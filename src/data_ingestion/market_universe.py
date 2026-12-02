"""Bounded market universe and session validation for daily collection."""

from contextlib import contextmanager
from datetime import date, datetime, timedelta, timezone
import fcntl
import json
from pathlib import Path
import re
from tempfile import NamedTemporaryFile
from uuid import uuid4

_SNAPSHOT_DIRECTORY = Path(__file__).resolve().parents[2] / "data" / "market_universe"


def _universe_counts(securities):
    counts = dict.fromkeys(("stock_sh", "stock_sz", "stock_bj", "etf_sh", "etf_sz"), 0)
    for code, asset in securities.items():
        if not isinstance(code, str) or not re.fullmatch(r"\d{6}\.(SH|SZ|BJ)", code):
            raise ValueError("invalid_security_code")
        if not isinstance(asset, dict) or asset.get("asset_type") not in (
            "a_share",
            "exchange_etf",
        ):
            raise ValueError("invalid_asset_type")
        category = "stock" if asset["asset_type"] == "a_share" else "etf"
        key = f"{category}_{code[-2:].lower()}"
        if key not in counts:
            raise ValueError("invalid_security_code")
        counts[key] += 1
    return counts


def _quality_anomalies(counts, prior, retained):
    anomalies = {}
    for key in counts:
        reasons = []
        if counts[key] * 5 < prior[key] * 4:
            reasons.append("count_decreased")
        if counts[key] * 5 > prior[key] * 6:
            reasons.append("count_increased")
        if retained[key] * 5 < prior[key] * 4:
            reasons.append("low_retention")
        if reasons:
            anomalies[key] = reasons
    return anomalies


def _validate_snapshot_quality(payload):
    quality = payload.get("quality")
    if quality is None:
        return  # Legacy snapshots remain unverified.
    if not isinstance(quality, dict):
        raise ValueError("invalid_universe_snapshot")
    status = quality.get("status")
    counts = _universe_counts(payload["securities"])
    if (
        quality.get("counts") != counts
        or quality.get("change_threshold_percent") != 20
        or status not in ("baseline_unavailable", "incomplete", "anomalous", "passed")
        or (status == "incomplete") != (not all(counts.values()))
        or (
            status in ("passed", "anomalous")
            and not quality.get("baseline_observed_at_utc")
        )
    ):
        raise ValueError("invalid_universe_snapshot")
    if status in ("passed", "anomalous"):
        prior = quality.get("baseline_counts")
        retained = quality.get("retained_counts")
        try:
            observed = datetime.fromisoformat(payload["observed_at_utc"])
            baseline = datetime.fromisoformat(quality["baseline_observed_at_utc"])
            if (
                observed.tzinfo is None
                or baseline.tzinfo is None
                or baseline >= observed
                or observed - baseline > timedelta(days=30)
                or not isinstance(prior, dict)
                or set(prior) != set(counts)
                or not isinstance(retained, dict)
                or set(retained) != set(counts)
                or any(
                    type(prior[k]) is not int
                    or prior[k] <= 0
                    or type(retained[k]) is not int
                    or retained[k] < 0
                    or retained[k] > min(prior[k], counts[k])
                    for k in counts
                )
            ):
                raise ValueError("invalid_universe_snapshot")
            anomalies = _quality_anomalies(counts, prior, retained)
            if quality.get("anomalies") != anomalies or (status == "anomalous") != bool(
                anomalies
            ):
                raise ValueError("invalid_universe_snapshot")
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError("invalid_universe_snapshot") from exc


def _universe_quality(securities, target_date, observed, directory):
    counts = _universe_counts(securities)
    quality = {
        "status": "baseline_unavailable",
        "counts": counts,
        "baseline_observed_at_utc": None,
        "change_threshold_percent": 20,
    }
    if not all(counts.values()):
        quality["status"] = "incomplete"
        return quality
    candidates = []
    for path in directory.glob("universe_*.json"):
        if not re.fullmatch(
            r"universe_\d{4}-\d{2}-\d{2}_[0-9a-f]{32}\.json", path.name
        ):
            continue
        try:
            previous = json.loads(path.read_text(encoding="utf-8"))
            when = datetime.fromisoformat(previous["observed_at_utc"])
            previous_target = date.fromisoformat(previous["target_date"])
            previous_securities = previous["securities"]
            if (
                when.tzinfo is None
                or when >= observed
                or observed - when > timedelta(days=30)
                or previous_target > target_date
                or previous["provider"] != "tushare"
                or previous["count"] != len(previous_securities)
                or previous.get("quality", {}).get("status")
                not in ("baseline_unavailable", "passed")
            ):
                continue
            _validate_snapshot_quality(previous)
            previous_counts = _universe_counts(previous_securities)
            if all(previous_counts.values()):
                candidates.append((when, previous_counts, previous_securities))
        except (OSError, ValueError, TypeError, KeyError, AttributeError):
            continue
    if not candidates:
        return quality
    when, prior, previous_securities = max(candidates, key=lambda item: item[0])
    retained = _universe_counts(
        {
            code: asset
            for code, asset in previous_securities.items()
            if code in securities
            and securities[code]["asset_type"] == asset["asset_type"]
        }
    )
    quality["baseline_observed_at_utc"] = when.isoformat()
    quality["baseline_counts"] = prior
    quality["retained_counts"] = retained
    quality["anomalies"] = _quality_anomalies(counts, prior, retained)
    quality["status"] = "anomalous" if quality["anomalies"] else "passed"
    return quality


def _save_universe_snapshot(assets, target_date, *, directory=None, observed_at=None):
    """Persist an observed universe without claiming upstream completeness."""
    if not assets or not isinstance(target_date, date):
        raise ValueError("universe_incomplete")
    securities = {}
    for code, asset in assets.items():
        if not re.fullmatch(r"\d{6}\.(SH|SZ|BJ)", code):
            raise ValueError("invalid_security_code")
        if asset.get("asset_type") not in ("a_share", "exchange_etf"):
            raise ValueError("invalid_asset_type")
        if asset["asset_type"] == "exchange_etf" and not code.endswith((".SH", ".SZ")):
            raise ValueError("invalid_security_code")
        name, listing = asset.get("name"), asset.get("list_date")
        if not isinstance(name, str) or not name.strip():
            name = code
        if listing is not None and not isinstance(listing, date):
            raise ValueError("invalid_list_date")
        securities[code] = {
            "asset_type": asset["asset_type"],
            "name": name,
            "list_date": listing.isoformat() if listing is not None else None,
        }
    observed = observed_at or datetime.now(timezone.utc)
    if observed.tzinfo is None:
        raise ValueError("invalid_observation_time")
    observed = observed.astimezone(timezone.utc)
    directory = Path(directory) if directory is not None else _SNAPSHOT_DIRECTORY
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / f"universe_{target_date.isoformat()}_{uuid4().hex}.json"
    payload = {
        "target_date": target_date.isoformat(),
        "observed_at_utc": observed.isoformat(),
        "provider": "tushare",
        "completeness": "unverified",
        "quality": _universe_quality(securities, target_date, observed, directory),
        "count": len(securities),
        "securities": securities,
    }
    with NamedTemporaryFile(
        mode="w", encoding="utf-8", dir=directory, delete=False
    ) as handle:
        temporary = Path(handle.name)
        try:
            json.dump(payload, handle, ensure_ascii=False, sort_keys=True)
            handle.flush()
        except BaseException:
            temporary.unlink(missing_ok=True)
            raise
    try:
        temporary.replace(path)
    except BaseException:
        temporary.unlink(missing_ok=True)
        raise
    return path


def _read_universe_snapshot_unlocked(target_date, *, directory=None):
    """Read an observed list only for its requested target day."""
    directory = Path(directory) if directory is not None else _SNAPSHOT_DIRECTORY
    candidates = []
    for path in directory.glob(f"universe_{target_date.isoformat()}_*.json"):
        if not re.fullmatch(
            r"universe_\d{4}-\d{2}-\d{2}_[0-9a-f]{32}\.json", path.name
        ):
            continue
        try:
            with path.open(encoding="utf-8") as handle:
                payload = json.load(handle)
            observed = datetime.fromisoformat(payload["observed_at_utc"])
            securities = payload["securities"]
            if (
                observed.tzinfo is None
                or payload["target_date"] != target_date.isoformat()
                or payload["provider"] != "tushare"
                or payload["completeness"] != "unverified"
                or not isinstance(securities, dict)
                or not securities
                or payload["count"] != len(securities)
            ):
                raise ValueError("invalid_universe_snapshot")
            _validate_snapshot_quality(payload)
        except FileNotFoundError:
            continue
        except (OSError, ValueError, TypeError, KeyError) as exc:
            raise ValueError("invalid_universe_snapshot") from exc
        candidates.append((observed, payload))
    return max(candidates, key=lambda item: item[0])[1] if candidates else None


def _cleanup_universe_snapshots_unlocked(directory, *, now=None, protected=()):
    """Remove old snapshots only; leave unknown or unreadable files untouched."""
    now = now or datetime.now(timezone.utc)
    if now.tzinfo is None:
        raise ValueError("invalid_observation_time")
    protected = {Path(path).resolve() for path in protected}
    candidates = []
    for path in Path(directory).glob("universe_*.json"):
        if not re.fullmatch(
            r"universe_\d{4}-\d{2}-\d{2}_[0-9a-f]{32}\.json", path.name
        ):
            continue
        try:
            with path.open(encoding="utf-8") as handle:
                payload = json.load(handle)
            observed = datetime.fromisoformat(payload["observed_at_utc"])
            securities = payload["securities"]
            if (
                observed.tzinfo is None
                or payload["provider"] != "tushare"
                or not isinstance(securities, dict)
                or not securities
                or payload["count"] != len(securities)
            ):
                continue
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError):
            continue
        candidates.append((observed, path))
    if not candidates:
        return
    latest = max(candidates, key=lambda item: item[0])[1]
    for observed, path in candidates:
        if (
            path != latest
            and path.resolve() not in protected
            and now - observed > timedelta(days=30)
        ):
            path.unlink(missing_ok=True)


@contextmanager
def _snapshot_access_lock(directory):
    """Keep readers and cleanup serialized across processes in the same workspace."""
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    with (directory / ".snapshot.lock").open("a", encoding="ascii") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(handle, fcntl.LOCK_UN)


def _read_universe_snapshot(target_date, *, directory=None):
    directory = Path(directory) if directory is not None else _SNAPSHOT_DIRECTORY
    with _snapshot_access_lock(directory):
        return _read_universe_snapshot_unlocked(target_date, directory=directory)


def _cleanup_universe_snapshots(directory, *, now=None, protected=()):
    with _snapshot_access_lock(directory):
        return _cleanup_universe_snapshots_unlocked(
            directory, now=now, protected=protected
        )


def _akshare_codes(stocks, etfs):
    if not stocks or not etfs:
        raise ValueError("universe_incomplete")
    result = {}
    for row in stocks:
        code = str(row.get("code", ""))
        if not re.fullmatch(r"\d{6}", code):
            raise ValueError("invalid_stock_code")
        if code.startswith(("60", "68")):
            exchange = "SH"
        elif code.startswith(("00", "30")):
            exchange = "SZ"
        elif code.startswith(("4", "8", "92")):
            exchange = "BJ"
        else:
            raise ValueError("invalid_stock_code")
        symbol = f"{code}.{exchange}"
        if symbol in result:
            raise ValueError("duplicate_security")
        result[symbol] = "a_share"
    for row in etfs:
        code = str(row.get("代码", "")).lower()
        if not re.fullmatch(r"(sh|sz)\d{6}", code):
            raise ValueError("invalid_etf_code")
        symbol = f"{code[2:]}.{code[:2].upper()}"
        if symbol in result:
            raise ValueError("duplicate_security")
        result[symbol] = "exchange_etf"
    return result


def _calendar_window(days, target: date, start: date | None, *, count=120):
    ordered = sorted(set(days))
    if not ordered or target not in ordered:
        raise ValueError("calendar_target_unavailable")
    eligible = [day for day in ordered if day <= target]
    if start is not None:
        if start > target or start < ordered[0]:
            raise ValueError("calendar_window_unavailable")
        return [day for day in eligible if day >= start]
    if len(eligible) < count:
        raise ValueError("calendar_window_unavailable")
    return eligible[-count:]


def _tushare_rows(rows, asset_type, exchange, page_limit):
    if not rows or len(rows) >= page_limit:
        raise ValueError("universe_incomplete")
    selected = {}
    excluded = 0
    for row in rows:
        code = row.get("ts_code")
        if not isinstance(code, str):
            raise ValueError("invalid_security_code")
        if asset_type == "exchange_etf" and code.endswith(".OF"):
            excluded += 1
            continue
        suffix = {"SSE": "SH", "SZSE": "SZ", "BSE": "BJ"}.get(exchange, exchange)
        if not re.fullmatch(r"\d{6}\." + suffix, code):
            raise ValueError("invalid_security_code")
        if asset_type == "exchange_etf" and (
            row.get("exchange") != exchange or row.get("list_status") != "L"
        ):
            raise ValueError("invalid_etf_metadata")
        if asset_type == "a_share" and row.get("list_status") != "L":
            raise ValueError("invalid_stock_status")
        value = row.get("list_date")
        if value:
            if not isinstance(value, str) or not re.fullmatch(r"\d{8}", value):
                raise ValueError("invalid_list_date")
            listing = date.fromisoformat(value)
        else:
            listing = None
        if code in selected:
            raise ValueError("duplicate_security")
        if asset_type == "exchange_etf":
            candidates = (row.get("csname"), row.get("extname"))
            name = next(
                (
                    item.strip()
                    for item in candidates
                    if isinstance(item, str) and item.strip()
                ),
                code,
            )
        else:
            name = row.get("name")
        if not isinstance(name, str) or not name.strip():
            raise ValueError("invalid_security_name")
        selected[code] = {
            "asset_type": asset_type,
            "name": name.strip(),
            "list_date": listing,
        }
    if not selected:
        raise ValueError("universe_incomplete")
    return selected, excluded


def _reference_rows(transport, api, params, fields):
    data = transport.request(api, params, fields)
    names, items = data.get("fields"), data.get("items")
    if (
        api in ("suspend_d", "fund_daily", "dividend", "fund_div")
        and names == []
        and items == []
    ):
        return []
    if (
        not isinstance(names, list)
        or not isinstance(items, list)
        or len(set(names)) != len(names)
        or not set(fields).issubset(names)
    ):
        raise ValueError("response_schema_invalid")
    rows = []
    for item in items:
        if not isinstance(item, (list, tuple)) or len(item) != len(names):
            raise ValueError("response_row_invalid")
        rows.append(dict(zip(names, item)))
    return rows


def _tushare_universe(transport):
    all_codes = {}
    excluded = 0
    for exchange in ("SSE", "SZSE", "BSE"):
        fields = ("ts_code", "name", "list_date", "delist_date", "list_status")
        rows = _reference_rows(
            transport, "stock_basic", {"exchange": exchange, "list_status": "L"}, fields
        )
        selected, dropped = _tushare_rows(rows, "a_share", exchange, 6000)
        if set(all_codes) & set(selected):
            raise ValueError("duplicate_security")
        all_codes.update(selected)
        excluded += dropped
    for exchange in ("SH", "SZ"):
        fields = (
            "ts_code",
            "csname",
            "extname",
            "exchange",
            "list_date",
            "list_status",
        )
        rows = _reference_rows(
            transport, "etf_basic", {"exchange": exchange, "list_status": "L"}, fields
        )
        selected, dropped = _tushare_rows(rows, "exchange_etf", exchange, 5000)
        if set(all_codes) & set(selected):
            raise ValueError("duplicate_security")
        all_codes.update(selected)
        excluded += dropped
    return all_codes, excluded


def _full_day_suspension(transport, code, day):
    fields = ("ts_code", "trade_date", "suspend_timing", "suspend_type")
    rows = _reference_rows(
        transport,
        "suspend_d",
        {"ts_code": code, "trade_date": day.strftime("%Y%m%d")},
        fields,
    )
    if len(rows) > 1:
        raise ValueError("suspension_response_ambiguous")
    if not rows:
        return False
    row = rows[0]
    if row["ts_code"] != code or row["trade_date"] != day.strftime("%Y%m%d"):
        raise ValueError("suspension_response_invalid")
    return row["suspend_type"] == "S" and row["suspend_timing"] in (None, "")


def _full_day_suspensions_in_range(transport, code, missing_days):
    """Verify many missing stock days with one bounded suspension response."""
    if not missing_days:
        return set()
    first, last = min(missing_days), max(missing_days)
    fields = ("ts_code", "trade_date", "suspend_timing", "suspend_type")
    rows = _reference_rows(
        transport,
        "suspend_d",
        {
            "ts_code": code,
            "start_date": first.strftime("%Y%m%d"),
            "end_date": last.strftime("%Y%m%d"),
        },
        fields,
    )
    if len(rows) >= 5000:
        raise ValueError("suspension_response_incomplete")
    seen = set()
    ambiguous = set()
    confirmed = set()
    for row in rows:
        value = row["trade_date"]
        if (
            row["ts_code"] != code
            or not isinstance(value, str)
            or not re.fullmatch(r"\d{8}", value)
            or row["suspend_type"] not in ("S", "R")
            or row["suspend_timing"] is not None
            and not isinstance(row["suspend_timing"], str)
        ):
            raise ValueError("suspension_response_invalid")
        day = date.fromisoformat(value)
        if day < first or day > last:
            raise ValueError("suspension_response_invalid")
        if day in seen:
            ambiguous.add(day)
            confirmed.discard(day)
            continue
        seen.add(day)
        if row["suspend_type"] == "S" and row["suspend_timing"] in (None, ""):
            confirmed.add(day)
    return confirmed - ambiguous


def _suspended_codes(transport, day):
    fields = ("ts_code", "trade_date", "suspend_timing", "suspend_type")
    rows = _reference_rows(
        transport,
        "suspend_d",
        {"trade_date": day.strftime("%Y%m%d"), "suspend_type": "S"},
        fields,
    )
    if len(rows) >= 5000:
        raise ValueError("suspension_response_incomplete")
    found = {}
    for row in rows:
        code = row["ts_code"]
        if (
            not isinstance(code, str)
            or not re.fullmatch(r"\d{6}\.(SH|SZ|BJ)", code)
            or row["trade_date"] != day.strftime("%Y%m%d")
        ):
            raise ValueError("suspension_response_invalid")
        if code in found:
            raise ValueError("suspension_response_ambiguous")
        found[code] = row["suspend_type"] == "S" and row["suspend_timing"] in (None, "")
    return {code for code, confirmed in found.items() if confirmed}

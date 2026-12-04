"""Plan daily market updates from persisted projections and trading sessions."""

from dataclasses import asdict, dataclass, replace
from datetime import date, datetime, timezone
import re
import json
import sys
import time
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Literal


from .market_gap import _missing_dates


def _persist_suspension_days(code, days, target, audit=None):
    from .market_suspension_store import (
        ConfirmedSuspension,
        persist_confirmed_suspensions,
    )

    observed_by_day = (audit or {}).get("suspension_observed_at", {})
    if any(day.isoformat() not in observed_by_day for day in days):
        if audit is not None:
            audit["suspension_persistence_reason"] = (
                "suspension_observation_time_missing"
            )
        return False
    facts = tuple(
        ConfirmedSuspension(
            code,
            day,
            "ts_suspend_d_v1",
            datetime.fromisoformat(value) if isinstance(value, str) else value,
        )
        for day in sorted(set(days))
        for value in (observed_by_day[day.isoformat()],)
    )
    try:
        result = persist_confirmed_suspensions(facts, target_date=target)
    except (ValueError, RuntimeError):
        if audit is not None:
            audit["suspension_persistence_reason"] = "suspension_store_failed"
        return False
    if audit is not None:
        audit["suspension_persistence_reason"] = result.reason or (
            "suspension_evidence_conflict" if result.conflict_days else None
        )
    return (
        not result.reason
        and not result.conflict_days
        and set(result.confirmed_days) == set(days)
    )


class _ObservedSuspensionDays(frozenset):
    def __new__(cls, days, observed_at):
        instance = super().__new__(cls, days)
        instance.observed_at = observed_at
        return instance


def _record_suspension_observations(audit, observed_days):
    observed = getattr(observed_days, "observed_at", None)
    if audit is not None and observed is not None:
        audit.setdefault("suspension_observed_at", {}).update(
            {day.isoformat(): observed.isoformat() for day in observed_days}
        )


def _observe_and_reconcile_suspensions(transport, code, days):
    from .market_suspension_store import _apply_reversals, _observe_suspensions

    observation = _observe_suspensions(transport, code=code, days=days)
    if observation.reversed_days:
        _apply_reversals(code, observation.reversed_days, observation.observed_at)
    return _ObservedSuspensionDays(observation.confirmed, observation.observed_at)


def _daily_prefetch_sessions(days, stored_inventory):
    if not days:
        return ()
    # Catch up recent tails with one shared window; old histories must not
    # turn daily acquisition into an unbounded market-wide backfill.
    eligible = set(days[-20:])
    first = days[-3:][0]
    prior_counts = {}
    for _, stored in stored_inventory:
        if not isinstance(stored, dict):
            continue
        tracks = [stored[mode] for mode in ("raw", "qfq", "bfq")]
        if not all(tracks) or not (tracks[0] == tracks[1] == tracks[2]):
            continue
        previous = max(tracks[0])
        if previous in eligible and previous < days[-1]:
            prior_counts[previous] = prior_counts.get(previous, 0) + 1
    if prior_counts:
        # An isolated old tail must not consume the shared budget before
        # the largest group of daily updates can acquire its target date.
        common_prior = max(prior_counts, key=lambda day: (prior_counts[day], day))
        first = min(first, common_prior)
    return tuple(day for day in days if day >= first)


def _coverage_window(start, end, present):
    existing = set().union(*(present[mode] for mode in ("raw", "qfq", "bfq")))
    return (min({start, *existing}), max({end, *existing}))


def _history_differences(code, rows_by_mode):
    from .db_config import execute_query

    columns = (
        "open_price",
        "high_price",
        "low_price",
        "close_price",
        "volume",
        "amount",
    )
    queries = {
        "none": "SELECT stock_code,trade_date,open_price,high_price,low_price,close_price,volume,amount,pre_close,suspend_flag FROM trade_stock_daily_raw WHERE stock_code=%s",
        "front": "SELECT stock_code,trade_date,open_price,high_price,low_price,close_price,volume,amount,turnover_rate FROM trade_stock_daily_qfq WHERE stock_code=%s",
        "back": "SELECT stock_code,trade_date,open_price,high_price,low_price,close_price,volume,amount,turnover_rate FROM trade_stock_daily_bfq WHERE stock_code=%s",
    }
    counts = {}
    for mode, label in (("none", "raw"), ("front", "qfq"), ("back", "bfq")):
        fields = columns + (
            ("pre_close", "suspend_flag") if mode == "none" else ("turnover_rate",)
        )
        stored = {
            str(row["trade_date"])[:10]: row
            for row in execute_query(queries[mode], (code,))
        }
        incoming = {str(row["trade_date"])[:10]: row for row in rows_by_mode[mode]}
        counts[label] = sum(
            day not in incoming
            or any(old.get(field) != incoming[day].get(field) for field in fields)
            for day, old in stored.items()
        )
    return counts


def _daily_batch_prior_changed(code, prior, batch):
    """Compare the batch overlap with all three stored price tracks."""
    from .db_config import execute_query

    tables = {
        "none": "trade_stock_daily_raw",
        "front": "trade_stock_daily_qfq",
        "back": "trade_stock_daily_bfq",
    }
    columns = (
        "open_price",
        "high_price",
        "low_price",
        "close_price",
        "volume",
        "amount",
    )
    for mode, table in tables.items():
        selected = [
            row
            for row in batch.rows_by_mode[mode]
            if str(row["trade_date"])[:10] == prior.isoformat()
        ]
        if len(selected) != 1:
            return True
        fields = columns + (
            ("pre_close", "suspend_flag") if mode == "none" else ("turnover_rate",)
        )
        rows = execute_query(
            f"SELECT {','.join(fields)} FROM {table} "
            "WHERE stock_code=%s AND trade_date=%s",
            (code, prior.isoformat()),
        )
        if len(rows) != 1 or any(
            rows[0].get(field) != selected[0].get(field) for field in fields
        ):
            return True
    return False


def _daily_batch_prior_changes(candidates):
    """Compare cached overlaps with the three tables using bounded group reads."""
    from collections import defaultdict

    from .db_config import execute_query

    tables = {
        "none": (
            "trade_stock_daily_raw",
            (
                "open_price",
                "high_price",
                "low_price",
                "close_price",
                "volume",
                "amount",
                "pre_close",
                "suspend_flag",
                "rebuild_source",
            ),
        ),
        "front": (
            "trade_stock_daily_qfq",
            (
                "open_price",
                "high_price",
                "low_price",
                "close_price",
                "volume",
                "amount",
                "turnover_rate",
            ),
        ),
        "back": (
            "trade_stock_daily_bfq",
            (
                "open_price",
                "high_price",
                "low_price",
                "close_price",
                "volume",
                "amount",
                "turnover_rate",
            ),
        ),
    }
    groups = defaultdict(list)
    for (code, prior), batch in candidates.items():
        groups[prior].append((code, batch))
    changed = {key: False for key in candidates}
    unknown = set()
    for prior, entries in groups.items():
        for offset in range(0, len(entries), 100):
            chunk = entries[offset : offset + 100]
            codes = [code for code, _ in chunk]
            placeholders = ",".join(["%s"] * len(codes))
            for mode, (table, fields) in tables.items():
                rows_by_code = {}
                query = (
                    f"SELECT stock_code,{','.join(fields)} FROM {table} "
                    f"WHERE trade_date=%s AND stock_code IN ({placeholders})"
                )
                try:
                    rows = execute_query(query, (prior.isoformat(), *codes))
                except Exception:
                    unknown.update((code, prior) for code in codes)
                    continue
                for row in rows:
                    rows_by_code.setdefault(row["stock_code"], []).append(row)
                for code, batch in chunk:
                    selected = [
                        row
                        for row in batch.rows_by_mode[mode]
                        if str(row["trade_date"])[:10] == prior.isoformat()
                    ]
                    stored = rows_by_code.get(code, [])
                    stock_ratio = (
                        getattr(batch, "provenance", {}).get("source_interface")
                        == "daily+adj_factor"
                    )
                    if (
                        stock_ratio
                        and mode == "none"
                        and len(selected) == len(stored) == 1
                    ):
                        try:
                            difference = _stock_raw_overlap_amount(
                                stored[0], selected[0]
                            )
                            batch.provenance["overlap_amount_difference"] = str(
                                difference
                            )
                        except ValueError:
                            changed[(code, prior)] = True
                        continue
                    compare_fields = (
                        fields[:5]
                        if stock_ratio
                        else tuple(f for f in fields if f != "rebuild_source")
                    )
                    if (
                        len(selected) != 1
                        or len(stored) != 1
                        or any(
                            stored[0].get(field) != selected[0].get(field)
                            for field in compare_fields
                        )
                    ):
                        changed[(code, prior)] = True
    return {
        key: True if changed[key] else None if key in unknown else False
        for key in candidates
    }


def _stock_increment_eligible(batch, prior, target, overlap_changed):
    from decimal import Decimal, InvalidOperation

    try:
        factors = batch.provenance["stock_factor_values"]
        values = [Decimal(str(value)) for value in factors.values()]
        return (
            overlap_changed is False
            and prior.isoformat() in factors
            and target.isoformat() in factors
            and bool(values)
            and all(
                value.is_finite() and value > 0 and value == values[0]
                for value in values
            )
        )
    except (KeyError, AttributeError, TypeError, InvalidOperation):
        return False


def _stock_increment_overlap(batch, prior, state):
    from .price_projection_store import _same_market_value

    fields = (
        "open_price",
        "high_price",
        "low_price",
        "close_price",
        "volume",
        "amount",
    )
    if len(state) != 3 or any(
        len(rows) != 1 or len(rows[0]) != 10 or rows[0][0] != prior for rows in state
    ):
        raise ValueError("raw_overlap_changed")
    for index, mode in enumerate(("none", "front", "back")):
        rows = [
            row
            for row in batch.rows_by_mode[mode]
            if str(row["trade_date"])[:10] == prior.isoformat()
        ]
        if len(rows) != 1:
            raise ValueError("raw_overlap_changed")
        stored = dict(zip(fields, state[index][0][4:]))
        if mode == "none":
            stored["rebuild_source"] = state[index][0][2]
            difference = _stock_raw_overlap_amount(stored, rows[0])
        elif any(
            not _same_market_value(stored[field], rows[0].get(field))
            for field in fields[:5]
        ):
            raise ValueError("raw_overlap_changed")
    return difference


def _backfill_covers_required_start(audit, observed):
    try:
        requested = date.fromisoformat(audit["requested_start"])
        listed = (
            date.fromisoformat(audit["list_date"]) if audit.get("list_date") else None
        )
    except (ValueError, TypeError, KeyError):
        return False
    if listed is not None and listed > observed:
        return False
    required = max(_five_year_start(observed), listed or date.min)
    return requested <= required


def _history_maintenance_limit(universe_size):
    return (universe_size + 19) // 20 if universe_size else 0


def _history_maintenance_plan(*, required, due, limit):
    ordered = list(dict.fromkeys(required))
    ordered.extend(code for code in sorted(set(due)) if code not in ordered)
    return tuple(ordered[:limit]), tuple(ordered[limit:])


def _reconciliation_plan(codes, sessions, report_dir):
    """Prioritize securities without a recent, successfully recorded full refresh."""
    known = {}
    attempted = {}
    if report_dir is not None:
        for path in Path(report_dir).glob("market_update_*.json"):
            try:
                report = json.loads(path.read_text(encoding="utf-8"))
                if report.get("provider") != "tushare":
                    continue
                observed = date.fromisoformat(report["target_date"])
                if observed > sessions[-1]:
                    continue
                for row in report["securities"]:
                    code = row["security_code"]
                    audit = row.get("audit") or {}
                    if audit.get("reconciliation_attempted") is True:
                        attempted[code] = max(observed, attempted.get(code, date.min))
                    backfill_completed = (
                        report.get("universe", {}).get("scope")
                        == "authorized_full_market_batch"
                        and row.get("status") == "updated"
                        and not row.get("missing_dates")
                        and audit.get("requested_end") == observed.isoformat()
                        and _backfill_covers_required_start(audit, observed)
                    )
                    if row.get("status") not in ("updated", "unchanged") or (
                        audit.get("reconciliation_completed") is not True
                        and not backfill_completed
                    ):
                        continue
                    start = date.fromisoformat(
                        audit["reconciliation_start"]
                        if audit.get("reconciliation_completed") is True
                        else audit["requested_start"]
                    )
                    if start > observed:
                        continue
                    if (
                        code in codes
                        and observed > known.get(code, (date.min, date.max))[0]
                    ):
                        known[code] = (observed, start)
            except (OSError, ValueError, KeyError, TypeError, AttributeError):
                continue
    threshold = sessions[-20] if len(sessions) >= 20 else sessions[0]
    due = [
        code
        for code in sorted(codes)
        if known.get(code, (date.min, date.max))[0] < threshold
    ]
    due.sort(
        key=lambda code: (
            attempted.get(code, date.min),
            known.get(code, (date.min, date.max))[0],
            code,
        )
    )
    budget = _history_maintenance_limit(len(codes))
    return set(due[:budget]), known


@dataclass(frozen=True)
class MarketUpdateRequest:
    target_date: date
    start_date: date | None = None
    security_codes: tuple[str, ...] | None = None
    dry_run: bool = True
    force_full_refresh: bool = False


@dataclass(frozen=True)
class SecurityUpdateResult:
    security_code: str
    status: Literal["updated", "unchanged", "suspended", "pending", "failed"]
    missing_dates: tuple[date, ...]
    reason: str | None


@dataclass(frozen=True)
class MarketUpdateResult:
    target_date: date
    start_date: date
    status: Literal["complete", "partial", "failed", "closed"]
    securities: tuple[SecurityUpdateResult, ...]
    report_path: str | None


class _TqdmMarketUpdateProgress:
    def __init__(self, stream, *, tqdm_factory=None):
        if tqdm_factory is None:
            from tqdm import tqdm

            tqdm_factory = tqdm
        self._stream = stream
        self._factory = tqdm_factory
        self._bar = None
        self._closed = False
        self._counts = {
            status: 0
            for status in ("updated", "unchanged", "suspended", "pending", "failed")
        }

    def start(self, total):
        self._bar = self._factory(
            total=total,
            desc="C02 行情日更",
            file=self._stream,
            mininterval=0.5,
            disable=False,
        )

    def complete_security(self, result):
        if self._bar is None:
            return
        self._counts[result.status] += 1
        self._bar.set_postfix(
            {"current": result.security_code, **self._counts}, refresh=False
        )
        self._bar.update(1)
        if result.status == "failed":
            self._bar.write(
                "daily_failure "
                f"code={result.security_code} reason={result.reason or 'update_failed'}",
                file=self._stream,
            )

    def close(self):
        if self._closed:
            return
        self._closed = True
        if self._bar is not None:
            self._bar.close()

    def finish(self):
        pass

    def write_summary(self, message):
        if self._bar is None:
            print(message, file=self._stream, flush=True)
        else:
            self._bar.write(message, file=self._stream)


class _TextMarketUpdateProgress:
    def __init__(self, stream, *, monotonic=time.monotonic):
        self._stream = stream
        self._monotonic = monotonic
        self._total = 0
        self._completed = 0
        self._last_snapshot_completed = 0
        self._last_snapshot_at = 0.0
        self._current = "none"
        self._closed = False
        self._finished = False
        self._counts = {
            status: 0
            for status in ("updated", "unchanged", "suspended", "pending", "failed")
        }

    def start(self, total):
        self._total = total
        self._last_snapshot_at = self._monotonic()
        self._snapshot("started")

    def complete_security(self, result):
        self._completed += 1
        self._current = result.security_code
        self._counts[result.status] += 1
        now = self._monotonic()
        if (
            self._completed - self._last_snapshot_completed >= 100
            or now - self._last_snapshot_at >= 60
        ):
            self._snapshot("running", now=now)
        if result.status == "failed":
            print(
                "daily_failure "
                f"code={result.security_code} reason={result.reason or 'update_failed'}",
                file=self._stream,
                flush=True,
            )

    def finish(self):
        if self._finished:
            return
        self._finished = True
        self._snapshot("finished")

    def write_summary(self, message):
        print(message, file=self._stream, flush=True)

    def close(self):
        self._closed = True

    def _snapshot(self, phase, *, now=None):
        print(
            "daily_progress "
            f"completed={self._completed} total={self._total} "
            + " ".join(
                f"{status}={self._counts[status]}"
                for status in ("updated", "unchanged", "suspended", "pending", "failed")
            )
            + f" current={self._current} phase={phase}",
            file=self._stream,
            flush=True,
        )
        self._last_snapshot_completed = self._completed
        self._last_snapshot_at = self._monotonic() if now is None else now


def _create_market_update_progress(stream):
    if stream.isatty():
        return _TqdmMarketUpdateProgress(stream)
    return _TextMarketUpdateProgress(stream)


def _five_year_start(target):
    try:
        return target.replace(year=target.year - 5)
    except ValueError:
        return target.replace(year=target.year - 5, day=28)


def _sessions(provider, target, start):
    from .market_universe import _calendar_window

    if provider == "akshare":
        import akshare as ak

        frame = ak.calendar_trade_date_hist_sina()
        days = [date.fromisoformat(str(value)[:10]) for value in frame["trade_date"]]
        if days and min(days) <= target <= max(days) and target not in days:
            return []
        return _calendar_window(days, target, start or _five_year_start(target))
    from .market_universe import _reference_rows
    from .tushare_transport import TushareTransport

    left = start or _five_year_start(target)
    fields = ("exchange", "cal_date", "is_open", "pretrade_date")
    rows = _reference_rows(
        TushareTransport(),
        "trade_cal",
        {
            "exchange": "SSE",
            "start_date": left.strftime("%Y%m%d"),
            "end_date": target.strftime("%Y%m%d"),
        },
        fields,
    )
    calendar = {}
    for row in rows:
        if row["exchange"] != "SSE" or row["is_open"] not in (0, 1, "0", "1"):
            raise ValueError("calendar_invalid")
        value = row["cal_date"]
        if not isinstance(value, str) or len(value) != 8 or not value.isdigit():
            raise ValueError("calendar_invalid")
        day = date.fromisoformat(value)
        if day in calendar or not left <= day <= target:
            raise ValueError("calendar_invalid")
        calendar[day] = str(row["is_open"]) == "1"
    if len(calendar) != (target - left).days + 1:
        raise ValueError("calendar_incomplete")
    if not calendar[target]:
        return []
    open_days = sorted(day for day, opened in calendar.items() if opened)
    return open_days


def _stored_dates(code):
    from .db_config import execute_query

    queries = {
        "raw": "SELECT trade_date FROM trade_stock_daily_raw WHERE stock_code=%s",
        "qfq": "SELECT trade_date FROM trade_stock_daily_qfq WHERE stock_code=%s",
        "bfq": "SELECT trade_date FROM trade_stock_daily_bfq WHERE stock_code=%s",
    }
    return {
        name: {row["trade_date"] for row in execute_query(sql, (code,))}
        for name, sql in queries.items()
    }


def _stored_dates_batch(codes):
    from .db_config import execute_query

    if not codes:
        return {}
    selected = {code: {"raw": set(), "qfq": set(), "bfq": set()} for code in codes}
    placeholders = ",".join(["%s"] * len(codes))
    tables = {
        "raw": "trade_stock_daily_raw",
        "qfq": "trade_stock_daily_qfq",
        "bfq": "trade_stock_daily_bfq",
    }
    for mode, table in tables.items():
        rows = execute_query(
            f"SELECT stock_code,trade_date FROM {table} WHERE stock_code IN ({placeholders})",
            tuple(codes),
        )
        for row in rows:
            selected[row["stock_code"]][mode].add(row["trade_date"])
    return selected


def _stored_codes(codes, automatic):
    if not automatic:
        for code in codes:
            yield code, None
        return
    for offset in range(0, len(codes), 100):
        group = codes[offset : offset + 100]
        try:
            items = _stored_dates_batch(group)
        except Exception:
            for code in group:
                yield code, False
        else:
            for code in group:
                yield code, items[code]


def _collect_one(
    provider,
    code,
    start,
    end,
    asset_type=None,
    listing_unknown=False,
    *,
    expected_days=None,
    audit=None,
    incremental_state=None,
    observed_full_state=None,
    prefetched_batch=None,
    stock_ratio_required=False,
    fund_factors_evidence=None,
):
    span = (end - start).days + 1
    safe_days = 1999 if provider == "akshare" else 3650
    if span > safe_days:
        return "pending", "requires_full_reprojection"
    from .akshare_market_provider import AKShareMarketProvider
    from .db_config import _connection_options
    from .market_row_validation import validate_projection_batch
    from .price_projection_store import (
        _write_projection_batch,
        _write_qfq_refresh_with_increment,
        write_projection_batch,
    )

    required_schema = {
        "akshare": "ai_quant_sys_tushare_akshare_baseline",
        "tushare": "ai_quant_sys_tushare",
    }.get(provider)
    if required_schema is None or _connection_options()["database"] != required_schema:
        return "failed", "provider_schema_mismatch"
    market_provider = None
    if provider != "akshare":
        if asset_type not in ("a_share", "exchange_etf"):
            return "pending", "security_type_unknown"
    if expected_days is None:
        expected_days = _sessions(provider, end, start)
    batch = prefetched_batch
    if (
        batch is None
        and stock_ratio_required
        and provider == "tushare"
        and asset_type == "a_share"
    ):
        from .market_daily_batch import _fetch_single_stock_ratio
        from .tushare_transport import TushareTransport

        try:
            batch = _fetch_single_stock_ratio(
                TushareTransport(), code, tuple(expected_days), confirmed_suspensions=()
            )
        except (ValueError, TypeError, KeyError, RuntimeError):
            return "pending", "stock_ratio_candidate_unavailable"
    if batch is None:
        if provider == "akshare":
            market_provider = AKShareMarketProvider()
        else:
            from .tushare_market_provider import TushareMarketProvider
            from .tushare_transport import TushareTransport

            market_provider = TushareMarketProvider(
                TushareTransport(), {code: asset_type}
            )
        batch = (
            market_provider._fetch_extended_batch(code, start, end)
            if provider == "tushare" and span > 365
            else market_provider.fetch_batch(code, start, end)
        )
    if audit is not None:
        source = getattr(batch, "provenance", {})
        allowed = (
            "provider",
            "interfaces",
            "source_interface",
            "source_adjustment_reference_date",
            "snapshot_observed_at",
            "batch_source_observed_at",
            "volume_unit",
            "amount_unit",
            "factor_only_dates",
            "no_trade_placeholder_dates",
            "confirmed_full_day_suspensions",
            "safe_error_code",
        )
        audit["actual_source"] = {key: source[key] for key in allowed if key in source}
    if not batch.is_complete:
        if provider == "tushare" and asset_type == "exchange_etf":
            safe_code = getattr(batch, "provenance", {}).get("safe_error_code")
            if span <= 365 or safe_code in {
                "factor_coverage_invalid",
                "empty_response",
                "response_schema_invalid",
            }:
                from .market_universe import _reference_rows

                try:
                    rows = _reference_rows(
                        TushareTransport(),
                        "fund_daily",
                        {
                            "ts_code": code,
                            "start_date": end.strftime("%Y%m%d"),
                            "end_date": end.strftime("%Y%m%d"),
                        },
                        ("ts_code", "trade_date"),
                    )
                except (ValueError, RuntimeError):
                    rows = None
                if rows == []:
                    return "pending", "missing_target_date"
        if provider == "tushare" and span > 365:
            return "pending", "long_window_unverified"
        if provider == "tushare" and asset_type == "a_share":
            observed_days = _observe_and_reconcile_suspensions(
                TushareTransport(), code, (end,)
            )
            _record_suspension_observations(audit, observed_days)
            if end in observed_days:
                return "suspended", "confirmed_full_day_suspension"
        return "failed", "provider_batch_incomplete"
    if not validate_projection_batch(batch.rows_by_mode).is_valid:
        return "failed", "batch_validation_failed"
    missing_by_mode = []
    for rows in batch.rows_by_mode.values():
        actual = {date.fromisoformat(str(row["trade_date"])[:10]) for row in rows}
        missing_by_mode.append(set(expected_days) - actual)
    unknown_prefix = False
    historical_suspensions = False
    verified_batch_suspensions = {
        date.fromisoformat(value)
        for value in getattr(batch, "provenance", {}).get(
            "confirmed_full_day_suspensions", ()
        )
    }
    stock_available_bar_days = False
    etf_available_bar_days = False
    if any(missing_by_mode):
        if (
            provider == "tushare"
            and asset_type == "a_share"
            and all(gap == missing_by_mode[0] for gap in missing_by_mode)
        ):
            missing_days = sorted(missing_by_mode[0])
            if audit is not None:
                audit["no_valid_bar_dates"] = [day.isoformat() for day in missing_days]
            if set(missing_days) <= verified_batch_suspensions:
                historical_suspensions = bool(missing_days)
                if audit is not None:
                    audit["suspension_evidence"] = "daily_batch_suspend_d"
            else:
                try:
                    observed_days = _observe_and_reconcile_suspensions(
                        TushareTransport(), code, tuple(missing_days)
                    )
                    _record_suspension_observations(audit, observed_days)
                    historical_suspensions = set(missing_days) <= observed_days
                except (ValueError, RuntimeError) as exc:
                    if str(exc) in {
                        "suspension_store_failed",
                        "suspension_evidence_conflict",
                    }:
                        return "pending", str(exc)
                    if audit is not None:
                        audit["suspension_evidence"] = "unavailable"
            if historical_suspensions and audit is not None:
                audit["confirmed_suspension_dates"] = [
                    day.isoformat() for day in missing_days
                ]
            if end in missing_by_mode[0]:
                if historical_suspensions:
                    return "suspended", "confirmed_full_day_suspension"
                return "pending", "missing_target_date"
            stock_available_bar_days = not listing_unknown
        if (
            provider == "tushare"
            and asset_type == "exchange_etf"
            and all(gap == missing_by_mode[0] for gap in missing_by_mode)
        ):
            if audit is not None:
                audit["no_valid_bar_dates"] = [
                    day.isoformat() for day in sorted(missing_by_mode[0])
                ]
            if end in missing_by_mode[0]:
                return "pending", "missing_target_date"
            etf_available_bar_days = not listing_unknown
        if provider == "tushare" and asset_type == "exchange_etf" and listing_unknown:
            first_gap = missing_by_mode[0]
            unknown_prefix = (
                bool(first_gap)
                and all(gap == first_gap for gap in missing_by_mode)
                and end not in first_gap
                and all(day < min(set(expected_days) - first_gap) for day in first_gap)
            )
        if (
            not unknown_prefix
            and not historical_suspensions
            and not stock_available_bar_days
            and not etf_available_bar_days
        ):
            return "pending", "missing_dates"
    if (
        provider == "tushare"
        and asset_type == "a_share"
        and batch.provenance.get("source_interface") == "daily+adj_factor"
    ):
        from .tushare_transport import TushareTransport

        return _collect_stock_ratio_candidate(
            code, batch, end, TushareTransport(), audit if audit is not None else {}
        )
    if audit is not None and audit.get("reconciliation_attempted"):
        audit["reconciliation_difference_counts"] = _history_differences(
            code, batch.rows_by_mode
        )
    basis = (
        batch.provenance.get("source_adjustment_reference_date")
        if provider == "tushare"
        else end
    )
    qfq_refresh_reason = {
        "event_or_factor",
        "source_price_revision",
        "scheduled_reconciliation",
        "explicit_source_revision",
    }
    if (
        provider == "tushare"
        and observed_full_state is not None
        and audit is not None
        and audit.get("refresh_reason") in qfq_refresh_reason
    ):
        latest = [max(row[0] for row in rows) for rows in observed_full_state]
        raw_increment = [
            row
            for row in batch.rows_by_mode["none"]
            if date.fromisoformat(str(row["trade_date"])[:10]) > latest[0]
        ]
        hfq_increment = [
            row
            for row in batch.rows_by_mode["back"]
            if date.fromisoformat(str(row["trade_date"])[:10]) > latest[2]
        ]
        try:
            affected = _write_qfq_refresh_with_increment(
                batch.rows_by_mode["front"],
                raw_increment,
                hfq_increment,
                basis,
                observed_full_state,
                {},
            )
        except ValueError as exc:
            if audit is not None:
                audit["refresh_write"] = "rejected"
                audit["refresh_write_reason"] = str(exc)
            return "pending", str(exc)
        if audit is not None:
            audit["refresh_write"] = "committed" if affected else "already_current"
            audit["qfq_rows_candidate"] = len(batch.rows_by_mode["front"])
            audit["raw_rows_candidate"] = len(raw_increment)
            audit["hfq_rows_candidate"] = len(hfq_increment)
            audit["refresh_rows_affected"] = affected
    elif incremental_state is None and observed_full_state is None:
        write_projection_batch(batch.rows_by_mode, basis)
    else:
        fund_factors = fund_factors_evidence
        if incremental_state is not None and asset_type == "exchange_etf":
            raw_factors = batch.provenance.get("fund_factor_values")
            if raw_factors is not None:
                fund_factors = {
                    date.fromisoformat(day): value for day, value in raw_factors.items()
                }
        _write_projection_batch(
            batch.rows_by_mode,
            basis,
            incremental_state=incremental_state,
            observed_full_state=observed_full_state,
            **({"fund_factors": fund_factors} if fund_factors is not None else {}),
        )
    if unknown_prefix:
        return "pending", "listing_date_unknown"
    return (
        "updated",
        "confirmed_historical_suspensions" if historical_suspensions else None,
    )


def update_market_history(request: MarketUpdateRequest) -> MarketUpdateResult:
    return _update_market_history(request, "tushare")


def _update_market_history(request, provider, *, report_dir=None, progress=None):
    codes = request.security_codes
    if (
        provider not in ("akshare", "tushare")
        or request.target_date > date.today()
        or (request.start_date is not None and request.start_date > request.target_date)
        or (codes is not None and len(codes) != len(set(codes)))
        or (
            codes is not None
            and any(
                not isinstance(code, str)
                or not re.fullmatch(r"\d{6}\.(SH|SZ|BJ)", code)
                for code in codes
            )
        )
        or (not request.dry_run and codes is not None and len(codes) > 10)
        or (not request.dry_run and not codes and provider != "tushare")
        or (
            request.force_full_refresh
            and (provider != "tushare" or request.dry_run or not codes)
        )
    ):
        raise ValueError("scope_rejected")
    days = _sessions(provider, request.target_date, request.start_date)
    if not days:
        result = MarketUpdateResult(
            request.target_date,
            request.start_date or request.target_date,
            "closed",
            (),
            None,
        )
        if report_dir is not None:
            path = _write_report(result, provider, report_dir, {"scope": "closed"})
            result = replace(result, report_path=str(path))
        return result
    assets = {}
    excluded = None
    universe_quality = {}
    if provider == "tushare":
        from .market_universe import _tushare_universe
        from .tushare_transport import TushareTransport

        assets, excluded = _tushare_universe(TushareTransport())
        if not request.dry_run and not request.security_codes:
            from .market_universe import (
                _SNAPSHOT_DIRECTORY,
                _cleanup_universe_snapshots,
                _read_universe_snapshot,
                _save_universe_snapshot,
            )

            snapshot_path = _save_universe_snapshot(assets, request.target_date)
            if snapshot_path is not None:
                observed_snapshot = _read_universe_snapshot(request.target_date)
                if observed_snapshot and set(
                    observed_snapshot.get("securities", {})
                ) == set(assets):
                    universe_quality = observed_snapshot.get("quality") or {}
            _cleanup_universe_snapshots(_SNAPSHOT_DIRECTORY)
    if not request.security_codes:
        if provider == "akshare":
            codes = tuple(sorted(_akshare_universe()))
        else:
            codes = tuple(sorted(assets))
        universe_unverified = True
    else:
        codes = request.security_codes
        universe_unverified = False
    reconciliation, reconciled = (set(), {})
    if provider == "tushare" and not request.dry_run and report_dir is not None:
        reconciliation, reconciled = _reconciliation_plan(codes, days, report_dir)
    scheduled_reconciliation = set(reconciliation)
    reconciliation_threshold = days[-20] if len(days) >= 20 else days[0]
    scheduled_reconciliation_backlog = {
        code
        for code in codes
        if reconciled.get(code, (date.min, date.max))[0] < reconciliation_threshold
    } - scheduled_reconciliation
    reconciliation = set()
    batch_stock_signals = {}
    batch_etf_signals = {}
    daily_market_cache = None
    daily_suspension_evidence = {}
    suspension_observed_at = {}
    processing_codes = tuple(sorted(codes))
    stored_inventory = tuple(_stored_codes(processing_codes, universe_unverified))
    saved_suspensions = None
    saved_suspensions_failed = False
    if provider == "tushare" and not request.dry_run and universe_unverified:
        from .market_suspension_store import read_confirmed_suspension_dates

        candidates = tuple(
            code
            for code, stored in stored_inventory
            if isinstance(stored, dict)
            and assets.get(code, {}).get("asset_type") == "a_share"
            and all(
                stored[mode] and max(stored[mode]) <= request.target_date
                for mode in stored
            )
        )
        try:
            saved_suspensions = read_confirmed_suspension_dates(
                candidates, days[0], request.target_date
            )
        except RuntimeError:
            saved_suspensions_failed = True
    if (
        provider == "tushare"
        and not request.dry_run
        and universe_unverified
        and len(codes) >= 100
        and len(days) >= 2
    ):
        from .market_daily_batch import prefetch_daily_market

        stock_codes = tuple(
            code
            for code in codes
            if assets.get(code, {}).get("asset_type") == "a_share"
        )
        etf_codes = tuple(
            code
            for code in codes
            if assets.get(code, {}).get("asset_type") == "exchange_etf"
        )
        recent_days = _daily_prefetch_sessions(days, stored_inventory)
        prefetch_started = time.monotonic()
        prefetch_deadline = prefetch_started + 300
        daily_market_cache = prefetch_daily_market(
            TushareTransport(),
            stock_codes,
            etf_codes,
            recent_days,
            deadline=prefetch_deadline,
            stock_ratio=True,
        )
        suspension_days = [
            day
            for day in recent_days
            if len(daily_market_cache.stock_rows.get(day, {})) < len(stock_codes)
        ]
        if suspension_days:
            from .market_universe import _suspended_codes

            suspension_transport = TushareTransport()
            for day in suspension_days:
                if time.monotonic() >= prefetch_deadline:
                    daily_suspension_evidence[day] = None
                    continue
                try:
                    daily_suspension_evidence[day] = _suspended_codes(
                        suspension_transport, day
                    )
                    suspension_observed_at[day] = datetime.now(timezone.utc)
                except (ValueError, TypeError, KeyError, RuntimeError):
                    daily_suspension_evidence[day] = None
        if progress is not None:
            progress.write_summary(
                "daily_batch_prefetch "
                f"seconds={time.monotonic() - prefetch_started:.1f} "
                f"stock_days={len(daily_market_cache.stock_rows)} "
                f"etf_days={len(daily_market_cache.fund_rows)} "
                f"stock_signals={len(batch_stock_signals)} "
                f"etf_signals={len(batch_etf_signals)} "
                f"suspension_days={sum(value is not None for value in daily_suspension_evidence.values())}"
            )
    results = []
    audit_by_code = {}
    maintenance_starts = {}
    required_reconciliation = {}
    earlier_calendars = {}
    suspended_by_day = dict(daily_suspension_evidence)
    if progress is not None:
        progress.start(len(processing_codes))
    cached_candidates = {}
    cached_overlap_changes = {}
    if daily_market_cache is not None and universe_unverified:
        for code, stored in stored_inventory:
            if not isinstance(stored, dict):
                continue
            tracks = [stored[mode] for mode in ("raw", "qfq", "bfq")]
            if not all(tracks) or not (tracks[0] == tracks[1] == tracks[2]):
                continue
            prior = max(tracks[0])
            if prior >= request.target_date:
                continue
            confirmed_suspensions = {
                day
                for day, suspended_codes in daily_suspension_evidence.items()
                if suspended_codes is not None and code in suspended_codes
            }
            if saved_suspensions is not None:
                confirmed_suspensions.update(saved_suspensions.get(code, ()))
            try:
                candidate = daily_market_cache.batch_for(
                    code,
                    assets.get(code, {}).get("asset_type"),
                    prior,
                    request.target_date,
                    confirmed_suspensions=confirmed_suspensions,
                )
            except (ValueError, TypeError, KeyError, RuntimeError):
                candidate = None
            if candidate is not None:
                cached_candidates[(code, prior)] = candidate
        cached_overlap_changes = _daily_batch_prior_changes(cached_candidates)

    def complete(result):
        if provider == "tushare" and not request.dry_run:
            audit = audit_by_code.get(result.security_code, {})
            if result.status == "suspended" and audit.get("asset_type") != "a_share":
                result = SecurityUpdateResult(
                    result.security_code,
                    "pending",
                    result.missing_dates,
                    "suspension_evidence_unavailable",
                )
            confirmed_days = {
                date.fromisoformat(value)
                for value in audit.get("confirmed_suspension_dates", ())
            }
            confirmed_days.difference_update(
                date.fromisoformat(value)
                for value in audit.get("persisted_suspension_dates", ())
            )
            if audit.get("asset_type") != "a_share":
                confirmed_days.clear()
            if (
                result.status == "suspended"
                and audit.get("suspension_evidence") != "persisted"
            ):
                confirmed_days.add(request.target_date)
            if confirmed_days and not _persist_suspension_days(
                result.security_code, tuple(confirmed_days), request.target_date, audit
            ):
                audit["daily_update_status"] = result.status
                audit["suspension_persistence_status"] = "failed"
                result = SecurityUpdateResult(
                    result.security_code,
                    "pending",
                    result.missing_dates,
                    audit.get("suspension_persistence_reason")
                    or "suspension_store_failed",
                )
        results.append(result)
        if progress is not None:
            progress.complete_security(result)

    historical_suspension_deadline = time.monotonic() + 60
    for code, stored in stored_inventory:
        missing = ()
        try:
            if stored is False:
                raise RuntimeError("database_read_failed")
            listing = assets.get(code, {}).get("list_date")
            eligible_days = [day for day in days if listing is None or day >= listing]
            if not eligible_days:
                complete(SecurityUpdateResult(code, "pending", (), "not_yet_listed"))
                continue
            present = _stored_dates(code) if stored is None else stored
            missing = _missing_dates(eligible_days, present)
            start, end = _coverage_window(
                eligible_days[0], request.target_date, present
            )
            audit = {
                "requested_start": start,
                "requested_end": end,
                "asset_type": assets.get(code, {}).get("asset_type"),
                "name": assets.get(code, {}).get("name"),
                "list_date": listing,
                "suspension_observed_at": {
                    day.isoformat(): observed.isoformat()
                    for day, observed in suspension_observed_at.items()
                    if code in (daily_suspension_evidence.get(day) or ())
                },
            }
            audit_by_code[code] = audit
            maintenance_starts[code] = start
            persisted_suspension_days = set()
            if (
                provider == "tushare"
                and not request.dry_run
                and assets.get(code, {}).get("asset_type") == "a_share"
                and missing
                and all(
                    present[mode] and max(present[mode]) <= request.target_date
                    for mode in present
                )
            ):
                from .market_suspension_store import read_confirmed_suspension_dates

                try:
                    if saved_suspensions_failed:
                        raise RuntimeError("suspension_store_failed")
                    saved = (
                        saved_suspensions
                        if saved_suspensions is not None
                        else read_confirmed_suspension_dates(
                            (code,), eligible_days[0], request.target_date
                        )
                    )
                except RuntimeError:
                    complete(
                        SecurityUpdateResult(
                            code, "pending", missing, "suspension_store_failed"
                        )
                    )
                    continue
                persisted_suspension_days = set(saved.get(code, ())) & set(missing)
                audit["persisted_suspension_dates"] = [
                    day.isoformat() for day in sorted(persisted_suspension_days)
                ]
                missing = tuple(
                    day for day in missing if day not in persisted_suspension_days
                )
                if request.target_date in persisted_suspension_days:
                    remaining = missing
                    audit["suspension_evidence"] = "persisted"
                    complete(
                        SecurityUpdateResult(
                            code,
                            "pending" if remaining else "suspended",
                            remaining,
                            "historical_gap"
                            if remaining
                            else "confirmed_full_day_suspension",
                        )
                    )
                    continue
            if (
                code in scheduled_reconciliation
                or code in scheduled_reconciliation_backlog
            ):
                audit["reconciliation_due"] = True
                audit["reconciliation_status"] = (
                    "queued"
                    if code in scheduled_reconciliation
                    else "deferred_due_limit"
                )
            common = [present[mode] for mode in ("raw", "qfq", "bfq")]
            previous = (
                max(common[0])
                if all(common) and common[0] == common[1] == common[2]
                else None
            )
            if (
                provider == "tushare"
                and not request.dry_run
                and not request.force_full_refresh
                and assets.get(code, {}).get("asset_type") == "a_share"
                and request.target_date in missing
                and len(missing) >= 5
                and previous is not None
            ):
                from .market_universe import _suspended_codes

                try:
                    if request.target_date not in suspended_by_day:
                        suspended_by_day[request.target_date] = _suspended_codes(
                            TushareTransport(), request.target_date
                        )
                        suspension_observed_at[request.target_date] = datetime.now(
                            timezone.utc
                        )
                    if code in (suspended_by_day[request.target_date] or ()):
                        audit["suspension_observed_at"][
                            request.target_date.isoformat()
                        ] = suspension_observed_at[request.target_date].isoformat()
                    if (
                        suspended_by_day[request.target_date] is not None
                        and code in suspended_by_day[request.target_date]
                    ):
                        confirmed = _observe_and_reconcile_suspensions(
                            TushareTransport(), code, missing
                        )
                        _record_suspension_observations(audit, confirmed)
                    else:
                        confirmed = set()
                except (ValueError, RuntimeError):
                    confirmed = set()
                if set(missing) <= confirmed:
                    audit["confirmed_suspension_dates"] = [
                        day.isoformat() for day in missing
                    ]
                    if request.target_date in missing:
                        audit["refresh_reason"] = "confirmed_full_day_suspension"
                        complete(
                            SecurityUpdateResult(
                                code, "suspended", (), "confirmed_full_day_suspension"
                            )
                        )
                        continue
                    missing = ()
            if (
                provider == "tushare"
                and assets.get(code, {}).get("asset_type") == "a_share"
                and request.target_date in missing
                and all(request.target_date not in present[mode] for mode in present)
                and suspended_by_day.get(request.target_date) is not None
                and code in suspended_by_day.get(request.target_date, set())
            ):
                audit["confirmed_suspension_dates"] = [request.target_date.isoformat()]
                remaining = tuple(day for day in missing if day != request.target_date)
                if remaining:
                    complete(
                        SecurityUpdateResult(
                            code, "pending", remaining, "historical_gap"
                        )
                    )
                else:
                    complete(
                        SecurityUpdateResult(
                            code,
                            "suspended",
                            (),
                            "confirmed_full_day_suspension",
                        )
                    )
                continue
            prior_gaps = [day for day in missing if day != request.target_date]
            historical_gaps = (
                tuple(day for day in missing if day <= previous)
                if previous is not None
                else ()
            )
            verified = reconciled.get(code)
            trusted_historical_gaps = bool(
                historical_gaps
                and verified is not None
                and all(verified[1] <= day <= verified[0] for day in historical_gaps)
            )
            if trusted_historical_gaps:
                audit["historical_gap_proof"] = "completed_full_report"
                audit["historical_gap_count"] = len(historical_gaps)
            if (
                provider == "tushare"
                and not request.dry_run
                and previous == request.target_date
                and assets.get(code, {}).get("asset_type") == "a_share"
                and getattr(daily_market_cache, "stock_factors", None) is None
                and not request.force_full_refresh
            ):
                audit["refresh_reason"] = "stock_ratio_same_day_unverified"
                complete(
                    SecurityUpdateResult(
                        code, "pending", missing, "stock_ratio_same_day_unverified"
                    )
                )
                continue
            if (
                provider == "tushare"
                and not request.dry_run
                and report_dir is not None
                and previous == request.target_date
                and assets.get(code, {}).get("asset_type") != "a_share"
                and (not missing or trusted_historical_gaps)
                and not request.force_full_refresh
            ):
                last_reconciliation = reconciled.get(code)
                needs_reconciliation = code in reconciliation or (
                    last_reconciliation is not None
                    and last_reconciliation[1] > min(common[0])
                )
                if not needs_reconciliation:
                    threshold = days[-20] if len(days) >= 20 else days[0]
                    audit["refresh_reason"] = "same_day_recheck"
                    audit["reconciliation_last_completed"] = (
                        last_reconciliation[0] if last_reconciliation else None
                    )
                    audit["reconciliation_due"] = (
                        last_reconciliation is None
                        or last_reconciliation[0] < threshold
                    )
                    complete(SecurityUpdateResult(code, "unchanged", (), None))
                    continue
            contiguous_tail = bool(
                previous is not None
                and missing
                and any(day > previous for day in missing)
                and (not historical_gaps or trusted_historical_gaps)
            )
            history_blocked = bool(prior_gaps) and not contiguous_tail
            if (
                history_blocked
                and not request.dry_run
                and universe_unverified
                and provider == "tushare"
                and assets.get(code, {}).get("asset_type") == "a_share"
                and all(present[mode] for mode in ("raw", "qfq", "bfq"))
            ):
                from .market_universe import _suspended_codes

                try:
                    for day in prior_gaps:
                        if day not in suspended_by_day:
                            if time.monotonic() >= historical_suspension_deadline:
                                audit["historical_suspension_check"] = (
                                    "deferred_soft_budget"
                                )
                                raise RuntimeError(
                                    "historical_suspension_budget_exhausted"
                                )
                            suspended_by_day[day] = _suspended_codes(
                                TushareTransport(), day
                            )
                            suspension_observed_at[day] = datetime.now(timezone.utc)
                        if suspended_by_day[day] is None:
                            raise RuntimeError("suspension_evidence_unavailable")
                        if code not in suspended_by_day[day]:
                            break
                        audit["suspension_observed_at"][day.isoformat()] = (
                            suspension_observed_at[day].isoformat()
                        )
                    else:
                        history_blocked = False
                except (ValueError, RuntimeError):
                    history_blocked = True
            if end > request.target_date:
                if provider == "tushare":
                    missing_target_tracks = [
                        mode
                        for mode in ("raw", "qfq", "bfq")
                        if request.target_date not in present[mode]
                    ]
                    audit["older_target_check"] = (
                        "target_missing"
                        if missing_target_tracks
                        else "target_rows_quality_unverified"
                    )
                    audit["older_target_missing_tracks"] = missing_target_tracks
                    audit["newer_history_max_date"] = end.isoformat()
                    reason = (
                        "newer_history_target_missing"
                        if missing_target_tracks
                        else "newer_history_target_quality_unverified"
                    )
                else:
                    reason = "newer_history_exists"
                status = "pending"
            elif not request.dry_run and universe_unverified and history_blocked:
                status, reason = (
                    "pending",
                    (
                        "history_maintenance_budget_exhausted"
                        if audit.get("historical_suspension_check")
                        == "deferred_soft_budget"
                        else "history_backfill_requires_explicit_scope"
                    ),
                )
            elif not request.dry_run and (
                (end - start).days + 1 > (1999 if provider == "akshare" else 3650)
            ):
                status, reason = "pending", "requires_full_reprojection"
            elif request.dry_run:
                if provider == "tushare" and not missing:
                    status, reason = "pending", "snapshot_refresh_required"
                else:
                    status, reason = (
                        ("pending", "preview_only") if missing else ("unchanged", None)
                    )
            else:
                if (
                    provider == "tushare"
                    and assets.get(code, {}).get("asset_type") == "a_share"
                    and getattr(daily_market_cache, "stock_factors", None) is not None
                ):
                    ratio_candidate = _ratio_daily_candidate(
                        daily_market_cache,
                        code,
                        previous,
                        request.target_date,
                        persisted_suspension_days
                        | {
                            day
                            for day, codes_on_day in daily_suspension_evidence.items()
                            if codes_on_day is not None and code in codes_on_day
                        },
                    )
                    if ratio_candidate is None:
                        audit["refresh_reason"] = "stock_ratio_candidate_unavailable"
                        complete(
                            SecurityUpdateResult(
                                code,
                                "pending",
                                missing,
                                "stock_ratio_candidate_unavailable",
                            )
                        )
                        continue
                    if _stock_increment_eligible(
                        ratio_candidate,
                        previous,
                        request.target_date,
                        cached_overlap_changes.get((code, previous)),
                    ):
                        from .price_projection_store import (
                            _read_incremental_state,
                            _write_projection_batch,
                        )

                        new_rows = {
                            mode: [
                                row
                                for row in rows
                                if date.fromisoformat(str(row["trade_date"])[:10])
                                > previous
                            ]
                            for mode, rows in ratio_candidate.rows_by_mode.items()
                        }
                        if all(new_rows.values()):
                            try:
                                state = _read_incremental_state(code, latest_only=True)
                                difference = _stock_increment_overlap(
                                    ratio_candidate, previous, state
                                )
                                factors = {
                                    date.fromisoformat(day): value
                                    for day, value in ratio_candidate.provenance[
                                        "stock_factor_values"
                                    ].items()
                                }
                                affected = _write_projection_batch(
                                    new_rows,
                                    request.target_date,
                                    incremental_state=(previous, state),
                                    stock_factors=factors,
                                )
                            except (ValueError, RuntimeError):
                                pass
                            else:
                                audit["refresh_reason"] = "daily_incremental"
                                audit["market_acquisition"] = "trade_date_batch"
                                audit["ratio_raw_amount_differences"] = {
                                    previous.isoformat(): str(difference)
                                }
                                complete(
                                    SecurityUpdateResult(
                                        code,
                                        "updated" if affected else "unchanged",
                                        (),
                                        None,
                                    )
                                )
                                continue
                    required_reconciliation[code] = {
                        "start": start,
                        "end": end,
                        "expected_days": tuple(
                            day
                            for day in daily_market_cache.sessions
                            if previous <= day <= request.target_date
                        ),
                        "asset_type": "a_share",
                        "listing_unknown": assets.get(code, {}).get("list_date")
                        is None,
                        "observed_full_state": None,
                        "prefetched_batch": ratio_candidate,
                        "missing_dates": missing,
                    }
                    audit["refresh_reason"] = "stock_ratio_required"
                    audit["reconciliation_attempted"] = False
                    audit["reconciliation_completed"] = False
                    audit["reconciliation_status"] = "queued_required"
                    continue
                incremental_state = None
                observed_full_state = None
                prefetched_batch = None
                fund_factors_evidence = None
                planned_reconciliation = False
                full_start = start
                if provider == "tushare" and report_dir is not None and any(common):
                    from .price_projection_store import _read_incremental_state

                    observed_full_state = _read_incremental_state(code)
                if request.force_full_refresh:
                    audit["refresh_reason"] = "explicit_source_revision"
                    audit["reconciliation_attempted"] = True
                    audit["reconciliation_completed"] = False
                if (
                    provider == "tushare"
                    and report_dir is not None
                    and all(common)
                    and common[0] == common[1] == common[2]
                    and not request.force_full_refresh
                ):
                    from .market_corporate_actions import _daily_action_check

                    previous = max(common[0])
                    if previous < end:
                        evidence_overlap_checked = False
                        try:
                            snapshot = observed_full_state
                            evidence_candidate = cached_candidates.get((code, previous))
                            cached_signal = None
                            if cached_signal is None:
                                if daily_market_cache is not None:
                                    if evidence_candidate is None:
                                        audit["increment_candidate_reason"] = getattr(
                                            daily_market_cache, "_rejections", {}
                                        ).get(
                                            (code, previous, request.target_date),
                                            "candidate_unavailable",
                                        )
                                        audit["action_signal_source"] = (
                                            "trade_date_batch_incomplete"
                                        )
                                        audit["event_status"] = "unknown"
                                        audit["event_lookup"] = "not_requested"
                                        audit["refresh_reason"] = (
                                            "increment_candidate_unavailable"
                                        )
                                        complete(
                                            SecurityUpdateResult(
                                                code,
                                                "pending",
                                                missing,
                                                "increment_candidate_unavailable",
                                            )
                                        )
                                        continue
                                    overlap_changed = cached_overlap_changes.get(
                                        (code, previous)
                                    )
                                    if overlap_changed is None:
                                        audit["increment_overlap_check"] = "unavailable"
                                        audit["event_status"] = "unknown"
                                        audit["event_lookup"] = "not_requested"
                                        complete(
                                            SecurityUpdateResult(
                                                code,
                                                "pending",
                                                missing,
                                                "increment_overlap_unavailable",
                                            )
                                        )
                                        continue
                                    if overlap_changed:
                                        signal, event_dates = "refresh", ()
                                        audit["action_signal_source"] = (
                                            "validated_increment_overlap"
                                        )
                                        audit["event_status"] = "unknown"
                                        audit["event_lookup"] = "not_requested"
                                        audit["source_revision_detected"] = True
                                        audit["refresh_reason"] = (
                                            "source_price_revision"
                                        )
                                        evidence_overlap_checked = True
                                    else:
                                        signal, event_dates = "unchanged", ()
                                        audit["action_signal_source"] = (
                                            "validated_increment_overlap"
                                        )
                                        audit["event_status"] = "unknown"
                                        audit["event_lookup"] = "not_requested"
                                        evidence_overlap_checked = True
                                else:
                                    if (
                                        assets.get(code, {}).get("asset_type")
                                        == "exchange_etf"
                                    ):
                                        fund_factors_evidence = {}
                                        signal, event_dates = _daily_action_check(
                                            TushareTransport(),
                                            code,
                                            "exchange_etf",
                                            previous,
                                            end,
                                            factor_evidence=fund_factors_evidence,
                                        )
                                        if signal == "unchanged":
                                            from .tushare_market_provider import (
                                                TushareMarketProvider,
                                            )

                                            overlap = TushareMarketProvider(
                                                TushareTransport(),
                                                {code: "exchange_etf"},
                                            ).fetch_batch(code, previous, end)
                                            if not overlap.is_complete:
                                                raise ValueError(
                                                    "increment_overlap_unavailable"
                                                )
                                            changed = _daily_batch_prior_changed(
                                                code, previous, overlap
                                            )
                                            if changed is None:
                                                raise ValueError(
                                                    "increment_overlap_unavailable"
                                                )
                                            if changed:
                                                signal = "refresh"
                                                audit["source_revision_detected"] = True
                                            else:
                                                evidence_overlap_checked = True
                                    else:
                                        signal, event_dates = _daily_action_check(
                                            TushareTransport(),
                                            code,
                                            assets.get(code, {}).get("asset_type"),
                                            previous,
                                            end,
                                        )
                                    audit["action_signal_source"] = "per_security"
                            else:
                                signal, event_dates = cached_signal
                                audit["action_signal_source"] = "trade_date_batch"
                        except (ValueError, RuntimeError) as exc:
                            if (
                                str(exc) == "factor_response_incomplete"
                                and assets.get(code, {}).get("asset_type") == "a_share"
                                and missing == (end,)
                            ):
                                try:
                                    observed_days = _observe_and_reconcile_suspensions(
                                        TushareTransport(), code, (end,)
                                    )
                                    _record_suspension_observations(
                                        audit, observed_days
                                    )
                                    suspended = end in observed_days
                                except (ValueError, RuntimeError):
                                    suspended = False
                                if suspended:
                                    complete(
                                        SecurityUpdateResult(
                                            code,
                                            "suspended",
                                            (),
                                            "confirmed_full_day_suspension",
                                        )
                                    )
                                    audit["refresh_reason"] = (
                                        "confirmed_full_day_suspension"
                                    )
                                    continue
                            complete(
                                SecurityUpdateResult(
                                    code,
                                    "pending",
                                    missing,
                                    "action_signal_unavailable",
                                )
                            )
                            audit["refresh_reason"] = "action_signal_unavailable"
                            continue
                        audit["event_dates"] = event_dates
                        observed_full_state = snapshot
                        previous_reconciliation = reconciled.get(code)
                        reconciliation_threshold = (
                            days[-20] if len(days) >= 20 else days[0]
                        )
                        audit["reconciliation_due"] = (
                            previous_reconciliation is None
                            or previous_reconciliation[0] < reconciliation_threshold
                            or previous_reconciliation[1] > min(common[0])
                        )
                        planned_reconciliation = code in reconciliation or (
                            previous_reconciliation is not None
                            and previous_reconciliation[1] > min(common[0])
                        )
                        if planned_reconciliation:
                            audit["reconciliation_attempted"] = True
                            audit["reconciliation_completed"] = False
                        audit["refresh_reason"] = (
                            "source_price_revision"
                            if audit.get("source_revision_detected")
                            else "event_or_factor"
                            if signal == "refresh"
                            else (
                                "scheduled_reconciliation"
                                if planned_reconciliation
                                else "daily_incremental"
                            )
                        )
                        audit["reconciliation_last_completed"] = (
                            previous_reconciliation[0]
                            if previous_reconciliation
                            else None
                        )
                        if (
                            signal == "unchanged"
                            and not planned_reconciliation
                            and (not prior_gaps or contiguous_tail)
                            and daily_market_cache is not None
                        ):
                            candidate = evidence_candidate or cached_candidates.get(
                                (code, previous)
                            )
                            if candidate is not None:
                                source_overlap_changed = False
                                if not evidence_overlap_checked:
                                    if (code, previous) in cached_overlap_changes:
                                        source_overlap_changed = cached_overlap_changes[
                                            (code, previous)
                                        ]
                                    else:
                                        source_overlap_changed = (
                                            _daily_batch_prior_changed(
                                                code, previous, candidate
                                            )
                                        )
                                    if source_overlap_changed is None:
                                        audit["increment_overlap_check"] = "unavailable"
                                        complete(
                                            SecurityUpdateResult(
                                                code,
                                                "pending",
                                                missing,
                                                "increment_overlap_unavailable",
                                            )
                                        )
                                        continue
                                if source_overlap_changed:
                                    signal = "refresh"
                                    audit["refresh_reason"] = "source_price_revision"
                                    audit["source_revision_detected"] = True
                                else:
                                    from .market_provider import MarketBatch

                                    new_start = min(
                                        day for day in days if day > previous
                                    )
                                    new_rows = {
                                        mode: [
                                            row
                                            for row in rows
                                            if date.fromisoformat(
                                                str(row["trade_date"])[:10]
                                            )
                                            > previous
                                        ]
                                        for mode, rows in candidate.rows_by_mode.items()
                                    }
                                    if all(new_rows.values()):
                                        prefetched_batch = MarketBatch(
                                            code,
                                            new_start,
                                            end,
                                            rows_by_mode=new_rows,
                                            provenance=dict(candidate.provenance),
                                            quarantines=candidate.quarantines,
                                        )
                                        audit["market_acquisition"] = "trade_date_batch"
                        if (
                            signal == "unchanged"
                            and not planned_reconciliation
                            and (not prior_gaps or contiguous_tail)
                        ):
                            incremental_state = (previous, snapshot)
                            observed_full_state = None
                            start = min(day for day in days if day > previous)
                            audit["requested_start"] = start
                    else:
                        last_reconciliation = reconciled.get(code)
                        planned_reconciliation = code in reconciliation or (
                            last_reconciliation is not None
                            and last_reconciliation[1] > min(common[0])
                        )
                        audit["refresh_reason"] = (
                            "scheduled_reconciliation"
                            if planned_reconciliation
                            else "same_day_recheck"
                        )
                        if not planned_reconciliation and not missing:
                            audit["reconciliation_last_completed"] = (
                                last_reconciliation[0] if last_reconciliation else None
                            )
                            threshold = days[-20] if len(days) >= 20 else days[0]
                            audit["reconciliation_due"] = (
                                last_reconciliation is None
                                or last_reconciliation[0] < threshold
                            )
                            complete(SecurityUpdateResult(code, "unchanged", (), None))
                            continue
                if start < days[0]:
                    if start not in earlier_calendars:
                        earlier_calendars[start] = _sessions(provider, end, start)
                    expected_days = earlier_calendars[start]
                else:
                    expected_days = [day for day in days if day >= start]
                expected_days = [
                    day for day in expected_days if day not in persisted_suspension_days
                ]
                if provider == "tushare":
                    if observed_full_state is not None and audit.get(
                        "refresh_reason"
                    ) in {
                        "event_or_factor",
                        "source_price_revision",
                        "explicit_source_revision",
                    }:
                        required_reconciliation[code] = {
                            "start": start,
                            "end": end,
                            "expected_days": expected_days,
                            "asset_type": assets.get(code, {}).get("asset_type"),
                            "listing_unknown": assets.get(code, {}).get("list_date")
                            is None,
                            "observed_full_state": observed_full_state,
                        }
                        audit["reconciliation_attempted"] = True
                        audit["reconciliation_completed"] = False
                        audit["reconciliation_status"] = "queued_required"
                        continue
                    kwargs = {"expected_days": expected_days, "audit": audit}
                    if assets.get(code, {}).get("asset_type") == "a_share":
                        kwargs["stock_ratio_required"] = True
                    if incremental_state is not None:
                        kwargs["incremental_state"] = incremental_state
                    if observed_full_state is not None:
                        kwargs["observed_full_state"] = observed_full_state
                    if prefetched_batch is not None:
                        kwargs["prefetched_batch"] = prefetched_batch
                    if fund_factors_evidence is not None:
                        kwargs["fund_factors_evidence"] = fund_factors_evidence
                    status, reason = _collect_one(
                        provider,
                        code,
                        start,
                        end,
                        assets.get(code, {}).get("asset_type"),
                        assets.get(code, {}).get("list_date") is None,
                        **kwargs,
                    )
                    if (
                        status == "updated"
                        and incremental_state is None
                        and start == full_start
                    ):
                        audit["reconciliation_completed"] = True
                        audit["reconciliation_start"] = start
                else:
                    status, reason = _collect_one(
                        provider,
                        code,
                        start,
                        end,
                        expected_days=expected_days,
                        audit=audit,
                    )
            if status == "pending" and reason == "listing_date_unknown":
                missing = _missing_dates(eligible_days, _stored_dates(code))
            if status == "suspended":
                if request.target_date not in missing:
                    status, reason = "pending", "suspension_data_conflict"
                else:
                    missing = tuple(
                        day for day in missing if day != request.target_date
                    )
                    if missing:
                        status, reason = "pending", "historical_gap"
            if status == "updated":
                missing = ()
            complete(SecurityUpdateResult(code, status, missing, reason))
        except ValueError as exc:
            if str(exc) == "requires_full_reprojection":
                complete(
                    SecurityUpdateResult(
                        code, "pending", missing, "requires_full_reprojection"
                    )
                )
            else:
                complete(SecurityUpdateResult(code, "failed", (), "update_failed"))
        except Exception:
            complete(SecurityUpdateResult(code, "failed", (), "update_failed"))
    maintenance_started = time.monotonic()
    maintenance_limit = _history_maintenance_limit(len(codes))
    maintenance_candidates = tuple(sorted(scheduled_reconciliation))
    maintenance_selected, maintenance_backlog = _history_maintenance_plan(
        required=_order_required_reconciliation(required_reconciliation, reconciled),
        due=maintenance_candidates,
        limit=maintenance_limit,
    )
    due_scope = set(maintenance_candidates) | scheduled_reconciliation_backlog
    maintenance_backlog = tuple(sorted(due_scope - set(maintenance_selected)))
    for code in due_scope - set(maintenance_selected):
        audit = audit_by_code.get(code)
        if audit is not None:
            audit["reconciliation_status"] = "deferred_due_limit"
    maintenance_attempted = []
    maintenance_completed = []
    maintenance_satisfied_by_daily = []
    required_attempted = []
    required_completed = []
    if (
        provider == "tushare"
        and not request.dry_run
        and (report_dir is not None or required_reconciliation)
    ):
        from .price_projection_store import _read_incremental_state

        result_index = {item.security_code: index for index, item in enumerate(results)}
        for code in maintenance_selected:
            elapsed = time.monotonic() - maintenance_started
            if elapsed >= 60:
                for deferred_code in maintenance_selected:
                    if (
                        deferred_code not in maintenance_attempted
                        and deferred_code not in required_attempted
                    ):
                        audit = audit_by_code.get(deferred_code)
                        if audit is not None:
                            audit["reconciliation_status"] = "deferred_soft_budget"
                            if deferred_code in required_reconciliation:
                                deferred = SecurityUpdateResult(
                                    deferred_code,
                                    "pending",
                                    required_reconciliation[deferred_code].get(
                                        "missing_dates", ()
                                    ),
                                    "history_maintenance_budget_exhausted",
                                )
                                result_index[deferred_code] = len(results)
                                results.append(deferred)
                                if progress is not None:
                                    progress.complete_security(deferred)
                            elif deferred_code in result_index:
                                index = result_index[deferred_code]
                                previous_result = results[index]
                                audit["daily_update_status"] = previous_result.status
                                results[index] = SecurityUpdateResult(
                                    deferred_code,
                                    "pending",
                                    previous_result.missing_dates,
                                    "history_maintenance_budget_exhausted",
                                )
                break
            index = result_index.get(code)
            audit = audit_by_code.get(code)
            if audit is None:
                continue
            required_item = required_reconciliation.get(code)
            daily_result = results[index] if index is not None else None
            if required_item is None and daily_result is None:
                continue
            if required_item is None and daily_result.status not in (
                "updated",
                "unchanged",
            ):
                audit["reconciliation_status"] = "blocked_by_daily_result"
                continue
            if required_item is None and audit.get("reconciliation_completed") is True:
                audit["reconciliation_status"] = "satisfied_by_daily_full_refresh"
                maintenance_completed.append(code)
                maintenance_satisfied_by_daily.append(code)
                continue
            start = (
                required_item["start"]
                if required_item is not None
                else maintenance_starts.get(code, days[0])
            )
            end = request.target_date
            if daily_result is not None:
                audit["daily_update_status"] = daily_result.status
            audit["reconciliation_attempted"] = True
            audit["reconciliation_completed"] = False
            if required_item is None:
                audit["refresh_reason"] = "scheduled_reconciliation"
            audit["reconciliation_start"] = start.isoformat()
            if required_item is None:
                maintenance_attempted.append(code)
            else:
                required_attempted.append(code)
                if code in scheduled_reconciliation:
                    maintenance_attempted.append(code)
            try:
                observed_full_state = (
                    required_item["observed_full_state"]
                    if required_item is not None
                    else _read_incremental_state(code)
                )
                expected_days = (
                    required_item["expected_days"]
                    if required_item is not None
                    else days
                    if start >= days[0]
                    else _sessions(provider, end, start)
                )
                status, reason = _collect_one(
                    provider,
                    code,
                    start,
                    end,
                    required_item["asset_type"]
                    if required_item is not None
                    else assets.get(code, {}).get("asset_type"),
                    required_item["listing_unknown"]
                    if required_item is not None
                    else assets.get(code, {}).get("list_date") is None,
                    expected_days=expected_days,
                    audit=audit,
                    observed_full_state=observed_full_state,
                    prefetched_batch=required_item.get("prefetched_batch")
                    if required_item
                    else None,
                    stock_ratio_required=(
                        assets.get(code, {}).get("asset_type") == "a_share"
                    ),
                )
            except Exception as exc:
                status, reason = "failed", "history_maintenance_failed"
                audit["reconciliation_error_category"] = type(exc).__name__
            if status in ("updated", "unchanged"):
                audit["reconciliation_completed"] = True
                audit["reconciliation_status"] = "completed"
                if required_item is not None:
                    required_completed.append(code)
                if code in scheduled_reconciliation:
                    maintenance_completed.append(code)
                updated_result = SecurityUpdateResult(code, status, (), reason)
                if index is None:
                    result_index[code] = len(results)
                    results.append(updated_result)
                    if progress is not None:
                        progress.complete_security(updated_result)
                else:
                    results[index] = updated_result
            else:
                audit["reconciliation_status"] = "failed"
                audit["reconciliation_error"] = reason or status
                failed_result = SecurityUpdateResult(
                    code,
                    "pending" if status != "failed" else "failed",
                    daily_result.missing_dates
                    if daily_result is not None
                    else required_item.get("missing_dates", ())
                    if required_item is not None
                    else (),
                    reason or "history_maintenance_failed",
                )
                if index is None:
                    result_index[code] = len(results)
                    results.append(failed_result)
                    if progress is not None:
                        progress.complete_security(failed_result)
                else:
                    results[index] = failed_result
        for code in required_reconciliation:
            if code not in required_attempted and code not in required_completed:
                audit = audit_by_code[code]
                if audit.get("reconciliation_status") != "deferred_soft_budget":
                    audit["reconciliation_status"] = "deferred_by_security_limit"
                if code not in result_index:
                    deferred = SecurityUpdateResult(
                        code,
                        "pending",
                        required_reconciliation[code].get("missing_dates", ()),
                        "history_maintenance_limit_reached",
                    )
                    result_index[code] = len(results)
                    results.append(deferred)
                    if progress is not None:
                        progress.complete_security(deferred)
        completed_set = set(maintenance_completed)
        maintenance_backlog = tuple(
            dict.fromkeys(
                (
                    *[
                        code
                        for code in maintenance_candidates
                        if code not in completed_set
                    ],
                    *[
                        code
                        for code in maintenance_backlog
                        if code not in completed_set
                    ],
                )
            )
        )
    required_repair_unfinished = sum(
        audit.get("refresh_reason")
        in {
            "event_or_factor",
            "source_price_revision",
            "explicit_source_revision",
            "stock_ratio_required",
        }
        and audit.get("reconciliation_completed") is not True
        for audit in audit_by_code.values()
    )
    history_maintenance_report = {
        "scheduled_due": len(maintenance_candidates)
        + len(scheduled_reconciliation_backlog),
        "selected_limit": maintenance_limit,
        "attempted": len(maintenance_attempted),
        "completed": len(maintenance_completed),
        "satisfied_by_daily_refresh": len(maintenance_satisfied_by_daily),
        "backlog": len(maintenance_backlog),
        "required_repair_unfinished": required_repair_unfinished,
        "required_attempted": len(required_attempted),
        "required_completed": len(required_completed),
        "soft_budget_seconds": 60,
        "elapsed_seconds": round(time.monotonic() - maintenance_started, 3),
        "downstream_scan_status": "not_evaluated",
    }
    summary_writer = getattr(progress, "write_summary", None)
    if callable(summary_writer):
        summary_writer(
            "history_maintenance "
            f"due={history_maintenance_report['scheduled_due']} "
            f"attempted={history_maintenance_report['attempted']} "
            f"completed={history_maintenance_report['completed']} "
            f"backlog={history_maintenance_report['backlog']} "
            f"required_unfinished={history_maintenance_report['required_repair_unfinished']} "
            f"seconds={history_maintenance_report['elapsed_seconds']:.3f}"
        )
    overall = (
        "partial"
        if (universe_unverified and universe_quality.get("status") != "passed")
        or len(results) != len(codes)
        or {item.security_code for item in results} != set(codes)
        or any(item.status in ("failed", "pending") for item in results)
        else "complete"
    )
    result = MarketUpdateResult(
        request.target_date, days[0], overall, tuple(results), None
    )
    if report_dir is not None:
        etfs = {
            code: value
            for code, value in assets.items()
            if value.get("asset_type") == "exchange_etf"
        }
        universe = {
            "scope": "explicit" if request.security_codes else "automatic",
            "selected": len(codes),
            "excluded_of_in_observed_universe": excluded,
            "etf_unknown_listing_date_in_observed_universe": sum(
                value.get("list_date") is None for value in etfs.values()
            )
            if provider == "tushare"
            else None,
            "etf_name_fallback_in_observed_universe": sum(
                value.get("name") == code for code, value in etfs.items()
            )
            if provider == "tushare"
            else None,
            "quality": universe_quality,
            "historical_membership_complete": False,
            "history_maintenance": history_maintenance_report,
        }
        path = _write_report(
            result, provider, report_dir, universe, details=audit_by_code
        )
        result = replace(result, report_path=str(path))
    if progress is not None:
        progress.finish()
    return result


def _akshare_universe():
    import akshare as ak
    from .market_universe import _akshare_codes

    stocks = ak.stock_info_a_code_name().to_dict("records")
    etfs = ak.fund_etf_category_sina(symbol="ETF基金").to_dict("records")
    return _akshare_codes(stocks, etfs)


def _write_report(result, provider, output_dir, universe, *, details=None):
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    observed = datetime.now(timezone.utc)
    filename = f"market_update_{result.target_date.isoformat()}_{observed.strftime('%Y%m%dT%H%M%S%fZ')}.json"
    path = output_dir / filename
    data = asdict(result)
    for row in data["securities"]:
        row["audit"] = (details or {}).get(row["security_code"], {})
    data.update(
        {
            "provider": provider,
            "observed_at_utc": observed.isoformat(),
            "universe": universe,
            "counts": {
                status: sum(item.status == status for item in result.securities)
                for status in ("updated", "unchanged", "suspended", "pending", "failed")
            },
        }
    )
    with NamedTemporaryFile(
        mode="w", encoding="utf-8", dir=output_dir, delete=False
    ) as handle:
        temporary = Path(handle.name)
        try:
            json.dump(data, handle, ensure_ascii=False, default=str, indent=2)
            handle.write("\n")
        except Exception:
            temporary.unlink(missing_ok=True)
            raise
    temporary.replace(path)
    return path


def _main(argv=None):
    import argparse

    parser = argparse.ArgumentParser(description="Daily market history update")
    parser.add_argument("--provider", required=True, choices=("akshare", "tushare"))
    parser.add_argument("--target-date", required=True, type=date.fromisoformat)
    parser.add_argument("--start-date", type=date.fromisoformat)
    parser.add_argument("--stock-code", action="append", default=[])
    parser.add_argument("--etf-code", action="append", default=[])
    parser.add_argument("--execute", action="store_true")
    parser.add_argument("--force-full-refresh", action="store_true")
    args = parser.parse_args(argv)
    codes = args.stock_code + args.etf_code
    if (
        len(codes) != len(set(codes))
        or any(not re.fullmatch(r"\d{6}\.(SH|SZ|BJ)", code) for code in codes)
        or any(not code.endswith((".SH", ".SZ")) for code in args.etf_code)
        or args.target_date > date.today()
        or (args.start_date and args.start_date > args.target_date)
        or (args.execute and codes and len(codes) > 10)
        or (args.execute and not codes and args.provider != "tushare")
        or (
            args.force_full_refresh
            and (not args.execute or not codes or args.provider != "tushare")
        )
    ):
        print("scope_rejected")
        return 2
    request = MarketUpdateRequest(
        args.target_date,
        args.start_date,
        tuple(codes) or None,
        not args.execute,
        args.force_full_refresh,
    )
    progress = _create_market_update_progress(sys.stderr)
    try:
        result = _update_market_history(
            request, args.provider, report_dir=Path("outputs"), progress=progress
        )
    except Exception:
        print("market_update_failed")
        return 1
    finally:
        progress.close()
    payload = asdict(result)
    if not codes:
        payload.pop("securities")
        payload["counts"] = {
            status: sum(item.status == status for item in result.securities)
            for status in ("updated", "unchanged", "suspended", "pending", "failed")
        }
        payload["selected"] = len(result.securities)
    print(json.dumps(payload, ensure_ascii=False, default=str))
    return 0 if result.status in ("complete", "closed") else 2


def _stock_raw_overlap_amount(stored, incoming):
    """Return daily minus stored amount only for an independently verified overlap."""
    from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

    try:
        fields = ("open_price", "high_price", "low_price", "close_price", "volume")
        for field in fields:
            left = Decimal(str(stored[field]))
            right = Decimal(str(incoming[field]))
            if not left.is_finite() or not right.is_finite() or left != right:
                raise ValueError("raw_overlap_changed")
        old = Decimal(str(stored["amount"]))
        new = Decimal(str(incoming["amount"]))
        if not old.is_finite() or not new.is_finite() or old < 0 or new < 0:
            raise ValueError("raw_overlap_changed")
        source = stored["rebuild_source"]
        if source == "ts_stk_factor_pro_v1":
            comparable = (new / Decimal(1000)).quantize(
                Decimal("0.01"), rounding=ROUND_HALF_UP
            ) * Decimal(1000)
            if comparable != old:
                raise ValueError("raw_overlap_changed")
        elif source == "ts_stock_daily_v1":
            if old != new:
                raise ValueError("raw_overlap_changed")
        else:
            raise ValueError("raw_overlap_changed")
        return new - old
    except (KeyError, TypeError, InvalidOperation) as exc:
        raise ValueError("raw_overlap_changed") from exc


def _prepare_stock_ratio_history(code, batch, observed, factors, target):
    """Reuse locked-snapshot raw facts and check every incoming overlap."""
    from .tushare_market_provider import _project_stock_from_raw

    if set(observed) != {"none", "front", "back"} or batch.stock_code != code:
        raise ValueError("stock_ratio_scope_invalid")
    if not batch.is_complete:
        raise ValueError("stock_ratio_batch_incomplete")
    fields = (
        "trade_date",
        "open_price",
        "high_price",
        "low_price",
        "close_price",
        "volume",
        "amount",
        "pre_close",
        "suspend_flag",
        "data_source",
        "rebuild_source",
    )
    stored = {}
    for item in observed["none"]:
        if len(item) != 15 or item[-1] != "valid":
            raise ValueError("stock_raw_snapshot_invalid")
        row = dict(zip(fields, item[:11]))
        day = row["trade_date"]
        if not isinstance(day, date) or day in stored or day > target:
            raise ValueError("stock_raw_snapshot_invalid")
        row["trade_date"] = day.isoformat()
        row["stock_code"] = code
        row["turnover_rate"] = None
        stored[day] = row
    differences = {}
    for incoming in batch.rows_by_mode["none"]:
        if incoming.get("stock_code") != code:
            raise ValueError("stock_ratio_scope_invalid")
        day = date.fromisoformat(str(incoming["trade_date"])[:10])
        if day > target:
            raise ValueError("stock_ratio_scope_invalid")
        if day in stored:
            differences[day.isoformat()] = _stock_raw_overlap_amount(
                stored[day], incoming
            )
        else:
            stored[day] = dict(incoming)
    if not stored or max(stored) != target:
        raise ValueError("stock_ratio_target_missing")
    result = _project_stock_from_raw(
        tuple(stored[day] for day in sorted(stored)), factors, target
    )
    for mode in ("front", "back"):
        historical = {}
        for item in observed[mode]:
            if len(item) != 14 or item[-1] != "valid" or item[0] in historical:
                raise ValueError("stock_adjusted_snapshot_invalid")
            historical[item[0]] = item[7]
        for row in result.rows_by_mode[mode]:
            day = date.fromisoformat(str(row["trade_date"])[:10])
            if day in historical:
                row["turnover_rate"] = historical[day]
    return result, differences


def _collect_stock_ratio_candidate(code, batch, target, transport, audit):
    """Connect a verified short window to full raw history and atomic projection."""
    from .price_projection_store import (
        _read_stock_ratio_state,
        _write_stock_ratio_transaction,
    )
    from .tushare_market_provider import _fetch_stock_history_factors

    try:
        state = _read_stock_ratio_state(code)
        incoming_days = [
            date.fromisoformat(str(row["trade_date"])[:10])
            for row in batch.rows_by_mode["none"]
        ]
        if not incoming_days:
            raise ValueError("empty_stock_batch")
        existing_days = [row[0] for row in state["none"]]
        first = min(existing_days + incoming_days)
        factors = _fetch_stock_history_factors(transport, code, first, target)
        from decimal import Decimal

        incoming_factors = batch.provenance.get("stock_factor_values")
        if not isinstance(incoming_factors, dict) or set(incoming_factors) != {
            d.isoformat() for d in incoming_days
        }:
            raise ValueError("stock_factor_observation_missing")
        if any(
            factors.get(day) != Decimal(str(incoming_factors[day.isoformat()]))
            for day in incoming_days
        ):
            raise ValueError("stock_factor_observation_changed")
        candidate, differences = _prepare_stock_ratio_history(
            code, batch, state, factors, target
        )
        qfq_asof = _select_stock_ratio_anchor(state["front"], factors, target)
        diff_summary = _stock_ratio_diff_summary(
            candidate.rows_by_mode, state, qfq_asof, target
        )
        affected = _write_stock_ratio_transaction(
            candidate.rows_by_mode, qfq_asof, target, factors, state
        )
    except (ValueError, KeyError, TypeError, RuntimeError) as exc:
        audit["ratio_failure_type"] = type(exc).__name__
        return "pending", "stock_ratio_evidence_incomplete"
    audit["ratio_rows_affected"] = affected
    audit["ratio_track_differences"] = diff_summary
    audit["ratio_qfq_asof"] = qfq_asof.isoformat()
    audit["ratio_hfq_asof"] = target.isoformat()
    audit["ratio_factor_hash"] = candidate.provenance["factor_hash"]
    audit["ratio_raw_amount_differences"] = {
        day: str(value) for day, value in differences.items()
    }
    return ("updated" if affected else "unchanged"), None


def _ratio_daily_candidate(cache, code, previous, target, confirmed_suspensions):
    """Select an evidenced short window without expanding the prefetch range."""
    if (
        previous is None
        or previous not in cache.sessions
        or target not in cache.sessions
        or previous > target
    ):
        return None
    return cache.batch_for(
        code, "a_share", previous, target, confirmed_suspensions=confirmed_suspensions
    )


def _select_stock_ratio_anchor(qfq_rows, factors, target):
    """Reuse an established qfq anchor only when its source and factor agree."""
    from .price_projection_store import _validate_stock_track_bases

    if not qfq_rows or any(
        len(row) != 14 or row[9] != "ts_stock_ratio_v1" or row[-1] != "valid"
        for row in qfq_rows
    ):
        return target
    anchors = {row[8] for row in qfq_rows}
    if len(anchors) != 1:
        return target
    anchor = next(iter(anchors))
    try:
        _validate_stock_track_bases(anchor, target, factors)
    except ValueError:
        return target
    return anchor


def _order_required_reconciliation(required, known):
    """Avoid repeatedly selecting already-reconciled securities first."""
    return tuple(
        sorted(required, key=lambda code: (known.get(code, (date.min,))[0], code))
    )


def _stock_ratio_diff_summary(rows_by_mode, observed, qfq_asof, hfq_asof):
    """Count candidate inserts, price/quantity changes and source/asof changes."""
    from .price_projection_store import _same_market_value

    result = {}
    fields = (
        "open_price",
        "high_price",
        "low_price",
        "close_price",
        "volume",
        "amount",
        "turnover_rate",
    )
    for mode, name in (("none", "raw"), ("front", "qfq"), ("back", "hfq")):
        previous = {row[0]: row for row in observed[mode]}
        counts = {"inserted": 0, "value_changed": 0, "metadata_changed": 0}
        for row in rows_by_mode[mode]:
            day = date.fromisoformat(str(row["trade_date"])[:10])
            old = previous.get(day)
            if old is None:
                counts["inserted"] += 1
                continue
            if mode == "none":
                continue
            changed = any(
                not _same_market_value(a, row.get(f)) for a, f in zip(old[1:8], fields)
            )
            source_changed = old[9] != row.get("rebuild_source")
            anchor_changed = mode == "front" and old[8] != qfq_asof
            if changed:
                counts["value_changed"] += 1
            if source_changed or anchor_changed:
                counts["metadata_changed"] += 1
        result[name] = counts
    return result


if __name__ == "__main__":
    raise SystemExit(_main())

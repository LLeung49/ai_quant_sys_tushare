"""TuShare-backed bounded, per-security immutable scanner history snapshots."""

import re
import sqlite3
from datetime import date, datetime, timedelta, timezone
from uuid import uuid4
from zoneinfo import ZoneInfo

from quant_sys.adapters.fund import FACTOR_FIELDS, normalize_factors, normalize_fund_daily
from quant_sys.adapters.stock import FIELDS, normalize_daily
from quant_sys.pipeline import publish_projected
from quant_sys.projection import project_prices, validate_adjusted_bar
from quant_sys.scanner_market_data import MarketHistorySourceError
from quant_sys.storage import StorageError
from quant_sys.transport import TransportError


class TushareMarketHistorySource:
    """Uses separate release scopes so a failed security cannot replace another.

    Trading calendar and a point-in-time universe are supplied by the caller;
    this object does not claim that an arbitrary current universe is historical.
    Provider response rows are not written to shard checkpoints.
    """

    def __init__(
        self,
        transport,
        store,
        *,
        trading_days,
        securities=None,
        expected_days=None,
        security_names=None,
    ):
        self.transport = transport
        self.store = store
        self.trading_days = frozenset(trading_days)
        self.securities = securities
        self.expected_days = expected_days
        self.security_names = security_names or {}
        self._pending = None
        self._pending_missing = None
        if isinstance(self.store.db, sqlite3.Connection):
            self.store.db.execute(
                "CREATE TABLE IF NOT EXISTS qs_scanner_gaps ("
                "asset_type TEXT NOT NULL, target_date TEXT NOT NULL, "
                "security_code TEXT NOT NULL, PRIMARY KEY (asset_type, target_date, security_code))"
            )
            self.store.db.execute(
                "CREATE TABLE IF NOT EXISTS qs_scanner_universe ("
                "asset_type TEXT NOT NULL, security_code TEXT NOT NULL, observed_on TEXT NOT NULL, "
                "PRIMARY KEY (asset_type, security_code))"
            )

    def start_run(self):
        if self._pending is not None:
            raise MarketHistorySourceError("source_failure", global_failure=True)
        self._pending = []

    def abort_run(self):
        self._pending = None
        self._pending_missing = None

    def stage_missing(self, asset_type, day, selected, prepared):
        self._pending_missing = (
            self._gap_asset(asset_type),
            day.isoformat(),
            tuple(selected),
            frozenset(prepared),
        )

    def _gap_asset(self, asset_type):
        return asset_type

    def commit_run(self):
        """Move every prepared scope in one transaction, or move none of them."""
        pending = self._pending
        if pending is None:
            raise MarketHistorySourceError("source_failure", global_failure=True)
        try:
            with self.store._transaction():
                for batch_id, scope, previous in sorted(pending, key=lambda item: item[1]):
                    batch = self.store._batch(batch_id)
                    if batch["state"] != "ready" or not self.store._quality(batch_id).complete:
                        raise StorageError("quality_gate_failed")
                    if self.store._lock_scope(scope) != previous:
                        raise StorageError("release_conflict")
                    release_id = uuid4().hex
                    self.store.db.execute(
                        "INSERT INTO qs_releases VALUES (?,?,?,?,?)",
                        (
                            release_id,
                            batch_id,
                            scope,
                            previous,
                            self.store._manifest_hash(batch_id),
                        ),
                    )
                    self.store.db.execute(
                        "UPDATE qs_batches SET state='published' WHERE batch_id=?", (batch_id,)
                    )
                    self.store._move(scope, release_id, previous, "publish")
                if self._pending_missing is not None:
                    asset, day, selected, prepared = self._pending_missing
                    for code in selected:
                        self.store.db.execute(
                            "DELETE FROM qs_scanner_gaps WHERE asset_type=? AND target_date=? "
                            "AND security_code=?",
                            (asset, day, code),
                        )
                        if code not in prepared:
                            self.store.db.execute(
                                "INSERT INTO qs_scanner_gaps VALUES (?,?,?)", (asset, day, code)
                            )
                    row = self.store.db.execute(
                        "SELECT security_code FROM qs_scanner_gaps WHERE asset_type=? "
                        "AND target_date=? AND security_code=?",
                        (asset, day, ""),
                    ).fetchone()
                    if not row:
                        self.store.db.execute(
                            "INSERT INTO qs_scanner_gaps VALUES (?,?,?)", (asset, day, "")
                        )
        except Exception as exc:
            raise MarketHistorySourceError("storage_failure", global_failure=True) from exc
        finally:
            self._pending = None
            self._pending_missing = None

    def _scope(self, asset_type, code):
        return f"scanner:{asset_type}:{code}"

    def is_trading_day(self, day):
        return day in self.trading_days

    def save_universe(self, asset_type, codes, observed_on):
        codes = tuple(sorted(set(codes)))
        if (
            asset_type not in ("a_share", "exchange_etf")
            or not codes
            or any(not re.fullmatch(r"\d{6}\.(SH|SZ|BJ)", code) for code in codes)
            or type(observed_on) is not date
        ):
            raise MarketHistorySourceError("universe_unavailable", global_failure=True)
        try:
            storage_asset = self._universe_asset(asset_type)
            with self.store._transaction():
                self.store.db.execute(
                    "DELETE FROM qs_scanner_universe WHERE asset_type=?", (storage_asset,)
                )
                for code in codes:
                    self.store.db.execute(
                        "INSERT INTO qs_scanner_universe VALUES (?,?,?)",
                        (storage_asset, code, observed_on.isoformat()),
                    )
        except Exception as exc:
            raise MarketHistorySourceError("storage_failure", global_failure=True) from exc

    def selected_codes(self, asset_type, target_date=None):
        if self.securities is not None:
            return tuple(sorted(self.securities.get(asset_type, ())))
        try:
            rows = self.store.db.execute(
                "SELECT security_code,observed_on FROM qs_scanner_universe WHERE asset_type=?",
                (self._universe_asset(asset_type),),
            ).fetchall()
        except Exception as exc:
            raise MarketHistorySourceError("storage_failure", global_failure=True) from exc
        if rows:
            if target_date is not None and any(
                date.fromisoformat(row["observed_on"]) > target_date for row in rows
            ):
                raise MarketHistorySourceError("universe_unavailable", global_failure=True)
            return tuple(sorted(row["security_code"] for row in rows))
        return ()

    def _universe_asset(self, asset_type):
        return asset_type

    def selected_codes_for_date(self, asset_type, target_date):
        return self.selected_codes(asset_type, target_date)

    def prepared_codes(self, asset_type):
        prefix = f"scanner:{asset_type}:"
        rows = self.store.db.execute(
            "SELECT scope FROM qs_current WHERE scope LIKE ? AND release_id IS NOT NULL",
            (prefix + "%",),
        ).fetchall()
        return tuple(
            sorted(
                row["scope"][len(prefix) :]
                for row in rows
                if row["scope"].startswith(prefix)
                and re.fullmatch(r"\d{6}\.(SH|SZ|BJ)", row["scope"][len(prefix) :])
            )
        )

    def missing_codes(self, asset_type, day):
        try:
            rows = self.store.db.execute(
                "SELECT security_code FROM qs_scanner_gaps WHERE asset_type=? AND target_date=?",
                (self._gap_asset(asset_type), day.isoformat()),
            ).fetchall()
        except Exception as exc:
            raise MarketHistorySourceError("storage_failure", global_failure=True) from exc
        codes = tuple(row["security_code"] for row in rows)
        if "" not in codes:
            raise MarketHistorySourceError("universe_unavailable", global_failure=True)
        return tuple(sorted(code for code in codes if code))

    def coverage_verified(self, asset_type, codes, start, end):
        return self.expected_days is not None and all(
            code in self.expected_days
            and any(start <= day <= end for day in self.expected_days[code])
            for code in codes
        )

    def confirmed_suspension(self, asset_type, code, day):
        if asset_type != "a_share":
            return None
        fields = ("ts_code", "trade_date", "suspend_type", "suspend_timing")
        try:
            response = self.transport.request(
                "suspend_d", {"ts_code": code, "trade_date": day.strftime("%Y%m%d")}, fields
            )
        except TransportError as exc:
            if str(exc) in {"request_budget_exhausted", "deadline_exceeded"}:
                raise MarketHistorySourceError("source_failure", global_failure=True) from exc
            return None
        if not isinstance(response, dict):
            return None
        names, items = response.get("fields"), response.get("items")
        if not isinstance(names, list) or len(names) != len(fields) or set(names) != set(fields):
            return None
        if not isinstance(items, list) or len(items) != 1:
            return None
        row = items[0]
        if not isinstance(row, list) or len(row) != len(names):
            return None
        record = dict(zip(names, row, strict=True))
        if (
            record["ts_code"] == code
            and record["trade_date"] == day.strftime("%Y%m%d")
            and record["suspend_type"] == "S"
            and record["suspend_timing"] in (None, "")
        ):
            return "tushare_compatible:suspend_d"
        return None

    def _fetch(self, api, code, start, end, fields, limit=5000):
        """Split saturated pages in memory; a single saturated day is rejected."""
        pending = [(start, end)]
        rows = []
        while pending:
            if len(pending) > 128:
                raise MarketHistorySourceError("truncated_response")
            left, right = pending.pop()
            try:
                response = self.transport.request(
                    api,
                    {
                        "ts_code": code,
                        "start_date": left.strftime("%Y%m%d"),
                        "end_date": right.strftime("%Y%m%d"),
                    },
                    fields,
                )
            except TransportError as exc:
                raise MarketHistorySourceError("source_failure", global_failure=True) from exc
            if not isinstance(response, dict):
                raise MarketHistorySourceError("schema_mismatch", global_failure=True)
            names, items = response.get("fields"), response.get("items")
            if (
                not isinstance(names, list)
                or not all(isinstance(name, str) for name in names)
                or len(names) != len(set(names))
                or set(names) != set(fields)
                or not isinstance(items, list)
            ):
                raise MarketHistorySourceError("schema_mismatch", global_failure=True)
            if len(items) >= limit:
                if left == right:
                    raise MarketHistorySourceError("truncated_response")
                middle = left + timedelta(days=(right - left).days // 2)
                pending.extend(((left, middle), (middle + timedelta(days=1), right)))
                continue
            for item in items:
                if not isinstance(item, list) or len(item) != len(names):
                    raise MarketHistorySourceError("schema_mismatch", global_failure=True)
                record = dict(zip(names, item, strict=True))
                try:
                    day = datetime.strptime(record["trade_date"], "%Y%m%d").date()
                except (ValueError, TypeError):
                    raise MarketHistorySourceError("invalid_bar") from None
                if record["ts_code"] != code or not left <= day <= right:
                    raise MarketHistorySourceError("invalid_bar")
                rows.append(record)
        days = [r["trade_date"] for r in rows]
        if len(days) != len(set(days)):
            raise MarketHistorySourceError("invalid_bar")
        return rows

    def load_window(self, asset_type, code, target, count):
        scope = self._scope(asset_type, code)
        release_id = self.store.current(f"{scope}:asof:{target.isoformat()}")
        if not release_id:
            release_id = self.store.current(scope)
        if not release_id:
            return ()
        window = self.store.load_window((code,), target, count, "qfq", release_id)
        bars = window.rows[code]
        # Do not use a future/different qfq anchor for a historical scan.
        if bars and any(bar.adjustment_anchor != target for bar in bars):
            return ()
        return bars

    def security_name(self, asset_type, code, target):
        scope = self._scope(asset_type, code)
        release_id = self.store.current(f"{scope}:asof:{target.isoformat()}")
        if not release_id:
            release_id = self.store.current(scope)
        if not release_id:
            return None
        provenance = self.store.get_release(release_id).provenance
        name = provenance.get("security_name")
        observed = provenance.get("security_name_observed_on")
        try:
            if (
                not isinstance(name, str)
                or not name.strip()
                or date.fromisoformat(observed) > target
            ):
                return None
        except (ValueError, TypeError):
            return None
        return name

    def fetch_and_save(self, asset_type, code, start, end):
        if asset_type == "exchange_etf":
            fields = ("ts_code", "exchange", "list_date", "list_status")
            try:
                reference = self.transport.request("etf_basic", {"ts_code": code}, fields)
            except TransportError as exc:
                raise MarketHistorySourceError("source_failure", global_failure=True) from exc
            if not isinstance(reference, dict):
                raise MarketHistorySourceError("schema_mismatch", global_failure=True)
            names, items = reference.get("fields"), reference.get("items")
            if (
                not isinstance(names, list)
                or len(names) != len(fields)
                or set(names) != set(fields)
                or not isinstance(items, list)
            ):
                raise MarketHistorySourceError("schema_mismatch", global_failure=True)
            if not items:
                raise MarketHistorySourceError("universe_unavailable")
            if len(items) != 1 or not isinstance(items[0], list) or len(items[0]) != len(names):
                raise MarketHistorySourceError("schema_mismatch", global_failure=True)
            record = dict(zip(names, items[0], strict=True))
            if (
                record["ts_code"] != code
                or record["exchange"] not in {"SH", "SZ"}
                or not code.endswith("." + record["exchange"])
            ):
                raise MarketHistorySourceError("invalid_bar")
            try:
                listed = datetime.strptime(record["list_date"], "%Y%m%d").date()
            except (TypeError, ValueError):
                raise MarketHistorySourceError("universe_unavailable") from None
            if listed > end:
                return "missing_target"
            if record["list_status"] not in {"L", "D"}:
                raise MarketHistorySourceError("universe_unavailable")
        scope = self._scope(asset_type, code)
        current = self.store.current(scope)
        previous = ()
        if current:
            latest = self.store.load_window((code,), date.max, 1, "raw", current).rows[code]
            if latest and latest[-1].trade_date > end:
                scope = f"{scope}:asof:{end.isoformat()}"
                current = self.store.current(scope)
        if current:
            previous = self.store.load_window((code,), end, 10000, "raw", current).rows[code]
            if previous:
                start = min(start, previous[0].trade_date)
        # Keep requests explicitly bounded. Historical downloads must be authorized separately.
        if (end - start).days > 3650:
            raise MarketHistorySourceError("invalid_bar")
        daily_api, factor_api = (
            ("daily", "adj_factor") if asset_type == "a_share" else ("fund_daily", "fund_adj")
        )
        raw_records = self._fetch(daily_api, code, start, end, FIELDS)
        if not any(row["trade_date"] == end.strftime("%Y%m%d") for row in raw_records):
            return "missing_target"
        normalizer = normalize_daily if asset_type == "a_share" else normalize_fund_daily
        bars = []
        for record in raw_records:
            day = datetime.strptime(record["trade_date"], "%Y%m%d").date()
            data = {"fields": list(FIELDS), "items": [[record[field] for field in FIELDS]]}
            normalized = normalizer(data, day, (code,), source="tushare_compatible")
            if not normalized.complete:
                raise MarketHistorySourceError("invalid_bar")
            bars.extend(normalized.bars)
        bars.sort(key=lambda b: b.trade_date)
        if not {bar.trade_date for bar in previous}.issubset({bar.trade_date for bar in bars}):
            raise MarketHistorySourceError("invalid_bar")
        if self.expected_days is not None and code in self.expected_days:
            expected = {d for d in self.expected_days[code] if start <= d <= end}
            if not expected.issubset({bar.trade_date for bar in bars}):
                raise MarketHistorySourceError("invalid_bar")
        factors = self._fetch(factor_api, code, bars[0].trade_date, end, FACTOR_FIELDS)
        data = {
            "fields": list(FACTOR_FIELDS),
            "items": [[r[f] for f in FACTOR_FIELDS] for r in factors],
        }
        try:
            parsed = normalize_factors(data, source="tushare_compatible")
            provenance = {
                "provider": "tushare_compatible",
                "interface": f"{daily_api}+{factor_api}",
                "fetched_at": datetime.now(timezone.utc).isoformat(),
                "available_at": None,
                "availability_basis": "unknown",
            }
            if code in self.security_names:
                provenance["security_name"] = self.security_names[code]
                provenance["security_name_observed_on"] = (
                    datetime.now(ZoneInfo("Asia/Shanghai")).date().isoformat()
                )
            expected = tuple((code, b.trade_date) for b in bars)
            projection = project_prices(
                bars,
                parsed,
                qfq_anchor=end,
                hfq_base=bars[0].trade_date,
                raw_version="tushare-raw-v1",
                factor_version="tushare-factor-v1",
            )
            if current and self.load_window(asset_type, code, end, len(bars) + 1) == projection.qfq:
                stored_name = self.store.get_release(current).provenance.get("security_name")
                if code not in self.security_names or stored_name == self.security_names[code]:
                    return "prepared"
            if self._pending is None:
                publish_projected(
                    self.store,
                    scope=scope,
                    request_key=uuid4().hex,
                    expected_keys=expected,
                    raw_bars=bars,
                    factors=parsed,
                    qfq_anchor=end,
                    hfq_base=bars[0].trade_date,
                    raw_version="tushare-raw-v1",
                    factor_version="tushare-factor-v1",
                    provenance=provenance,
                    expected_current=current,
                )
            else:
                if any(validate_adjusted_bar(b) for b in projection.qfq + projection.hfq):
                    raise StorageError("adjusted_price_quarantined")
                batch = self.store.create_batch(uuid4().hex, scope, expected, provenance)
                self.store.stage(batch, projection.raw + projection.qfq + projection.hfq)
                if not self.store.validate(batch).complete:
                    raise StorageError("quality_gate_failed")
                self._pending.append((batch, scope, current))
        except StorageError as exc:
            raise MarketHistorySourceError("storage_failure") from exc
        except ValueError as exc:
            raise MarketHistorySourceError("missing_factor") from exc
        return "prepared"

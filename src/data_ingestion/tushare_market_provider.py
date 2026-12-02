"""Direct stock three-track prices; ETF factor adaptation only where necessary."""

from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP, localcontext
import hashlib
import json
import re
from typing import Literal, Mapping

from .market_provider import MarketBatch, MarketProvider
from .market_row_validation import validate_projection_batch
from .tushare_transport import TushareTransport

_BASE = ("ts_code", "trade_date", "open", "high", "low", "close", "vol", "amount")
_ETF = _BASE + ("pre_close",)
_STOCK = _BASE + tuple(
    f"{field}_{mode}"
    for mode in ("qfq", "hfq")
    for field in ("open", "high", "low", "close")
)
_CAP = {
    "stk_factor_pro": 10000,
    "fund_daily": 5000,
    "fund_adj": 2000,
    "adj_factor": 2000,
    "daily": 6000,
}


def _decimal(value):
    number = Decimal(str(value))
    if not number.is_finite():
        raise ValueError("invalid_numeric_value")
    return number


def _stored(value, precision, scale, *, price=False, negative=False):
    value = _decimal(value)
    if value < 0 and not negative:
        raise ValueError("negative_value")
    quantum = Decimal(1).scaleb(-scale)
    rounded = value.quantize(quantum, rounding=ROUND_HALF_UP)
    if abs(rounded) >= Decimal(10) ** (precision - scale):
        raise ValueError("numeric_overflow")
    if price:
        if rounded == 0:
            raise ValueError("zero_price_after_storage_rounding")
    elif rounded != value:
        raise ValueError("trading_value_precision_loss")
    return rounded


class TushareMarketProvider(MarketProvider):
    def __init__(
        self,
        transport: TushareTransport,
        asset_types: Mapping[str, Literal["a_share", "exchange_etf"]],
    ) -> None:
        for code, asset in asset_types.items():
            if (
                asset not in ("a_share", "exchange_etf")
                or not re.fullmatch(r"[0-9]{6}\.(SH|SZ|BJ)", code)
                or (asset == "exchange_etf" and not code.endswith((".SH", ".SZ")))
            ):
                raise ValueError("scope_rejected")
        self.transport = transport
        self.asset_types = dict(asset_types)
        self._audit = {}
        self._single_page_codes: set[str] = set()

    def _fetch(self, api, fields, code, start, end):
        seen = set()

        def read(left, right):
            audit = self._audit[code]
            if api not in audit["interfaces"]:
                audit["interfaces"].append(api)
            data = self.transport.request(
                api,
                {
                    "ts_code": code,
                    "start_date": left.strftime("%Y%m%d"),
                    "end_date": right.strftime("%Y%m%d"),
                },
                fields,
            )
            names, items = data.get("fields"), data.get("items")
            if (
                not isinstance(names, list)
                or not isinstance(items, list)
                or any(not isinstance(n, str) for n in names)
                or len(set(names)) != len(names)
                or not set(fields).issubset(names)
            ):
                raise ValueError("response_schema_invalid")
            if len(items) >= _CAP[api]:
                if code in self._single_page_codes:
                    raise ValueError("saturated_or_repeated_page")
                fingerprint = hashlib.sha256(
                    json.dumps(data, default=str, sort_keys=True).encode()
                ).hexdigest()
                if left == right or fingerprint in seen:
                    raise ValueError("saturated_or_repeated_page")
                seen.add(fingerprint)
                mid = left + timedelta(days=(right - left).days // 2)
                return read(left, mid) + read(mid + timedelta(days=1), right)
            rows = []
            for item in items:
                if not isinstance(item, (list, tuple)) or len(item) != len(names):
                    raise ValueError("response_row_invalid")
                row = dict(zip(names, item))
                if (
                    row["ts_code"] != code
                    or not isinstance(row["trade_date"], str)
                    or not re.fullmatch(r"[0-9]{8}", row["trade_date"])
                ):
                    raise ValueError("response_identity_invalid")
                day = date.fromisoformat(row["trade_date"])
                if not left <= day <= right:
                    raise ValueError("response_range_invalid")
                row["trade_date"] = day
                rows.append(row)
            return rows

        result = read(start, end)
        days = [row["trade_date"] for row in result]
        if len(set(days)) != len(days):
            raise ValueError("duplicate_date")
        return sorted(result, key=lambda row: row["trade_date"])

    def fetch_batch(
        self, stock_code: str, start_date: date, end_date: date
    ) -> MarketBatch:
        if (
            stock_code not in self.asset_types
            or not 1 <= (end_date - start_date).days + 1 <= 365
        ):
            raise ValueError("scope_rejected")
        return self._fetch_bounded_batch(stock_code, start_date, end_date)

    def _fetch_extended_batch(
        self, stock_code: str, start_date: date, end_date: date
    ) -> MarketBatch:
        if stock_code not in self.asset_types:
            raise ValueError("scope_rejected")
        max_days = 3650
        if not 1 <= (end_date - start_date).days + 1 <= max_days:
            raise ValueError("scope_rejected")
        self._single_page_codes.add(stock_code)
        try:
            return self._fetch_bounded_batch(stock_code, start_date, end_date)
        finally:
            self._single_page_codes.discard(stock_code)

    def _fetch_bounded_batch(
        self, stock_code: str, start_date: date, end_date: date
    ) -> MarketBatch:
        stock = self.asset_types[stock_code] == "a_share"
        observed = datetime.now(timezone.utc).isoformat()
        provenance = {
            "provider": "tushare",
            "stock_code": stock_code,
            "start_date": start_date.isoformat(),
            "end_date": end_date.isoformat(),
            "interfaces": [],
            "source_interface": "stk_factor_pro" if stock else "fund_daily+fund_adj",
            "price_acquisition": "direct" if stock else "factor_adaptation",
            "source_adjustment_reference_date": None if stock else end_date,
            "source_reference": None if stock else end_date,
            "snapshot_observed_at": observed,
            "volume_unit": "lot",
            "amount_unit": "yuan",
        }
        self._audit[stock_code] = provenance
        try:
            raw = self._fetch(
                "stk_factor_pro" if stock else "fund_daily",
                _STOCK if stock else _ETF,
                stock_code,
                start_date,
                end_date,
            )
            if not raw:
                raise ValueError("empty_response")
            if not stock:
                valid = []
                placeholders = []
                for row in raw:
                    zero_session = all(
                        _decimal(row[field]) == 0
                        for field in ("open", "high", "low", "vol", "amount")
                    )
                    if zero_session:
                        close = _decimal(row["close"])
                        previous = _decimal(row["pre_close"])
                        if close <= 0 or close != previous:
                            raise ValueError("invalid_no_trade_placeholder")
                        placeholders.append(row["trade_date"].isoformat())
                    else:
                        valid.append(row)
                raw = valid
                provenance["no_trade_placeholder_dates"] = tuple(placeholders)
                if not raw:
                    raise ValueError("empty_response")
            factors = {}
            if not stock:
                records = self._fetch(
                    "fund_adj",
                    ("ts_code", "trade_date", "adj_factor"),
                    stock_code,
                    start_date,
                    end_date,
                )
                factors = {
                    row["trade_date"]: _decimal(row["adj_factor"]) for row in records
                }
                price_dates = {row["trade_date"] for row in raw}
                if (
                    not price_dates <= set(factors)
                    or end_date not in factors
                    or any(f <= 0 for f in factors.values())
                ):
                    raise ValueError("factor_coverage_invalid")
                provenance["factor_only_dates"] = tuple(
                    day.isoformat() for day in sorted(set(factors) - price_dates)
                )
                provenance["factor_hash"] = hashlib.sha256(
                    json.dumps(
                        {d.isoformat(): str(f) for d, f in sorted(factors.items())},
                        sort_keys=True,
                    ).encode()
                ).hexdigest()
                provenance["formula"] = "qfq=raw*f(day)/f(target); hfq=raw*f(day)"
            rows_by_mode = {mode: [] for mode in ("none", "front", "back")}
            with localcontext() as context:
                context.prec = 50
                for source in raw:
                    for mode, suffix in (
                        ("none", ""),
                        ("front", "_qfq"),
                        ("back", "_hfq"),
                    ):
                        row = {
                            "stock_code": stock_code,
                            "trade_date": source["trade_date"].isoformat(),
                            "volume": _stored(source["vol"], 24, 6),
                            "amount": _stored(_decimal(source["amount"]) * 1000, 24, 4),
                            "data_source": "tushare",
                            "rebuild_source": "ts_stk_factor_pro_v1"
                            if stock
                            else "ts_fund_ratio_v1",
                            "pre_close": None,
                            "suspend_flag": None,
                            "turnover_rate": None,
                        }
                        for field in ("open", "high", "low", "close"):
                            value = _decimal(
                                source[field + suffix] if stock else source[field]
                            )
                            if not stock and mode != "none":
                                value *= factors[source["trade_date"]]
                                if mode == "front":
                                    value /= factors[end_date]
                            row[field + "_price"] = _stored(
                                value, 20, 6, price=True, negative=mode == "front"
                            )
                        rows_by_mode[mode].append(row)
            validation = validate_projection_batch(rows_by_mode)
            if not validation.is_valid:
                raise ValueError("batch_validation_failed")
            quarantines = tuple(
                {
                    "code": issue.code,
                    "stock_code": issue.stock_code,
                    "trade_date": issue.trade_date,
                    "mode": issue.mode,
                }
                for issue in validation.issues
                if issue.severity == "warning"
            )
            provenance["quarantines"] = quarantines
            batch = MarketBatch(
                stock_code,
                start_date,
                end_date,
                rows_by_mode=rows_by_mode,
                provenance=provenance,
                quarantines=quarantines,
            )
        except (ValueError, TypeError, KeyError, InvalidOperation, RuntimeError) as exc:
            safe_codes = {
                "empty_response",
                "saturated_or_repeated_page",
                "duplicate_date",
                "response_schema_invalid",
                "response_row_invalid",
                "response_identity_invalid",
                "response_range_invalid",
                "factor_coverage_invalid",
                "invalid_no_trade_placeholder",
                "zero_price_after_storage_rounding",
                "batch_validation_failed",
            }
            code = str(exc)
            provenance["safe_error_code"] = (
                code if code in safe_codes else "provider_failed"
            )
            batch = MarketBatch(
                stock_code,
                start_date,
                end_date,
                provenance=provenance,
                failures={"batch": "provider_failed"},
            )
        provenance["source_interface"] = "+".join(provenance["interfaces"])
        self._audit[stock_code] = dict(provenance)
        return batch


def _project_stock_from_raw(raw_rows, factors, target_date):
    """Project validated raw rows using one explicit, positive target factor."""
    if not raw_rows or not isinstance(target_date, date):
        raise ValueError("projection_scope_invalid")
    try:
        normalized = {day: _decimal(value) for day, value in factors.items()}
        if any(
            not isinstance(day, date) or value <= 0 for day, value in normalized.items()
        ):
            raise ValueError("factor_invalid")
        target_factor = normalized[target_date]
        codes = {row["stock_code"] for row in raw_rows}
        days = [date.fromisoformat(str(row["trade_date"])[:10]) for row in raw_rows]
        if (
            len(codes) != 1
            or len(set(days)) != len(days)
            or any(day > target_date or day not in normalized for day in days)
        ):
            raise ValueError("factor_coverage_invalid")
        modes = {mode: [] for mode in ("none", "front", "back")}
        with localcontext() as context:
            context.prec = 50
            for source, day in sorted(zip(raw_rows, days), key=lambda pair: pair[1]):
                for mode in modes:
                    row = dict(source)
                    if mode != "none":
                        row["rebuild_source"] = "ts_stock_ratio_v1"
                        for field in (
                            "open_price",
                            "high_price",
                            "low_price",
                            "close_price",
                        ):
                            value = _decimal(source[field]) * normalized[day]
                            if mode == "front":
                                value /= target_factor
                            row[field] = _stored(value, 20, 6, price=True)
                    modes[mode].append(row)
        if not validate_projection_batch(modes).is_valid:
            raise ValueError("batch_validation_failed")
        return MarketBatch(
            stock_code=next(iter(codes)),
            start_date=min(days),
            end_date=target_date,
            rows_by_mode=modes,
            provenance={
                "formula": "qfq=raw*f(day)/f(target); hfq=raw*f(day)",
                "source_adjustment_reference_date": target_date,
                "target_factor": str(target_factor),
                "factor_hash": hashlib.sha256(
                    json.dumps(
                        {d.isoformat(): str(f) for d, f in sorted(normalized.items())},
                        sort_keys=True,
                        separators=(",", ":"),
                    ).encode()
                ).hexdigest(),
            },
        )
    except (KeyError, TypeError, InvalidOperation) as exc:
        raise ValueError("factor_coverage_invalid") from exc


def _fetch_stock_history_factors(transport, code, start, target):
    """Fetch a bounded per-stock factor history, splitting any saturated page."""
    if (
        not isinstance(start, date)
        or not isinstance(target, date)
        or not 1 <= (target - start).days + 1 <= 3650
    ):
        raise ValueError("stock_factor_scope_invalid")
    provider = TushareMarketProvider(transport, {code: "a_share"})
    provider._audit[code] = {"interfaces": []}
    rows = provider._fetch(
        "adj_factor", ("ts_code", "trade_date", "adj_factor"), code, start, target
    )
    factors = {row["trade_date"]: _decimal(row["adj_factor"]) for row in rows}
    if target not in factors or any(value <= 0 for value in factors.values()):
        raise ValueError("factor_coverage_invalid")
    return factors

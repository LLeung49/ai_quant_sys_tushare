"""Bounded, validated daily-market batches for the automatic short-window path."""

from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation
import re
import time

from .market_universe import _reference_rows
from .tushare_market_provider import _ETF, _STOCK, TushareMarketProvider


_STOCK_FIELDS = _STOCK + ("adj_factor",)
_FACTOR_FIELDS = ("ts_code", "trade_date", "adj_factor")
_STOCK_CODE = re.compile(r"\d{6}\.(SH|SZ|BJ)")
_FUND_CODE = re.compile(r"\d{6}\.(SH|SZ|OF)")


def _day_rows(transport, api, day, fields, cap, *, code_pattern):
    rows = _reference_rows(
        transport, api, {"trade_date": day.strftime("%Y%m%d")}, fields
    )
    if len(rows) >= cap:
        raise ValueError("daily_batch_saturated")
    selected = {}
    for row in rows:
        code = row.get("ts_code")
        if (
            not isinstance(code, str)
            or not code_pattern.fullmatch(code)
            or row.get("trade_date") != day.strftime("%Y%m%d")
            or code in selected
        ):
            raise ValueError("daily_batch_invalid")
        selected[code] = row
    return selected


def _factor_day(transport, day):
    selected = {}
    first_page = None
    for offset in range(0, 10000, 2000):
        params = {
            "trade_date": day.strftime("%Y%m%d"),
            "offset": str(offset),
            "limit": "2000",
        }
        rows = _reference_rows(transport, "fund_adj", params, _FACTOR_FIELDS)
        if len(rows) > 2000:
            raise ValueError("factor_page_oversized")
        if first_page is None:
            first_page = rows
        for row in rows:
            code = row.get("ts_code")
            if (
                not isinstance(code, str)
                or not _FUND_CODE.fullmatch(code)
                or row.get("trade_date") != day.strftime("%Y%m%d")
                or code in selected
            ):
                raise ValueError("factor_page_invalid")
            value = Decimal(str(row.get("adj_factor")))
            if not value.is_finite() or value <= 0:
                raise ValueError("factor_value_invalid")
            selected[code] = row
        if len(rows) < 2000:
            if (
                offset
                and _reference_rows(
                    transport,
                    "fund_adj",
                    {
                        "trade_date": day.strftime("%Y%m%d"),
                        "offset": "0",
                        "limit": "2000",
                    },
                    _FACTOR_FIELDS,
                )
                != first_page
            ):
                raise ValueError("factor_page_changed")
            return selected
    raise ValueError("factor_pages_unbounded")


class _CachedTransport:
    def __init__(self, code, rows):
        self.code = code
        self.rows = rows

    def request(self, api, params, fields):
        if params.get("ts_code") != self.code or api not in self.rows:
            raise ValueError("cached_scope_rejected")
        start = date.fromisoformat(params["start_date"])
        end = date.fromisoformat(params["end_date"])
        selected = [row for day, row in self.rows[api].items() if start <= day <= end]
        if any(not set(fields).issubset(row) for row in selected):
            raise ValueError("cached_fields_missing")
        return {
            "fields": list(fields),
            "items": [[row[field] for field in fields] for row in selected],
        }


@dataclass
class DailyMarketCache:
    sessions: tuple[date, ...]
    stock_rows: dict
    fund_rows: dict
    fund_factors: dict
    observed_at_utc: str
    _rejections: dict = field(default_factory=dict, init=False, repr=False)

    def _reject(self, code, start, end, reason):
        self._rejections[(code, start, end)] = reason
        return None

    def batch_for(self, code, asset_type, start, end, *, confirmed_suspensions=()):
        self._rejections.pop((code, start, end), None)
        days = tuple(day for day in self.sessions if start <= day <= end)
        if not days or days[0] != start or days[-1] != end:
            return self._reject(
                code, start, end, "overlap_or_target_outside_batch_window"
            )
        confirmed_suspensions = set(confirmed_suspensions)
        confirmed_gaps = set()
        if asset_type == "a_share":
            source = self.stock_rows
            if not source:
                return self._reject(code, start, end, "stock_batch_unavailable")
            actual_days = tuple(day for day in days if code in source.get(day, {}))
            missing_days = set(days) - set(actual_days)
            if not actual_days or not missing_days <= confirmed_suspensions:
                return self._reject(code, start, end, "stock_price_day_unconfirmed")
            confirmed_gaps = missing_days
            try:
                anchors = []
                for day in actual_days:
                    row = source[day][code]
                    close = Decimal(str(row["close"]))
                    front = Decimal(str(row["close_qfq"]))
                    factor = Decimal(str(row["adj_factor"]))
                    if (
                        not all(x.is_finite() for x in (close, front, factor))
                        or close == 0
                        or factor <= 0
                    ):
                        return self._reject(
                            code, start, end, "stock_anchor_input_invalid"
                        )
                    anchors.append(front / close / factor)
                largest = max(abs(value) for value in anchors)
                if largest == 0 or any(
                    abs(value - anchors[0]) / largest > Decimal("0.000001")
                    for value in anchors[1:]
                ):
                    return self._reject(
                        code, start, end, "cross_day_factor_basis_unverified"
                    )
            except (KeyError, ValueError, TypeError, InvalidOperation):
                return self._reject(code, start, end, "stock_anchor_input_invalid")
            rows = {"stk_factor_pro": {day: source[day][code] for day in actual_days}}
        elif asset_type == "exchange_etf":
            if (
                not self.fund_rows
                or not self.fund_factors
                or any(
                    code not in self.fund_rows.get(day, {})
                    or code not in self.fund_factors.get(day, {})
                    for day in days
                )
            ):
                return self._reject(code, start, end, "etf_price_or_factor_day_missing")
            rows = {
                "fund_daily": {day: self.fund_rows[day][code] for day in days},
                "fund_adj": {day: self.fund_factors[day][code] for day in days},
            }
        else:
            return self._reject(code, start, end, "asset_type_unknown")
        provider = TushareMarketProvider(
            _CachedTransport(code, rows), {code: asset_type}
        )
        batch = provider.fetch_batch(code, start, end)
        if not batch.is_complete:
            return self._reject(code, start, end, "provider_batch_invalid")
        batch.provenance["batch_source_observed_at"] = self.observed_at_utc
        if asset_type == "exchange_etf":
            batch.provenance["fund_factor_values"] = {
                day.isoformat(): str(self.fund_factors[day][code]["adj_factor"])
                for day in days
            }
        batch.provenance["confirmed_full_day_suspensions"] = [
            day.isoformat() for day in sorted(confirmed_gaps)
        ]
        return batch


def prefetch_daily_market(
    transport, stock_codes, etf_codes, sessions, *, deadline=None, stock_ratio=False
):
    """Read bounded trading days with independent stock-factor mode when selected."""
    if stock_ratio:
        return _prefetch_ratio_market(
            transport, stock_codes, etf_codes, sessions, deadline=deadline
        )
    days = tuple(sessions)
    observed = datetime.now(timezone.utc).isoformat()
    stock_rows = {}
    fund_rows = {}
    fund_factors = {}
    if stock_codes:
        for day in days:
            if deadline is not None and time.monotonic() >= deadline:
                break
            try:
                stock_rows[day] = _day_rows(
                    transport,
                    "stk_factor_pro",
                    day,
                    _STOCK_FIELDS,
                    10000,
                    code_pattern=_STOCK_CODE,
                )
            except (ValueError, TypeError, KeyError, RuntimeError, InvalidOperation):
                continue
    if etf_codes:
        for day in days:
            if deadline is not None and time.monotonic() >= deadline:
                break
            try:
                fund_rows[day] = _day_rows(
                    transport,
                    "fund_daily",
                    day,
                    _ETF,
                    5000,
                    code_pattern=_FUND_CODE,
                )
                fund_factors[day] = _factor_day(transport, day)
            except (ValueError, TypeError, KeyError, RuntimeError, InvalidOperation):
                fund_factors.pop(day, None)
    return DailyMarketCache(days, stock_rows, fund_rows, fund_factors, observed)


def _stock_day_pages(
    transport, api, day, fields, *, page_size, max_pages, deadline=None
):
    """Read bounded stock pages, rejecting duplicated or shifting snapshots."""
    if api not in ("daily", "adj_factor") or page_size <= 0 or max_pages <= 0:
        raise ValueError("page_scope_invalid")
    if not {"ts_code", "trade_date"}.issubset(fields):
        raise ValueError("page_fields_invalid")
    selected = {}
    first = None
    for page in range(max_pages):
        if deadline is not None and time.monotonic() >= deadline:
            raise ValueError("stock_prefetch_deadline")
        params = {
            "trade_date": day.strftime("%Y%m%d"),
            "offset": str(page * page_size),
            "limit": str(page_size),
        }
        rows = _reference_rows(transport, api, params, fields)
        if len(rows) > page_size:
            raise ValueError("page_oversized")
        if first is None:
            first = rows
        for row in rows:
            code = row.get("ts_code")
            if (
                not isinstance(code, str)
                or not _STOCK_CODE.fullmatch(code)
                or row.get("trade_date") != params["trade_date"]
                or code in selected
            ):
                raise ValueError("page_invalid")
            if api == "adj_factor":
                try:
                    factor = Decimal(str(row.get("adj_factor")))
                    if not factor.is_finite() or factor <= 0:
                        raise ValueError("factor_invalid")
                except InvalidOperation as exc:
                    raise ValueError("factor_invalid") from exc
            selected[code] = row
        if len(rows) < page_size:
            if deadline is not None and time.monotonic() >= deadline:
                raise ValueError("stock_prefetch_deadline")
            check = dict(params, offset="0")
            if _reference_rows(transport, api, check, fields) != first:
                raise ValueError("first_page_changed")
            return selected
    raise ValueError("pages_unbounded")


def _stock_factor_batch(code, sessions, prices, factors, *, confirmed_suspensions):
    """Build a candidate only from explicit daily prices and independent factors."""
    from .tushare_market_provider import _decimal, _project_stock_from_raw, _stored

    days = tuple(sessions)
    if not days or not _STOCK_CODE.fullmatch(code) or tuple(sorted(set(days))) != days:
        raise ValueError("stock_scope_invalid")
    suspensions = set(confirmed_suspensions)
    actual = tuple(day for day in days if code in prices.get(day, {}))
    if (
        not actual
        or days[-1] not in actual
        or not set(days).difference(actual) <= suspensions
    ):
        raise ValueError("stock_price_day_unconfirmed")
    try:
        values = {}
        for day in actual:
            factor = factors[day][code]
            if factor["ts_code"] != code or factor["trade_date"] != day.strftime(
                "%Y%m%d"
            ):
                raise ValueError("stock_factor_identity_invalid")
            values[day] = _decimal(factor["adj_factor"])
        rows = []
        for day in actual:
            source = prices[day][code]
            if source["ts_code"] != code or source["trade_date"] != day.strftime(
                "%Y%m%d"
            ):
                raise ValueError("stock_price_identity_invalid")
            row = {
                "stock_code": code,
                "trade_date": day.isoformat(),
                "volume": _stored(source["vol"], 24, 6),
                "amount": _stored(_decimal(source["amount"]) * 1000, 24, 4),
                "data_source": "tushare",
                "rebuild_source": "ts_stock_daily_v1",
                "pre_close": None,
                "suspend_flag": None,
                "turnover_rate": None,
            }
            for field in ("open", "high", "low", "close"):
                row[field + "_price"] = _stored(source[field], 20, 6, price=True)
            rows.append(row)
        batch = _project_stock_from_raw(tuple(rows), values, days[-1])
        batch.provenance["source_interface"] = "daily+adj_factor"
        batch.provenance["stock_factor_values"] = {
            day.isoformat(): str(value) for day, value in values.items()
        }
        batch.provenance["confirmed_full_day_suspensions"] = [
            d.isoformat() for d in sorted(set(days) - set(actual))
        ]
        return batch
    except (KeyError, TypeError, InvalidOperation) as exc:
        raise ValueError("stock_price_or_factor_invalid") from exc


def _prefetch_stock_ratio(transport, sessions, *, page_size, max_pages, deadline=None):
    """Fetch both stock inputs without returning a partial window on failure."""
    from .tushare_market_provider import _BASE

    days = tuple(sessions)
    if not days or tuple(sorted(set(days))) != days:
        raise ValueError("stock_scope_invalid")
    prices, factors = {}, {}
    for day in days:
        if deadline is not None and time.monotonic() >= deadline:
            raise ValueError("stock_prefetch_deadline")
        prices[day] = _stock_day_pages(
            transport,
            "daily",
            day,
            _BASE,
            page_size=page_size,
            max_pages=max_pages,
            deadline=deadline,
        )
        if deadline is not None and time.monotonic() >= deadline:
            raise ValueError("stock_prefetch_deadline")
        factors[day] = _stock_day_pages(
            transport,
            "adj_factor",
            day,
            _FACTOR_FIELDS,
            page_size=page_size,
            max_pages=max_pages,
            deadline=deadline,
        )
        if not prices[day] or not factors[day]:
            raise ValueError("stock_prefetch_empty")
    return prices, factors


@dataclass
class _StockRatioCache:
    sessions: tuple[date, ...]
    stock_rows: dict
    stock_factors: dict
    etf_cache: DailyMarketCache
    observed_at_utc: str
    _rejections: dict = field(default_factory=dict, init=False, repr=False)

    @property
    def fund_rows(self):
        return self.etf_cache.fund_rows

    def batch_for(self, code, asset_type, start, end, *, confirmed_suspensions=()):
        key = (code, start, end)
        self._rejections.pop(key, None)
        if asset_type != "a_share":
            result = self.etf_cache.batch_for(
                code,
                asset_type,
                start,
                end,
                confirmed_suspensions=confirmed_suspensions,
            )
            if result is None:
                self._rejections[key] = self.etf_cache._rejections.get(
                    key, "provider_batch_invalid"
                )
            return result
        days = tuple(day for day in self.sessions if start <= day <= end)
        if not days or days[0] != start or days[-1] != end:
            self._rejections[key] = "overlap_or_target_outside_batch_window"
            return None
        try:
            batch = _stock_factor_batch(
                code,
                days,
                self.stock_rows,
                self.stock_factors,
                confirmed_suspensions=confirmed_suspensions,
            )
        except (ValueError, TypeError, KeyError, InvalidOperation) as exc:
            self._rejections[key] = str(exc)
            return None
        batch.provenance["batch_source_observed_at"] = self.observed_at_utc
        return batch


def _prefetch_ratio_market(
    transport, stock_codes, etf_codes, sessions, *, deadline=None
):
    """Prefetch stock ratio inputs and preserve the separate ETF path."""
    days = tuple(sessions)
    observed = datetime.now(timezone.utc).isoformat()
    prices, factors = {}, {}
    if stock_codes:
        try:
            prices, factors = _prefetch_stock_ratio(
                transport, days, page_size=1000, max_pages=20, deadline=deadline
            )
        except (ValueError, TypeError, KeyError, RuntimeError, InvalidOperation):
            prices, factors = {}, {}
    etf = prefetch_daily_market(transport, (), etf_codes, days, deadline=deadline)
    return _StockRatioCache(days, prices, factors, etf, observed)


def _fetch_single_stock_ratio(transport, code, sessions, *, confirmed_suspensions):
    """Read at most 20 explicitly selected sessions for one stock."""
    from .tushare_market_provider import _BASE, TushareMarketProvider

    days = tuple(sessions)
    if not days or len(days) > 20 or tuple(sorted(set(days))) != days:
        raise ValueError("stock_ratio_window_invalid")
    provider = TushareMarketProvider(transport, {code: "a_share"})
    provider._audit[code] = {"interfaces": []}
    prices = provider._fetch("daily", _BASE, code, days[0], days[-1])
    factors = provider._fetch("adj_factor", _FACTOR_FIELDS, code, days[0], days[-1])
    price_map, factor_map = {}, {}
    for row in prices:
        day = row["trade_date"]
        if day not in days:
            raise ValueError("stock_ratio_day_outside_sessions")
        row["trade_date"] = day.strftime("%Y%m%d")
        price_map[day] = {code: row}
    for row in factors:
        day = row["trade_date"]
        if day not in days:
            raise ValueError("stock_ratio_day_outside_sessions")
        row["trade_date"] = day.strftime("%Y%m%d")
        factor_map[day] = {code: row}
    return _stock_factor_batch(
        code, days, price_map, factor_map, confirmed_suspensions=confirmed_suspensions
    )

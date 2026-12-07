"""Bounded, directly sourced listing intervals; never infer status from prices."""

from contextlib import contextmanager
from dataclasses import dataclass
from datetime import date, datetime, timezone
import re
from threading import RLock, get_ident
from zoneinfo import ZoneInfo

from data_ingestion import tushare_transport
from data_ingestion.tushare_transport import TushareTransport

_FIELDS = ("ts_code", "list_date", "delist_date", "list_status", "exchange")
_EXCHANGES = {"SH": "SSE", "SZ": "SZSE", "BJ": "BSE"}
_COUNT_LOCK = RLock()


@dataclass(frozen=True)
class StockListingInterval:
    stock_code: str
    list_date: date
    delist_date: date | None
    observed_at: datetime

    def __post_init__(self):
        if (
            not isinstance(self.stock_code, str)
            or not re.fullmatch(r"T?[0-9]{6}\.(SH|SZ|BJ)", self.stock_code)
            or type(self.list_date) is not date
            or (
                self.delist_date is not None
                and (
                    type(self.delist_date) is not date
                    or self.delist_date <= self.list_date
                )
            )
            or not isinstance(self.observed_at, datetime)
        ):
            raise ValueError("listing_interval_invalid")


def is_listed_on(interval: StockListingInterval, day: date) -> bool:
    return interval.list_date <= day and (
        interval.delist_date is None or day < interval.delist_date
    )


class _ListingIntervals(dict):
    request_count = 0
    retry_count = 0
    raw_rows = ()


@contextmanager
def _count_attempts():
    # The existing transport has no observer argument. Preserve its shared lock,
    # backoff and retry policy; count only this thread, without capturing secrets.
    with _COUNT_LOCK:
        original = tushare_transport._reserve_request_slot
        owner = get_ident()
        counts = [0, 0]

        def counted():
            original()
            if get_ident() == owner:
                counts[0] += 1

        tushare_transport._reserve_request_slot = counted
        try:
            yield counts
        except Exception as error:
            error.request_count = counts[0]
            error.retry_count = max(0, counts[0] - counts[1])
            raise
        finally:
            tushare_transport._reserve_request_slot = original


def _date(value):
    if not isinstance(value, str) or not re.fullmatch(r"[0-9]{8}", value):
        raise ValueError("listing_interval_invalid")
    try:
        return datetime.strptime(value, "%Y%m%d").date()
    except ValueError:
        raise ValueError("listing_interval_invalid") from None


def _parse_row(row, observed):
    code, exchange, status = row["ts_code"], row["exchange"], row["list_status"]
    if (
        not isinstance(code, str)
        or not re.fullmatch(r"T?[0-9]{6}\.(SH|SZ|BJ)", code)
        or _EXCHANGES[code[-2:]] != exchange
    ):
        raise ValueError("listing_exchange_invalid")
    if status not in {"L", "D", "P"}:
        raise ValueError("listing_status_invalid")
    end = row["delist_date"]
    if status == "D" and not end:
        raise ValueError("delist_date_missing")
    end_date = _date(end) if end else None
    if status == "P" and end_date:
        raise ValueError("listing_status_date_conflict")
    if status == "L" and end_date:
        if (
            observed.tzinfo is None
            or end_date <= observed.astimezone(ZoneInfo("Asia/Shanghai")).date()
        ):
            raise ValueError("listing_status_date_conflict")
    return StockListingInterval(code, _date(row["list_date"]), end_date, observed)


def fetch_stock_listing_intervals(
    required_stock_codes: tuple[str, ...],
    *,
    allow_incomplete: bool = False,
) -> dict[str, StockListingInterval]:
    if any(
        not isinstance(c, str) or not re.fullmatch(r"[0-9]{6}\.(SH|SZ|BJ)", c)
        for c in required_stock_codes
    ):
        raise ValueError("listing_code_invalid")
    required = set(required_stock_codes)
    result, seen, raw_rows = _ListingIntervals(), {}, []
    observed = datetime.now(timezone.utc)
    logical = 0
    transport = TushareTransport()
    with _count_attempts() as counts:

        def fetch(exchange, status):
            nonlocal logical
            logical += 1
            counts[1] += 1
            data = transport.request(
                "stock_basic", {"exchange": exchange, "list_status": status}, _FIELDS
            )
            fields, items = data.get("fields"), data.get("items")
            if allow_incomplete and status == "P" and fields == [] and items == []:
                return
            if (
                not isinstance(fields, list)
                or len(set(fields)) != len(fields)
                or not set(_FIELDS) <= set(fields)
                or not isinstance(items, list)
            ):
                raise ValueError("listing_reference_fields")
            if len(items) >= 6000:
                raise ValueError("listing_reference_saturated")
            for item in items:
                if not isinstance(item, (list, tuple)) or len(item) != len(fields):
                    raise ValueError("listing_reference_row")
                row = dict(zip(fields, item, strict=True))
                if row["exchange"] != exchange:
                    raise ValueError("listing_exchange_invalid")
                if row["list_status"] != status:
                    raise ValueError("listing_status_invalid")
                interval = _parse_row(row, observed)
                if interval.stock_code in seen:
                    raise ValueError("listing_reference_duplicate")
                seen[interval.stock_code] = interval
                if interval.stock_code in required:
                    raw_rows.append({f: row[f] for f in _FIELDS})

        for exchange in ("SSE", "SZSE", "BSE"):
            for status in ("L", "D"):
                fetch(exchange, status)
        for exchange in sorted({_EXCHANGES[c[-2:]] for c in required - seen.keys()}):
            fetch(exchange, "P")
        missing = required - seen.keys()
        if missing and not allow_incomplete:
            raise ValueError("listing_reference_incomplete")
        result.unresolved_codes = tuple(sorted(missing))
        result.update({c: seen[c] for c in sorted(required - missing)})
        result.request_count = counts[0]
        result.retry_count = max(0, counts[0] - logical)
        result.raw_rows = tuple(sorted(raw_rows, key=lambda r: r["ts_code"]))
    return result

"""Finite, fail-closed access to TuShare SW2021 daily industry bars."""

from dataclasses import dataclass
from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation
import re

from data_ingestion.tushare_transport import TushareTransport


FIELDS = (
    "ts_code",
    "trade_date",
    "name",
    "open",
    "high",
    "low",
    "close",
    "pct_change",
    "vol",
    "amount",
)
_CODE = re.compile(r"^\d{6}\.SI$")


@dataclass(frozen=True)
class SectorDailyBar:
    sector_code: str
    sector_name: str
    trade_date: date
    open_idx: Decimal
    high_idx: Decimal
    low_idx: Decimal
    close_idx: Decimal
    change_pct: Decimal
    total_volume: Decimal
    total_amount: Decimal
    data_source: str = "tushare_sw_daily_v1"
    classification_version: str = "SW2021"
    source_observed_at: datetime = datetime.min.replace(tzinfo=timezone.utc)


def _decimal(value, reason="source_number_invalid"):
    try:
        number = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        raise ValueError(reason) from None
    if not number.is_finite():
        raise ValueError(reason)
    return number


def fetch_sw_daily(industry_codes, start_date, end_date, transport=None):
    codes = tuple(industry_codes)
    if (
        not codes
        or len(codes) != len(set(codes))
        or any(not _CODE.fullmatch(code) for code in codes)
        or not isinstance(start_date, date)
        or not isinstance(end_date, date)
        or start_date > end_date
    ):
        raise ValueError("source_scope_invalid")
    transport = transport or TushareTransport()
    observed = datetime.now(timezone.utc)
    results = []
    seen = set()
    for code in codes:
        data = transport.request(
            "sw_daily",
            {
                "ts_code": code,
                "start_date": start_date.strftime("%Y%m%d"),
                "end_date": end_date.strftime("%Y%m%d"),
            },
            FIELDS,
        )
        fields, items = data.get("fields"), data.get("items")
        if (
            not isinstance(fields, list)
            or not isinstance(items, list)
            or len(fields) != len(set(fields))
            or not set(FIELDS).issubset(fields)
        ):
            raise ValueError("source_fields_missing")
        if not items:
            raise ValueError("source_empty")
        if len(items) >= 4000:
            raise ValueError("page_saturated")
        for item in items:
            if not isinstance(item, list) or len(item) != len(fields):
                raise ValueError("source_row_shape_invalid")
            row = dict(zip(fields, item, strict=True))
            if row["ts_code"] != code:
                raise ValueError("source_scope_invalid")
            try:
                day = datetime.strptime(str(row["trade_date"]), "%Y%m%d").date()
            except ValueError:
                raise ValueError("source_date_invalid") from None
            if not start_date <= day <= end_date:
                raise ValueError("source_scope_invalid")
            key = (code, day)
            if key in seen:
                raise ValueError("source_duplicate")
            seen.add(key)
            open_, high, low, close = (
                _decimal(row[field]) for field in ("open", "high", "low", "close")
            )
            if (
                min(open_, high, low, close) <= 0
                or high < max(open_, low, close)
                or low > min(open_, high, close)
            ):
                raise ValueError("ohlc_invalid")
            change_pct = _decimal(row["pct_change"])
            if abs(change_pct) > 100:
                raise ValueError("source_number_invalid")
            volume = _decimal(row["vol"]) * 100
            amount = _decimal(row["amount"]) * 10000
            if volume < 0 or amount < 0:
                raise ValueError("source_number_invalid")
            results.append(
                SectorDailyBar(
                    code,
                    str(row["name"] or "").strip() or code,
                    day,
                    open_,
                    high,
                    low,
                    close,
                    change_pct,
                    volume,
                    amount,
                    source_observed_at=observed,
                )
            )
    return tuple(sorted(results, key=lambda bar: (bar.trade_date, bar.sector_code)))

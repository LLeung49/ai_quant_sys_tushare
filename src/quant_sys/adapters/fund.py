"""Verified fund_daily units and strict stock/fund adjustment factor parsing."""

from dataclasses import replace
from datetime import datetime
from decimal import Decimal, InvalidOperation
import re

from quant_sys.adapters.stock import FIELDS, normalize_daily
from quant_sys.projection import AdjustmentFactor

FACTOR_FIELDS = ("ts_code", "trade_date", "adj_factor")


def normalize_fund_daily(data, target_date, expected, *, source, row_limit=5000):
    # Independent unit verification: fund_daily also specifies lots/thousand CNY.
    result = normalize_daily(data, target_date, expected, source=source, row_limit=row_limit)
    return replace(
        result, bars=tuple(replace(b, projection_version="fund-daily-raw-v1") for b in result.bars)
    )


def fetch_fund_day(transport, target_date, expected, *, source, row_limit=5000):
    data = transport.request("fund_daily", {"trade_date": target_date.strftime("%Y%m%d")}, FIELDS)
    return normalize_fund_daily(data, target_date, expected, source=source, row_limit=row_limit)


def normalize_factors(data, *, source):
    try:
        fields, rows = data["fields"], data["items"]
        if (
            not isinstance(fields, list)
            or len(fields) != 3
            or set(fields) != set(FACTOR_FIELDS)
            or not isinstance(rows, list)
        ):
            raise ValueError
        result, seen = [], set()
        for row in rows:
            if not isinstance(row, list) or len(row) != 3:
                raise ValueError
            r = dict(zip(fields, row, strict=True))
            if not isinstance(r["trade_date"], str) or not re.fullmatch(r"\d{8}", r["trade_date"]):
                raise ValueError
            factor = AdjustmentFactor(
                r["ts_code"],
                datetime.strptime(r["trade_date"], "%Y%m%d").date(),
                Decimal(str(r["adj_factor"])),
                source,
            )
            key = (factor.stock_code, factor.trade_date)
            if key in seen:
                raise ValueError
            seen.add(key)
            result.append(factor)
        return tuple(result)
    except (KeyError, TypeError, ValueError, InvalidOperation):
        raise ValueError("invalid_factor_response") from None

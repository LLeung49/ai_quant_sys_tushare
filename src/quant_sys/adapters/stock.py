"""TuShare daily: volume in lots, amount in thousand CNY."""

from dataclasses import replace
from datetime import date, datetime
from decimal import Decimal, InvalidOperation

from quant_sys.adapters.daily_basic import DailyBasicResult
from quant_sys.contracts import StockDayResult
from quant_sys.market import CanonicalBar

FIELDS = ("ts_code", "trade_date", "open", "high", "low", "close", "vol", "amount")


def normalize_daily(data, target_date: date, expected, *, source: str, row_limit=6000):
    if type(target_date) is not date or type(row_limit) is not int or row_limit <= 0:
        raise ValueError("invalid_request")
    expected = tuple(sorted(set(expected)))
    bars, issues, seen = [], [], set()
    if not isinstance(data, dict):
        return StockDayResult((), expected, expected, ("schema_mismatch",))
    fields, rows = data.get("fields"), data.get("items")
    if (
        not isinstance(fields, list)
        or not all(isinstance(f, str) for f in fields)
        or len(set(fields)) != len(fields)
        or set(fields) != set(FIELDS)
        or not isinstance(rows, list)
    ):
        return StockDayResult((), expected, expected, ("schema_mismatch",))
    if len(rows) >= row_limit:
        issues.append("row_limit_reached")
    for row in rows:
        try:
            if not isinstance(row, list) or len(row) != len(fields):
                raise ValueError
            record = dict(zip(fields, row, strict=True))
            code = record["ts_code"]
            if code not in expected:
                raise ValueError
            if code in seen:
                issues.append("duplicate_row")
                continue
            seen.add(code)
            day = datetime.strptime(record["trade_date"], "%Y%m%d").date()
            if day != target_date:
                raise ValueError
            prices = {
                name + "_price": Decimal(str(record[name]))
                for name in ("open", "high", "low", "close")
            }
            bars.append(
                CanonicalBar(
                    stock_code=code,
                    trade_date=day,
                    **prices,
                    volume=Decimal(str(record["vol"])),
                    amount=Decimal(str(record["amount"])) * 1000,
                    price_mode="raw",
                    volume_unit="lot",
                    amount_unit="CNY",
                    provider=source,
                    projection_version="daily-raw-v1",
                    adjustment_anchor=day,
                )
            )
        except (ValueError, TypeError, InvalidOperation):
            issues.append("invalid_row")
    obtained = {b.stock_code for b in bars}
    return StockDayResult(
        tuple(bars), expected, tuple(sorted(set(expected) - obtained)), tuple(issues)
    )


def fetch_stock_day(transport, target_date, expected, *, source, row_limit=6000):
    data = transport.request("daily", {"trade_date": target_date.strftime("%Y%m%d")}, FIELDS)
    return normalize_daily(data, target_date, expected, source=source, row_limit=row_limit)


def merge_turnover_rates(day: StockDayResult, basics: DailyBasicResult):
    """Attach same-day turnover only when both normalized denominators agree."""
    if day.expected != basics.expected:
        raise ValueError("mismatched_expected_securities")
    issues = list(day.issues)
    if basics.missing:
        issues.append("daily_basic_missing")
    issues.extend(f"daily_basic_{issue}" for issue in basics.issues)
    return StockDayResult(
        tuple(
            replace(bar, turnover_rate=basics.turnover_by_code.get(bar.stock_code))
            for bar in day.bars
        ),
        day.expected,
        day.missing,
        tuple(sorted(set(issues))),
    )

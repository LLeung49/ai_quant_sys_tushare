"""Strict parsing for daily turnover-rate observations."""

from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal, InvalidOperation


FIELDS = ("ts_code", "trade_date", "turnover_rate")


@dataclass(frozen=True)
class DailyBasicResult:
    turnover_by_code: dict[str, Decimal | None]
    expected: tuple[str, ...]
    missing: tuple[str, ...]
    issues: tuple[str, ...]

    @property
    def complete(self):
        return bool(self.expected) and not self.missing and not self.issues


def normalize_daily_basic(data, target_date: date, expected, *, row_limit=6000):
    if type(target_date) is not date or type(row_limit) is not int or row_limit <= 0:
        raise ValueError("invalid_request")
    expected = tuple(sorted(set(expected)))
    if not isinstance(data, dict):
        return DailyBasicResult({}, expected, expected, ("schema_mismatch",))
    fields, rows = data.get("fields"), data.get("items")
    if (
        not isinstance(fields, list)
        or len(fields) != len(FIELDS)
        or set(fields) != set(FIELDS)
        or not isinstance(rows, list)
    ):
        return DailyBasicResult({}, expected, expected, ("schema_mismatch",))
    values, issues = {}, []
    if len(rows) >= row_limit:
        issues.append("row_limit_reached")
    for row in rows:
        try:
            if not isinstance(row, list) or len(row) != len(fields):
                raise ValueError
            record = dict(zip(fields, row, strict=True))
            code = record["ts_code"]
            if code not in expected or code in values:
                raise ValueError
            if datetime.strptime(record["trade_date"], "%Y%m%d").date() != target_date:
                raise ValueError
            value = record["turnover_rate"]
            rate = None if value is None else Decimal(str(value))
            if rate is not None and (not rate.is_finite() or rate < 0):
                raise ValueError
            values[code] = rate
        except (TypeError, ValueError, InvalidOperation):
            issues.append("invalid_row")
    missing = tuple(sorted(set(expected) - set(values)))
    return DailyBasicResult(values, expected, missing, tuple(sorted(set(issues))))

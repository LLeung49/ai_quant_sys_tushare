"""Point-in-time reference records; parsing never fills missing history."""

from dataclasses import dataclass
from datetime import date, datetime
import re


def _day(value):
    if not isinstance(value, str) or not re.fullmatch(r"\d{8}", value):
        raise ValueError("invalid_reference_date")
    return datetime.strptime(value, "%Y%m%d").date()


def _records(data, fields):
    if (
        not isinstance(data, dict)
        or not isinstance(data.get("fields"), list)
        or len(data["fields"]) != len(set(data["fields"]))
        or not set(fields) <= set(data["fields"])
        or not isinstance(data.get("items"), list)
    ):
        raise ValueError("reference_schema_mismatch")
    for row in data["items"]:
        if not isinstance(row, list) or len(row) != len(data["fields"]):
            raise ValueError("reference_schema_mismatch")
        yield dict(zip(data["fields"], row, strict=True))


@dataclass(frozen=True)
class TradingSession:
    exchange: str
    trade_date: date
    is_open: bool
    previous_open: date | None


def normalize_calendar(data):
    result = []
    for row in _records(data, ("exchange", "cal_date", "is_open")):
        if row["is_open"] not in (0, 1, "0", "1") or not row["exchange"]:
            raise ValueError("invalid_calendar_row")
        result.append(
            TradingSession(
                row["exchange"],
                _day(row["cal_date"]),
                bool(int(row["is_open"])),
                _day(row["pretrade_date"]) if row.get("pretrade_date") else None,
            )
        )
    if len({(r.exchange, r.trade_date) for r in result}) != len(result):
        raise ValueError("duplicate_calendar_day")
    return tuple(result)


@dataclass(frozen=True)
class Security:
    code: str
    name: str
    kind: str
    listed_on: date | None
    delisted_on: date | None
    observed_at: datetime

    def active_on(self, day: date):
        return (self.listed_on is None or self.listed_on <= day) and (
            self.delisted_on is None or day <= self.delisted_on
        )


def normalize_securities(data, *, kind, observed_at):
    if kind not in ("stock", "fund") or observed_at.tzinfo is None:
        raise ValueError("invalid_reference_request")
    result = []
    for row in _records(data, ("ts_code", "name", "list_date", "delist_date")):
        if not isinstance(row["ts_code"], str) or not re.fullmatch(
            r"\d{6}\.(SH|SZ|BJ)", row["ts_code"]
        ):
            raise ValueError("invalid_security_code")
        listed = _day(row["list_date"]) if row["list_date"] else None
        delisted = _day(row["delist_date"]) if row["delist_date"] else None
        if listed and delisted and listed > delisted:
            raise ValueError("invalid_listing_interval")
        result.append(Security(row["ts_code"], row["name"], kind, listed, delisted, observed_at))
    if len({r.code for r in result}) != len(result):
        raise ValueError("duplicate_security")
    return tuple(result)


def expected_on(securities, day, *, observed_at):
    """Only snapshots observed by the cutoff can define a historical denominator."""
    if observed_at.tzinfo is None:
        raise ValueError("naive_availability_cutoff")
    return tuple(
        sorted(s.code for s in securities if s.observed_at <= observed_at and s.active_on(day))
    )


@dataclass(frozen=True)
class Membership:
    index_code: str
    security_code: str
    valid_from: date
    valid_to: date | None
    available_at: datetime

    def visible_on(self, day, cutoff):
        return (
            self.available_at <= cutoff
            and self.valid_from <= day
            and (self.valid_to is None or day <= self.valid_to)
        )


def normalize_memberships(data, *, available_at):
    if available_at.tzinfo is None:
        raise ValueError("naive_availability_cutoff")
    result = []
    for row in _records(data, ("index_code", "ts_code", "in_date", "out_date")):
        start = _day(row["in_date"])
        end = _day(row["out_date"]) if row["out_date"] else None
        if end and end < start:
            raise ValueError("invalid_membership_interval")
        result.append(Membership(row["index_code"], row["ts_code"], start, end, available_at))
    if len({(r.index_code, r.security_code, r.valid_from) for r in result}) != len(result):
        raise ValueError("duplicate_membership")
    return tuple(result)


def normalize_sw_memberships(data, *, level, available_at):
    """Map index_member_all level codes into the canonical interval record."""
    if level not in (1, 2, 3):
        raise ValueError("invalid_industry_level")
    field = f"l{level}_code"
    rows = list(_records(data, (field, "ts_code", "in_date", "out_date")))
    mapped = {
        "fields": ["index_code", "ts_code", "in_date", "out_date"],
        "items": [[row[field], row["ts_code"], row["in_date"], row["out_date"]] for row in rows],
    }
    return normalize_memberships(mapped, available_at=available_at)

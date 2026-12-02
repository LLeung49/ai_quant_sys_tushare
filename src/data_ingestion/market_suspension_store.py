"""Sparse, date-specific evidence for confirmed full-day suspensions."""

from dataclasses import dataclass
from datetime import date, datetime, timezone
import re

from . import db_config


@dataclass(frozen=True)
class ConfirmedSuspension:
    stock_code: str
    trade_date: date
    source: str
    observed_at: datetime


@dataclass(frozen=True)
class SuspensionWriteResult:
    confirmed_days: tuple[date, ...]
    unresolved_days: tuple[date, ...]
    conflict_days: tuple[date, ...]
    inserted_count: int
    updated_count: int
    unchanged_count: int
    reason: str | None


_TABLES = ("trade_stock_daily_raw", "trade_stock_daily_qfq", "trade_stock_daily_bfq")


def _assert_schema(cursor):
    expected = db_config._connection_options()["database"]
    cursor.execute("SELECT DATABASE()")
    row = cursor.fetchone()
    if not row or row[0] != expected:
        raise RuntimeError("suspension_store_failed")


@dataclass(frozen=True)
class _SuspensionObservation:
    confirmed: frozenset[date]
    reversed_days: frozenset[date]
    observed_at: datetime


def _observe_suspensions(transport, *, code, days):
    from .market_universe import _reference_rows

    requested = frozenset(days)
    if not requested:
        return _SuspensionObservation(
            frozenset(), frozenset(), datetime.now(timezone.utc)
        )
    first, last = min(requested), max(requested)
    params = {"ts_code": code}
    if first == last:
        params["trade_date"] = first.strftime("%Y%m%d")
    else:
        params.update(
            start_date=first.strftime("%Y%m%d"), end_date=last.strftime("%Y%m%d")
        )
    rows = _reference_rows(
        transport,
        "suspend_d",
        params,
        ("ts_code", "trade_date", "suspend_timing", "suspend_type"),
    )
    observed = datetime.now(timezone.utc)
    if len(rows) >= 5000:
        raise ValueError("suspension_response_incomplete")
    confirmed, reversed_days, seen = set(), set(), set()
    for row in rows:
        value, timing = row["trade_date"], row["suspend_timing"]
        if (
            row["ts_code"] != code
            or not isinstance(value, str)
            or not re.fullmatch(r"\d{8}", value)
            or row["suspend_type"] not in ("S", "R")
            or (timing is not None and not isinstance(timing, str))
        ):
            raise ValueError("suspension_response_invalid")
        day = date.fromisoformat(value)
        if not first <= day <= last or day in seen:
            raise ValueError("suspension_response_ambiguous")
        seen.add(day)
        if day not in requested:
            continue
        if row["suspend_type"] == "S" and timing in (None, ""):
            confirmed.add(day)
        else:
            reversed_days.add(day)
    return _SuspensionObservation(
        frozenset(confirmed), frozenset(reversed_days), observed
    )


def _apply_reversals(code, days, observed_at):
    if not days:
        return
    observed = observed_at.astimezone(timezone.utc).replace(tzinfo=None)
    conn = None
    try:
        conn = db_config.get_connection()
        cursor = conn.cursor()
        _assert_schema(cursor)
        for day in sorted(set(days)):
            cursor.execute(
                "SELECT evidence_status,last_observed_at FROM trade_security_daily_suspension WHERE stock_code=%s AND trade_date=%s FOR UPDATE",
                (code, day),
            )
            existing = cursor.fetchone()
            if existing is None or observed < existing[1]:
                continue
            if observed == existing[1]:
                if existing[0] != "revoked":
                    raise ValueError("suspension_evidence_conflict")
                continue
            cursor.execute(
                "UPDATE trade_security_daily_suspension SET evidence_status='revoked',last_observed_at=%s,resolution_reason='confirmed_not_full_day' WHERE stock_code=%s AND trade_date=%s",
                (observed, code, day),
            )
        conn.commit()
    except ValueError:
        if conn is not None:
            conn.rollback()
        raise
    except Exception:
        if conn is not None:
            conn.rollback()
        raise RuntimeError("suspension_store_failed") from None
    finally:
        if conn is not None:
            conn.close()


def _validate(fact, target):
    if not isinstance(fact.stock_code, str) or not re.fullmatch(
        r"\d{6}\.(SH|SZ|BJ)", fact.stock_code
    ):
        raise ValueError("invalid_stock_code")
    if fact.source != "ts_suspend_d_v1":
        raise ValueError("invalid_suspension_source")
    if not isinstance(fact.trade_date, date) or not isinstance(target, date):
        raise ValueError("invalid_suspension_date")
    observed = fact.observed_at
    if (
        not isinstance(observed, datetime)
        or observed.tzinfo is None
        or observed.utcoffset() is None
        or observed > datetime.now(timezone.utc)
    ):
        raise ValueError("invalid_observation_time")


def _inventory(cursor, code):
    starts = []
    for table in _TABLES:
        cursor.execute(
            f"SELECT trade_date FROM {table} WHERE stock_code=%s ORDER BY trade_date ASC LIMIT 1 FOR UPDATE",
            (code,),
        )
        row = cursor.fetchone()
        starts.append(row[0] if row else None)
    if any(day is None for day in starts):
        return None, "history_baseline_unavailable"
    if len(set(starts)) != 1:
        return None, "history_start_mismatch"
    return starts[0], None


def _has_price(cursor, code, day):
    from .market_row_validation import validate_market_row

    for table in _TABLES:
        cursor.execute(
            f"SELECT open_price,high_price,low_price,close_price,volume,amount FROM {table} WHERE stock_code=%s AND trade_date=%s LIMIT 1",
            (code, day),
        )
        row = cursor.fetchone()
        if row:
            values = dict(
                zip(
                    (
                        "open_price",
                        "high_price",
                        "low_price",
                        "close_price",
                        "volume",
                        "amount",
                    ),
                    row,
                )
            )
            values.update(stock_code=code, trade_date=day, data_source="tushare")
            if validate_market_row(
                values, allow_negative_price=table.endswith("qfq")
            ).is_valid:
                return True
    return False


def persist_confirmed_suspensions(facts, *, target_date):
    if not facts:
        return SuspensionWriteResult((), (), (), 0, 0, 0, None)
    for fact in facts:
        _validate(fact, target_date)
    grouped = {}
    for fact in facts:
        grouped.setdefault(fact.stock_code, []).append(fact)
    confirmed, unresolved, conflicts, reasons = set(), set(), set(), set()
    inserted = updated = unchanged = 0
    for code, items in sorted(grouped.items()):
        conn = None
        local_confirmed, local_unresolved, local_conflicts, local_reasons = (
            set(),
            set(),
            set(),
            set(),
        )
        local_inserted = local_updated = local_unchanged = 0
        try:
            conn = db_config.get_connection()
            cursor = conn.cursor()
            _assert_schema(cursor)
            start, reason = _inventory(cursor, code)
            if reason:
                local_unresolved.update(item.trade_date for item in items)
                local_reasons.add(reason)
            else:
                for fact in sorted(
                    items, key=lambda item: (item.trade_date, item.observed_at)
                ):
                    day = fact.trade_date
                    if not start <= day <= target_date:
                        local_unresolved.add(day)
                        local_reasons.add("suspension_date_out_of_range")
                        continue
                    cursor.execute(
                        "SELECT evidence_status,last_observed_at,evidence_source FROM trade_security_daily_suspension WHERE stock_code=%s AND trade_date=%s FOR UPDATE",
                        (code, day),
                    )
                    existing = cursor.fetchone()
                    observed = fact.observed_at.astimezone(timezone.utc).replace(
                        tzinfo=None
                    )
                    price = _has_price(cursor, code, day)
                    if price:
                        local_conflicts.add(day)
                        if existing and existing[0] == "confirmed":
                            cursor.execute(
                                "UPDATE trade_security_daily_suspension SET evidence_status='conflict',last_observed_at=%s,resolution_reason='price_evidence_conflict' WHERE stock_code=%s AND trade_date=%s",
                                (max(observed, existing[1]), code, day),
                            )
                            local_updated += 1
                        continue
                    if existing is None:
                        cursor.execute(
                            "INSERT INTO trade_security_daily_suspension (stock_code,trade_date,evidence_status,evidence_source,first_confirmed_at,last_observed_at,resolution_reason) VALUES (%s,%s,'confirmed',%s,%s,%s,NULL)",
                            (code, day, fact.source, observed, observed),
                        )
                        local_inserted += 1
                    elif observed < existing[1] or (
                        observed == existing[1] and existing[0] != "confirmed"
                    ):
                        local_unresolved.add(day)
                        local_reasons.add("suspension_evidence_conflict")
                        continue
                    elif observed == existing[1] and existing[2] == fact.source:
                        local_unchanged += 1
                    else:
                        cursor.execute(
                            "UPDATE trade_security_daily_suspension SET evidence_status='confirmed',evidence_source=%s,last_observed_at=%s,resolution_reason=NULL WHERE stock_code=%s AND trade_date=%s",
                            (fact.source, observed, code, day),
                        )
                        local_updated += 1
                    local_confirmed.add(day)
            conn.commit()
        except Exception:
            if conn is not None:
                conn.rollback()
            local_confirmed.clear()
            local_conflicts.clear()
            local_unresolved.update(item.trade_date for item in items)
            local_reasons.add("suspension_store_failed")
            local_inserted = local_updated = local_unchanged = 0
        finally:
            if conn is not None:
                conn.close()
        confirmed.update(local_confirmed)
        unresolved.update(local_unresolved)
        conflicts.update(local_conflicts)
        reasons.update(local_reasons)
        inserted += local_inserted
        updated += local_updated
        unchanged += local_unchanged
    reason = (
        next(iter(reasons))
        if len(reasons) == 1
        else "suspension_partial"
        if reasons
        else None
    )
    return SuspensionWriteResult(
        tuple(sorted(confirmed)),
        tuple(sorted(unresolved)),
        tuple(sorted(conflicts)),
        inserted,
        updated,
        unchanged,
        reason,
    )


def read_confirmed_suspension_dates(codes, start_date, end_date):
    if start_date > end_date:
        raise ValueError("invalid_date_range")
    if not codes:
        return {}
    result = {code: set() for code in codes}
    try:
        conn = db_config.get_connection()
        try:
            cursor = conn.cursor()
            _assert_schema(cursor)
            ordered = sorted(result)
            for offset in range(0, len(ordered), 100):
                group = ordered[offset : offset + 100]
                placeholders = ",".join(["%s"] * len(group))
                cursor.execute(
                    f"SELECT stock_code,trade_date FROM trade_security_daily_suspension WHERE evidence_status='confirmed' AND stock_code IN ({placeholders}) AND trade_date BETWEEN %s AND %s",
                    (*group, start_date, end_date),
                )
                rows = cursor.fetchall()
                if not rows:
                    continue
                group = tuple(sorted({code for code, _ in rows}))
                placeholders = ",".join(["%s"] * len(group))
                starts = {code: [] for code in group}
                prices = set()
                for table in _TABLES:
                    cursor.execute(
                        f"SELECT stock_code,MIN(trade_date) FROM {table} WHERE stock_code IN ({placeholders}) GROUP BY stock_code",
                        tuple(group),
                    )
                    found = dict(cursor.fetchall())
                    for code in group:
                        value = found.get(code)
                        starts[code].append(
                            date.fromisoformat(value)
                            if isinstance(value, str)
                            else value
                        )
                    price_rows = []
                    for key_offset in range(0, len(rows), 100):
                        keys = rows[key_offset : key_offset + 100]
                        key_placeholders = ",".join(["(%s,%s)"] * len(keys))
                        cursor.execute(
                            f"SELECT stock_code,trade_date,open_price,high_price,low_price,close_price,volume,amount FROM {table} WHERE (stock_code,trade_date) IN ({key_placeholders})",
                            tuple(value for key in keys for value in key),
                        )
                        price_rows.extend(cursor.fetchall())
                    from .market_row_validation import validate_market_row

                    for row in price_rows:
                        code, day, *values = row
                        bar = dict(
                            zip(
                                (
                                    "open_price",
                                    "high_price",
                                    "low_price",
                                    "close_price",
                                    "volume",
                                    "amount",
                                ),
                                values,
                            )
                        )
                        bar.update(
                            stock_code=code, trade_date=day, data_source="tushare"
                        )
                        if validate_market_row(
                            bar, allow_negative_price=table.endswith("qfq")
                        ).is_valid:
                            prices.add((code, day))
                for code, day in rows:
                    inventory = starts[code]
                    if (
                        all(inventory)
                        and len(set(inventory)) == 1
                        and day >= inventory[0]
                        and (code, day) not in prices
                    ):
                        result[code].add(day)
        finally:
            conn.close()
    except Exception:
        raise RuntimeError("suspension_store_failed") from None
    return {code: frozenset(days) for code, days in result.items()}

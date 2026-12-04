"""Read-only evidence checks for existing ETF front-adjustment anchors."""

from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation
import hashlib
import json

from .market_daily_batch import _factor_day
from .price_projection_store import _daily_metadata

ROW_FIELDS = """q.stock_code,q.trade_date,q.adjustment_asof,q.rebuild_source,
q.rebuild_validation_status,q.rebuild_fingerprint,q.rebuild_fetched_at,
q.rebuild_batch_id,q.turnover_rate,q.open_price q_open,q.high_price q_high,
q.low_price q_low,q.close_price q_close,q.volume q_volume,q.amount q_amount,
r.rebuild_source raw_source,r.rebuild_validation_status raw_status,
r.rebuild_fingerprint raw_fingerprint,r.rebuild_fetched_at raw_fetched_at,
r.open_price raw_open,r.high_price raw_high,r.low_price raw_low,
r.close_price raw_close,r.volume raw_volume,r.amount raw_amount"""
ROW_JOIN = " FROM trade_stock_daily_qfq q LEFT JOIN trade_stock_daily_raw r ON r.stock_code=q.stock_code AND r.trade_date=q.trade_date "


def assess_rows(rows, factors):
    """Check anchor-factor equality and internal raw/qfq consistency.

    This does not prove historic upstream factor revisions did not occur.
    """
    if not rows or len({r["trade_date"] for r in rows}) != len(rows):
        return False, "rows_invalid", None
    anchors = {r.get("adjustment_asof") for r in rows}
    if any(not isinstance(anchor, date) for anchor in anchors):
        return False, "anchor_missing", None
    if not anchors.issubset(factors):
        return False, "anchor_factor_missing", None
    try:
        values = [Decimal(str(factors[anchor])) for anchor in anchors]
        if any(not v.is_finite() or v <= 0 for v in values):
            return False, "anchor_factor_invalid", None
        if any(v != values[0] for v in values):
            return False, "anchor_factors_differ", None
        for row in rows:
            if (
                row.get("rebuild_source") != "ts_fund_ratio_v1"
                or row.get("rebuild_validation_status") != "valid"
            ):
                return False, "source_or_quality_invalid", None
            if (
                row.get("raw_source") != "ts_fund_ratio_v1"
                or row.get("raw_status") != "valid"
            ):
                return False, "source_or_quality_invalid", None
            if row.get("raw_volume") != row.get("q_volume") or row.get(
                "raw_amount"
            ) != row.get("q_amount"):
                return False, "volume_amount_mismatch", None
            raw = [
                Decimal(str(row["raw_" + key]))
                for key in ("open", "high", "low", "close")
            ]
            qfq = [
                Decimal(str(row["q_" + key]))
                for key in ("open", "high", "low", "close")
            ]
            if any(not v.is_finite() or v <= 0 for v in raw + qfq):
                return False, "price_inconsistent", None
            ratio = qfq[3] / raw[3]
            if any(
                abs(q - r * ratio) > Decimal("0.000002") * max(Decimal(1), ratio)
                for r, q in zip(raw, qfq)
            ):
                return False, "price_inconsistent", None
    except (InvalidOperation, TypeError, KeyError, ZeroDivisionError):
        return False, "price_inconsistent", None
    return True, "eligible", max(anchors)


def fetch_anchor_factors(transport, anchor_dates):
    """Use the existing bounded, checked daily pagination once per anchor day."""
    return {
        day: {
            code: row["adj_factor"] for code, row in _factor_day(transport, day).items()
        }
        for day in sorted(set(anchor_dates))
    }


def snapshot_digest(rows):
    """Fingerprint every observed field so a later locked read detects drift."""
    payload = json.dumps(rows, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(payload.encode()).hexdigest()


def align_locked(
    cursor, code, expected_digest, factors, target_anchor, *, chunk_size=200
):
    """Validate under locks and update qfq metadata; caller owns commit/rollback."""
    cursor.execute(
        "SELECT "
        + ROW_FIELDS
        + ROW_JOIN
        + "WHERE q.stock_code=%s ORDER BY q.trade_date FOR UPDATE",
        (code,),
    )
    rows = list(cursor.fetchall())
    if snapshot_digest(rows) != expected_digest:
        raise ValueError("inventory_drift")
    eligible, reason, anchor = assess_rows(rows, factors)
    if not eligible or anchor != target_anchor:
        raise ValueError("alignment_rejected:" + reason)
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    if not 1 <= chunk_size <= 200:
        raise ValueError("chunk_size_invalid")
    updates = []
    expected_after = [dict(row) for row in rows]
    for row in rows:
        if row["adjustment_asof"] == anchor:
            continue
        value = {
            "stock_code": code,
            "trade_date": row["trade_date"],
            "data_source": "tushare",
            "turnover_rate": row["turnover_rate"],
            "volume": row["q_volume"],
            "amount": row["q_amount"],
            "rebuild_source": row["rebuild_source"],
        }
        value.update(
            {
                key + "_price": row["q_" + key]
                for key in ("open", "high", "low", "close")
            }
        )
        batch_id, _, fetched_at, fingerprint = _daily_metadata(value, anchor, now)
        updates.append((row["trade_date"], fingerprint, batch_id, fetched_at))
    updated_by_day = {
        day: (fingerprint, batch_id, fetched_at)
        for day, fingerprint, batch_id, fetched_at in updates
    }
    for row in expected_after:
        if row["trade_date"] in updated_by_day:
            fingerprint, batch_id, fetched_at = updated_by_day[row["trade_date"]]
            row.update(
                adjustment_asof=anchor,
                rebuild_fingerprint=fingerprint,
                rebuild_batch_id=batch_id,
                rebuild_fetched_at=fetched_at,
            )
    for offset in range(0, len(updates), chunk_size):
        chunk = updates[offset : offset + chunk_size]
        cases = " ".join(["WHEN %s THEN %s"] * len(chunk))
        placeholders = ",".join(["%s"] * len(chunk))
        params = [anchor, chunk[0][2], chunk[0][3]]
        for day, fingerprint, _, _ in chunk:
            params.extend((day, fingerprint))
        params.append(code)
        params.extend(day for day, _, _, _ in chunk)
        cursor.execute(
            "UPDATE trade_stock_daily_qfq SET adjustment_asof=%s,rebuild_batch_id=%s,rebuild_fetched_at=%s,rebuild_fingerprint=CASE trade_date "
            + cases
            + " END WHERE stock_code=%s AND trade_date IN ("
            + placeholders
            + ")",
            tuple(params),
        )
        if cursor.rowcount != len(chunk):
            raise RuntimeError("alignment_update_mismatch")
    cursor.execute(
        "SELECT "
        + ROW_FIELDS
        + ROW_JOIN
        + "WHERE q.stock_code=%s ORDER BY q.trade_date FOR UPDATE",
        (code,),
    )
    if list(cursor.fetchall()) != expected_after:
        raise RuntimeError("alignment_readback_mismatch")
    return len(updates)

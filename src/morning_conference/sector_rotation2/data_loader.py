"""Read C06 sector facts without mixing source stages."""

import pandas as pd

from data_ingestion.db_config import _connection_options, execute_query


def _require_source_database(source_stage: str) -> None:
    expected = (
        "ai_quant_sys_tushare_akshare_baseline"
        if source_stage == "akshare_baseline"
        else "ai_quant_sys_tushare"
    )
    if _connection_options()["database"] != expected:
        raise ValueError(source_stage + "_schema_required")


def load_sector_panel(
    level: int, end_date: str, source_stage: str, min_history_days: int = 60
):
    _require_source_database(source_stage)
    source = (
        "akshare_legacy_equal_weight_v1"
        if source_stage == "akshare_baseline"
        else "tushare_sw_daily_v1"
    )
    rows = execute_query(
        "SELECT sector_name,trade_date,close_idx AS close,total_amount AS amount,stock_count,kline_stock_count,rise_count,fall_count,flat_count,coverage_status,data_source,source_observed_at FROM trade_sector_daily WHERE sector_level=%s AND trade_date<=%s AND data_source=%s ORDER BY sector_name,trade_date",
        (level, end_date, source),
    )
    frame = pd.DataFrame(rows)
    if frame.empty:
        return {}
    frame["trade_date"] = pd.to_datetime(frame.trade_date)
    result = {}
    for name, group in frame.groupby("sector_name"):
        ordered = group.sort_values("trade_date").set_index("trade_date")
        if (
            len(ordered) >= min_history_days
            and ordered.index.is_unique
            and ordered.index[-1].date() == pd.Timestamp(end_date).date()
        ):
            result[str(name)] = ordered
    return result


def load_rotation_history(
    *,
    level: int,
    end_date: str,
    model_version: str,
    source_stage: str,
) -> pd.DataFrame:
    """Load at most 20 prior succeeded snapshots per sector for state transitions."""
    _require_source_database(source_stage)
    rows = execute_query(
        "SELECT s.sector_name,s.as_of_date,s.phase_raw,s.phase_confirmed,s.phase_age,"
        "s.composite_rank,s.lifecycle_state,s.lifecycle_age "
        "FROM sector_rotation_sector_daily_snapshot s "
        "JOIN sector_rotation_run_log r ON r.run_id=s.run_id "
        "WHERE r.status=%s AND s.as_of_date<%s AND s.sector_level=%s "
        "AND s.model_version=%s AND s.source_stage=%s "
        "ORDER BY s.sector_name,s.as_of_date",
        ("succeeded", end_date, level, model_version, source_stage),
    )
    history = pd.DataFrame(rows)
    if history.empty:
        return history
    history["as_of_date"] = pd.to_datetime(history["as_of_date"]).dt.date
    return history.groupby("sector_name", sort=False, group_keys=False).tail(20)


def _short_term_sessions(target):
    from datetime import timedelta
    from data_ingestion.market_update import _sessions

    sessions = tuple(_sessions("tushare", target, target - timedelta(days=180)))
    if len(sessions) < 70 or sessions[-1] != target:
        raise ValueError("short_term_calendar_unavailable")
    return sessions[-70:]


def load_short_term_inputs(target, level, source_stage):
    """Read bounded, same-source facts needed for a 70-session calculation."""
    from data_ingestion.stock_listing_source import (
        _count_attempts,
        fetch_stock_listing_intervals,
    )

    _require_source_database(source_stage)
    if source_stage == "akshare_baseline":
        # Baseline comparison is the fixed offline fixture; do not fetch legacy history.
        return {
            "sessions": (),
            "sectors": (),
            "children": (),
            "sector_rows": (),
            "members": (),
            "prices": (),
            "listings": {},
            "invalid_codes": (),
            "request_count": 0,
            "retry_count": 0,
        }
    with _count_attempts() as calendar_counts:
        calendar_counts[1] += 1
        sessions = _short_term_sessions(target)
    calendar_requests = calendar_counts[0]
    calendar_retries = max(0, calendar_counts[0] - calendar_counts[1])
    sectors = execute_query(
        "SELECT industry_code,industry_name,industry_level,parent_code,is_published,source_observed_at FROM trade_sw_industry WHERE classification_version=%s AND industry_level=%s AND is_published=1 ORDER BY industry_code",
        ("SW2021", level),
    )
    children = (
        execute_query(
            "SELECT industry_code,parent_code FROM trade_sw_industry WHERE classification_version=%s AND industry_level=2 ORDER BY industry_code",
            ("SW2021",),
        )
        if level == 1
        else []
    )
    sector_rows = execute_query(
        "SELECT sector_code,sector_name,trade_date,close_idx,total_amount,rise_count,fall_count,flat_count,limit_up,limit_down,coverage_status,source_observed_at,data_source FROM trade_sector_daily WHERE sector_level=%s AND trade_date BETWEEN %s AND %s AND data_source=%s ORDER BY sector_code,trade_date",
        (level, sessions[0], target, "tushare_sw_daily_v1"),
    )
    members = execute_query(
        "SELECT h.stock_code,h.l1_code,h.l2_code,h.in_date,h.out_date,h.source_observed_at FROM trade_sw_member_history h JOIN (SELECT l2_code,MAX(source_observed_at) AS latest FROM trade_sw_member_history WHERE classification_version='SW2021' GROUP BY l2_code) obs ON h.l2_code=obs.l2_code AND h.source_observed_at=obs.latest WHERE h.classification_version=%s AND h.in_date<=%s AND (h.out_date IS NULL OR h.out_date>%s) ORDER BY h.l2_code,h.stock_code,h.in_date",
        ("SW2021", target, sessions[0]),
    )
    import re

    codes = tuple(
        sorted(
            {
                row["stock_code"]
                for row in members
                if re.fullmatch(r"[0-9]{6}\.(?:SH|SZ|BJ)", row["stock_code"])
            }
        )
    )
    invalid = sorted({row["stock_code"] for row in members} - set(codes))
    listings = (
        fetch_stock_listing_intervals(codes, allow_incomplete=True) if codes else {}
    )
    unresolved = getattr(listings, "unresolved_codes", ())
    if codes and len(unresolved) / len(codes) > 0.005:
        raise ValueError("listing_reference_excessive_unknown")
    prices = []
    for offset in range(0, len(codes), 500):
        batch = codes[offset : offset + 500]
        placeholders = ",".join(["%s"] * len(batch))
        prices.extend(
            execute_query(
                f"SELECT stock_code,trade_date,open_price,high_price,low_price,close_price,volume,amount,rebuild_source,rebuild_fingerprint,rebuild_validation_status FROM trade_stock_daily_qfq WHERE trade_date BETWEEN %s AND %s AND stock_code IN ({placeholders}) ORDER BY stock_code,trade_date",
                (sessions[0], target, *batch),
            )
        )
    return {
        "sessions": sessions,
        "sectors": sectors,
        "children": children,
        "sector_rows": sector_rows,
        "members": members,
        "prices": prices,
        "listings": listings,
        "invalid_codes": invalid,
        "unresolved_listing_codes": unresolved,
        "request_count": calendar_requests + getattr(listings, "request_count", 0),
        "retry_count": calendar_retries + getattr(listings, "retry_count", 0),
    }

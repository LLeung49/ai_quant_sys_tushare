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

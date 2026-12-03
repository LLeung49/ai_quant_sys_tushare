"""Transactional short-term snapshots and input fingerprints."""

import hashlib
import json
from uuid import uuid4

import pandas as pd
from data_ingestion.db_config import get_connection
from .data_loader import _require_source_database


def input_fingerprint(records):
    """Fingerprint the actual input facts, with stable row ordering."""
    rows = sorted(
        json.dumps(
            row, ensure_ascii=False, sort_keys=True, default=str, separators=(",", ":")
        )
        for row in records
    )
    return hashlib.sha256(
        json.dumps(rows, ensure_ascii=False, separators=(",", ":")).encode()
    ).hexdigest()


FIELDS = (
    "coverage_ratio",
    "ret_1",
    "ret_2",
    "ret_3",
    "rs_1",
    "rs_2",
    "rs_5",
    "rs5_accel_1d",
    "ma5_slope",
    "rvol_1_20",
    "rvol_1_60",
    "amount_share_today",
    "share_impulse_1d",
    "breadth_up",
    "breadth_above_ma5",
    "breadth_new_high_5",
    "breadth_strong_1d",
    "breadth_weak_1d",
    "breadth_rvol_1d",
    "limit_up_ratio",
    "limit_down_ratio",
    "intraday_range",
    "ret_dispersion",
    "streak_pos_ret",
    "streak_high_breadth",
    "streak_top_limit_up",
    "score_eligible",
    "pulse_score",
    "volume_spike_score",
    "breadth_spike_score",
    "limit_score",
    "momentum_shift_score",
    "short_term_composite",
    "short_term_composite_rank",
    "short_term_labels",
    "short_term_intensity",
    "eligible_member_count",
    "valid_member_count",
)


def model_config_hash(config):
    return hashlib.sha256(
        json.dumps(config, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def persist_snapshot(command, frame, fingerprint, recheck, *, skipped_count=None):
    """Write snapshot and succeeded state atomically after checking frozen inputs."""
    from .short_term_rotation import MODEL_CONFIG

    _require_source_database(command.source_stage)
    if frame.empty:
        raise ValueError("short_term_empty_snapshot")
    run_id = str(uuid4())
    connection = get_connection()
    try:
        with connection.cursor() as cursor:
            cursor.execute(
                "INSERT INTO sector_rotation_run_log (run_id,as_of_date,sector_level,model_version,source_stage,config_hash,input_fingerprint,source_max_trade_date,status,started_at) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,'running',NOW())",
                (
                    run_id,
                    command.as_of_date,
                    command.sector_level,
                    command.model_version,
                    command.source_stage,
                    model_config_hash(MODEL_CONFIG),
                    fingerprint,
                    command.as_of_date,
                ),
            )
        connection.commit()
        if recheck() != fingerprint:
            raise ValueError("short_term_input_changed")
        columns = (
            "as_of_date",
            "sector_level",
            "sector_name",
            "model_version",
            "source_stage",
            "run_id",
            "data_source",
            "source_observed_at",
            "coverage_status",
            "coverage_notes",
            "membership_asof_mode",
            *FIELDS,
        )
        rows = []
        for _, row in frame.iterrows():
            values = (
                command.as_of_date,
                command.sector_level,
                row["sector_name"],
                command.model_version,
                command.source_stage,
                run_id,
                row["data_source"],
                row.get("source_observed_at"),
                row["coverage_status"],
                json.dumps(row.get("coverage_notes") or [], ensure_ascii=False),
                "pit_listed_intersection",
                *(row.get(field) for field in FIELDS),
            )
            rows.append(tuple(None if pd.isna(value) else value for value in values))
        with connection.cursor() as cursor:
            cursor.execute(
                "DELETE FROM sector_rotation_short_term_daily_snapshot WHERE as_of_date=%s AND sector_level=%s AND model_version=%s AND source_stage=%s",
                (
                    command.as_of_date,
                    command.sector_level,
                    command.model_version,
                    command.source_stage,
                ),
            )
            cursor.executemany(
                f"INSERT INTO sector_rotation_short_term_daily_snapshot ({','.join(columns)}) VALUES ({','.join(['%s'] * len(columns))})",
                rows,
            )
            cursor.execute(
                "UPDATE sector_rotation_run_log SET status='succeeded',eligible_sector_count=%s,skipped_sector_count=%s,finished_at=NOW() WHERE run_id=%s",
                (
                    int(frame.score_eligible.sum()),
                    int((~frame.score_eligible).sum())
                    if skipped_count is None
                    else skipped_count,
                    run_id,
                ),
            )
        connection.commit()
        return run_id
    except Exception:
        connection.rollback()
        try:
            with connection.cursor() as cursor:
                cursor.execute(
                    "UPDATE sector_rotation_run_log SET status='failed',error_summary=%s,finished_at=NOW() WHERE run_id=%s",
                    ("short_term_write_failed", run_id),
                )
            connection.commit()
        except Exception:
            connection.rollback()
        raise
    finally:
        connection.close()


def fingerprint_inputs(inputs):
    """Hash the data actually read, excluding the time a listing was re-observed."""
    records = []
    for name in (
        "sessions",
        "sectors",
        "children",
        "sector_rows",
        "members",
        "prices",
        "invalid_codes",
        "unresolved_listing_codes",
    ):
        records.extend({"type": name, "value": value} for value in inputs.get(name, ()))
    for code, interval in inputs["listings"].items():
        records.append(
            {
                "type": "listing",
                "code": code,
                "list_date": interval.list_date,
                "delist_date": interval.delist_date,
            }
        )
    return input_fingerprint(records)

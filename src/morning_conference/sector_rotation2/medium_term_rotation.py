"""Fixed v1 medium-term sector scoring, phases and lifecycle."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import date
from hashlib import sha256
import json
from typing import Literal, Mapping
from uuid import uuid4

import numpy as np
import pandas as pd

from data_ingestion.db_config import get_connection


@dataclass(frozen=True)
class MediumTermRotationQuery:
    as_of_date: date
    sector_level: Literal[1, 2]
    source_stage: Literal["akshare_baseline", "tushare"]
    model_version: str = "v1"

    def __post_init__(self):
        if self.sector_level not in (1, 2):
            raise ValueError("sector_level_invalid")
        if self.source_stage not in ("akshare_baseline", "tushare"):
            raise ValueError("source_stage_invalid")
        if not isinstance(self.as_of_date, date) or not self.model_version:
            raise ValueError("medium_term_query_invalid")


@dataclass(frozen=True)
class ModelConfig:
    model_version: str = "v1"
    min_cross_section: int = 20
    min_coverage_ratio: float = 0.80
    phase_enter_threshold: float = 0.25
    phase_hold_threshold: float = 0.10
    score_minimum_weight: float = 0.60
    score_weights: Mapping[str, float] = field(
        default_factory=lambda: {
            "trend_level_score": 0.45,
            "velocity_score": 0.25,
            "acceleration_score": 0.15,
            "participation_score": 0.15,
        }
    )


DEFAULT_CONFIG = ModelConfig()

SNAPSHOT_FIELDS = (
    "rs_5",
    "rs_20",
    "rs_60",
    "distance_ma20",
    "distance_ma60",
    "ma20_slope",
    "rs20_accel",
    "ma20_accel",
    "macd_hist_delta",
    "rvol_5_20",
    "share_impulse",
    "breadth_up",
    "breadth_above_ma20",
    "breadth_new_high_20",
    "breadth_rvol",
    "score_eligible",
    "trend_level_score",
    "velocity_score",
    "acceleration_score",
    "volume_score",
    "participation_score",
    "base_score",
    "composite_score",
    "composite_rank",
    "phase_raw",
    "phase_confirmed",
    "phase_age",
    "phase_changed",
    "phase_confidence",
    "rank_change_1d",
    "rank_change_5d",
    "top10_days_20",
    "lifecycle_state",
    "lifecycle_action",
    "lifecycle_position_multiplier",
    "lifecycle_reason",
    "lifecycle_changed",
    "lifecycle_age",
)


def config_hash(config: ModelConfig) -> str:
    payload = json.dumps(asdict(config), sort_keys=True, separators=(",", ":"))
    return sha256(payload.encode()).hexdigest()


def input_fingerprint(query: MediumTermRotationQuery, sector_names: list[str]) -> str:
    payload = json.dumps(
        {
            "as_of_date": query.as_of_date.isoformat(),
            "sector_level": query.sector_level,
            "source_stage": query.source_stage,
            "model_version": query.model_version,
            "sector_names": sorted(sector_names),
        },
        sort_keys=True,
        separators=(",", ":"),
    )
    return sha256(payload.encode()).hexdigest()


def persist_rotation_snapshot(
    query: MediumTermRotationQuery,
    frame: pd.DataFrame,
    data_source: str,
    config: ModelConfig = DEFAULT_CONFIG,
) -> str:
    """Persist one run; failed snapshot transactions leave only a failed audit row."""
    from .data_loader import _require_source_database

    _require_source_database(query.source_stage)
    run_id = str(uuid4())
    names = [str(row.get("sector_name", index)) for index, row in frame.iterrows()]
    fingerprint = input_fingerprint(query, names)
    connection = get_connection()
    try:
        with connection.cursor() as cursor:
            cursor.execute(
                "INSERT INTO sector_rotation_run_log (run_id,as_of_date,sector_level,model_version,source_stage,config_hash,input_fingerprint,source_max_trade_date,status,started_at) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,'running',NOW())",
                (
                    run_id,
                    query.as_of_date,
                    query.sector_level,
                    query.model_version,
                    query.source_stage,
                    config_hash(config),
                    fingerprint,
                    query.as_of_date,
                ),
            )
        connection.commit()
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
            "membership_asof_mode",
            "coverage_ratio",
            *SNAPSHOT_FIELDS,
        )
        rows = []
        for index, row in frame.iterrows():
            values = (
                query.as_of_date,
                query.sector_level,
                str(row.get("sector_name", index)),
                query.model_version,
                query.source_stage,
                run_id,
                data_source,
                row.get("source_observed_at"),
                row.get("coverage_status", "partial"),
                "pit_history",
                row.get("coverage_ratio"),
                *(row.get(field) for field in SNAPSHOT_FIELDS),
            )
            rows.append(tuple(None if pd.isna(value) else value for value in values))
        placeholders = ",".join(["%s"] * len(columns))
        updates = ",".join(
            f"{column}=VALUES({column})"
            for column in columns
            if column
            not in {
                "as_of_date",
                "sector_level",
                "sector_name",
                "model_version",
                "source_stage",
            }
        )
        with connection.cursor() as cursor:
            if rows:
                cursor.executemany(
                    f"INSERT INTO sector_rotation_sector_daily_snapshot ({','.join(columns)}) VALUES ({placeholders}) ON DUPLICATE KEY UPDATE {updates}",
                    rows,
                )
            eligible = int(frame.get("score_eligible", pd.Series(dtype=bool)).sum())
            cursor.execute(
                "UPDATE sector_rotation_run_log SET status='succeeded',eligible_sector_count=%s,skipped_sector_count=%s,finished_at=NOW() WHERE run_id=%s",
                (eligible, len(frame) - eligible, run_id),
            )
        connection.commit()
        return run_id
    except Exception as error:
        connection.rollback()
        try:
            with connection.cursor() as cursor:
                cursor.execute(
                    "UPDATE sector_rotation_run_log SET status='failed',error_summary=%s,finished_at=NOW() WHERE run_id=%s",
                    (str(error)[:1000], run_id),
                )
            connection.commit()
        finally:
            connection.close()
        raise
    finally:
        if getattr(connection, "open", False):
            connection.close()


def _period_return(values: pd.Series, periods: int) -> float:
    clean = pd.to_numeric(values, errors="coerce").dropna()
    if len(clean) < periods + 1 or clean.iloc[-periods - 1] <= 0:
        return float("nan")
    return float(clean.iloc[-1] / clean.iloc[-periods - 1] - 1)


def calculate_price_features(
    close: pd.Series, benchmark: pd.Series
) -> dict[str, float]:
    result = {}
    for window in (5, 20, 60):
        sector_return = _period_return(close, window)
        benchmark_return = _period_return(benchmark, window)
        result[f"rs_{window}"] = (
            sector_return - benchmark_return
            if np.isfinite(sector_return) and np.isfinite(benchmark_return)
            else float("nan")
        )
    for window in (20, 60):
        clean = pd.to_numeric(close, errors="coerce").dropna()
        average = clean.tail(window).mean() if len(clean) >= window else float("nan")
        result[f"distance_ma{window}"] = (
            float(clean.iloc[-1] / average - 1)
            if np.isfinite(average) and average > 0
            else float("nan")
        )
    return result


def build_feature_panel(sector_panel: Mapping[str, pd.DataFrame]) -> pd.DataFrame:
    if not sector_panel:
        return pd.DataFrame()
    normalized = []
    for frame in sector_panel.values():
        close = pd.to_numeric(frame["close"], errors="coerce")
        if close.notna().any() and close.dropna().iloc[0] > 0:
            normalized.append(close / close.dropna().iloc[0])
    if not normalized:
        return pd.DataFrame()
    benchmark = pd.concat(normalized, axis=1).mean(axis=1)
    market_amount = pd.concat(
        [pd.to_numeric(f["amount"], errors="coerce") for f in sector_panel.values()],
        axis=1,
    ).sum(axis=1, min_count=1)
    rows = []
    for name, frame in sector_panel.items():
        close = pd.to_numeric(frame["close"], errors="coerce")
        amount = pd.to_numeric(frame["amount"], errors="coerce")
        features = calculate_price_features(close, benchmark)
        ma20 = close.rolling(20).mean()
        slope = ma20.pct_change(5)
        rs20 = close.pct_change(20) - benchmark.pct_change(20)
        stock_count = pd.to_numeric(frame["stock_count"], errors="coerce").iloc[-1]
        priced = pd.to_numeric(frame["kline_stock_count"], errors="coerce").iloc[-1]
        counts = [
            pd.to_numeric(frame[c], errors="coerce").iloc[-1]
            for c in ("rise_count", "fall_count", "flat_count")
        ]
        denominator = sum(counts) if all(pd.notna(v) for v in counts) else np.nan
        share = amount.div(market_amount)
        features.update(
            sector_name=name,
            coverage_ratio=priced / stock_count if stock_count > 0 else np.nan,
            coverage_status=str(frame["coverage_status"].iloc[-1]),
            data_source=str(frame["data_source"].iloc[-1]),
            source_observed_at=frame["source_observed_at"].iloc[-1],
            ma20_slope=slope.iloc[-1],
            rs20_accel=rs20.diff(5).iloc[-1],
            ma20_accel=slope.diff(5).iloc[-1],
            macd_hist_delta=np.nan,
            rvol_5_20=amount.tail(5).mean() / amount.tail(20).mean()
            if amount.tail(20).mean() > 0
            else np.nan,
            share_impulse=share.iloc[-1] / share.tail(20).mean()
            if share.tail(20).mean() > 0
            else np.nan,
            breadth_up=(
                counts[0] / denominator
                if pd.notna(denominator) and denominator > 0
                else np.nan
            ),
            breadth_above_ma20=np.nan,
            breadth_new_high_20=np.nan,
            breadth_rvol=np.nan,
        )
        rows.append(features)
    return pd.DataFrame(rows).set_index("sector_name", drop=False)


@dataclass(frozen=True)
class MediumTermRotationResult:
    rows: tuple[dict, ...]
    availability: Literal["available", "partial", "not_available"]
    coverage_notes: tuple[str, ...]


def load_medium_term_rotation(
    query: MediumTermRotationQuery, *, persist: bool = False
) -> MediumTermRotationResult:
    from .data_loader import load_rotation_history, load_sector_panel

    panel = load_sector_panel(
        query.sector_level, query.as_of_date.isoformat(), query.source_stage, 61
    )
    features = build_feature_panel(panel)
    if features.empty or len(features) < DEFAULT_CONFIG.min_cross_section:
        return MediumTermRotationResult(
            (), "not_available", ("cross_section_insufficient",)
        )
    previous = load_rotation_history(
        level=query.sector_level,
        end_date=query.as_of_date.isoformat(),
        model_version=query.model_version,
        source_stage=query.source_stage,
    )
    final = apply_lifecycle_v0(
        apply_phase_history(score_feature_panel(features), previous), previous
    )
    notes = (
        ("upstream_coverage_partial",)
        if (final.coverage_status != "complete").any()
        else ()
    )
    availability = (
        "available" if final.score_eligible.all() and not notes else "partial"
    )
    if persist:
        persist_rotation_snapshot(query, final, str(final.data_source.iloc[0]))
    clean = final.astype(object).where(pd.notna(final), None).to_dict("records")
    return MediumTermRotationResult(tuple(clean), availability, notes)


def _signed_percentile(series: pd.Series, minimum_count: int) -> pd.Series:
    numeric = pd.to_numeric(series, errors="coerce")
    if numeric.notna().sum() < minimum_count:
        return pd.Series(float("nan"), index=series.index)
    return numeric.rank(pct=True, method="average") * 2 - 1


def _score_group(frame: pd.DataFrame, columns: list[str], minimum: int) -> pd.Series:
    available = [column for column in columns if column in frame]
    normalized = pd.DataFrame(
        {c: _signed_percentile(frame[c], minimum) for c in available}
    )
    if normalized.empty:
        return pd.Series(float("nan"), index=frame.index)
    return normalized.mean(axis=1, skipna=True).where(
        normalized.notna().sum(axis=1) >= 2
    )


def score_feature_panel(
    panel: pd.DataFrame, config: ModelConfig = DEFAULT_CONFIG
) -> pd.DataFrame:
    result = panel.copy()
    result["trend_level_score"] = _score_group(
        result,
        ["rs_20", "rs_60", "distance_ma20", "distance_ma60"],
        config.min_cross_section,
    )
    result["velocity_score"] = _score_group(
        result, ["rs_5", "rs_20", "ma20_slope"], config.min_cross_section
    )
    result["acceleration_score"] = _score_group(
        result,
        ["rs20_accel", "ma20_accel", "macd_hist_delta"],
        config.min_cross_section,
    )
    result["volume_score"] = _score_group(
        result, ["rvol_5_20", "share_impulse"], config.min_cross_section
    )
    result["participation_score"] = _score_group(
        result,
        ["breadth_up", "breadth_above_ma20", "breadth_new_high_20", "breadth_rvol"],
        config.min_cross_section,
    )
    columns = list(config.score_weights)
    values = result[columns]
    available = values.notna().mul(pd.Series(config.score_weights)).sum(axis=1)
    numerator = values.mul(pd.Series(config.score_weights)).sum(axis=1, min_count=1)
    result["base_score"] = numerator.div(
        available.where(available >= config.score_minimum_weight)
    )
    coverage = result.get("coverage_ratio", pd.Series(1.0, index=result.index))
    result["base_score"] = result["base_score"].where(
        coverage >= config.min_coverage_ratio
    )
    result["composite_score"] = result["base_score"]
    result["score_eligible"] = result["base_score"].notna()
    result["composite_rank"] = result.loc[result.score_eligible, "base_score"].rank(
        ascending=False, method="min"
    )
    return result


def _history(previous, sector_name):
    if previous is None or previous.empty:
        return pd.DataFrame()
    history = previous.loc[previous.sector_name == sector_name].copy()
    return history.sort_values("as_of_date").tail(20) if not history.empty else history


def apply_phase_history(
    scored: pd.DataFrame,
    previous: pd.DataFrame | None,
    config: ModelConfig = DEFAULT_CONFIG,
) -> pd.DataFrame:
    result = scored.copy()
    for name, row in result.iterrows():
        history = _history(previous, name)
        prior = (
            history.iloc[-1].get("phase_confirmed", "neutral")
            if not history.empty
            else "neutral"
        )
        threshold = (
            config.phase_hold_threshold
            if prior != "neutral"
            else config.phase_enter_threshold
        )
        velocity, acceleration = (
            row.get("velocity_score"),
            row.get("acceleration_score"),
        )
        if pd.isna(velocity) or pd.isna(acceleration):
            raw = "neutral"
        elif velocity >= threshold and acceleration >= threshold:
            raw = "accel_up"
        elif velocity >= threshold and acceleration <= -threshold:
            raw = "decel_up"
        elif velocity <= -threshold and acceleration <= -threshold:
            raw = "accel_down"
        elif velocity <= -threshold and acceleration >= threshold:
            raw = "bottoming_candidate"
        else:
            raw = "neutral"
        recent = history.get("phase_raw", pd.Series(dtype=object)).tail(2).tolist() + [
            raw
        ]
        confirmed = raw if raw != "neutral" and recent.count(raw) >= 2 else prior
        changed = confirmed != prior
        prior_age = (
            int(history.iloc[-1].get("phase_age", 0) or 0) if not history.empty else 0
        )
        result.loc[
            name, ["phase_raw", "phase_confirmed", "phase_age", "phase_changed"]
        ] = [raw, confirmed, 1 if changed else prior_age + 1, changed]
        result.loc[name, "phase_confidence"] = (
            min(1.0, (abs(float(velocity)) + abs(float(acceleration))) / 2)
            if pd.notna(velocity) and pd.notna(acceleration)
            else np.nan
        )
        ranks = history.get("composite_rank", pd.Series(dtype=float)).dropna()
        rank = row.get("composite_rank", np.nan)
        result.loc[name, "rank_change_1d"] = (
            ranks.iloc[-1] - rank if len(ranks) and pd.notna(rank) else np.nan
        )
        result.loc[name, "rank_change_5d"] = (
            ranks.iloc[-5] - rank if len(ranks) >= 5 and pd.notna(rank) else np.nan
        )
        result.loc[name, "top10_days_20"] = int((ranks.tail(19) <= 10).sum()) + int(
            pd.notna(rank) and rank <= 10
        )
    return result


def apply_lifecycle_v0(
    frame: pd.DataFrame, previous: pd.DataFrame | None = None
) -> pd.DataFrame:
    result = frame.copy()
    for name, row in result.iterrows():
        phase, raw = (
            row.get("phase_confirmed", "neutral"),
            row.get("phase_raw", "neutral"),
        )
        if not bool(row.get("score_eligible", False)):
            state, action, multiplier, reason = (
                "neutral",
                "observe",
                0.0,
                "score_ineligible",
            )
        elif phase == "accel_down":
            state, action, multiplier, reason = (
                "exit",
                "exit_or_avoid",
                0.0,
                "phase_accel_down",
            )
        elif phase == "decel_up" and (
            row.get("participation_score", 0) < 0 or row.get("rank_change_1d", 0) < 0
        ):
            state, action, multiplier, reason = (
                "divergence",
                "reduce",
                0.25,
                "decel_up_with_fading_breadth_or_rank",
            )
        elif phase == "decel_up" and row.get("top10_days_20", 0) >= 15:
            state, action, multiplier, reason = (
                "crowded",
                "hold_or_trim",
                0.5,
                "decel_up_with_extended_top10_duration",
            )
        elif phase == "accel_up":
            state, action, multiplier, reason = (
                "trending",
                "hold_or_add",
                1.0,
                "phase_accel_up",
            )
        elif phase == "reversal_confirmed":
            state, action, multiplier, reason = (
                "emerging",
                "hold_or_probe",
                0.5,
                "reversal_confirmed",
            )
        elif raw == "bottoming_candidate":
            state, action, multiplier, reason = (
                "repair",
                "watch_or_probe",
                0.25,
                "repair_phase",
            )
        elif phase == "decel_up":
            state, action, multiplier, reason = (
                "emerging",
                "hold_or_probe",
                0.5,
                "decel_up_without_warning",
            )
        else:
            state, action, multiplier, reason = (
                "neutral",
                "observe",
                0.0,
                "no_lifecycle_signal",
            )
        history = _history(previous, name)
        prior = (
            history.iloc[-1].get("lifecycle_state", "neutral")
            if not history.empty
            else "neutral"
        )
        age = (
            int(history.iloc[-1].get("lifecycle_age", 0) or 0)
            if not history.empty
            else 0
        )
        changed = state != prior
        result.loc[
            name,
            [
                "lifecycle_state",
                "lifecycle_action",
                "lifecycle_position_multiplier",
                "lifecycle_reason",
                "lifecycle_changed",
                "lifecycle_age",
            ],
        ] = [state, action, multiplier, reason, changed, 1 if changed else age + 1]
    return result

# Fixed old pure functions bb0f96d493f6634a08a21750d96bcdd606231926

from dataclasses import dataclass, field
from typing import Mapping
from math import sqrt
import numpy as np
import pandas as pd


@dataclass(frozen=True)
class TrendAlphaConfig:
    """All result-affecting parameters for stock-level Trend Alpha V1."""

    model_version: str = "stock_trend_v2"
    min_listing_age: int = 120
    min_price_history: int = 60
    windows: tuple = (5, 10, 20)
    alpha_weights: tuple = (0.5, 0.3, 0.2)
    min_alpha_weight: float = 0.6
    trend_quality_weights: tuple = (0.5, 0.5)
    structure_weights: Mapping = field(
        default_factory=lambda: {
            "ma_stack": 0.35,
            "breakout20": 0.25,
            "breakout60": 0.2,
            "strong_pullback": 0.2,
        }
    )
    score_weights: Mapping = field(
        default_factory=lambda: {
            "alpha_strength": 0.35,
            "persistence": 0.2,
            "trend_quality": 0.2,
            "structure": 0.1,
            "liquidity": 0.1,
            "hot_leader_bonus": 0.05,
        }
    )
    risk_penalty_threshold: float = 0.4
    hot_leader_cap: float = 0.05
    hot_leader_streak: int = 2
    min_score_for_leader: float = 0.3
    persistence_lookback: int = 10
    persistence_top_threshold: float = 0.7
    persistence_min_dates: int = 6
    liquidity_window: int = 20
    extension_start: float = 0.2
    extension_max: float = 1.0
    extension_max_penalty: float = 0.4

    def __post_init__(self) -> None:
        if len(self.windows) != len(self.alpha_weights):
            raise ValueError("windows and alpha_weights must have the same length")
        if abs(sum(self.alpha_weights) - 1.0) > 1e-09:
            raise ValueError("alpha_weights must sum to 1.0")
        if abs(sum(self.trend_quality_weights) - 1.0) > 1e-09:
            raise ValueError("trend_quality_weights must sum to 1.0")
        if abs(sum(self.structure_weights.values()) - 1.0) > 1e-09:
            raise ValueError("structure_weights must sum to 1.0")
        if abs(sum(self.score_weights.values()) - 1.0) > 1e-09:
            raise ValueError("score_weights must sum to 1.0")
        if not 0.0 < self.min_alpha_weight <= 1.0:
            raise ValueError("min_alpha_weight must be in (0, 1]")
        if self.risk_penalty_threshold < 0 or self.risk_penalty_threshold > 1:
            raise ValueError("risk_penalty_threshold must be in [0, 1]")
        if self.hot_leader_cap < 0 or self.hot_leader_cap > 1:
            raise ValueError("hot_leader_cap must be in [0, 1]")
        if self.min_listing_age <= 0 or self.min_price_history <= 0:
            raise ValueError("min_listing_age and min_price_history must be positive")
        if self.persistence_lookback <= 0 or self.persistence_min_dates <= 0:
            raise ValueError("persistence lookback and min_dates must be positive")
        if self.extension_start >= self.extension_max:
            raise ValueError("extension_start must be < extension_max")


def calc_relative_return(stock_ret: float, sector_ret: float) -> float:
    """Return the simple sector-relative return for a single window."""
    return float(stock_ret) - float(sector_ret)


def calc_relative_returns(
    stock_close: pd.Series, sector_close: pd.Series, windows: tuple = (5, 10, 20)
) -> dict:
    """Compute per-window sector-relative simple returns.

    Both series must share an index aligned on the same trading dates.  The
    function returns ``{f"rr_{n}": rr_n, ...}`` where ``rr_n = stock_ret_n -
    sector_ret_n``.  Missing or misaligned inputs yield ``None`` for that
    window only.
    """
    if stock_close is None or sector_close is None:
        return {f"rr_{window}": None for window in windows}
    aligned = pd.concat(
        [stock_close.rename("stock"), sector_close.rename("sector")], axis=1
    ).dropna()
    out: dict = {}
    for window in windows:
        if len(aligned) < window + 1:
            out[f"rr_{window}"] = None
            continue
        head = aligned.tail(window + 1)
        stock_ret = float(head["stock"].iloc[-1] / head["stock"].iloc[0] - 1.0)
        sector_ret = float(head["sector"].iloc[-1] / head["sector"].iloc[0] - 1.0)
        out[f"rr_{window}"] = stock_ret - sector_ret
    return out


def _signed_percentile(values: pd.Series) -> pd.Series:
    """Return signed-percentile rank ``[-0.5, +0.5]`` for a numeric series.

    NaNs stay NaN.  Single non-NaN values map to ``0.0``.  Two or more values
    are evenly spaced between ``-0.5`` (lowest rank) and ``+0.5`` (highest).
    """
    ranks = values.rank(method="average", na_option="keep")
    size = int(ranks.notna().sum())
    if size == 0:
        return pd.Series(np.nan, index=values.index)
    if size == 1:
        return ranks.apply(lambda r: 0.0 if pd.notna(r) else np.nan)
    return (ranks - 0.5 * (size + 1)) / (size - 1)


def sector_local_percentile(
    frame: pd.DataFrame,
    value_column: str,
    group_keys: tuple = ("as_of_date", "sector_name"),
) -> pd.Series:
    """Return a signed percentile rank of ``value_column`` within each group."""
    if value_column not in frame.columns:
        raise ValueError(f"missing column: {value_column}")
    if not all((key in frame.columns for key in group_keys)):
        raise ValueError(f"missing group keys: {group_keys}")
    return frame.groupby(list(group_keys))[value_column].transform(_signed_percentile)


def _renormalize_weights(values: Mapping, weights: Mapping) -> tuple:
    """Return ``(weighted_sum, total_weight)`` ignoring ``None`` entries."""
    total_weight = 0.0
    weighted_sum = 0.0
    for name, weight in weights.items():
        value = values.get(name)
        if value is None or pd.isna(value):
            continue
        total_weight += weight
        weighted_sum += float(value) * weight
    return (weighted_sum, total_weight)


def score_alpha_strength(
    frame: pd.DataFrame,
    *,
    windows: tuple = (5, 10, 20),
    alpha_weights: tuple = (0.5, 0.3, 0.2),
    min_alpha_weight: float = 0.6,
    group_keys: tuple = ("as_of_date", "sector_name"),
) -> pd.DataFrame:
    """Compute ``rr_<n>_pct`` columns and ``alpha_strength`` for the frame.

    The frame must already contain ``rr_<n>`` columns.  Percentiles are
    computed sector-locally; ``alpha_strength`` is the weighted sum of the
    sector-local signed percentiles, renormalized to weights of valid
    windows only when the total valid weight is at least
    ``min_alpha_weight``.  Otherwise ``alpha_strength`` is ``NaN`` and the
    caller is expected to down-rank the row.
    """
    if len(alpha_weights) != len(windows):
        raise ValueError("windows and alpha_weights must have the same length")
    out = frame.copy()
    weight_by_window = {
        f"rr_{window}_pct": weight for window, weight in zip(windows, alpha_weights)
    }
    for window in windows:
        col = f"rr_{window}"
        pct_col = f"{col}_pct"
        out[pct_col] = sector_local_percentile(out, col, group_keys=group_keys)
    strength = np.full(len(out), np.nan, dtype="float64")
    for idx in range(len(out)):
        per_window = {name: out.iloc[idx][name] for name in weight_by_window}
        weighted_sum, total_weight = _renormalize_weights(per_window, weight_by_window)
        if total_weight >= min_alpha_weight:
            strength[idx] = weighted_sum / total_weight
    out["alpha_strength"] = strength
    return out


def calc_alpha_persistence(
    relative_rank_history: Mapping,
    *,
    lookback: int = 10,
    top_threshold: float = 0.7,
    min_dates: int = 6,
) -> float:
    """Return persistence score in ``[-1, 1]`` for the given history.

    Each iterable must yield signed percentiles (already sector-local).  A
    history shorter than ``min_dates`` returns ``None``.  The persistence is
    computed as ``2 * top_ratio - 1`` where ``top_ratio`` is the fraction of
    dates where the stock ranked in the top ``top_threshold`` percentile.
    The top threshold accepts signed percentiles >= ``0.0`` by default,
    which corresponds to "ranked at or above the group median".
    """
    del lookback
    valid: list = []
    for values in relative_rank_history.values():
        for value in values:
            if value is None or pd.isna(value):
                continue
            valid.append(float(value))
    if len(valid) < min_dates:
        return None
    top = sum((1 for value in valid if value >= top_threshold))
    return 2 * top / len(valid) - 1


def calc_kama_er(close: pd.Series, window: int = 10) -> float:
    """Return the Kaufman Efficiency Ratio for the trailing window."""
    if close is None or len(close) < window + 1:
        return None
    values = pd.Series(close).tail(window + 1).astype("float64").to_numpy()
    diffs = np.diff(values)
    direction = abs(values[-1] - values[0])
    path = float(np.sum(np.abs(diffs)))
    if path <= 0:
        return 0.0
    return float(direction / path)


def calc_adx14(high: pd.Series, low: pd.Series, close: pd.Series) -> float:
    """Return the latest 14-period ADX value, or ``None`` when too short.

    The Wilder True Range / +/-DM / ADX formula is reproduced here so callers
    can feed a pure-Python pipeline.  It avoids duplicating the MACD-pool
    implementation because Phase 2's ``step2_filter_trap_avoidance`` is
    optimized for daily-row vectors, not stock-only analytic use.
    """
    if high is None or low is None or close is None or (len(close) < 28):
        return None
    h = pd.Series(high).astype("float64").to_numpy()
    l = pd.Series(low).astype("float64").to_numpy()  # noqa: E741
    c = pd.Series(close).astype("float64").to_numpy()
    tr = np.maximum(
        h[1:] - l[1:], np.maximum(np.abs(h[1:] - c[:-1]), np.abs(l[1:] - c[:-1]))
    )
    up = np.diff(h)
    down = -np.diff(l)
    plus = np.where((up > down) & (up > 0), up, 0.0)
    minus = np.where((down > up) & (down > 0), down, 0.0)
    atr = pd.Series(tr).rolling(14, min_periods=14).mean()
    pdi = 100 * pd.Series(plus).rolling(14, min_periods=14).mean() / atr
    mdi = 100 * pd.Series(minus).rolling(14, min_periods=14).mean() / atr
    dx = (100 * (pdi - mdi).abs() / (pdi + mdi)).replace([np.inf, -np.inf], np.nan)
    adx = dx.rolling(14, min_periods=14).mean().iloc[-1]
    if pd.isna(adx):
        return None
    return float(adx)


def score_trend_quality(
    frame: pd.DataFrame,
    *,
    weights: tuple = (0.5, 0.5),
    group_keys: tuple = ("as_of_date", "sector_name"),
) -> pd.DataFrame:
    """Combine ER and ADX into a sector-local signed-percentile score."""
    if abs(sum(weights) - 1.0) > 1e-09:
        raise ValueError("trend_quality weights must sum to 1.0")
    out = frame.copy()
    out["er_pct"] = sector_local_percentile(out, "er", group_keys=group_keys)
    out["adx_pct"] = sector_local_percentile(out, "adx", group_keys=group_keys)
    er_w, adx_w = weights
    quality = np.full(len(out), np.nan, dtype="float64")
    for idx in range(len(out)):
        er_pct = out.iloc[idx]["er_pct"]
        adx_pct = out.iloc[idx]["adx_pct"]
        if pd.isna(er_pct) and pd.isna(adx_pct):
            continue
        num = (0.0 if pd.isna(er_pct) else float(er_pct) * er_w) + (
            0.0 if pd.isna(adx_pct) else float(adx_pct) * adx_w
        )
        denom = (0.0 if pd.isna(er_pct) else er_w) + (
            0.0 if pd.isna(adx_pct) else adx_w
        )
        if denom <= 0:
            continue
        quality[idx] = num / denom
    out["trend_quality"] = quality
    return out


def calc_volatility(ret_1d: pd.Series, window: int = 20) -> float:
    """Return annualized 20-day volatility from a daily return series."""
    if ret_1d is None or len(ret_1d) < window:
        return None
    series = pd.Series(ret_1d).tail(window).astype("float64")
    if series.isna().any():
        return None
    return float(series.std(ddof=0) * sqrt(252))


def calc_stock_liquidity(
    frame: pd.DataFrame,
    *,
    amount_column: str = "amount_20d_median",
    group_keys: tuple = ("as_of_date", "sector_name"),
) -> pd.Series:
    """Return sector-local signed-percentile of trailing 20-day median amount."""
    if amount_column not in frame.columns:
        raise ValueError(f"missing column: {amount_column}")
    return sector_local_percentile(frame, amount_column, group_keys=group_keys)


def calc_extension_penalty(
    distance_ma20: float | None,
    *,
    start: float = 0.2,
    end: float = 1.0,
    max_penalty: float = 0.4,
) -> float | None:
    """Return a linear penalty in ``[0, max_penalty]`` for over-extension."""
    if distance_ma20 is None:
        return None
    try:
        distance = float(distance_ma20)
    except (TypeError, ValueError):
        return None
    if np.isnan(distance):
        return None
    if start >= end:
        raise ValueError("extension_start must be < extension_end")
    if distance <= start:
        return 0.0
    if distance >= end:
        return float(max_penalty)
    return float(max_penalty * (distance - start) / (end - start))


def calc_volatility_penalty(
    frame: pd.DataFrame,
    *,
    column: str = "volatility_20d",
    group_keys: tuple = ("as_of_date", "sector_name"),
) -> pd.Series:
    """Return sector-local signed-percentile of 20-day annualized volatility."""
    if column not in frame.columns:
        raise ValueError(f"missing column: {column}")
    return sector_local_percentile(frame, column, group_keys=group_keys)


def calc_hot_leader_bonus(
    *, streak: int | None, source: str, cap: float = 0.05, streak_threshold: int = 2
) -> tuple:
    """Return ``(bonus, unavailable_flag)`` for hot-leader evidence."""
    if cap < 0 or cap > 1:
        raise ValueError("cap must be in [0, 1]")
    if streak_threshold <= 0:
        raise ValueError("streak_threshold must be positive")
    if source == "unavailable":
        return (0.0, True)
    if streak is None:
        return (0.0, False)
    try:
        streak_value = int(streak)
    except (TypeError, ValueError):
        return (0.0, False)
    if streak_value < streak_threshold:
        return (0.0, False)
    return (float(cap), False)


def total_risk_penalty(
    extension: float | None,
    volatility_pct: float | None,
    *,
    extension_weight: float = 0.5,
    volatility_weight: float = 0.5,
) -> float:
    """Combine extension and volatility contributions into a single penalty.

    Weighted average: missing components renormalize over remaining weights.
    Returns 0.0 when both components are missing.
    """
    num = 0.0
    denom = 0.0
    if extension is not None and (not np.isnan(extension)):
        num += float(extension) * extension_weight
        denom += extension_weight
    if volatility_pct is not None and (not np.isnan(volatility_pct)):
        penalty = max(0.0, float(volatility_pct))
        num += penalty * volatility_weight
        denom += volatility_weight
    if denom <= 0:
        return 0.0
    return float(num / denom)


def calc_ma_stack(
    close: pd.Series, ma20: pd.Series, ma60: pd.Series, ma20_slope: pd.Series
) -> bool:
    """Return True iff ``close > ma20 > ma60`` and MA20 slope is positive."""
    if close is None or ma20 is None or ma60 is None or (ma20_slope is None):
        return False
    if len(close) == 0 or len(ma20) == 0 or len(ma60) == 0 or (len(ma20_slope) == 0):
        return False
    try:
        c = float(close.iloc[-1])
        m20 = float(ma20.iloc[-1])
        m60 = float(ma60.iloc[-1])
        slope = float(ma20_slope.iloc[-1])
    except (TypeError, ValueError):
        return False
    if any((np.isnan(value) for value in (c, m20, m60, slope))):
        return False
    return c > m20 > m60 and slope > 0


def calc_breakout_flags(
    high: pd.Series, prev_high_20: pd.Series, prev_high_60: pd.Series
) -> tuple:
    """Return ``(breakout20, breakout60)`` using only prior-day history.

    ``prev_high_20`` and ``prev_high_60`` must already be shifted by the
    caller using ``high.shift(1).rolling(...).max()`` so that no current-day
    high can leak into the comparison.
    """
    if high is None or prev_high_20 is None or prev_high_60 is None:
        return (False, False)
    if len(high) == 0 or len(prev_high_20) == 0 or len(prev_high_60) == 0:
        return (False, False)
    try:
        h = float(high.iloc[-1])
        p20 = float(prev_high_20.iloc[-1])
        p60 = float(prev_high_60.iloc[-1])
    except (TypeError, ValueError):
        return (False, False)
    if any((np.isnan(value) for value in (h, p20, p60))):
        return (False, False)
    return (h > p20, h > p60)


def calc_strong_pullback(
    close: pd.Series,
    high: pd.Series,
    ma20: pd.Series,
    volume_3d_mean: pd.Series,
    volume_20d_mean: pd.Series,
    *,
    drawdown_low: float = 0.02,
    drawdown_high: float = 0.08,
    volume_ratio_cap: float = 0.8,
) -> bool:
    """Return True iff the stock is in a healthy MA20>MA60 pullback."""
    if close is None or len(close) < 10:
        return False
    if ma20 is None:
        return False
    try:
        c0 = float(close.iloc[-1])
        m20 = float(ma20.iloc[-1])
        high_10 = float(high.iloc[-10:].max())
        vol_3 = (
            float(volume_3d_mean.iloc[-1])
            if volume_3d_mean is not None
            else float("nan")
        )
        vol_20 = (
            float(volume_20d_mean.iloc[-1])
            if volume_20d_mean is not None
            else float("nan")
        )
    except (TypeError, ValueError, IndexError):
        return False
    if any((np.isnan(value) for value in (c0, m20, high_10, vol_3, vol_20))):
        return False
    if not c0 > m20:
        return False
    drawdown = (high_10 - c0) / high_10
    if not drawdown_low <= drawdown <= drawdown_high:
        return False
    if vol_20 <= 0 or vol_3 / vol_20 > volume_ratio_cap:
        return False
    for i in range(1, 4):
        idx = -i
        if idx < -len(close):
            return False
        c_i = float(close.iloc[idx])
        m_i = float(ma20.iloc[idx])
        if np.isnan(c_i) or np.isnan(m_i):
            return False
        if c_i < m_i:
            return False
    return True


DEFAULT_STRUCTURE_WEIGHTS: dict = {
    "ma_stack": 0.35,
    "breakout20": 0.25,
    "breakout60": 0.2,
    "strong_pullback": 0.2,
}


def _is_missing(value: object) -> bool:
    if value is None:
        return True
    if isinstance(value, float) and np.isnan(value):
        return True
    try:
        return bool(np.isnan(value))
    except (TypeError, ValueError):
        return False


def score_trend_structure(
    frame: pd.DataFrame, *, weights: Mapping = None
) -> pd.DataFrame:
    """Combine MA stack, breakout20/60, strong_pullback into a 0-1 score.

    Each component is a boolean column on the input frame.  The output
    ``trend_structure`` is the weighted average of valid components; missing
    components (``NaN``) are excluded from the normalization and the average is
    only emitted when at least one valid component exists.
    """
    if weights is None:
        weights = DEFAULT_STRUCTURE_WEIGHTS
    weights = dict(weights)
    if abs(sum(weights.values()) - 1.0) > 1e-09:
        raise ValueError("structure_weights must sum to 1.0")
    out = frame.copy()
    scores = np.full(len(out), np.nan, dtype="float64")
    for idx in range(len(out)):
        row = out.iloc[idx]
        total_weight = 0.0
        weighted = 0.0
        for name, weight in weights.items():
            value = row[name]
            if _is_missing(value):
                continue
            total_weight += weight
            weighted += float(value) * weight
        if total_weight <= 0:
            scores[idx] = np.nan
        else:
            scores[idx] = weighted / total_weight
    out["trend_structure"] = scores
    return out


def calc_prev_high(series: pd.Series, window: int) -> pd.Series:
    """Return ``series.shift(1).rolling(window).max()`` for breakout usage."""
    if window <= 0:
        raise ValueError("window must be positive")
    return series.shift(1).rolling(window, min_periods=window).max()


def calc_ma(series: pd.Series, window: int) -> pd.Series:
    """Return a simple moving average of ``series`` over ``window`` days."""
    if window <= 0:
        raise ValueError("window must be positive")
    return series.rolling(window, min_periods=window).mean()


def calc_ma_slope(series: pd.Series, window: int = 5) -> pd.Series:
    """Return the slope of the trailing ``window``-day mean as a ratio."""
    if window <= 0:
        raise ValueError("window must be positive")
    shifted = series.shift(1)
    return (shifted - shifted.shift(window)) / shifted.shift(window)


def score_trend_candidates(
    frame: pd.DataFrame,
    *,
    config: TrendAlphaConfig,
    group_keys: tuple = ("as_of_date", "sector_name"),
) -> pd.DataFrame:
    """Compute ``candidate_score`` (clipped to [-1, 1]) for each row."""
    out = frame.copy()
    score_weights = dict(config.score_weights)
    if abs(sum(score_weights.values()) - 1.0) > 1e-09:
        raise ValueError("score_weights must sum to 1.0")
    if "risk_penalty" not in out.columns:
        out["risk_penalty"] = 0.0
    raw_scores = np.full(len(out), np.nan, dtype="float64")
    for idx in range(len(out)):
        row = out.iloc[idx]
        total_weight = 0.0
        weighted = 0.0
        for name, weight in score_weights.items():
            if name not in out.columns:
                continue
            value = row[name]
            if value is None or (isinstance(value, float) and np.isnan(value)):
                continue
            total_weight += weight
            weighted += float(value) * weight
        risk_penalty = row.get("risk_penalty")
        if risk_penalty is not None and (
            not (isinstance(risk_penalty, float) and np.isnan(risk_penalty))
        ):
            weighted -= float(risk_penalty)
            total_weight += sum(score_weights.values())
        if total_weight <= 0:
            raw_scores[idx] = np.nan
        else:
            raw_scores[idx] = max(-1.0, min(1.0, weighted / total_weight))
    out["candidate_score"] = raw_scores
    if len(out) > 0:
        ranks = out.groupby(list(group_keys))["candidate_score"].rank(
            method="min", ascending=False, na_option="keep"
        )
        sector_size = out.groupby(list(group_keys))["candidate_score"].transform(
            "count"
        )
        out["rank_in_sector"] = ranks.where(sector_size > 0, other=np.nan).astype(
            "float64"
        )
    else:
        out["rank_in_sector"] = np.nan
    return out


def classify_candidate(features: Mapping, *, config: TrendAlphaConfig) -> str:
    """Return the candidate_status label for one row's feature bundle."""
    risk_penalty = float(features.get("risk_penalty") or 0.0)
    if risk_penalty > config.risk_penalty_threshold:
        return "risk_watch"
    score = features.get("candidate_score")
    if score is None or (isinstance(score, float) and np.isnan(score)):
        return "risk_watch"
    streak = features.get("limit_up_streak")
    hot_source = features.get("hot_leader_source", "unavailable")
    if (
        streak is not None
        and hot_source != "unavailable"
        and (int(streak) >= config.hot_leader_streak)
        and (float(score) >= config.min_score_for_leader)
        and (float(features.get("alpha_strength") or 0.0) > 0)
    ):
        return "hot_leader"
    if bool(features.get("strong_pullback")):
        return "trend_pullback"
    breakout = bool(features.get("breakout20")) or bool(features.get("breakout60"))
    alpha = float(features.get("alpha_strength") or 0.0)
    if breakout and alpha > 0 and (float(score) >= config.min_score_for_leader):
        return "trend_leader"
    return "risk_watch"


def attach_attribution(
    frame: pd.DataFrame, *, config: TrendAlphaConfig
) -> pd.DataFrame:
    """Persist the standardized classification onto the frame."""
    out = frame.copy()
    out["candidate_status"] = [
        classify_candidate(row, config=config) for _, row in out.iterrows()
    ]
    return out


def corrected_persistence(signed_values):
    """Approved C13 rule: signed rr_5 percentile + .5, >= .70, 6–10 dates."""
    values = [
        float(x) for x in signed_values if x is not None and np.isfinite(float(x))
    ][-10:]
    if len(values) < 6 or any(x < -0.5 or x > 0.5 for x in values):
        return None
    return 2 * sum(x + 0.5 >= 0.7 for x in values) / len(values) - 1


def member_on(member, day):
    """C05 membership is a half-open interval."""
    start = member.get("in_date")
    end = member.get("out_date")
    return bool(start and start <= day and (end is None or day < end))


def rr5_percentile_history(stock_closes, sector_closes, members, target):
    """Use each historical day's membership and same-day rr_5 cross section."""
    days = sorted(day for day in sector_closes if day <= target)[-10:]
    history = {code: [] for code in stock_closes}
    sector = pd.Series(sector_closes).sort_index()
    for day in days:
        values = {}
        for code, closes in stock_closes.items():
            if not any(m["stock_code"] == code and member_on(m, day) for m in members):
                continue
            stock = pd.Series(
                {d: v for d, v in closes.items() if d <= day}
            ).sort_index()
            group = sector.loc[sector.index <= day]
            if day not in stock.index or day not in group.index:
                continue
            rr = calc_relative_returns(stock, group, windows=(5,))["rr_5"]
            if rr is not None and np.isfinite(rr):
                values[code] = rr
        if not values:
            continue
        for code, rank in _signed_percentile(pd.Series(values)).items():
            history[code].append(float(rank))
    return history


def load_security_evidence(target, directory=None):
    """Read the latest complete same-day local C02 report; missing is unknown."""
    import json
    import re
    from datetime import datetime
    from pathlib import Path

    target = str(target)
    base = (
        Path(directory)
        if directory is not None
        else Path(__file__).resolve().parents[3] / "outputs"
    )
    pattern = re.compile(r"market_update_\d{4}-\d{2}-\d{2}_\d{8}T\d{12}Z\.json")
    files = sorted(
        p
        for p in base.glob(f"market_update_{target}_*.json")
        if pattern.fullmatch(p.name)
    )
    if not files:
        return None
    try:
        obj = json.loads(files[-1].read_text(encoding="utf-8"))
        if (
            obj.get("target_date") != target
            or obj.get("provider") != "tushare"
            or not obj.get("observed_at_utc")
        ):
            return None
        observed = datetime.fromisoformat(obj["observed_at_utc"])
        if observed.tzinfo is None:
            return None
        records = obj.get("securities")
        if not isinstance(records, list) or not records:
            return None
        evidence = {}
        for row in records:
            code = row.get("security_code")
            if (
                not isinstance(code, str)
                or code in evidence
                or row.get("status")
                not in ("updated", "unchanged", "pending", "failed", "suspended")
            ):
                return None
            evidence[code] = {"status": row["status"], "audit": row.get("audit") or {}}
        if sum(
            obj.get("counts", {}).get(key, 0)
            for key in ("updated", "unchanged", "pending", "failed", "suspended")
        ) != len(records):
            return None
        return {
            "securities": evidence,
            "report": files[-1].name,
            "observed_at": obj["observed_at_utc"],
        }
    except (OSError, ValueError, TypeError, AttributeError):
        return None


def calculate_sector_candidates(sector, facts, target, level, security_evidence):
    """Calculate one sector; preserve unverified identity and coverage limitations."""
    from datetime import date

    target = date.fromisoformat(str(target))
    if facts.get("error"):
        return {
            "sector_name": sector["sector_name"],
            "availability": "not_available",
            "quality_reasons": [facts["error"]],
            "candidates": [],
        }
    if security_evidence is None:
        return {
            "sector_name": sector["sector_name"],
            "availability": "not_available",
            "quality_reasons": ["market_quality_report_unavailable"],
            "candidates": [],
        }
    industry_rows = facts.get("industry", [])
    industry = {
        r["trade_date"]: float(r["close_idx"])
        for r in industry_rows
        if r.get("close_idx") is not None
        and np.isfinite(float(r["close_idx"]))
        and float(r["close_idx"]) > 0
        and r["trade_date"] <= target
    }
    if target not in industry:
        return {
            "sector_name": sector["sector_name"],
            "availability": "not_available",
            "quality_reasons": ["industry_target_missing"],
            "candidates": [],
        }
    members = facts.get("members", [])
    info = security_evidence["securities"]
    eligible = {}
    for code, record in info.items():
        if (
            record["status"] not in ("updated", "unchanged")
            or record["audit"].get("asset_type") != "a_share"
        ):
            continue
        if facts.get("suspensions", {}).get(code) in ("confirmed", "conflict"):
            continue
        listing = record["audit"].get("list_date")
        if listing:
            try:
                if (target - date.fromisoformat(str(listing))).days < 120:
                    continue
            except ValueError:
                continue
        eligible[code] = record
    by_code = {}
    for row in facts.get("prices", []):
        code = row.get("stock_code")
        if code in eligible and row.get("trade_date") and row["trade_date"] <= target:
            by_code.setdefault(code, []).append(row)
    prices = {}
    rows_by_code = {}
    for code, rows in by_code.items():
        rows = sorted(rows, key=lambda r: r["trade_date"])
        bases = {
            (r.get("rebuild_source"), str(r.get("adjustment_asof") or "")) for r in rows
        }
        if (
            len(rows) < 60
            or len({r["trade_date"] for r in rows}) != len(rows)
            or rows[-1]["trade_date"] != target
            or len(bases) != 1
        ):
            continue
        if any(
            r.get("rebuild_source") not in ("ts_stock_ratio_v1", "ts_stk_factor_pro_v1")
            or r.get("rebuild_validation_status") != "valid"
            or not r.get("adjustment_asof")
            for r in rows
        ):
            continue
        try:
            finite = all(
                np.isfinite(float(r[k]))
                and (
                    float(r[k]) > 0
                    if k in ("open_price", "high_price", "low_price", "close_price")
                    else float(r[k]) >= 0
                )
                for r in rows
                for k in (
                    "open_price",
                    "high_price",
                    "low_price",
                    "close_price",
                    "volume",
                    "amount",
                )
            )
        except (TypeError, ValueError, OverflowError):
            finite = False
        if not finite or any(
            float(r["high_price"])
            < max(
                float(r["open_price"]), float(r["close_price"]), float(r["low_price"])
            )
            or float(r["low_price"])
            > min(float(r["open_price"]), float(r["close_price"]))
            for r in rows
        ):
            continue
        rows_by_code[code] = rows
        prices[code] = {r["trade_date"]: float(r["close_price"]) for r in rows}
    history = rr5_percentile_history(prices, industry, members, target)
    sector_series = pd.Series(industry).sort_index()
    feature_rows = []
    blocked = []
    for code, rows in rows_by_code.items():
        active = [
            m for m in members if m["stock_code"] == code and member_on(m, target)
        ]
        if not active:
            continue
        signed = history.get(code, [])
        persistence = corrected_persistence(signed)
        close = pd.Series(prices[code]).sort_index()
        aligned = pd.concat(
            [close.rename("stock"), sector_series.rename("sector")], axis=1
        ).dropna()
        if len(aligned) < 60 or target not in aligned.index:
            blocked.append(
                {
                    "stock_code": code,
                    "candidate_status": None,
                    "candidate_score": None,
                    "rank_in_sector": None,
                    "availability": "not_available",
                    "quality_reasons": ["insufficient_aligned_history"],
                }
            )
            continue
        stock = aligned["stock"]
        relative = calc_relative_returns(stock, aligned["sector"])
        indexed = {r["trade_date"]: r for r in rows}
        high = pd.Series({d: float(indexed[d]["high_price"]) for d in aligned.index})
        low = pd.Series({d: float(indexed[d]["low_price"]) for d in aligned.index})
        vol = pd.Series({d: float(indexed[d]["volume"]) for d in aligned.index})
        ma20 = calc_ma(stock, 20)
        ma60 = calc_ma(stock, 60)
        prev20 = calc_prev_high(stock, 20)
        prev60 = calc_prev_high(stock, 60)
        breakout20, breakout60 = calc_breakout_flags(stock, prev20, prev60)
        pullback = calc_strong_pullback(
            stock, high, ma20, vol.rolling(3).mean(), vol.rolling(20).mean()
        )
        feature_rows.append(
            {
                "stock_code": code,
                "as_of_date": target,
                "sector_name": sector["sector_name"],
                "sector_level": level,
                **relative,
                "er": calc_kama_er(stock),
                "adx": calc_adx14(high, low, stock),
                "ma_stack": calc_ma_stack(stock, ma20, ma60, calc_ma_slope(ma20)),
                "breakout20": breakout20,
                "breakout60": breakout60,
                "strong_pullback": pullback,
                "distance_ma20": float(stock.iloc[-1] / ma20.iloc[-1] - 1),
                "volatility_20d": calc_volatility(stock.pct_change().dropna()),
                "amount_20d_median": float(
                    np.median([float(r["amount"]) for r in rows[-20:]])
                ),
                "persistence": persistence,
                "alpha_persistence": persistence,
                "history_dates": len(signed),
                "hot_leader_bonus": 0.0,
                "hot_leader_source": "unavailable",
                "limit_up_streak": None,
            }
        )
    candidates = []
    if feature_rows:
        frame = pd.DataFrame(feature_rows)
        frame = score_alpha_strength(frame)
        frame = score_trend_quality(frame)
        frame = score_trend_structure(frame)
        frame["structure"] = frame["trend_structure"]
        frame["liquidity"] = calc_stock_liquidity(frame)
        frame["volatility_pct"] = calc_volatility_penalty(frame)
        frame["risk_penalty"] = [
            total_risk_penalty(
                calc_extension_penalty(row["distance_ma20"]), row["volatility_pct"]
            )
            for _, row in frame.iterrows()
        ]
        frame = score_trend_candidates(frame, config=TrendAlphaConfig())
        for _, row in frame.iterrows():
            code = row["stock_code"]
            required = (
                "alpha_strength",
                "persistence",
                "trend_quality",
                "liquidity",
                "structure",
                "candidate_score",
            )
            missing = [
                k
                for k in required
                if pd.isna(row.get(k)) or not np.isfinite(float(row[k]))
            ]
            if missing:
                blocked.append(
                    {
                        "stock_code": code,
                        "candidate_status": None,
                        "candidate_score": None,
                        "rank_in_sector": None,
                        "availability": "not_available",
                        "quality_reasons": [
                            "insufficient_rr5_history"
                            if x == "persistence"
                            else "missing_" + x
                            for x in missing
                        ],
                    }
                )
                continue
            member_rows = [
                m for m in members if m["stock_code"] == code and member_on(m, target)
            ]
            late = any(
                m.get("source_observed_at") and m["source_observed_at"].date() > target
                for m in member_rows
            )
            unknown = [
                "tradability_unverified",
                "suspension_absence_not_proof",
                "historical_universe_may_be_incomplete",
            ]
            history_start = sorted(industry)[-10]
            if any(
                m.get("source_observed_at") is None
                or m["source_observed_at"].date() > history_start
                for m in members
            ):
                unknown.append("historical_membership_observed_late")
            observed_at = security_evidence.get("observed_at")
            if observed_at:
                from datetime import datetime

                if datetime.fromisoformat(observed_at).date() > target:
                    unknown.append("listing_report_observed_late")
            if not eligible[code]["audit"].get("list_date"):
                unknown.append("listing_date_unknown")
            if late:
                unknown.append("membership_observed_late")
            candidates.append(
                {
                    "stock_code": code,
                    "stock_name": eligible[code]["audit"].get("name") or code,
                    "sector_name": sector["sector_name"],
                    "sector_level": level,
                    "candidate_status": classify_candidate(
                        row, config=TrendAlphaConfig()
                    ),
                    "candidate_score": float(row["candidate_score"]),
                    "rank_in_sector": None,
                    "availability": "partial",
                    "quality_reasons": unknown
                    + (
                        ["upstream_partial"]
                        if sector["availability"] == "partial"
                        else []
                    ),
                    "feature_json": {
                        k: (
                            None
                            if pd.isna(row[k])
                            else (
                                row[k].item()
                                if isinstance(row[k], np.generic)
                                else row[k]
                            )
                        )
                        for k in (
                            "rr_5",
                            "rr_10",
                            "rr_20",
                            "alpha_strength",
                            "alpha_persistence",
                            "persistence",
                            "er",
                            "adx",
                            "trend_quality",
                            "ma_stack",
                            "breakout20",
                            "breakout60",
                            "strong_pullback",
                            "trend_structure",
                            "structure",
                            "liquidity",
                            "amount_20d_median",
                            "distance_ma20",
                            "volatility_20d",
                            "risk_penalty",
                            "history_dates",
                            "hot_leader_source",
                        )
                    },
                    "reasons_json": [
                        f"alpha_strength={float(row['alpha_strength']):.3f}"
                    ]
                    + [
                        flag
                        for flag in (
                            "breakout20",
                            "breakout60",
                            "strong_pullback",
                            "ma_stack",
                        )
                        if bool(row[flag])
                    ],
                    "risk_flags_json": ["hot_leader_unavailable"],
                    "adjustment_asof": str(rows_by_code[code][-1]["adjustment_asof"]),
                }
            )
    for item in blocked:
        item.update(
            sector_name=sector["sector_name"],
            sector_level=level,
            stock_name=eligible[item["stock_code"]]["audit"].get("name")
            or item["stock_code"],
            feature_json={},
            reasons_json=[],
            risk_flags_json=item["quality_reasons"],
            adjustment_asof=str(
                rows_by_code[item["stock_code"]][-1]["adjustment_asof"]
            ),
        )
    candidates.sort(key=lambda x: (-x["candidate_score"], x["stock_code"]))
    for item in candidates:
        item["rank_in_sector"] = 1 + sum(
            other["candidate_score"] > item["candidate_score"] for other in candidates
        )
    candidates.extend(blocked)
    return {
        "sector_name": sector["sector_name"],
        "availability": "partial"
        if any(c["availability"] == "partial" for c in candidates)
        else "not_available",
        "quality_reasons": ["local_metadata_and_historical_observation_limited"]
        if any(c["availability"] == "partial" for c in candidates)
        else ["no_eligible_prices_or_history"],
        "candidates": candidates,
        "input_members": len(members),
        "target_member_count": len(
            {m["stock_code"] for m in members if member_on(m, target)}
        ),
        "quarantined_count": len(
            {
                m["stock_code"]
                for m in members
                if member_on(m, target)
                and (
                    m["stock_code"] not in info
                    or info[m["stock_code"]]["status"] not in ("updated", "unchanged")
                )
            }
        ),
        "priced_stocks": len(rows_by_code),
        "target_price_quality_skipped_count": len(
            {
                m["stock_code"]
                for m in members
                if member_on(m, target)
                and m["stock_code"] in eligible
                and m["stock_code"] not in rows_by_code
            }
        ),
    }

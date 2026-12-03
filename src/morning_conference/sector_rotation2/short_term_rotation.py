"""Short-term sector rotation calculations with explicit missing-data semantics."""

from dataclasses import dataclass
from datetime import date

import pandas as pd

MODEL_CONFIG = {
    "minimum_cross_section": 20,
    "minimum_member_samples": 5,
    "minimum_weight": 0.60,
    "minimum_coverage": 0.80,
    "streak_cap": 5,
    "history_sessions": 70,
    "price_windows": [1, 2, 3, 5],
    "amount_windows": [20, 60],
    "weights": {
        "pulse_score": 0.30,
        "volume_spike_score": 0.20,
        "breadth_spike_score": 0.20,
        "limit_score": 0.15,
        "momentum_shift_score": 0.15,
    },
    "thresholds": {
        "pulse_rs": 0.005,
        "pulse_breadth": 0.55,
        "extreme_move": 0.03,
        "volume_rvol": 1.8,
        "volume_share": 1.3,
        "limit_min": 0.05,
        "limit_max": 0.01,
        "rebound_rs": 0.01,
        "intense_pulse": 0.75,
        "intense_volume": 0.50,
        "strong_move": 0.05,
        "member_rvol": 1.5,
    },
}

LABEL_PRIORITY = (
    "pulse_up",
    "pulse_down",
    "extreme_up",
    "extreme_down",
    "limit_cluster",
    "limit_panic",
    "volume_spike",
    "short_rebound_candidate",
    "short_breakdown_candidate",
)


def history_ready(bars, target, sessions=None):
    dates = pd.to_datetime(bars["date"], errors="coerce")
    if sessions is not None:
        expected = pd.to_datetime(sessions)
        if len(expected) < 70 or not set(expected[-70:]).issubset(set(dates)):
            return False
    return bool(
        len(dates) >= 70
        and dates.notna().all()
        and dates.is_unique
        and dates.max().date() == pd.Timestamp(target).date()
    )


def sector_price_features(close, amount):
    close = pd.to_numeric(close, errors="coerce")
    amount = pd.to_numeric(amount, errors="coerce")
    result = {}
    for n in (1, 2, 3):
        previous = close.iloc[-n - 1] if len(close) > n else float("nan")
        result[f"ret_{n}"] = (
            close.iloc[-1] / previous - 1 if previous > 0 else float("nan")
        )
    for n in (20, 60):
        window = amount.iloc[-n:]
        mean = (
            window.mean() if len(window) == n and window.notna().all() else float("nan")
        )
        result[f"rvol_1_{n}"] = amount.iloc[-1] / mean if mean > 0 else float("nan")
    return result


def classify_labels(row):
    if not row.get("score_eligible", False):
        return "", "none"

    def number(key):
        value = row.get(key)
        return float(value) if value is not None else float("nan")

    rs, rs5, breadth = number("rs_1"), number("rs_5"), number("breadth_up")
    ret, up, down = (
        number("ret_1"),
        number("limit_up_ratio"),
        number("limit_down_ratio"),
    )
    labels = set()
    thresholds = MODEL_CONFIG["thresholds"]
    if rs >= thresholds["pulse_rs"] and breadth >= thresholds["pulse_breadth"]:
        labels.add("pulse_up")
    if rs <= -thresholds["pulse_rs"] and breadth <= round(
        1 - thresholds["pulse_breadth"], 12
    ):
        labels.add("pulse_down")
    if ret >= thresholds["extreme_move"]:
        labels.add("extreme_up")
    if ret <= -thresholds["extreme_move"]:
        labels.add("extreme_down")
    if up >= thresholds["limit_min"] and down <= thresholds["limit_max"]:
        labels.add("limit_cluster")
    if down >= thresholds["limit_min"] and up <= thresholds["limit_max"]:
        labels.add("limit_panic")
    if (
        number("rvol_1_20") >= thresholds["volume_rvol"]
        or number("share_impulse_1d") >= thresholds["volume_share"]
    ):
        labels.add("volume_spike")
    if rs >= thresholds["rebound_rs"] and rs5 < 0:
        labels.add("short_rebound_candidate")
    if rs <= -thresholds["rebound_rs"] and rs5 > 0:
        labels.add("short_breakdown_candidate")
    pulse, volume = number("pulse_score"), number("volume_spike_score")
    if not labels:
        intensity = "none"
    elif labels & {"limit_cluster", "limit_panic"} or (
        pulse >= thresholds["intense_pulse"] and volume >= thresholds["intense_volume"]
    ):
        intensity = "intense"
    elif labels & {"pulse_up", "pulse_down", "extreme_up", "extreme_down"}:
        intensity = "moderate"
    else:
        intensity = "mild"
    return ",".join(label for label in LABEL_PRIORITY if label in labels), intensity


def member_breadth(frame, target, sessions=None):
    """Calculate per-security windows within each uninterrupted eligible interval."""
    target = pd.Timestamp(target)
    work = frame.copy()
    work["date"] = pd.to_datetime(work["date"])
    work = work.sort_values(["code", "date"])
    per_member = []
    for _, group in work.groupby("code", sort=True):
        group = group.loc[group.date <= target]
        if group.empty or group.iloc[-1].date != target or not group.iloc[-1].eligible:
            continue
        invalid = [i for i, eligible in enumerate(group.eligible) if not eligible]
        if invalid:
            group = group.iloc[invalid[-1] + 1 :]
        if sessions is not None:
            relevant = pd.DatetimeIndex(pd.to_datetime(sessions))
            relevant = relevant[(relevant >= group.date.iloc[0]) & (relevant <= target)]
            group = group.set_index("date").reindex(relevant)
        close = pd.to_numeric(group.close, errors="coerce")
        amount = pd.to_numeric(group.amount, errors="coerce")
        last = close.iloc[-1]
        current = {}
        if len(close) >= 5 and close.iloc[-5:].notna().all():
            current["breadth_above_ma5"] = last > close.iloc[-5:].mean()
            current["breadth_new_high_5"] = last >= close.iloc[-5:].max()
        if len(close) >= 2 and pd.notna(last) and close.iloc[-2] > 0:
            ret = last / close.iloc[-2] - 1
            current["breadth_strong_1d"] = (
                ret > MODEL_CONFIG["thresholds"]["strong_move"]
            )
            current["breadth_weak_1d"] = (
                ret < -MODEL_CONFIG["thresholds"]["strong_move"]
            )
            current["ret"] = ret
        if (
            len(amount) >= 20
            and amount.iloc[-20:].notna().all()
            and amount.iloc[-20:].mean() > 0
        ):
            current["breadth_rvol_1d"] = (
                amount.iloc[-1] / amount.iloc[-20:].mean()
                > MODEL_CONFIG["thresholds"]["member_rvol"]
            )
        if (
            pd.notna(last)
            and last > 0
            and pd.notna(group.iloc[-1].high)
            and pd.notna(group.iloc[-1].low)
        ):
            current["intraday_range"] = (
                float(group.iloc[-1].high) - float(group.iloc[-1].low)
            ) / float(last)
        per_member.append(current)
    output = {}
    for metric in (
        "breadth_above_ma5",
        "breadth_new_high_5",
        "breadth_strong_1d",
        "breadth_weak_1d",
        "breadth_rvol_1d",
        "intraday_range",
        "ret",
    ):
        values = [item[metric] for item in per_member if metric in item]
        metric_name = "ret_dispersion" if metric == "ret" else metric
        output[metric_name + "_valid_count"] = len(values)
        output[metric_name] = (
            float(
                pd.Series(values).std(ddof=1)
                if metric == "ret"
                else sum(values) / len(values)
            )
            if len(values) >= MODEL_CONFIG["minimum_member_samples"]
            else float("nan")
        )
    return output


def score_panel(panel):
    """Apply the frozen five-group cross-sectional scoring rules."""
    import numpy as np

    result = panel.copy()
    coverage_ok = (
        pd.to_numeric(result.coverage_ratio, errors="coerce")
        >= MODEL_CONFIG["minimum_coverage"]
    )
    groups = {
        "pulse_score": ("rs_1", "rs_2"),
        "volume_spike_score": ("rvol_1_20", "share_impulse_1d"),
        "breadth_spike_score": (
            "breadth_above_ma5",
            "breadth_new_high_5",
            "breadth_strong_1d",
            "breadth_rvol_1d",
        ),
        "momentum_shift_score": ("rs5_accel_1d", "ma5_slope"),
    }

    def percentile(values):
        values = pd.to_numeric(values, errors="coerce")
        count = values.count()
        if count < MODEL_CONFIG["minimum_cross_section"] or values.nunique() <= 1:
            return pd.Series(np.nan, index=values.index)
        return 2 * (values.rank(method="average") - 1) / (count - 1) - 1

    for group, columns in groups.items():
        normalized = []
        for column in columns:
            values = pd.to_numeric(result[column], errors="coerce").where(coverage_ok)
            if group == "volume_spike_score":
                values = np.log(values.where(values > 0))
            normalized.append(percentile(values))
        features = pd.concat(normalized, axis=1)
        result[group] = features.mean(axis=1).where(features.notna().sum(axis=1) >= 2)
    result["limit_score"] = percentile(
        (result.limit_up_ratio - result.limit_down_ratio).where(coverage_ok)
    )
    weights = MODEL_CONFIG["weights"]
    present_weight = sum(
        result[col].notna() * weight for col, weight in weights.items()
    )
    total = sum(result[col].fillna(0) * weight for col, weight in weights.items())
    result["short_term_composite"] = (total / present_weight).where(
        (present_weight >= MODEL_CONFIG["minimum_weight"])
        & (result.coverage_ratio >= MODEL_CONFIG["minimum_coverage"])
    )
    result["score_eligible"] = result.short_term_composite.notna()
    result["short_term_composite_rank"] = result.short_term_composite.rank(
        ascending=False, method="min"
    )
    return result


def sector_features(close, benchmark, amount, benchmark_amount, extras):
    import numpy as np

    close, benchmark, amount, benchmark_amount = (
        pd.to_numeric(series, errors="coerce").reset_index(drop=True)
        for series in (close, benchmark, amount, benchmark_amount)
    )
    result = sector_price_features(close, amount)

    def relative(index, n):
        if index < n or close.iloc[index - n] <= 0 or benchmark.iloc[index - n] <= 0:
            return np.nan
        return (
            close.iloc[index] / close.iloc[index - n]
            - benchmark.iloc[index] / benchmark.iloc[index - n]
        )

    last = len(close) - 1
    for n in (1, 2, 5):
        result[f"rs_{n}"] = relative(last, n)
    result["rs5_accel_1d"] = relative(last, 5) - relative(last - 1, 5)
    means = close.rolling(5, min_periods=5).mean()
    result["ma5_slope"] = means.iloc[-1] - means.iloc[-2] if len(means) > 1 else np.nan
    market_mean = (
        benchmark_amount.iloc[-20:].mean()
        if len(benchmark_amount) >= 20 and benchmark_amount.iloc[-20:].notna().all()
        else np.nan
    )
    result["amount_share_today"] = (
        amount.iloc[-1] / market_mean if market_mean > 0 else np.nan
    )
    today_market = benchmark_amount.iloc[-1]
    prior_market = benchmark_amount.iloc[-2] if len(benchmark_amount) > 1 else np.nan
    prior_amount = amount.iloc[-2] if len(amount) > 1 else np.nan
    result["share_impulse_1d"] = (
        (amount.iloc[-1] / today_market) / (prior_amount / prior_market)
        if today_market > 0 and prior_market > 0 and prior_amount > 0
        else np.nan
    )

    def count_streak(values):
        count = 0
        for value in list(values)[-MODEL_CONFIG["streak_cap"] :][::-1]:
            if pd.isna(value):
                return np.nan
            if not value:
                break
            count += 1
        return count

    changes = close.pct_change(fill_method=None)
    result["streak_pos_ret"] = count_streak(changes.where(changes.isna(), changes > 0))
    extras = extras.reset_index(drop=True)
    rise, fall, flat = (
        pd.to_numeric(extras[name], errors="coerce")
        for name in ("rise_count", "fall_count", "flat_count")
    )
    denom = rise + fall + flat
    breadth = rise.div(denom.where(denom > 0))
    result["breadth_up"] = breadth.iloc[-1]
    result["streak_high_breadth"] = count_streak(
        breadth.where(breadth.isna(), breadth > 0.5)
    )
    for direction in ("up", "down"):
        counts = pd.to_numeric(extras[f"limit_{direction}"], errors="coerce")
        result[f"limit_{direction}_ratio"] = (
            counts.iloc[-1] / denom.iloc[-1] if denom.iloc[-1] > 0 else np.nan
        )
        if direction == "up":
            result["streak_top_limit_up"] = count_streak(
                counts.where(counts.isna(), counts >= 1)
            )
    return result


@dataclass(frozen=True)
class ShortTermRotationCommand:
    as_of_date: date
    sector_level: int
    source_stage: str
    model_version: str | None = None

    def __post_init__(self):
        if type(self.as_of_date) is not date or self.sector_level not in (1, 2):
            raise ValueError("short_term_command_invalid")
        models = {
            "tushare": "v2_short_term_pit_v1",
            "akshare_baseline": "v2_short_term",
        }
        if self.source_stage not in models or self.model_version not in (
            None,
            models[self.source_stage],
        ):
            raise ValueError("short_term_source_model_invalid")
        object.__setattr__(self, "model_version", models[self.source_stage])


@dataclass(frozen=True)
class ShortTermRotationResult:
    rows: tuple[dict, ...]
    availability: str
    coverage_notes: tuple[str, ...]
    eligible_sector_count: int
    skipped_sector_count: int
    total_sector_count: int
    run_id: str | None = None
    input_fingerprint: str | None = None
    request_count: int = 0
    retry_count: int = 0
    source_stage: str | None = None
    model_version: str | None = None
    config_hash: str | None = None
    data_source: str | None = None
    membership_asof_mode: str | None = None


def run_short_term_rotation(command, *, persist=False):
    """Calculate one target day; insufficient evidence never writes a snapshot."""
    from .data_loader import load_short_term_inputs

    inputs = load_short_term_inputs(
        command.as_of_date, command.sector_level, command.source_stage
    )
    counts = [inputs.get("request_count", 0), inputs.get("retry_count", 0)]
    if not inputs["sectors"] or len(inputs["sessions"]) < 70:
        return ShortTermRotationResult(
            (),
            "not_available",
            ("window_or_scope_unavailable",),
            0,
            len(inputs["sectors"]),
            len(inputs["sectors"]),
            request_count=counts[0],
            retry_count=counts[1],
        )
    import numpy as np
    from data_ingestion.stock_listing_source import is_listed_on

    sessions = list(inputs["sessions"][-70:])
    all_bars = pd.DataFrame(inputs["sector_rows"])
    panels = {}
    if not all_bars.empty:
        published_codes = {sector["industry_code"] for sector in inputs["sectors"]}
        for code, group in all_bars.groupby("sector_code"):
            if code not in published_codes:
                continue
            frame = group.rename(columns={"trade_date": "date"}).sort_values("date")
            if history_ready(frame, command.as_of_date, sessions):
                panels[code] = frame.set_index("date").loc[sessions]
    if len(panels) < 20:
        return ShortTermRotationResult(
            (),
            "not_available",
            ("cross_section_or_window_insufficient",),
            0,
            len(inputs["sectors"]),
            len(inputs["sectors"]),
            request_count=counts[0],
            retry_count=counts[1],
        )
    closes = {
        code: pd.to_numeric(frame.close_idx, errors="coerce")
        for code, frame in panels.items()
    }
    normalized = [
        series / series.iloc[0] for series in closes.values() if series.iloc[0] > 0
    ]
    if len(normalized) < 20:
        return ShortTermRotationResult(
            (),
            "not_available",
            ("benchmark_insufficient",),
            0,
            len(inputs["sectors"]),
            len(inputs["sectors"]),
            request_count=counts[0],
            retry_count=counts[1],
        )
    benchmark = pd.concat(normalized, axis=1).mean(axis=1)
    market_amount = pd.concat(
        [
            pd.to_numeric(frame.total_amount, errors="coerce")
            for frame in panels.values()
        ],
        axis=1,
    ).sum(axis=1, min_count=1)
    latest_observed = {}
    for member in inputs["members"]:
        code = member["l2_code"]
        observed = member["source_observed_at"]
        if code not in latest_observed or observed > latest_observed[code]:
            latest_observed[code] = observed
    members = [
        m
        for m in inputs["members"]
        if m["source_observed_at"] == latest_observed[m["l2_code"]]
    ]
    prices = pd.DataFrame(inputs["prices"])
    rows = []
    for sector in inputs["sectors"]:
        code = sector["industry_code"]
        if code not in panels:
            continue
        frame = panels[code]
        selected = [
            m
            for m in members
            if m["l2_code" if command.sector_level == 2 else "l1_code"] == code
        ]
        candidate_members = {
            m["stock_code"]
            for m in selected
            if m["in_date"] <= command.as_of_date
            and (m["out_date"] is None or command.as_of_date < m["out_date"])
        }
        unknown_listing = candidate_members - set(inputs["listings"])
        child_codes = {
            child["industry_code"]
            for child in inputs.get("children", ())
            if child["parent_code"] == code
        }
        missing_children = child_codes - {member["l2_code"] for member in selected}
        membership_incomplete = command.sector_level == 1 and (
            not child_codes or bool(missing_children)
        )
        target_members = {
            m["stock_code"]
            for m in selected
            if m["in_date"] <= command.as_of_date
            and (m["out_date"] is None or command.as_of_date < m["out_date"])
            and m["stock_code"] in inputs["listings"]
            and is_listed_on(inputs["listings"][m["stock_code"]], command.as_of_date)
        }
        history = []
        if not prices.empty:
            for item in prices.loc[prices.stock_code.isin(target_members)].to_dict(
                "records"
            ):
                day, stock = item["trade_date"], item["stock_code"]
                eligible = is_listed_on(inputs["listings"][stock], day) and any(
                    m["stock_code"] == stock
                    and m["in_date"] <= day
                    and (m["out_date"] is None or day < m["out_date"])
                    for m in selected
                )
                history.append(
                    {
                        "code": stock,
                        "date": day,
                        "close": item["close_price"]
                        if item.get("rebuild_validation_status") == "valid"
                        else None,
                        "open": item["open_price"]
                        if item.get("rebuild_validation_status") == "valid"
                        else None,
                        "high": item["high_price"]
                        if item.get("rebuild_validation_status") == "valid"
                        else None,
                        "low": item["low_price"]
                        if item.get("rebuild_validation_status") == "valid"
                        else None,
                        "volume": item["volume"]
                        if item.get("rebuild_validation_status") == "valid"
                        else None,
                        "amount": item["amount"]
                        if item.get("rebuild_validation_status") == "valid"
                        else None,
                        "eligible": eligible,
                    }
                )
        valid = {
            item["code"]
            for item in history
            if item["date"] == command.as_of_date
            and item["eligible"]
            and all(
                pd.notna(item[field])
                for field in ("open", "close", "high", "low", "volume", "amount")
            )
        }
        features = sector_features(
            closes[code],
            benchmark,
            pd.to_numeric(frame.total_amount),
            market_amount,
            frame,
        )
        if history:
            features.update(
                member_breadth(pd.DataFrame(history), command.as_of_date, sessions)
            )
        for key in (
            "breadth_above_ma5",
            "breadth_new_high_5",
            "breadth_strong_1d",
            "breadth_weak_1d",
            "breadth_rvol_1d",
            "intraday_range",
            "ret_dispersion",
        ):
            features.setdefault(key, np.nan)
        denominator_notes = [
            f"{key}={value}"
            for key, value in features.items()
            if key.endswith("_valid_count")
        ]
        notes = []
        if not selected or membership_incomplete:
            notes.append("membership_unavailable")
        if unknown_listing:
            notes.append("listing_reference_missing")
        if target_members and len(valid) < len(target_members):
            notes.append("member_price_missing")
        observations = [sector.get("source_observed_at")] + [
            m.get("source_observed_at") for m in selected
        ]
        observations += [
            inputs["listings"][stock].observed_at for stock in target_members
        ]
        if any(
            observed is not None and observed.date() > command.as_of_date
            for observed in observations
        ):
            notes.append("observation_after_target")
        if any(
            value != "complete"
            for value in frame.get("coverage_status", pd.Series([None]))
        ):
            notes.append("sector_input_partial")
        if pd.isna(features.get("limit_up_ratio")) or pd.isna(
            features.get("limit_down_ratio")
        ):
            notes.append("limit_data_missing")
        rows.append(
            {
                **features,
                "sector_name": sector["industry_name"],
                "coverage_ratio": len(valid) / len(target_members)
                if target_members
                and selected
                and not unknown_listing
                and not membership_incomplete
                else np.nan,
                "eligible_member_count": len(target_members)
                if selected and not unknown_listing and not membership_incomplete
                else None,
                "valid_member_count": len(valid),
                "data_source": "tushare_sw_daily_v1",
                "source_observed_at": sector.get("source_observed_at"),
                "coverage_notes": notes + denominator_notes,
                "coverage_status": "partial" if notes else "complete",
            }
        )
    if len(rows) < 20:
        return ShortTermRotationResult(
            (),
            "not_available",
            ("cross_section_insufficient",),
            0,
            len(inputs["sectors"]),
            len(inputs["sectors"]),
            request_count=counts[0],
            retry_count=counts[1],
        )
    scored = score_panel(pd.DataFrame(rows))
    pairs = scored.apply(classify_labels, axis=1)
    scored["short_term_labels"] = pairs.map(lambda item: item[0])
    scored["short_term_intensity"] = pairs.map(lambda item: item[1])
    eligible = int(scored.score_eligible.sum())
    clean = scored.astype(object).where(pd.notna(scored), None).to_dict("records")
    from .short_term_store import (
        fingerprint_inputs,
        model_config_hash,
        persist_snapshot,
    )

    run_id = None
    fingerprint = fingerprint_inputs(inputs)
    if persist:
        if not eligible:
            raise ValueError("short_term_no_eligible_sectors")

        def recheck():
            current = load_short_term_inputs(
                command.as_of_date, command.sector_level, command.source_stage
            )
            counts[0] += current.get("request_count", 0)
            counts[1] += current.get("retry_count", 0)
            return fingerprint_inputs(current)

        run_id = persist_snapshot(
            command,
            scored,
            fingerprint,
            recheck,
            skipped_count=len(inputs["sectors"]) - eligible,
        )
    availability = (
        "not_available"
        if not eligible
        else (
            "available"
            if eligible == len(inputs["sectors"])
            and all(row["coverage_status"] == "complete" for row in clean)
            else "partial"
        )
    )
    notes = tuple(sorted({note for row in clean for note in row["coverage_notes"]}))
    if len(clean) < len(inputs["sectors"]):
        notes += ("sector_window_missing",)
    return ShortTermRotationResult(
        tuple(clean),
        availability,
        notes,
        eligible,
        len(inputs["sectors"]) - eligible,
        len(inputs["sectors"]),
        run_id,
        fingerprint,
        counts[0],
        counts[1],
        command.source_stage,
        command.model_version,
        model_config_hash(MODEL_CONFIG),
        "tushare_sw_daily_v1",
        "pit_listed_intersection",
    )


def main(argv=None):
    import argparse
    import json
    from dataclasses import asdict

    parser = argparse.ArgumentParser(description="短期板块轮动，默认预览")
    parser.add_argument("--as-of-date", required=True, type=date.fromisoformat)
    parser.add_argument("--level", required=True, type=int, choices=(1, 2))
    parser.add_argument(
        "--source-stage", required=True, choices=("tushare", "akshare_baseline")
    )
    parser.add_argument("--model-version")
    parser.add_argument("--csv-output")
    parser.add_argument("--execute", action="store_true")
    args = parser.parse_args(argv)
    command = ShortTermRotationCommand(
        args.as_of_date, args.level, args.source_stage, args.model_version
    )
    result = run_short_term_rotation(command, persist=args.execute)
    if args.csv_output and result.rows:
        pd.DataFrame(result.rows).to_csv(
            args.csv_output, index=False, encoding="utf-8-sig"
        )
    print(json.dumps(asdict(result), ensure_ascii=False, default=str))
    return 1 if result.availability == "not_available" else 0


if __name__ == "__main__":
    raise SystemExit(main())

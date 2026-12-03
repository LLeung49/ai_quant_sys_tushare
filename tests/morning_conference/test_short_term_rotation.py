"""Offline contracts for short-term calculations on fixed, shared input."""

import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from morning_conference.sector_rotation2 import short_term_rotation as short

FIXTURE = Path(__file__).parents[1] / "fixtures/c08/short_term_rotation.json"


def test_fixture_contains_nonconstant_70_day_cross_section():
    sample = json.loads(FIXTURE.read_text())
    assert len(sample["dates"]) == 70
    assert len(sample["sectors"]) == 20
    assert all(len(s["bars"]) == 70 for s in sample["sectors"])
    assert len({s["bars"][-1]["close"] for s in sample["sectors"]}) == 20


def test_same_input_legacy_return_and_volume_formula():
    sample = json.loads(FIXTURE.read_text())
    bars = sample["sectors"][0]["bars"]
    close = pd.Series([bar["close"] for bar in bars], dtype=float)
    amount = pd.Series([bar["amount"] for bar in bars], dtype=float)
    # Frozen old pure expressions: close[-1]/close[-2]-1 and amount[-1]/mean20.
    old_return = close.iloc[-1] / close.iloc[-2] - 1
    old_volume = amount.iloc[-1] / amount.iloc[-20:].mean()
    result = short.sector_price_features(close, amount)
    assert result["ret_1"] == pytest.approx(old_return)
    assert result["rvol_1_20"] == pytest.approx(old_volume)
    assert result["ret_1"] == pytest.approx(0.02)
    assert result["rvol_1_20"] == pytest.approx(2.0)


def test_missing_limits_are_unknown_not_zero_and_labels_respect_breadth():
    row = {
        "score_eligible": True,
        "rs_1": 0.01,
        "rs_5": 0.02,
        "ret_1": 0.02,
        "breadth_up": 12 / 22,
        "rvol_1_20": 2,
        "limit_up_ratio": np.nan,
        "limit_down_ratio": np.nan,
    }
    labels, intensity = short.classify_labels(row)
    assert "pulse_up" not in labels
    assert "volume_spike" in labels
    assert "limit_cluster" not in labels
    assert intensity == "mild"


def test_history_gate_requires_70_distinct_days_and_target():
    sample = json.loads(FIXTURE.read_text())
    bars = pd.DataFrame(sample["sectors"][0]["bars"])
    assert short.history_ready(bars, sample["dates"][-1])
    assert not short.history_ready(bars.iloc[1:], sample["dates"][-1])
    assert not short.history_ready(bars.iloc[:-1], sample["dates"][-1])


def test_member_windows_respect_membership_and_order():
    days = pd.date_range("2026-01-01", periods=20)
    rows = []
    for code, multiplier in (("A", 1), ("B", 2), ("C", 3), ("D", 4), ("E", 5)):
        for i, day in enumerate(days):
            rows.append(
                {
                    "code": code,
                    "date": day,
                    "close": 10 + i * multiplier,
                    "high": 11 + i * multiplier,
                    "low": 9 + i * multiplier,
                    "amount": 100 if i < 19 else 200,
                    "eligible": True,
                }
            )
    frame = pd.DataFrame(rows)
    a = short.member_breadth(frame, days[-1])
    b = short.member_breadth(frame.sample(frac=1, random_state=2), days[-1])
    assert a == b
    assert a["breadth_above_ma5"] == 1
    assert a["breadth_rvol_1d"] == 1
    # An entry on the last day cannot borrow pre-membership warmup.
    frame.loc[(frame.code == "E") & (frame.date < days[-1]), "eligible"] = False
    assert pd.isna(short.member_breadth(frame, days[-1])["breadth_above_ma5"])


def test_scoring_minimum_cross_section_and_missing_limits():
    rows = []
    for n in range(20):
        rows.append(
            {
                "coverage_ratio": 0.9,
                "rs_1": n / 1000,
                "rs_2": n / 500,
                "rvol_1_20": 1 + n / 20,
                "share_impulse_1d": 1 + n / 50,
                "breadth_above_ma5": n / 20,
                "breadth_new_high_5": n / 25,
                "breadth_strong_1d": n / 30,
                "breadth_rvol_1d": n / 40,
                "limit_up_ratio": np.nan,
                "limit_down_ratio": np.nan,
                "rs5_accel_1d": n / 100,
                "ma5_slope": n / 10,
            }
        )
    scored = short.score_panel(pd.DataFrame(rows))
    assert scored.limit_score.isna().all()
    assert scored.score_eligible.all()
    assert scored.short_term_composite_rank.iloc[-1] == 1
    assert not short.score_panel(pd.DataFrame(rows[:19])).score_eligible.any()


def test_history_rejects_gap_in_last_70_market_sessions():
    sample = json.loads(FIXTURE.read_text())
    bars = pd.DataFrame(sample["sectors"][0]["bars"])
    missing = bars.drop(index=35)
    older = bars.iloc[[0]].copy()
    older["date"] = "2026-01-01"
    missing = pd.concat([older, missing], ignore_index=True)
    assert not short.history_ready(missing, sample["dates"][-1], sample["dates"])


def test_sector_features_relative_strength_and_zero_amount():
    close = pd.Series([100.0] * 69 + [102.0])
    benchmark = pd.Series([100.0] * 69 + [101.0])
    amount = pd.Series([0.0] * 70)
    extras = pd.DataFrame(
        {
            "rise_count": [12] * 70,
            "fall_count": [10] * 70,
            "flat_count": [0] * 70,
            "limit_up": [None] * 70,
            "limit_down": [None] * 70,
        }
    )
    actual = short.sector_features(close, benchmark, amount, amount, extras)
    assert actual["rs_1"] == pytest.approx(0.01)
    assert actual["breadth_up"] == pytest.approx(12 / 22)
    assert pd.isna(actual["rvol_1_20"])
    assert pd.isna(actual["limit_up_ratio"])
    assert actual["streak_high_breadth"] == 5


def test_command_enforces_source_model_pair():
    from datetime import date

    cmd = short.ShortTermRotationCommand(date(2026, 12, 1), 2, "tushare")
    assert cmd.model_version == "v2_short_term_pit_v1"
    with pytest.raises(ValueError):
        short.ShortTermRotationCommand(date(2026, 12, 1), 2, "tushare", "v2_short_term")


def test_fingerprint_tracks_values_and_ignores_row_order():
    from morning_conference.sector_rotation2.short_term_store import input_fingerprint

    a = [{"sector": "A", "close": 10}, {"sector": "B", "close": 11}]
    assert input_fingerprint(a) == input_fingerprint(list(reversed(a)))
    assert input_fingerprint(a) != input_fingerprint(
        [a[0], {"sector": "B", "close": 12}]
    )


def test_member_missing_session_does_not_borrow_old_prices():
    days = pd.date_range("2026-01-01", periods=6)
    rows = [
        {
            "code": str(code),
            "date": day,
            "close": 10 + i,
            "high": 11 + i,
            "low": 9 + i,
            "amount": 100,
            "eligible": True,
        }
        for code in range(5)
        for i, day in enumerate(days)
        if i != 3
    ]
    result = short.member_breadth(pd.DataFrame(rows), days[-1], days)
    assert pd.isna(result["breadth_above_ma5"])


def test_drift_prevents_snapshot_writes(monkeypatch):
    from datetime import date
    from morning_conference.sector_rotation2 import short_term_store

    class Cursor:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def execute(self, sql, params):
            executed.append(sql)

        def executemany(self, sql, rows):
            executed.append(sql)

    class Connection:
        def cursor(self):
            return Cursor()

        def commit(self):
            pass

        def rollback(self):
            pass

        def close(self):
            pass

    executed = []
    monkeypatch.setattr(short_term_store, "get_connection", lambda: Connection())
    monkeypatch.setattr(
        short_term_store, "_require_source_database", lambda source: None
    )
    cmd = short.ShortTermRotationCommand(date(2026, 12, 1), 2, "tushare")
    frame = pd.DataFrame([{"sector_name": "A", "coverage_status": "partial"}])
    with pytest.raises(ValueError, match="short_term_input_changed"):
        short_term_store.persist_snapshot(cmd, frame, "before", lambda: "after")
    assert not any(
        "INSERT INTO sector_rotation_short_term_daily_snapshot" in sql
        for sql in executed
    )


def test_loader_requires_market_calendar_and_finite_target_window(monkeypatch):
    from datetime import date
    from morning_conference.sector_rotation2 import data_loader

    sample = json.loads(FIXTURE.read_text())
    days = tuple(date.fromisoformat(value) for value in sample["dates"])
    monkeypatch.setattr(data_loader, "_short_term_sessions", lambda target: days)
    monkeypatch.setattr(data_loader, "_require_source_database", lambda source: None)
    monkeypatch.setattr(data_loader, "execute_query", lambda sql, params=None: [])
    result = data_loader.load_short_term_inputs(days[-1], 2, "tushare")
    assert result["sessions"] == days
    assert result["sectors"] == []
    assert result["members"] == []
    assert result["prices"] == []


def test_empty_inputs_do_not_create_false_snapshot(monkeypatch):
    from datetime import date
    from morning_conference.sector_rotation2 import data_loader

    command = short.ShortTermRotationCommand(date(2026, 12, 1), 2, "tushare")
    monkeypatch.setattr(
        data_loader,
        "load_short_term_inputs",
        lambda *args: {
            "sessions": (),
            "sectors": (),
            "sector_rows": (),
            "members": (),
            "prices": (),
            "listings": {},
            "invalid_codes": (),
        },
    )
    result = short.run_short_term_rotation(command)
    assert result.availability == "not_available"
    assert not result.rows


def test_short_pipeline_scores_complete_synthetic_cross_section(monkeypatch):
    from datetime import date, datetime, timezone
    from data_ingestion.stock_listing_source import StockListingInterval
    from morning_conference.sector_rotation2 import data_loader

    fixture = json.loads(FIXTURE.read_text())
    days = tuple(date.fromisoformat(day) for day in fixture["dates"])
    sectors, sector_rows, members, prices, listings = [], [], [], [], {}
    observed = datetime(2020, 1, 1, tzinfo=timezone.utc)
    for i, item in enumerate(fixture["sectors"]):
        sc = f"{i:06}.SI"
        sectors.append(
            {
                "industry_code": sc,
                "industry_name": item["name"],
                "source_observed_at": observed,
            }
        )
        for b in item["bars"]:
            sector_rows.append(
                {
                    "sector_code": sc,
                    "trade_date": date.fromisoformat(b["date"]),
                    "close_idx": b["close"],
                    "total_amount": b["amount"],
                    "rise_count": 6,
                    "fall_count": 4,
                    "flat_count": 0,
                    "limit_up": None,
                    "limit_down": None,
                    "coverage_status": "complete",
                    "source_observed_at": observed,
                    "data_source": "tushare_sw_daily_v1",
                }
            )
        for k in range(5):
            code = f"{i * 5 + k:06}.SZ"
            listings[code] = StockListingInterval(
                code, date(2020, 1, 1), None, observed
            )
            members.append(
                {
                    "stock_code": code,
                    "l1_code": "parent",
                    "l2_code": sc,
                    "in_date": date(2020, 1, 1),
                    "out_date": None,
                    "source_observed_at": observed,
                }
            )
            for j, day in enumerate(days):
                price = 10 + j * (i + 1) / 1000 + k / 100
                prices.append(
                    {
                        "stock_code": code,
                        "trade_date": day,
                        "open_price": price,
                        "close_price": price,
                        "high_price": price + 1,
                        "low_price": price - 1,
                        "volume": 100,
                        "amount": 100 + j * (i + 1),
                        "rebuild_validation_status": "valid",
                    }
                )
    values = {
        "sessions": days,
        "sectors": sectors,
        "sector_rows": sector_rows,
        "members": members,
        "prices": prices,
        "listings": listings,
        "invalid_codes": [],
    }
    monkeypatch.setattr(data_loader, "load_short_term_inputs", lambda *args: values)
    result = short.run_short_term_rotation(
        short.ShortTermRotationCommand(days[-1], 2, "tushare")
    )
    assert len(result.rows) == 20
    assert result.total_sector_count == 20
    assert all(row["coverage_ratio"] == 1 for row in result.rows)
    assert result.eligible_sector_count > 0
    extra = [
        dict(
            bar,
            sector_code="unpublished",
            close_idx=bar["close_idx"] * (1 if i < 69 else 100),
        )
        for i, bar in enumerate(sector_rows[:70])
    ]
    values["sector_rows"] = sector_rows + extra
    with_extra = short.run_short_term_rotation(
        short.ShortTermRotationCommand(days[-1], 2, "tushare")
    )
    assert with_extra.rows[0]["rs_1"] == pytest.approx(result.rows[0]["rs_1"])
    values["sector_rows"] = sector_rows
    changed_members = [dict(member) for member in members]
    changed_members[0]["out_date"] = days[-1]
    values["members"] = changed_members
    changed = short.run_short_term_rotation(
        short.ShortTermRotationCommand(days[-1], 2, "tushare")
    )
    assert changed.rows[0]["eligible_member_count"] == 4
    assert changed.rows[0]["valid_member_count"] == 4
    values["members"] = members
    from morning_conference.sector_rotation2 import short_term_store

    saved = []

    def persist(command, frame, fingerprint, recheck, *, skipped_count=None):
        assert recheck() == fingerprint
        saved.append(len(frame))
        return "test-run"

    monkeypatch.setattr(short_term_store, "persist_snapshot", persist)
    short.run_short_term_rotation(
        short.ShortTermRotationCommand(days[-1], 2, "tushare"), persist=True
    )
    assert saved == [20]


def test_missing_listing_reference_never_counts_as_zero_membership(monkeypatch):
    from datetime import date, datetime, timezone
    from morning_conference.sector_rotation2 import data_loader

    sample = json.loads(FIXTURE.read_text())
    days = tuple(date.fromisoformat(value) for value in sample["dates"])
    observed = datetime(2020, 1, 1, tzinfo=timezone.utc)
    sectors = [
        {
            "industry_code": str(i),
            "industry_name": s["name"],
            "source_observed_at": observed,
        }
        for i, s in enumerate(sample["sectors"])
    ]
    sector_rows = [
        {
            "sector_code": str(i),
            "trade_date": date.fromisoformat(b["date"]),
            "close_idx": b["close"],
            "total_amount": b["amount"],
            "rise_count": 1,
            "fall_count": 1,
            "flat_count": 0,
            "limit_up": None,
            "limit_down": None,
        }
        for i, s in enumerate(sample["sectors"])
        for b in s["bars"]
    ]
    members = [
        {
            "stock_code": "000001.SZ",
            "l1_code": "parent",
            "l2_code": "0",
            "in_date": date(2020, 1, 1),
            "out_date": None,
            "source_observed_at": observed,
        }
    ]
    values = {
        "sessions": days,
        "sectors": sectors,
        "sector_rows": sector_rows,
        "members": members,
        "prices": [],
        "listings": {},
        "invalid_codes": [],
    }
    monkeypatch.setattr(data_loader, "load_short_term_inputs", lambda *args: values)
    result = short.run_short_term_rotation(
        short.ShortTermRotationCommand(days[-1], 2, "tushare")
    )
    row = next(
        row for row in result.rows if row["sector_name"] == sample["sectors"][0]["name"]
    )
    assert row["coverage_ratio"] is None
    assert row["eligible_member_count"] is None


def test_cli_defaults_to_preview(monkeypatch, capsys):
    seen = []

    def run(command, *, persist=False):
        seen.append((command, persist))
        return short.ShortTermRotationResult((), "not_available", ("missing",), 0, 0, 0)

    monkeypatch.setattr(short, "run_short_term_rotation", run)
    assert (
        short.main(
            ["--as-of-date", "2026-12-01", "--level", "2", "--source-stage", "tushare"]
        )
        == 1
    )
    assert not seen[0][1]
    assert "not_available" in capsys.readouterr().out


def test_input_fingerprint_changes_on_price_or_membership_change():
    from morning_conference.sector_rotation2.short_term_store import fingerprint_inputs

    facts = {
        "sessions": ["2026-12-01"],
        "sectors": [{"industry_code": "A"}],
        "sector_rows": [{"close_idx": 100}],
        "members": [{"stock_code": "a"}],
        "prices": [{"close_price": 10}],
        "listings": {},
        "invalid_codes": [],
    }
    changed = {**facts, "prices": [{"close_price": 11}]}
    assert fingerprint_inputs(facts) != fingerprint_inputs(changed)


# Frozen pure functions from bb0f96d493f6634a08a21750d96bcdd606231926.
def _safe_float(value):
    """把 Pandas 标量安全转换为 ``float``，缺失返回 NaN。"""
    if value is None:
        return float("nan")
    try:
        result = float(value)
    except (TypeError, ValueError):
        return float("nan")
    return result


def _previous_value(series, lag):
    """读取序列倒数第 ``lag`` 个有效值；越界或缺失返回 NaN。"""
    if lag <= 0 or len(series) <= lag:
        return float("nan")
    return _safe_float(series.iloc[-lag - 1])


def _relative_strength(close, benchmark_close, lookback):
    """计算 ``lookback`` 日累计相对强度 ``rs_n = sector_ret_n - bench_ret_n``。

    与 ``rs_1`` / ``rs_2`` 共用同一口径（基于 ``build_market_benchmark`` 的归一化基准），
    仅窗口不同；窗口不足或基准缺失返回 NaN。
    """
    if len(close) <= lookback or len(benchmark_close) <= lookback:
        return float("nan")
    sector_close_today = _safe_float(close.iloc[-1])
    sector_close_prev = _safe_float(close.iloc[-lookback - 1])
    bench_close_today = _safe_float(benchmark_close.iloc[-1])
    bench_close_prev = _safe_float(benchmark_close.iloc[-lookback - 1])
    if sector_close_prev <= 0 or bench_close_prev <= 0:
        return float("nan")
    sector_ret = sector_close_today / sector_close_prev - 1.0
    bench_ret = bench_close_today / bench_close_prev - 1.0
    return _safe_float(sector_ret - bench_ret)


def signed_percentile(series, minimum_count=20):
    """以对并列值安全的平均排名，将有效横截面映射到 [-1, 1]。

    常数列或样本过少时不存在可区分的排名信息，返回 NaN 而不是伪造为 0 分。

    参数:
        series: 单一交易日、以板块为索引的待标准化数值序列。
        minimum_count: 允许形成有效截面的最少非空板块数。
    返回:
        与输入索引一致的浮点序列；有效值映射至 [-1, 1]，无效位置为 NaN。
    """
    result = pd.Series(float("nan"), index=series.index, dtype="float64")
    valid = series.dropna()
    if len(valid) < minimum_count or valid.nunique() < 2:
        return result
    ranks = valid.rank(method="average")
    result.loc[valid.index] = 2.0 * (ranks - 1.0) / (len(valid) - 1.0) - 1.0
    return result


def weighted_available_mean(frame, weights, minimum_weight):
    """按可用列计算加权均值，并受最低有效权重约束。

    每个板块只对实际可用指标重新归一化；证据不足的行保持 NaN，
    后续不得获得综合排名。

    参数:
        frame: 行为板块、列为评分维度的特征 DataFrame。
        weights: 评分维度到原始权重的映射，键必须全部存在于 frame。
        minimum_weight: 单行参与综合评分所需的最小可用权重和。
    返回:
        与 frame 索引一致的加权均值序列；证据不足的行返回 NaN。
    异常:
        KeyError: weights 中任一评分维度不在 frame 列中时抛出。
    """
    columns = list(weights)
    missing = set(columns).difference(frame.columns)
    if missing:
        raise KeyError(f"Missing weighted columns: {sorted(missing)}")
    weight_series = pd.Series(weights, dtype="float64")
    available = frame[columns].notna()
    available_weight = available.mul(weight_series, axis=1).sum(axis=1)
    numerator = frame[columns].mul(weight_series, axis=1).sum(axis=1, min_count=1)
    result = numerator.div(available_weight.where(available_weight >= minimum_weight))
    return result.astype("float64")


def _score_group(frame, columns, minimum_count):
    """对一组原始指标做当日百分位标准化后等权合成。

    与 v1 的同款实现完全一致，但放在 v2 包内避免任何隐式依赖。
    """
    available = [column for column in columns if column in frame]
    if not available:
        return pd.Series(float("nan"), index=frame.index)
    normalized = pd.DataFrame(
        {
            column: signed_percentile(frame[column], minimum_count)
            for column in available
        }
    )
    return normalized.mean(axis=1, skipna=True).where(
        normalized.notna().sum(axis=1) >= 2
    )


def score_short_term_panel(panel, config):
    """计算五类短期评分、主评分与短期排名。

    参数:
        panel: 行为板块、列为原始特征的同日横截面 DataFrame。
        config: ``ModelConfigShortTerm`` 实例。
    返回:
        在 ``panel`` 副本上新增五类评分、``score_eligible``、``short_term_composite`` 与
        ``short_term_composite_rank`` 列的 DataFrame。
    """
    result = panel.copy()
    minimum = int(
        config.thresholds.get("rank_minimum_sectors", config.min_cross_section)
    )
    result["pulse_score"] = _score_group(result, ["rs_1", "rs_2"], minimum)
    for source, target in (
        ("rvol_1_20", "_log_rvol_1_20"),
        ("share_impulse_1d", "_log_share_impulse_1d"),
    ):
        result[target] = (
            np.log(result[source].where(result[source] > 0))
            if source in result
            else np.nan
        )
    result["volume_spike_score"] = _score_group(
        result, ["_log_rvol_1_20", "_log_share_impulse_1d"], minimum
    )
    result["breadth_spike_score"] = _score_group(
        result,
        [
            "breadth_above_ma5",
            "breadth_new_high_5",
            "breadth_strong_1d",
            "breadth_rvol_1d",
        ],
        minimum,
    )
    result["_limit_input"] = result["limit_up_ratio"].fillna(0) - result[
        "limit_down_ratio"
    ].fillna(0)
    result["limit_score"] = signed_percentile(result["_limit_input"], minimum)
    result["momentum_shift_score"] = _score_group(
        result, ["rs5_accel_1d", "ma5_slope"], minimum
    )
    weights = dict(config.score_weights)
    result["short_term_composite"] = weighted_available_mean(
        result, weights, float(config.score_minimum_weight)
    )
    result["score_eligible"] = result["short_term_composite"].notna()
    eligible = result["score_eligible"]
    result["short_term_composite_rank"] = result.loc[
        eligible, "short_term_composite"
    ].rank(ascending=False, method="min")
    return result.drop(
        columns=["_log_rvol_1_20", "_log_share_impulse_1d", "_limit_input"],
        errors="ignore",
    )


def classify_short_term_labels(row, config):
    """对单板块应用全部异动标签规则。

    返回:
        ``(labels_csv, intensity)``：标签为逗号分隔字符串或空串；强度取值
        ``intense`` / ``moderate`` / ``mild`` / ``none``。
    """
    if not bool(row.get("score_eligible", False)):
        return ("", "none")
    labels: list[str] = []
    pulse = config.pulse_thresholds()
    volume = config.volume_thresholds()
    limit = config.limit_thresholds()
    extreme = config.extreme_thresholds()
    rebound = config.rebound_thresholds()
    rs_1 = row.get("rs_1", float("nan"))
    breadth_up = row.get("breadth_up", float("nan"))
    if pd.notna(rs_1) and pd.notna(breadth_up):
        if rs_1 >= pulse["rs_min"] and breadth_up >= pulse["breadth_min"]:
            labels.append("pulse_up")
        if rs_1 <= -pulse["rs_min"] and breadth_up <= 1.0 - pulse["breadth_min"]:
            labels.append("pulse_down")
    if pd.notna(rs_1) and pd.notna(row.get("rs_5", float("nan"))):
        if rs_1 >= rebound["rs_min"] and row["rs_5"] < 0:
            labels.append("short_rebound_candidate")
        if rs_1 <= -rebound["rs_min"] and row["rs_5"] > 0:
            labels.append("short_breakdown_candidate")
    if (
        pd.notna(row.get("rvol_1_20", float("nan")))
        and row["rvol_1_20"] >= volume["rvol_min"]
    ):
        labels.append("volume_spike")
    elif (
        pd.notna(row.get("share_impulse_1d", float("nan")))
        and row["share_impulse_1d"] >= volume["share_impulse_min"]
    ):
        labels.append("volume_spike")
    limit_up_ratio = row.get("limit_up_ratio", float("nan"))
    limit_down_ratio = row.get("limit_down_ratio", float("nan"))
    if pd.notna(limit_up_ratio) and pd.notna(limit_down_ratio):
        if (
            limit_up_ratio >= limit["up_min"]
            and limit_down_ratio <= limit["down_max_for_cluster"]
        ):
            labels.append("limit_cluster")
        if (
            limit_down_ratio >= limit["down_min_for_panic"]
            and limit_up_ratio <= limit["up_max_for_panic"]
        ):
            labels.append("limit_panic")
    if pd.notna(row.get("ret_1", float("nan"))):
        if row["ret_1"] >= extreme["min_move"]:
            labels.append("extreme_up")
        if row["ret_1"] <= -extreme["min_move"]:
            labels.append("extreme_down")
    intensity = _intensity_for(row, labels, config)
    if not labels:
        return ("", "none")
    ordered = [label for label in SHORT_TERM_LABEL_PRIORITY if label in labels]
    return (",".join(ordered), intensity)


def _intensity_for(row, labels, config):
    """根据命中的标签与评分判定强度等级。"""
    if not labels:
        return "none"
    intense_set = {"limit_cluster", "limit_panic"}
    if any((label in intense_set for label in labels)):
        return "intense"
    threshold = config.intensity_thresholds()
    pulse_score = row.get("pulse_score", float("nan"))
    volume_score = row.get("volume_spike_score", float("nan"))
    if pd.notna(pulse_score) and pd.notna(volume_score):
        if (
            pulse_score >= threshold["intense_pulse_score"]
            and volume_score >= threshold["intense_volume_score"]
        ):
            return "intense"
    if (
        "pulse_up" in labels
        or "pulse_down" in labels
        or "extreme_up" in labels
        or ("extreme_down" in labels)
    ):
        return "moderate"
    return "mild"


SHORT_TERM_LABEL_PRIORITY = short.LABEL_PRIORITY


class FrozenConfig:
    min_cross_section = 20
    thresholds = {"rank_minimum_sectors": 20}
    score_minimum_weight = 0.60
    score_weights = {
        "pulse_score": 0.30,
        "volume_spike_score": 0.20,
        "breadth_spike_score": 0.20,
        "limit_score": 0.15,
        "momentum_shift_score": 0.15,
    }

    def pulse_thresholds(self):
        return {"rs_min": 0.005, "breadth_min": 0.55}

    def volume_thresholds(self):
        return {"rvol_min": 1.8, "share_impulse_min": 1.3}

    def limit_thresholds(self):
        return {
            "up_min": 0.05,
            "down_max_for_cluster": 0.01,
            "down_min_for_panic": 0.05,
            "up_max_for_panic": 0.01,
        }

    def extreme_thresholds(self):
        return {"min_move": 0.03}

    def rebound_thresholds(self):
        return {"rs_min": 0.01}

    def intensity_thresholds(self):
        return {"intense_pulse_score": 0.75, "intense_volume_score": 0.5}


def test_frozen_legacy_same_input_scoring_and_labels():
    rows = []
    fixture = json.loads(FIXTURE.read_text())
    for n, sector in enumerate(fixture["sectors"]):
        actual_ret = sector["bars"][-1]["close"] / sector["bars"][-2]["close"] - 1
        rows.append(
            {
                "coverage_ratio": 1.0,
                "rs_1": n / 1000,
                "rs_2": n / 500,
                "rs_5": n / 2000,
                "ret_1": actual_ret,
                "breadth_up": 0.4 + n / 100,
                "rvol_1_20": 1 + n / 20,
                "share_impulse_1d": 1 + n / 50,
                "breadth_above_ma5": n / 20,
                "breadth_new_high_5": n / 25,
                "breadth_strong_1d": n / 30,
                "breadth_rvol_1d": n / 40,
                "limit_up_ratio": n / 1000,
                "limit_down_ratio": n / 2000,
                "rs5_accel_1d": n / 100,
                "ma5_slope": n / 10,
            }
        )
    panel = pd.DataFrame(rows)
    old = score_short_term_panel(panel, FrozenConfig())
    current = short.score_panel(panel)
    for field in (
        "pulse_score",
        "volume_spike_score",
        "breadth_spike_score",
        "limit_score",
        "momentum_shift_score",
        "short_term_composite",
        "short_term_composite_rank",
    ):
        np.testing.assert_allclose(old[field], current[field], equal_nan=True)
    for idx in panel.index:
        assert classify_short_term_labels(
            old.loc[idx], FrozenConfig()
        ) == short.classify_labels(current.loc[idx])


def test_frozen_legacy_same_input_relative_strength():
    fixture = json.loads(FIXTURE.read_text())
    for sector in fixture["sectors"]:
        close = pd.Series([bar["close"] for bar in sector["bars"]])
        benchmark = pd.Series(np.linspace(100, 110, 70))
        amount = pd.Series([bar["amount"] for bar in sector["bars"]])
        extras = pd.DataFrame(
            {
                "rise_count": [5] * 70,
                "fall_count": [5] * 70,
                "flat_count": [0] * 70,
                "limit_up": [0] * 70,
                "limit_down": [0] * 70,
            }
        )
        calculated = short.sector_features(close, benchmark, amount, amount, extras)
        for n in (1, 2, 5):
            assert calculated[f"rs_{n}"] == pytest.approx(
                _relative_strength(close, benchmark, n)
            )


def test_fixture_sample_realizes_22_of_23_and_12_of_22():
    sample = json.loads(FIXTURE.read_text())
    last = sample["dates"][-1]
    rows = [row for row in sample["member_prices"] if row["date"] == last]
    previous = {
        row["code"]: row["close"]
        for row in sample["member_prices"]
        if row["date"] == sample["dates"][-2]
    }
    assert len(sample["members"]) == 23
    assert len(rows) == 22
    assert sum(row["close"] > previous[row["code"]] for row in rows) == 12
    assert len(rows) / len(sample["members"]) == pytest.approx(22 / 23)


def test_member_observation_selected_before_date_filter(monkeypatch):
    from datetime import date
    from morning_conference.sector_rotation2 import data_loader

    sample = json.loads(FIXTURE.read_text())
    days = tuple(date.fromisoformat(day) for day in sample["dates"])
    queries = []
    monkeypatch.setattr(data_loader, "_short_term_sessions", lambda target: days)
    monkeypatch.setattr(data_loader, "_require_source_database", lambda source: None)

    def query(sql, params=None):
        queries.append(sql)
        return []

    monkeypatch.setattr(data_loader, "execute_query", query)
    data_loader.load_short_term_inputs(days[-1], 2, "tushare")
    member_query = next(sql for sql in queries if "trade_sw_member_history" in sql)
    assert "MAX(source_observed_at)" in member_query
    assert "JOIN" in member_query


def test_preview_result_has_no_persistent_run_id():
    result = short.ShortTermRotationResult((), "not_available", (), 0, 0, 0)
    assert result.run_id is None
    assert result.input_fingerprint is None


def test_zero_baseline_does_not_crash_or_fake_scores(monkeypatch):
    from datetime import date
    from morning_conference.sector_rotation2 import data_loader

    fixture = json.loads(FIXTURE.read_text())
    days = tuple(date.fromisoformat(x) for x in fixture["dates"])
    sectors = [{"industry_code": str(i), "industry_name": str(i)} for i in range(20)]
    bars = [
        {"sector_code": str(i), "trade_date": day, "close_idx": 0, "total_amount": 0}
        for i in range(20)
        for day in days
    ]
    inputs = {
        "sessions": days,
        "sectors": sectors,
        "sector_rows": bars,
        "members": [],
        "prices": [],
        "listings": {},
        "invalid_codes": [],
    }
    monkeypatch.setattr(data_loader, "load_short_term_inputs", lambda *args: inputs)
    result = short.run_short_term_rotation(
        short.ShortTermRotationCommand(days[-1], 2, "tushare")
    )
    assert result.availability == "not_available"


def test_each_member_metric_exposes_its_own_denominator():
    days = pd.date_range("2026-01-01", periods=20)
    rows = [
        {
            "code": str(code),
            "date": day,
            "close": 10 + i,
            "high": 11 + i,
            "low": 9 + i,
            "amount": 100,
            "eligible": True,
        }
        for code in range(5)
        for i, day in enumerate(days)
    ]
    frame = pd.DataFrame(rows)
    frame.loc[(frame.code == "0") & (frame.date == days[-3]), "amount"] = None
    result = short.member_breadth(frame, days[-1], days)
    assert result["breadth_above_ma5_valid_count"] == 5
    assert result["breadth_rvol_1d_valid_count"] == 4
    assert pd.isna(result["breadth_rvol_1d"])


def _streak(flag_series, max_days):
    """从序列末尾向前数连续 ``True`` 的天数，上限 ``max_days``。

    入参允许为 ``None``、空 ``Series``、单值；非 ``Series`` 输入会被强制转换，
    避免调用方传错类型时崩溃。
    """
    if flag_series is None:
        return 0
    if not isinstance(flag_series, pd.Series):
        flag_series = pd.Series([bool(flag_series)])
    if flag_series.empty:
        return 0
    streak = 0
    for value in flag_series.iloc[::-1]:
        if bool(value):
            streak += 1
            if streak >= max_days:
                return max_days
        else:
            break
    return streak


def calculate_sector_short_term_features(
    close,
    benchmark_close,
    amount,
    benchmark_amount,
    member_amount_history,
    config,
    sector_daily_extras=None,
):
    """计算单个板块的短期原始特征。

    参数:
        close: 按交易日升序的板块收盘指数序列。
        benchmark_close: 同期市场基准收盘序列。
        amount: 板块成交额序列。
        benchmark_amount: 市场基准成交额序列。
        member_amount_history: 含 ``stock_code``、``trade_date``、``amount``、``close``
            （可选 high/low）的个股面板；缺省时 ``breadth_above_ma5`` 等需要个股的字段返回 NaN。
        config: ``ModelConfigShortTerm`` 实例。
        sector_daily_extras: 板块日线的扩展列，至少含 ``limit_up``、``limit_down``、
            ``rise_count``、``fall_count``、``flat_count``；缺省时涨跌停与上涨广度返回 NaN。
    返回:
        与计划文档 §4 对齐的字段字典；任何窗口不足时对应字段为 NaN。
    """
    streak_cap = int(config.streak_max_days)
    ret_1 = (
        _safe_float(close.iloc[-1] / _previous_value(close, 1) - 1.0)
        if len(close) >= 2
        else float("nan")
    )
    ret_2 = (
        _safe_float(close.iloc[-1] / _previous_value(close, 2) - 1.0)
        if len(close) >= 3
        else float("nan")
    )
    ret_3 = (
        _safe_float(close.iloc[-1] / _previous_value(close, 3) - 1.0)
        if len(close) >= 4
        else float("nan")
    )
    rs_1 = _relative_strength(close, benchmark_close, lookback=1)
    rs_2 = _relative_strength(close, benchmark_close, lookback=2)
    rs_5 = _relative_strength(close, benchmark_close, lookback=5)
    rs5_accel_1d = float("nan")
    if len(close) >= 6 and len(benchmark_close) >= 6:
        rs5_today = _relative_strength(close, benchmark_close, lookback=5)
        rs5_yesterday = _relative_strength(
            close.iloc[:-1], benchmark_close.iloc[:-1], lookback=5
        )
        if not np.isnan(rs5_today) and (not np.isnan(rs5_yesterday)):
            rs5_accel_1d = _safe_float(rs5_today - rs5_yesterday)
    ma5 = (
        close.rolling(5, min_periods=5).mean()
        if len(close) >= 5
        else pd.Series(dtype=float)
    )
    ma5_slope = (
        _safe_float(ma5.iloc[-1] - ma5.iloc[-2]) if len(ma5) >= 2 else float("nan")
    )
    rvol_1_20 = float("nan")
    rvol_1_60 = float("nan")
    amount_share_today = float("nan")
    share_impulse_1d = float("nan")
    if len(amount) >= 20 and len(benchmark_amount) >= 20:
        baseline_20 = amount.iloc[-20:].mean()
        if pd.notna(baseline_20) and baseline_20 > 0:
            rvol_1_20 = _safe_float(amount.iloc[-1] / baseline_20)
        market_baseline_20 = benchmark_amount.iloc[-20:].mean()
        if pd.notna(market_baseline_20) and market_baseline_20 > 0:
            amount_share_today = _safe_float(amount.iloc[-1] / market_baseline_20)
    if len(amount) >= 21 and len(benchmark_amount) >= 21:
        today_share = _safe_float(amount.iloc[-1] / benchmark_amount.iloc[-1])
        yesterday_share = _safe_float(amount.iloc[-2] / benchmark_amount.iloc[-2])
        if today_share > 0 and yesterday_share > 0:
            share_impulse_1d = _safe_float(today_share / yesterday_share)
    if len(amount) >= 60 and len(benchmark_amount) >= 60:
        baseline_60 = amount.iloc[-60:].mean()
        if pd.notna(baseline_60) and baseline_60 > 0:
            rvol_1_60 = _safe_float(amount.iloc[-1] / baseline_60)
    if len(close) >= 2:
        ret_series = close.pct_change().iloc[1:]
        streak_pos_ret = _streak(ret_series > 0, streak_cap)
    else:
        streak_pos_ret = 0
    limit_up_ratio = float("nan")
    limit_down_ratio = float("nan")
    streak_top_limit_up = 0
    breadth_up = float("nan")
    streak_high_breadth = 0
    if sector_daily_extras is not None and (not sector_daily_extras.empty):
        latest = sector_daily_extras.iloc[-1]
        total_house = (
            float(latest.get("rise_count", 0) or 0)
            + float(latest.get("fall_count", 0) or 0)
            + float(latest.get("flat_count", 0) or 0)
        )
        if total_house > 0:
            limit_up = float(latest.get("limit_up", 0) or 0)
            limit_down = float(latest.get("limit_down", 0) or 0)
            limit_up_ratio = _safe_float(limit_up / total_house)
            limit_down_ratio = _safe_float(limit_down / total_house)
            rise_count = float(latest.get("rise_count", 0) or 0)
            breadth_up = _safe_float(rise_count / total_house)
        rise_history = pd.to_numeric(
            sector_daily_extras.get("rise_count"), errors="coerce"
        ).fillna(0)
        flat_history = pd.to_numeric(
            sector_daily_extras.get("flat_count"), errors="coerce"
        ).fillna(0)
        fall_history = pd.to_numeric(
            sector_daily_extras.get("fall_count"), errors="coerce"
        ).fillna(0)
        denom_history = rise_history + flat_history + fall_history
        high_breadth_history = (
            rise_history / denom_history.where(denom_history > 0) > 0.5
        )
        streak_high_breadth = _streak(high_breadth_history.fillna(False), streak_cap)
        limit_up_history = pd.to_numeric(
            sector_daily_extras.get("limit_up"), errors="coerce"
        ).fillna(0)
        streak_top_limit_up = _streak(limit_up_history >= 1, streak_cap)
    breadth_features = _calculate_member_breadth_features(
        member_amount_history, streak_cap, int(config.min_member_samples)
    )
    result: dict[str, float] = {
        "ret_1": ret_1,
        "ret_2": ret_2,
        "ret_3": ret_3,
        "rs_1": rs_1,
        "rs_2": rs_2,
        "rs_5": rs_5,
        "rs5_accel_1d": rs5_accel_1d,
        "ma5_slope": ma5_slope,
        "rvol_1_20": rvol_1_20,
        "rvol_1_60": rvol_1_60,
        "amount_share_today": amount_share_today,
        "share_impulse_1d": share_impulse_1d,
        "breadth_up": breadth_up,
        "limit_up_ratio": limit_up_ratio,
        "limit_down_ratio": limit_down_ratio,
        "streak_pos_ret": float(streak_pos_ret),
        "streak_high_breadth": float(streak_high_breadth),
        "streak_top_limit_up": float(streak_top_limit_up),
    }
    result.update(breadth_features)
    return result


def _calculate_member_breadth_features(
    member_amount_history, streak_cap, min_member_samples
):
    """根据个股面板计算短期广度 4 项 + intraday_range / ret_dispersion。

    返回:
        包含 ``breadth_above_ma5`` / ``breadth_new_high_5`` / ``breadth_strong_1d`` /
        ``breadth_weak_1d`` / ``breadth_rvol_1d`` / ``intraday_range`` / ``ret_dispersion``
        的字典；个股面板不足时返回空值。
    """
    empty: dict[str, float] = {
        "breadth_above_ma5": float("nan"),
        "breadth_new_high_5": float("nan"),
        "breadth_strong_1d": float("nan"),
        "breadth_weak_1d": float("nan"),
        "breadth_rvol_1d": float("nan"),
        "intraday_range": float("nan"),
        "ret_dispersion": float("nan"),
    }
    if member_amount_history is None or member_amount_history.empty:
        return empty
    history = member_amount_history.copy()
    history["trade_date"] = pd.to_datetime(history["trade_date"])
    history = history.sort_values(["stock_code", "trade_date"])
    latest_date = history["trade_date"].max()
    today = history[history["trade_date"] == latest_date].dropna(subset=["close"])
    today_count = len(today)
    if today_count < min_member_samples:
        result = {
            key: float("nan")
            for key in (
                "breadth_above_ma5",
                "breadth_new_high_5",
                "breadth_strong_1d",
                "breadth_weak_1d",
                "breadth_rvol_1d",
            )
        }
    else:
        history["ret_1"] = history.groupby("stock_code")["close"].pct_change()
        today = today.copy()
        today["ret_1"] = today["close"].pct_change()
        ma5 = today["close"].rolling(5, min_periods=5).mean()
        new_high5 = today["close"].rolling(5, min_periods=5).max()
        amount_ma20 = today["amount"].rolling(20, min_periods=5).mean()
        result = {
            "breadth_above_ma5": _safe_float(
                (today["close"] > ma5).sum() / today_count
            ),
            "breadth_new_high_5": _safe_float(
                (today["close"] >= new_high5).sum() / today_count
            ),
            "breadth_strong_1d": _safe_float(
                (today["ret_1"] > 0.05).sum() / today_count
            ),
            "breadth_weak_1d": _safe_float(
                (today["ret_1"] < -0.05).sum() / today_count
            ),
            "breadth_rvol_1d": _safe_float(
                (today["amount"] / amount_ma20 > 1.5).sum() / today_count
            ),
        }
    intraday_range = float("nan")
    if {"high_price", "low_price"}.issubset(history.columns):
        latest_day = history[history["trade_date"] == latest_date].dropna(
            subset=["close", "high_price", "low_price"]
        )
        if len(latest_day) >= min_member_samples:
            intraday_range = _safe_float(
                (
                    (latest_day["high_price"] - latest_day["low_price"])
                    / latest_day["close"]
                ).mean()
            )
    ret_dispersion = float("nan")
    today_ret = today.get("ret_1") if today_count >= min_member_samples else None
    if today_ret is not None and today_ret.notna().any():
        ret_dispersion = _safe_float(today_ret.std())
    result.update({"intraday_range": intraday_range, "ret_dispersion": ret_dispersion})
    return result


def test_frozen_legacy_all_sector_price_and_volume_features():
    fixture = json.loads(FIXTURE.read_text())
    benchmark = pd.Series(np.linspace(100, 115, 70))
    market_amount = pd.Series(np.linspace(20000, 25000, 70))
    extras = pd.DataFrame(
        {
            "rise_count": [12] * 70,
            "fall_count": [10] * 70,
            "flat_count": [0] * 70,
            "limit_up": [1] * 70,
            "limit_down": [0] * 70,
        }
    )

    class Config:
        streak_max_days = 5
        min_member_samples = 5

    for sector in fixture["sectors"]:
        close = pd.Series([bar["close"] for bar in sector["bars"]])
        amount = pd.Series([bar["amount"] for bar in sector["bars"]])
        old = calculate_sector_short_term_features(
            close, benchmark, amount, market_amount, None, Config(), extras
        )
        current = short.sector_features(close, benchmark, amount, market_amount, extras)
        for key in (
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
            "limit_up_ratio",
            "limit_down_ratio",
            "streak_pos_ret",
            "streak_high_breadth",
            "streak_top_limit_up",
        ):
            assert current[key] == pytest.approx(old[key]), key


def test_config_hash_changes_when_threshold_changes():
    from morning_conference.sector_rotation2.short_term_store import model_config_hash

    a = {"weights": {"pulse": 0.3}, "minimum_weight": 0.6}
    b = {"weights": {"pulse": 0.3}, "minimum_weight": 0.7}
    assert model_config_hash(a) != model_config_hash(b)
    assert model_config_hash(a) == model_config_hash(
        {"minimum_weight": 0.6, "weights": {"pulse": 0.3}}
    )


@pytest.mark.parametrize(
    "updates,label",
    [
        ({"rs_1": 0.005, "breadth_up": 0.55}, "pulse_up"),
        ({"rs_1": -0.005, "breadth_up": 0.45}, "pulse_down"),
        ({"ret_1": 0.03}, "extreme_up"),
        ({"ret_1": -0.03}, "extreme_down"),
        ({"limit_up_ratio": 0.05, "limit_down_ratio": 0.01}, "limit_cluster"),
        ({"limit_up_ratio": 0.01, "limit_down_ratio": 0.05}, "limit_panic"),
        ({"rvol_1_20": 1.8}, "volume_spike"),
        ({"rs_1": 0.01, "rs_5": -0.01}, "short_rebound_candidate"),
        ({"rs_1": -0.01, "rs_5": 0.01}, "short_breakdown_candidate"),
    ],
)
def test_label_threshold_boundaries(updates, label):
    row = {
        "score_eligible": True,
        "rs_1": 0,
        "rs_5": 0,
        "breadth_up": 0.5,
        "ret_1": 0,
        "rvol_1_20": 1,
        "share_impulse_1d": 1,
        "limit_up_ratio": 0,
        "limit_down_ratio": 0,
    }
    row.update(updates)
    labels, _ = short.classify_labels(row)
    assert label in labels.split(",")


def test_documented_legacy_float_boundary_difference():
    row = pd.Series(
        {
            "score_eligible": True,
            "rs_1": -0.005,
            "rs_5": 0,
            "breadth_up": 0.45,
            "ret_1": 0,
            "rvol_1_20": 1,
            "share_impulse_1d": 1,
            "limit_up_ratio": 0,
            "limit_down_ratio": 0,
        }
    )
    old, _ = classify_short_term_labels(row, FrozenConfig())
    current, _ = short.classify_labels(row)
    assert "pulse_down" not in old.split(",")
    assert "pulse_down" in current.split(",")


def test_low_coverage_sector_cannot_change_other_sector_scores():
    rows = []
    for n in range(21):
        rows.append(
            {
                "coverage_ratio": 0.9 if n < 20 else 0.5,
                "rs_1": n / 1000,
                "rs_2": n / 500,
                "rvol_1_20": 1 + n / 20,
                "share_impulse_1d": 1 + n / 50,
                "breadth_above_ma5": n / 20,
                "breadth_new_high_5": n / 25,
                "breadth_strong_1d": n / 30,
                "breadth_rvol_1d": n / 40,
                "limit_up_ratio": n / 1000,
                "limit_down_ratio": n / 2000,
                "rs5_accel_1d": n / 100,
                "ma5_slope": n / 10,
            }
        )
    base = short.score_panel(pd.DataFrame(rows[:20]))
    extra = short.score_panel(pd.DataFrame(rows))
    np.testing.assert_allclose(
        base.short_term_composite, extra.short_term_composite.iloc[:20]
    )
    assert not extra.score_eligible.iloc[-1]


def test_loader_isolates_few_unknown_listings_and_rejects_excess(monkeypatch):
    from datetime import date
    from data_ingestion import stock_listing_source
    from morning_conference.sector_rotation2 import data_loader

    days = tuple(
        date.fromisoformat(day) for day in json.loads(FIXTURE.read_text())["dates"]
    )
    monkeypatch.setattr(data_loader, "_short_term_sessions", lambda target: days)
    monkeypatch.setattr(data_loader, "_require_source_database", lambda source: None)
    members = [{"stock_code": f"{i:06d}.SZ"} for i in range(200)]
    monkeypatch.setattr(
        data_loader,
        "execute_query",
        lambda sql, params=None: members if "trade_sw_member_history" in sql else [],
    )

    class Listings(dict):
        unresolved_codes = ("000000.SZ",)

    monkeypatch.setattr(
        stock_listing_source,
        "fetch_stock_listing_intervals",
        lambda codes, allow_incomplete=False: Listings(),
    )
    result = data_loader.load_short_term_inputs(days[-1], 2, "tushare")
    assert result["unresolved_listing_codes"] == ("000000.SZ",)
    Listings.unresolved_codes = ("000000.SZ", "000001.SZ")
    with pytest.raises(ValueError, match="listing_reference_excessive_unknown"):
        data_loader.load_short_term_inputs(days[-1], 2, "tushare")

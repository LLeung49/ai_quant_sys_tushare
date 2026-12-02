from datetime import date

import pandas as pd

from morning_conference.sector_rotation2.medium_term_rotation import (
    DEFAULT_CONFIG,
    MediumTermRotationQuery,
    apply_lifecycle_v0,
    apply_phase_history,
    build_feature_panel,
    calculate_price_features,
    load_medium_term_rotation,
    persist_rotation_snapshot,
    score_feature_panel,
)
from morning_conference.sector_rotation2 import data_loader


def test_query_rejects_invalid_level_and_source():
    for kwargs in ({"sector_level": 3}, {"source_stage": "mixed"}):
        values = dict(
            as_of_date=date(2026, 11, 19), sector_level=2, source_stage="tushare"
        )
        values.update(kwargs)
        try:
            MediumTermRotationQuery(**values)
        except ValueError:
            pass
        else:
            raise AssertionError("invalid query accepted")


def test_rs_requires_effective_windows():
    short = pd.Series(range(1, 60), dtype=float)
    assert pd.isna(calculate_price_features(short, short)["rs_60"])
    close = pd.Series([100 + i for i in range(61)], dtype=float)
    benchmark = pd.Series([100 + i / 2 for i in range(61)], dtype=float)
    result = calculate_price_features(close, benchmark)
    assert result["rs_5"] > 0 and result["rs_20"] > 0 and result["rs_60"] > 0


def test_v1_scoring_requires_twenty_sectors_and_fixed_weights():
    columns = {
        name: [i / 10 for i in range(20)]
        for name in (
            "rs_5",
            "rs_20",
            "rs_60",
            "distance_ma20",
            "distance_ma60",
            "ma20_slope",
            "rs20_accel",
            "ma20_accel",
            "macd_hist_delta",
            "breadth_up",
            "breadth_above_ma20",
            "breadth_new_high_20",
            "breadth_rvol",
        )
    }
    scored = score_feature_panel(pd.DataFrame(columns), DEFAULT_CONFIG)
    assert scored["score_eligible"].all()
    assert scored.iloc[-1]["composite_rank"] == 1
    assert DEFAULT_CONFIG.score_weights == {
        "trend_level_score": 0.45,
        "velocity_score": 0.25,
        "acceleration_score": 0.15,
        "participation_score": 0.15,
    }
    assert not score_feature_panel(pd.DataFrame(columns).iloc[:19], DEFAULT_CONFIG)[
        "score_eligible"
    ].any()


def test_phase_uses_only_prior_rows_and_two_of_three_confirmation():
    current = pd.DataFrame(
        {
            "velocity_score": [0.8],
            "acceleration_score": [0.8],
            "participation_score": [0.5],
            "rs_5": [0.2],
            "distance_ma20": [0.2],
            "breadth_up": [0.6],
            "share_impulse": [1.2],
            "composite_rank": [1],
        },
        index=["A"],
    )
    history = pd.DataFrame(
        {
            "sector_name": ["A", "A"],
            "as_of_date": [date(2026, 11, 17), date(2026, 11, 18)],
            "phase_raw": ["neutral", "accel_up"],
            "phase_confirmed": ["neutral", "neutral"],
            "phase_age": [1, 2],
            "velocity_score": [0, 0.5],
            "composite_rank": [3, 2],
        }
    )
    result = apply_phase_history(current, history, DEFAULT_CONFIG)
    assert result.loc["A", "phase_confirmed"] == "accel_up"


def test_lifecycle_does_not_change_score():
    frame = pd.DataFrame(
        {
            "score_eligible": [True],
            "phase_confirmed": ["accel_up"],
            "phase_raw": ["accel_up"],
            "participation_score": [0.4],
            "rank_change_1d": [1],
            "top10_days_20": [2],
            "base_score": [0.7],
            "composite_score": [0.7],
            "composite_rank": [1],
        },
        index=["A"],
    )
    result = apply_lifecycle_v0(frame)
    assert result.loc["A", "lifecycle_state"] == "trending"
    assert result.loc["A", "composite_score"] == 0.7


def test_feature_panel_keeps_partial_coverage_and_nulls():
    dates = pd.date_range("2026-08-27", periods=61, freq="B")
    frame = pd.DataFrame(
        {
            "close": [100 + i for i in range(61)],
            "amount": [1000 + i for i in range(61)],
            "stock_count": [23] * 61,
            "kline_stock_count": [22] * 61,
            "rise_count": [12] * 61,
            "fall_count": [10] * 61,
            "flat_count": [0] * 61,
            "coverage_status": ["partial"] * 61,
            "data_source": ["tushare_sw_daily_v1"] * 61,
            "source_observed_at": [dates[-1]] * 61,
        },
        index=dates,
    )
    features = build_feature_panel({f"S{i:02d}": frame for i in range(20)})
    assert len(features) == 20
    assert features.iloc[0]["coverage_ratio"] == 22 / 23
    assert pd.isna(features.iloc[0]["breadth_above_ma20"])


def test_feature_panel_does_not_use_incomplete_breadth_denominator():
    dates = pd.date_range("2026-08-27", periods=61, freq="B")
    frame = pd.DataFrame(
        {
            "close": range(100, 161),
            "amount": range(1000, 1061),
            "stock_count": [23] * 61,
            "kline_stock_count": [22] * 61,
            "rise_count": [12] * 61,
            "fall_count": [10] * 60 + [None],
            "flat_count": [0] * 61,
            "coverage_status": ["partial"] * 61,
            "data_source": ["tushare_sw_daily_v1"] * 61,
            "source_observed_at": [dates[-1]] * 61,
        },
        index=dates,
    )
    features = build_feature_panel({"A": frame})
    assert pd.isna(features.loc["A", "breadth_up"])


def test_history_loader_uses_only_prior_succeeded_same_source_rows(monkeypatch):
    captured = {}

    def fake_query(sql, params):
        captured["sql"] = sql
        captured["params"] = params
        return [
            {
                "sector_name": "A",
                "as_of_date": date(2026, 11, day),
                "phase_raw": "accel_up",
                "phase_confirmed": "neutral",
                "phase_age": day,
                "composite_rank": 1,
                "lifecycle_state": "neutral",
                "lifecycle_age": day,
            }
            for day in range(1, 22)
        ]

    monkeypatch.setattr(data_loader, "execute_query", fake_query)
    monkeypatch.setattr(
        data_loader,
        "_connection_options",
        lambda: {"database": "ai_quant_sys_tushare"},
    )
    history = data_loader.load_rotation_history(
        level=2, end_date="2026-11-22", model_version="v1", source_stage="tushare"
    )
    assert "r.status=%s" in captured["sql"]
    assert "s.as_of_date<%s" in captured["sql"]
    assert captured["params"] == (
        "succeeded",
        "2026-11-22",
        2,
        "v1",
        "tushare",
    )
    assert list(history["as_of_date"]) == [date(2026, 11, day) for day in range(2, 22)]


def test_loaders_reject_wrong_physical_source_database(monkeypatch):
    monkeypatch.setattr(
        data_loader,
        "_connection_options",
        lambda: {"database": "ai_quant_sys_tushare"},
    )
    for call in (
        lambda: data_loader.load_sector_panel(2, "2026-11-19", "akshare_baseline"),
        lambda: data_loader.load_rotation_history(
            level=2,
            end_date="2026-11-19",
            model_version="v1",
            source_stage="akshare_baseline",
        ),
    ):
        try:
            call()
        except ValueError as error:
            assert str(error) == "akshare_baseline_schema_required"
        else:
            raise AssertionError("cross-source database accepted")


def test_persistence_rejects_wrong_physical_source_database(monkeypatch):
    monkeypatch.setattr(
        data_loader,
        "_connection_options",
        lambda: {"database": "ai_quant_sys_tushare"},
    )
    try:
        persist_rotation_snapshot(
            MediumTermRotationQuery(date(2026, 11, 19), 2, "akshare_baseline"),
            pd.DataFrame(),
            "akshare_legacy_equal_weight_v1",
        )
    except ValueError as error:
        assert str(error) == "akshare_baseline_schema_required"
    else:
        raise AssertionError("cross-source persistence accepted")


def test_service_returns_not_available_for_current_one_day_scope(monkeypatch):
    monkeypatch.setattr(
        "morning_conference.sector_rotation2.data_loader.load_sector_panel",
        lambda *args: {},
    )
    result = load_medium_term_rotation(
        MediumTermRotationQuery(date(2026, 11, 19), 2, "tushare")
    )
    assert result.availability == "not_available"


def test_service_applies_prior_snapshot_history(monkeypatch):
    dates = pd.date_range("2026-08-27", periods=61, freq="B")
    panel = {}
    for number in range(20):
        panel[f"S{number:02d}"] = pd.DataFrame(
            {
                "close": [100 + number + day * (number + 1) / 20 for day in range(61)],
                "amount": [1000 + number * 10 + day for day in range(61)],
                "stock_count": [20] * 61,
                "kline_stock_count": [20] * 61,
                "rise_count": [12] * 61,
                "fall_count": [8] * 61,
                "flat_count": [0] * 61,
                "coverage_status": ["complete"] * 61,
                "data_source": ["tushare_sw_daily_v1"] * 61,
                "source_observed_at": [dates[-1]] * 61,
            },
            index=dates,
        )
    history = pd.DataFrame(
        {
            "sector_name": [f"S{number:02d}" for number in range(20)],
            "as_of_date": [date(2026, 11, 18)] * 20,
            "phase_raw": ["neutral"] * 20,
            "phase_confirmed": ["neutral"] * 20,
            "phase_age": [4] * 20,
            "composite_rank": list(range(1, 21)),
            "lifecycle_state": ["neutral"] * 20,
            "lifecycle_age": [4] * 20,
        }
    )
    monkeypatch.setattr(data_loader, "load_sector_panel", lambda *args: panel)
    monkeypatch.setattr(data_loader, "load_rotation_history", lambda **kwargs: history)
    result = load_medium_term_rotation(
        MediumTermRotationQuery(date(2026, 11, 19), 2, "tushare")
    )
    assert result.rows
    assert all(row["phase_age"] >= 5 for row in result.rows)


def test_sector_panel_excludes_stale_history_without_target_date(monkeypatch):
    monkeypatch.setattr(data_loader, "_require_source_database", lambda *_: None)
    rows = [
        {"sector_name": name, "trade_date": day, "close": 1, "amount": 1}
        for name, days in (
            ("current", ("2026-11-19", "2026-12-01")),
            ("stale", ("2026-11-18", "2026-11-19")),
        )
        for day in days
    ]
    monkeypatch.setattr(data_loader, "execute_query", lambda *_: rows)
    panel = data_loader.load_sector_panel(2, "2026-12-01", "tushare", 2)
    assert set(panel) == {"current"}

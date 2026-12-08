"""Frozen legacy divergence boundaries for the pattern radar."""

import importlib.util
import sys
import types
from pathlib import Path

import numpy as np
import pandas as pd
import pytest


@pytest.fixture
def radar(monkeypatch):
    names = types.ModuleType("pattern_detection.instrument_names")
    names.get_scan_names = lambda codes: {}
    monkeypatch.setitem(sys.modules, names.__name__, names)
    path = Path(__file__).parents[2] / "src/pattern_detection/9-形态选股雷达.py"
    spec = importlib.util.spec_from_file_location("c03_radar_algorithm", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize(
    ("previous", "recent", "expected"),
    [
        (-2.0, -1.8, True),
        (-20.0, -19.0, False),
        (0.0, -0.5, False),
        (float("nan"), -0.5, False),
    ],
)
def test_divergence_improvement_and_invalid_denominator(
    radar, previous, recent, expected
):
    close = np.full(60, 110.0)
    close[10], close[55] = 100.0, 98.0
    dif = np.zeros(60)
    dif[10], dif[55] = previous, recent
    result, _ = radar.detect_bottom_divergence(close, dif, require_prev_downtrend=False)
    assert bool(result) is expected


def test_zero_volume_has_zero_volume_ratio_and_no_divergence(radar):
    frame = pd.DataFrame(
        {
            "open": np.full(120, 10.0),
            "high": np.full(120, 11.0),
            "low": np.full(120, 9.0),
            "close": np.full(120, 10.0),
            "volume": np.zeros(120),
        }
    )
    result = radar.scan_one(frame)
    assert result["vol_ratio"] == 0.0
    assert result["has_divergence"] is False
    assert result["combined"] is False


@pytest.mark.parametrize(
    ("change", "volume", "name", "expected"),
    [
        (9.89, 0.3, "测试股票", True),
        (9.9, 0.3, "测试股票", False),
        (-9.9, 0.3, "测试股票", False),
        (0.0, 0.299, "测试股票", False),
        (0.0, 1.0, "*ST测试", False),
        (0.0, 1.0, "测试股票", True),
    ],
)
def test_legacy_tradability_boundaries(radar, change, volume, name, expected):
    assert (
        radar._is_tradable({"change_pct": change, "vol_ratio": volume}, name)
        is expected
    )


def test_ten_pattern_wrappers_match_actual_talib_functions(radar):
    rng = np.random.default_rng(20261118)
    close = 10 + np.cumsum(rng.normal(0, 0.15, 120))
    opening = close + rng.normal(0, 0.1, 120)
    high = np.maximum(opening, close) + rng.uniform(0.01, 0.2, 120)
    low = np.minimum(opening, close) - rng.uniform(0.01, 0.2, 120)
    expected = []
    for function_name, chinese_name in radar.BULLISH_PATTERNS.items():
        value = int(getattr(radar.talib, function_name)(opening, high, low, close)[-1])
        if value >= 100:
            expected.append((chinese_name, function_name, value))
    assert len(radar.BULLISH_PATTERNS) == 10
    assert radar.scan_bullish_patterns(opening, high, low, close) == expected


def test_export_levels_thresholds_and_column_order(radar, monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    div = {
        "prev_price": 10,
        "recent_price": 9,
        "prev_macd": -2,
        "recent_macd": -1,
        "days_apart": 20,
    }

    def record(code, vol, combined=False):
        return {
            "code": code,
            "close": 10.0,
            "change_pct": 0.0,
            "vol_ratio": vol,
            "macd": -1.0,
            "combined": combined,
            "divergence_info": div,
            "bullish_patterns": [("锤子线", "CDLHAMMER", 100)],
        }

    a = record("600001.SH", 0.3, True)
    b = record("600002.SH", 1.0)
    c = record("510300.SH", 1.5)
    too_low = record("600003.SH", 0.99)
    result = radar.export_candidate_pool(
        {
            "scan_date": "2026-09-18",
            "names": {},
            "asset_types": {
                "600001.SH": "a_share",
                "600002.SH": "a_share",
                "600003.SH": "a_share",
                "510300.SH": "exchange_etf",
            },
            "combined": [a],
            "divergence": [a, b, too_low],
            "patterns": [a, c],
        }
    )
    assert list(result["信号等级"]) == ["A-双重共振", "B-底背离放量", "C-形态放量"]
    assert len(result.columns) == 14
    assert (
        (tmp_path / "outputs/候选池_股票_2026-09-18.csv")
        .read_bytes()
        .startswith(b"\xef\xbb\xbf")
    )
    assert (tmp_path / "outputs/候选池_ETF基金_2026-09-18.csv").exists()


def test_new_scan_matches_frozen_legacy_input_and_output(radar):
    import json

    path = Path(__file__).parents[1] / "fixtures/c03/pattern_radar_cases.json"
    fixture = json.loads(path.read_text(encoding="utf-8"))
    assert fixture["legacy_git_blob"] == "f1fd00b1086a10fac0b5d61c430a04979b79fde9"
    assert len(fixture["cases"]) == 4
    for case in fixture["cases"]:
        frame = pd.DataFrame(case["rows"], columns=case["columns"])
        actual = radar.scan_one(frame)
        normalized = json.loads(json.dumps(actual, default=lambda value: value.item()))
        assert normalized == case["expected"], case["name"]


def test_every_pattern_has_a_positive_frozen_legacy_comparison(radar):
    import json

    path = Path(__file__).parents[1] / "fixtures/c03/pattern_positive_cases.json"
    fixture = json.loads(path.read_text(encoding="utf-8"))
    assert fixture["legacy_git_blob"] == "f1fd00b1086a10fac0b5d61c430a04979b79fde9"
    assert set(fixture["cases"]) == set(radar.BULLISH_PATTERNS)
    for name, case in fixture["cases"].items():
        frame = pd.DataFrame(
            case["rows"], columns=["open", "high", "low", "close", "volume"]
        )
        actual = radar.scan_one(frame)
        normalized = json.loads(json.dumps(actual, default=lambda value: value.item()))
        assert normalized == case["expected"], name
        assert any(
            item[1] == name and item[2] >= 100 for item in actual["bullish_patterns"]
        ), name


def test_export_matches_frozen_legacy_rows_columns_and_csv(
    radar, monkeypatch, tmp_path
):
    import json

    path = Path(__file__).parents[1] / "fixtures/c03/pattern_radar_cases.json"
    fixture = json.loads(path.read_text(encoding="utf-8"))["export_case"]
    scan = fixture["input"]
    scan["asset_types"] = {
        "600001.SH": "a_share",
        "600002.SH": "a_share",
        "600003.SH": "a_share",
        "510300.SH": "exchange_etf",
    }
    monkeypatch.chdir(tmp_path)
    for _ in range(2):
        result = radar.export_candidate_pool(scan)
        assert list(result.columns) == fixture["columns"]
        assert (
            json.loads(result.to_json(orient="records", force_ascii=False))
            == fixture["records"]
        )
        for name, expected in fixture["csv"].items():
            content = (tmp_path / "outputs" / name).read_bytes()
            assert content.startswith(b"\xef\xbb\xbf")
            assert content.decode("utf-8-sig") == expected


def test_daily_summary_preserves_full_candidate_csv(
    radar, monkeypatch, tmp_path, capsys
):
    monkeypatch.chdir(tmp_path)
    records = []
    assets = {}
    names = {}
    for i in range(292):
        code = f"{600000 + i:06d}.SH" if i < 195 else f"{510000 + i:06d}.SH"
        assets[code] = "a_share" if i < 195 else "exchange_etf"
        names[code] = f"名称{i}"
        records.append(
            {
                "code": code,
                "close": 10.0,
                "change_pct": 0.0,
                "vol_ratio": 2.0,
                "macd": -1.0,
                "combined": False,
                "divergence_info": None,
                "bullish_patterns": [("锤子线", "CDLHAMMER", 100)],
            }
        )
    scan = {
        "scan_date": "2026-12-07",
        "names": names,
        "asset_types": assets,
        "combined": [],
        "divergence": [],
        "patterns": records,
    }
    radar.export_candidate_pool(scan)
    old_output = capsys.readouterr().out
    paths = sorted((tmp_path / "outputs").glob("*.csv"))
    old_bytes = [p.read_bytes() for p in paths]
    radar.export_candidate_pool(scan, show_details=False)
    summary = capsys.readouterr().out
    assert [p.read_bytes() for p in paths] == old_bytes
    assert "名称0" in old_output and "名称0" not in summary
    assert "195" in summary and "97" in summary


def test_single_type_summary_and_csv_failure(radar, monkeypatch, tmp_path, capsys):
    import json

    path = Path(__file__).parents[1] / "fixtures/c03/pattern_radar_cases.json"
    scan = json.loads(path.read_text(encoding="utf-8"))["export_case"]["input"]
    for key in ("combined", "divergence", "patterns"):
        scan[key] = [row for row in scan[key] if row["code"] != "510300.SH"]
    scan["asset_types"] = {f"60000{i}.SH": "a_share" for i in range(1, 4)}
    monkeypatch.chdir(tmp_path)
    assert radar.export_candidate_pool(scan, show_details=False) is not None
    output = capsys.readouterr().out
    assert "个股:" in output and "ETF/基金:" not in output
    assert len(list((tmp_path / "outputs").glob("*.csv"))) == 1

    def fail_write(*args, **kwargs):
        raise OSError("磁盘写入失败")

    monkeypatch.setattr(radar.pd.DataFrame, "to_csv", fail_write)
    with pytest.raises(OSError, match="磁盘写入失败"):
        radar.export_candidate_pool(scan, show_details=False)

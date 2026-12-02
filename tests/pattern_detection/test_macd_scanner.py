"""Lock down the fixed legacy scanner before the C04 migration."""

import importlib.util
import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture
def legacy():
    spec = importlib.util.spec_from_file_location(
        "legacy_c04", ROOT / "src/pattern_detection/10-MACD全市场扫描选股.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_real_talib_stock_and_etf_positive_frozen_cases(legacy):
    cases = json.loads(
        (ROOT / "tests/fixtures/c04/macd_scanner_cases.json").read_text()
    )
    assert {case["security_code"] for case in cases} == {"600519.SH", "510300.SH"}
    for case in cases:
        passed, details = legacy.step1_filter_macd_momentum_trend(
            pd.DataFrame({"close": case["close"], "volume": case["volume"]})
        )
        assert passed is True
        assert details == case["expected"]


@pytest.mark.parametrize("offset", [0, 1])
@pytest.mark.parametrize("cross", ["prior_equal", "prior_below"])
def test_cross_t0_t1_and_previous_equality(legacy, monkeypatch, offset, cross):
    n = 55
    dif = np.ones(n)
    dea = np.ones(n)
    dif[-1 - offset] = 1.1
    if offset:
        dif[-1] = 1.1
    if cross == "prior_below":
        dif[-2 - offset] = 0.9
    monkeypatch.setattr(legacy.talib, "MACD", lambda *a, **k: (dif, dea, dif - dea))
    monkeypatch.setattr(legacy.talib, "SMA", lambda *a, **k: np.full(n, 100.0))
    volume = np.full(n, 100.0)
    volume[-1 - offset] = 150.0
    passed, details = legacy.step1_filter_macd_momentum_trend(
        pd.DataFrame({"close": np.full(n, 10.0), "volume": volume})
    )
    assert passed is True
    assert details["gc_offset"] == offset
    assert details["vol_ratio_gc"] == 1.5


@pytest.mark.parametrize("failure", ["equal_today", "zero_axis", "nan", "volume"])
def test_signal_boundaries_do_not_pass(legacy, monkeypatch, failure):
    n = 55
    dif = np.ones(n)
    dea = np.ones(n)
    dif[-1] = 1.1
    if failure == "equal_today":
        dif[-1] = dea[-1]
    elif failure == "zero_axis":
        dea[-1] = 0.0
        dif[-2] = 0.0
        dea[-2] = 0.0
    elif failure == "nan":
        dif[-2] = np.nan
    monkeypatch.setattr(legacy.talib, "MACD", lambda *a, **k: (dif, dea, dif - dea))
    monkeypatch.setattr(legacy.talib, "SMA", lambda *a, **k: np.full(n, 100.0))
    volume = np.full(n, 100.0)
    volume[-1] = 149.99 if failure == "volume" else 150.0
    passed, _ = legacy.step1_filter_macd_momentum_trend(
        pd.DataFrame({"close": np.full(n, 10.0), "volume": volume})
    )
    assert passed is False


def test_filter_rejects_under_35_rows(legacy):
    passed, details = legacy.step1_filter_macd_momentum_trend(
        pd.DataFrame({"close": np.ones(34), "volume": np.ones(34)})
    )
    assert (passed, details) == (False, {})


@pytest.mark.parametrize("volume_ma", [0.0, np.nan])
def test_nonpositive_or_missing_volume_average_rejects(legacy, monkeypatch, volume_ma):
    n = 55
    dif = np.ones(n)
    dea = np.ones(n)
    dif[-1] = 1.1
    monkeypatch.setattr(legacy.talib, "MACD", lambda *a, **k: (dif, dea, dif - dea))
    monkeypatch.setattr(legacy.talib, "SMA", lambda *a, **k: np.full(n, volume_ma))
    passed, _ = legacy.step1_filter_macd_momentum_trend(
        pd.DataFrame({"close": np.full(n, 10.0), "volume": np.full(n, 100.0)})
    )
    assert passed is False


def test_cross_outside_two_day_window_rejects(legacy, monkeypatch):
    n = 55
    dif = np.ones(n)
    dea = np.ones(n)
    dif[-3:] = 1.1
    monkeypatch.setattr(legacy.talib, "MACD", lambda *a, **k: (dif, dea, dif - dea))
    monkeypatch.setattr(legacy.talib, "SMA", lambda *a, **k: np.full(n, 100.0))
    passed, _ = legacy.step1_filter_macd_momentum_trend(
        pd.DataFrame({"close": np.full(n, 10.0), "volume": np.full(n, 200.0)})
    )
    assert passed is False


def test_t1_cross_with_only_latest_day_volume_passes(legacy, monkeypatch):
    n = 55
    dif = np.ones(n)
    dea = np.ones(n)
    dif[-2:] = 1.1
    volume = np.full(n, 100.0)
    volume[-1] = 150.0
    monkeypatch.setattr(legacy.talib, "MACD", lambda *a, **k: (dif, dea, dif - dea))
    monkeypatch.setattr(legacy.talib, "SMA", lambda *a, **k: np.full(n, 100.0))
    passed, details = legacy.step1_filter_macd_momentum_trend(
        pd.DataFrame({"close": np.full(n, 10.0), "volume": volume})
    )
    assert passed is True
    assert details["gc_offset"] == 1
    assert details["vol_ratio_gc"] == 1.0
    assert details["vol_ratio"] == 1.5


def test_legacy_zero_previous_close_raises_after_positive_signal(legacy, monkeypatch):
    """Document the old failure so the migrated data-quality gate can reject it."""
    n = 55
    dif = np.ones(n)
    dea = np.ones(n)
    dif[-1] = 1.1
    monkeypatch.setattr(legacy.talib, "MACD", lambda *a, **k: (dif, dea, dif - dea))
    monkeypatch.setattr(legacy.talib, "SMA", lambda *a, **k: np.full(n, 100.0))
    close = np.full(n, 10.0)
    close[-2] = 0.0
    volume = np.full(n, 100.0)
    volume[-1] = 150.0
    with pytest.raises(ZeroDivisionError):
        legacy.step1_filter_macd_momentum_trend(
            pd.DataFrame({"close": close, "volume": volume})
        )

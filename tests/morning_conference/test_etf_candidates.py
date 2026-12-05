"""Legacy selector and 20-day evidence compared against the fixed old code."""

import importlib.util
import itertools
from datetime import date, timedelta
from pathlib import Path

import pytest
from morning_conference.sector_rotation2 import etf_candidates as new

spec = importlib.util.spec_from_file_location(
    "c12_legacy",
    Path(__file__).resolve().parents[1] / "fixtures/c12/legacy_etf_rules.py",
)
old = importlib.util.module_from_spec(spec)
spec.loader.exec_module(old)


@pytest.mark.parametrize(
    "allowed,liquid,triggered,extended,fresh,confidence",
    list(
        itertools.product(
            (False, True),
            (None, False, True),
            (False, True),
            (None, False, True),
            (None, "stale"),
            (None, "low_confidence"),
        )
    ),
)
def test_selector_fixed_old_parity(
    allowed, liquid, triggered, extended, fresh, confidence
):
    args = dict(
        sector_allowed=allowed,
        liquid=liquid,
        macd_triggered=triggered,
        extended=extended,
        freshness_status=fresh,
        confidence_status=confidence,
    )
    assert new.select_candidate_status(**args) == old.select_candidate_status(**args)


def bars(amount=10000000):
    target = date(2026, 12, 3)
    return [
        {
            "trade_date": target - timedelta(days=i),
            "close_price": 10.0,
            "amount": amount,
            "rebuild_source": "ts_fund_ratio_v1",
            "rebuild_validation_status": "valid",
            "adjustment_asof": target,
        }
        for i in range(20)
    ]


@pytest.mark.parametrize("amount", [0, 9999999, 10000000, 10000001])
def test_20_day_fixed_old_parity(amount):
    rows = bars(amount)
    expected = old.load_etf_execution_evidence(
        "510300.SH", date(2026, 12, 3), query=lambda sql, params: rows
    )
    actual = new.execution_evidence(rows, date(2026, 12, 3))
    assert actual == expected


@pytest.mark.parametrize(
    "failure",
    ["short", "stale", "duplicate", "mixed_basis", "invalid_price", "negative_amount"],
)
def test_invalid_window_is_unavailable(failure):
    rows = bars()
    if failure == "short":
        rows.pop()
    if failure == "stale":
        rows.pop(0)
    if failure == "duplicate":
        rows[1]["trade_date"] = rows[0]["trade_date"]
    if failure == "mixed_basis":
        rows[1]["adjustment_asof"] = date(2026, 12, 2)
    if failure == "invalid_price":
        rows[1]["close_price"] = float("nan")
    if failure == "negative_amount":
        rows[1]["amount"] = -1
    assert new.execution_evidence(rows, date(2026, 12, 3)) is None


def return_mapping():
    return {
        "sector_level": 2,
        "sector_name": "种植业",
        "etf_code": "510300.SH",
        "mapping_type": "return_exposure_derived",
        "mapping_method": "sw2_return_regression_v1",
        "effective_from": date(2026, 12, 3),
        "effective_to": date(2026, 12, 3),
        "source_as_of_date": date(2026, 12, 3),
        "source_provider": "tushare",
        "price_source": "tushare",
        "mapping_version": "v1",
        "config_hash": "abc",
        "quality_status": "qualified",
        "failure_reason": None,
        "window_start_date": date(2026, 8, 1),
        "window_end_date": date(2026, 12, 3),
        "price_as_of_date": date(2026, 12, 3),
        "universe_source": "local",
        "confidence_status": "qualified",
        "lookback_trading_days": 60,
        "sample_count": 50,
        "corr": 0.8,
        "beta": 1,
        "r_squared": 0.64,
        "residual_vol": 0.1,
        "sector_fit_score": 0.4,
        "rank_no": 1,
    }


def test_mapping_date_evidence_and_method():
    m = return_mapping()
    assert new.valid_mapping(m, date(2026, 12, 3), 2)
    assert not new.valid_mapping(m, date(2026, 12, 4), 2)
    assert not new.valid_mapping(
        {**m, "source_as_of_date": date(2026, 12, 4)}, date(2026, 12, 3), 2
    )
    assert not new.valid_mapping({**m, "source_provider": None}, date(2026, 12, 3), 2)
    assert not new.valid_mapping({**m, "sample_count": 49}, date(2026, 12, 3), 2)
    assert not new.valid_mapping(m, date(2026, 12, 3), 1)


def test_candidates_propagate_partial_and_missing_macd():
    m = return_mapping()
    base = {
        "mapping_status": "available",
        "opportunities": [
            {
                "sector_name": "种植业",
                "candidate_status": "trend_reinforced",
                "availability": "partial",
            }
        ],
        "mappings": [m],
        "prices": {"510300.SH": bars()},
        "macd": {},
    }
    out = new.combine_etf_candidates(base, "2026-12-03", 2)
    assert out["candidates"][0]["candidate_status"] is None
    assert "macd_evidence_unavailable" in out["candidates"][0]["quality_reasons"]
    base["macd"]["510300.SH"] = {"is_triggered": 0, "run_id": "ok"}
    out = new.combine_etf_candidates(base, "2026-12-03", 2)
    assert out["candidates"][0]["candidate_status"] == "wait_timing"
    assert out["candidates"][0]["availability"] == "partial"
    assert "统计关联" in out["candidates"][0]["feature_json"]["mapping_note"]


@pytest.mark.parametrize("offset", [-0.00001, 0, 0.00001])
def test_extension_threshold_matches_fixed_old(offset):
    rows = bars()
    rows[0]["close_price"] = 209.0 / 18.9 + offset
    expected = old.load_etf_execution_evidence(
        "510300.SH", date(2026, 12, 3), query=lambda sql, params: rows
    )
    actual = new.execution_evidence(rows, date(2026, 12, 3))
    assert actual == expected


def test_unknown_and_bad_mapping_evidence_fail_closed():
    m = return_mapping()
    for changes in (
        {"mapping_type": "manual_guess"},
        {"rank_no": None},
        {"quality_status": "failed"},
        {"confidence_status": "unknown"},
        {"window_end_date": date(2026, 12, 4)},
        {"r_squared": float("nan")},
    ):
        assert not new.valid_mapping({**m, **changes}, date(2026, 12, 3), 2)


def test_missing_mapping_does_not_invent_etf():
    data = {
        "mapping_status": "mapping_unavailable",
        "opportunities": [
            {
                "sector_name": "种植业",
                "candidate_status": "trend_reinforced",
                "availability": "available",
            }
        ],
        "mappings": [],
        "prices": {},
        "macd": {},
    }
    result = new.combine_etf_candidates(data, "2026-12-03", 2)
    assert result["availability"] == "not_available"
    assert result["candidates"] == []
    assert result["sectors"][0]["quality_reasons"] == ["mapping_unavailable"]


def test_old_low_confidence_risk_flag_preserved():
    mapping = {**return_mapping(), "confidence_status": "low_confidence"}
    data = {
        "mapping_status": "available",
        "opportunities": [
            {
                "sector_name": "种植业",
                "candidate_status": "trend_reinforced",
                "availability": "available",
            }
        ],
        "mappings": [mapping],
        "prices": {"510300.SH": bars()},
        "macd": {"510300.SH": {"is_triggered": 1, "run_id": "ok"}},
    }
    candidate = new.combine_etf_candidates(data, "2026-12-03", 2)["candidates"][0]
    assert candidate["candidate_status"] == "blocked"
    assert candidate["risk_flags_json"] == ["low_return_exposure_confidence"]

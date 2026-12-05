"""Offline parity and explicitly approved C13 corrections."""

import importlib.util
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from morning_conference.sector_rotation2 import stock_trend_candidates as new

spec = importlib.util.spec_from_file_location(
    "c13_legacy",
    Path(__file__).resolve().parents[1] / "fixtures/c13/legacy_stock_trend.py",
)
old = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = old
spec.loader.exec_module(old)


def test_old_functions_same_input():
    index = pd.date_range("2026-01-01", periods=90)
    close = pd.Series(
        10 + np.arange(90) * 0.03 + np.sin(np.arange(90) / 4), index=index
    )
    sector = pd.Series(100 + np.arange(90) * 0.1, index=index)
    assert new.calc_relative_returns(close, sector) == old.calc_relative_returns(
        close, sector
    )
    assert new.calc_kama_er(close) == pytest.approx(old.calc_kama_er(close))
    assert new.calc_adx14(close + 1, close - 1, close) == pytest.approx(
        old.calc_adx14(close + 1, close - 1, close)
    )
    assert new.calc_extension_penalty(0.5) == old.calc_extension_penalty(0.5)
    assert new.calc_hot_leader_bonus(
        streak=2, source="known"
    ) == old.calc_hot_leader_bonus(streak=2, source="known")
    pd.testing.assert_series_equal(
        new._signed_percentile(pd.Series([1, 1, 2])),
        old._signed_percentile(pd.Series([1, 1, 2])),
    )


def test_score_denominator_remains_legacy():
    frame = pd.DataFrame(
        [
            dict(
                as_of_date="2026-12-03",
                sector_name="A",
                alpha_strength=0.4,
                persistence=0.4,
                trend_quality=0.4,
                structure=0.4,
                liquidity=0.4,
                hot_leader_bonus=0.4,
                risk_penalty=0.1,
            )
        ]
    )
    a = new.score_trend_candidates(frame, config=new.TrendAlphaConfig())
    b = old.score_trend_candidates(frame, config=old.TrendAlphaConfig())
    assert a.iloc[0].candidate_score == pytest.approx(0.15)
    assert a.iloc[0].candidate_score == b.iloc[0].candidate_score


def test_approved_persistence_differs_from_legacy():
    signed = [0.3, 0.3, 0.3, -0.3, -0.3, -0.3]
    assert (
        old.calc_alpha_persistence({"self": signed}, top_threshold=0.7, min_dates=6)
        == -1
    )
    assert new.corrected_persistence(signed) == 0
    assert new.corrected_persistence(signed[:5]) is None
    assert new.corrected_persistence([0.2] * 6) == 1


def test_history_percentile_uses_each_days_membership():
    from datetime import date, timedelta

    days = [date(2026, 1, 1) + timedelta(days=i) for i in range(20)]
    sector = {d: 100 + i for i, d in enumerate(days)}
    prices = {
        "A": {d: 10 + i * 0.2 for i, d in enumerate(days)},
        "B": {d: 20 + i * 0.1 for i, d in enumerate(days)},
    }
    members = [
        {"stock_code": "A", "in_date": days[0], "out_date": None},
        {"stock_code": "B", "in_date": days[15], "out_date": None},
    ]
    history = new.rr5_percentile_history(prices, sector, members, days[-1])
    assert len(history["A"]) == 10
    assert history["A"][:5] == [0] * 5
    assert all(x == 0.5 for x in history["A"][5:])
    assert new.corrected_persistence(history["A"]) == 0


def test_membership_end_date_exclusive():
    from datetime import date

    membership = {"in_date": date(2026, 1, 1), "out_date": date(2026, 12, 3)}
    assert new.member_on(membership, date(2026, 12, 2))
    assert not new.member_on(membership, date(2026, 12, 3))


def test_full_sector_outputs_corrected_features_without_writes():
    from datetime import date, timedelta, datetime

    days = [date(2026, 1, 1) + timedelta(days=i) for i in range(85)]
    target = days[-1]
    members = [
        {
            "stock_code": code,
            "in_date": days[0],
            "out_date": None,
            "source_observed_at": datetime(2026, 1, 1),
        }
        for code in ("000001.SZ", "000002.SZ")
    ]
    prices = []
    for n, code in enumerate(("000001.SZ", "000002.SZ")):
        for i, d in enumerate(days):
            p = 10 + i * (0.1 if n == 0 else 0.03) + 0.1 * np.sin(i / 4)
            prices.append(
                {
                    "stock_code": code,
                    "trade_date": d,
                    "open_price": p,
                    "high_price": p + 1,
                    "low_price": p - 1,
                    "close_price": p,
                    "volume": 1000 + i,
                    "amount": 10000000 + n * 1000000,
                    "rebuild_source": "ts_stock_ratio_v1",
                    "rebuild_validation_status": "valid",
                    "adjustment_asof": target,
                }
            )
    facts = {
        "members": members,
        "industry": [
            {"trade_date": d, "close_idx": 100 + i * 0.1, "coverage_status": "complete"}
            for i, d in enumerate(days)
        ],
        "prices": prices,
        "suspensions": {},
    }
    security = {
        "securities": {
            code: {
                "status": "updated",
                "audit": {
                    "asset_type": "a_share",
                    "list_date": "2020-01-01",
                    "name": code,
                },
            }
            for code in ("000001.SZ", "000002.SZ")
        }
    }
    sector = {"sector_name": "A", "availability": "partial"}
    result = new.calculate_sector_candidates(sector, facts, target, 2, security)
    assert result["availability"] == "partial"
    assert len(result["candidates"]) == 2
    assert all(
        r["candidate_score"] is not None and r["feature_json"]["history_dates"] == 10
        for r in result["candidates"]
    )
    assert all("upstream_partial" in r["quality_reasons"] for r in result["candidates"])

    # Future prices must not affect an as-of calculation.
    from copy import deepcopy

    future = deepcopy(facts)
    for row in deepcopy(future["prices"][-2:]):
        row["trade_date"] = target + timedelta(days=1)
        row["close_price"] = 999
        future["prices"].append(row)
    assert (
        new.calculate_sector_candidates(sector, future, target, 2, security)[
            "candidates"
        ]
        == result["candidates"]
    )
    suspended = deepcopy(facts)
    suspended["suspensions"] = {"000001.SZ": "confirmed"}
    assert [
        x["stock_code"]
        for x in new.calculate_sector_candidates(
            sector, suspended, target, 2, security
        )["candidates"]
    ] == ["000002.SZ"]
    duplicate = deepcopy(facts)
    duplicate["prices"].append(deepcopy(duplicate["prices"][0]))
    assert [
        x["stock_code"]
        for x in new.calculate_sector_candidates(
            sector, duplicate, target, 2, security
        )["candidates"]
    ] == ["000002.SZ"]
    missing_target = deepcopy(facts)
    missing_target["prices"] = [
        r
        for r in missing_target["prices"]
        if not (r["stock_code"] == "000001.SZ" and r["trade_date"] == target)
    ]
    assert [
        x["stock_code"]
        for x in new.calculate_sector_candidates(
            sector, missing_target, target, 2, security
        )["candidates"]
    ] == ["000002.SZ"]
    assert all(
        "tradability_unverified" in x["quality_reasons"] for x in result["candidates"]
    )

    late = deepcopy(facts)
    late["members"][0]["source_observed_at"] = datetime(2027, 1, 1)
    late_security = deepcopy(security)
    del late_security["securities"]["000001.SZ"]["audit"]["list_date"]
    late_candidates = new.calculate_sector_candidates(
        sector, late, target, 2, late_security
    )["candidates"]
    late_row = next(x for x in late_candidates if x["stock_code"] == "000001.SZ")
    assert late_row["availability"] == "partial"
    assert "membership_observed_late" in late_row["quality_reasons"]
    assert "listing_date_unknown" in late_row["quality_reasons"]

    # Stock history exists, but too few dates align with the industry series.
    facts["industry"] = facts["industry"][-30:]
    blocked = new.calculate_sector_candidates(sector, facts, target, 2, security)
    assert blocked["availability"] == "not_available"
    assert len(blocked["candidates"]) == 2
    assert all(
        c["candidate_score"] is None and c["sector_name"] == "A"
        for c in blocked["candidates"]
    )


def test_pending_and_missing_evidence_are_never_candidates():
    from datetime import date

    sector = {"sector_name": "A", "availability": "partial"}
    facts = {
        "industry": [{"trade_date": date(2026, 12, 3), "close_idx": 100}],
        "members": [],
        "prices": [],
        "suspensions": {},
    }
    result = new.calculate_sector_candidates(sector, facts, date(2026, 12, 3), 2, None)
    assert result["availability"] == "not_available"
    assert "market_quality_report_unavailable" in result["quality_reasons"]


def test_daily_report_quarantine_is_explicit_and_missing_fails_closed(tmp_path):
    import json

    day = "2026-12-03"
    payload = {
        "target_date": day,
        "provider": "tushare",
        "observed_at_utc": "2026-12-04T00:00:00+00:00",
        "securities": [
            {
                "security_code": "000001.SZ",
                "status": "pending",
                "audit": {"asset_type": "a_share"},
            }
        ],
        "counts": {"pending": 1},
    }
    p = tmp_path / "market_update_2026-12-03_20261204T040543432127Z.json"
    p.write_text(json.dumps(payload))
    evidence = new.load_security_evidence(day, tmp_path)
    assert evidence["securities"]["000001.SZ"]["status"] == "pending"
    assert new.load_security_evidence("2026-12-02", tmp_path) is None
    payload["securities"].append(payload["securities"][0])
    p.write_text(json.dumps(payload))
    assert new.load_security_evidence(day, tmp_path) is None


def test_score_quality_rejects_mixed_qfq_and_pending():
    from datetime import date, timedelta, datetime

    days = [date(2026, 1, 1) + timedelta(days=i) for i in range(85)]
    target = days[-1]
    members = [
        {
            "stock_code": "000001.SZ",
            "in_date": days[0],
            "out_date": None,
            "source_observed_at": datetime(2026, 1, 1),
        }
    ]
    prices = [
        {
            "stock_code": "000001.SZ",
            "trade_date": d,
            "open_price": 10,
            "high_price": 11,
            "low_price": 9,
            "close_price": 10 + i * 0.01,
            "volume": 100,
            "amount": 1000,
            "rebuild_source": "ts_stock_ratio_v1",
            "rebuild_validation_status": "valid",
            "adjustment_asof": target,
        }
        for i, d in enumerate(days)
    ]
    prices[0]["adjustment_asof"] = days[0]
    facts = {
        "members": members,
        "industry": [
            {"trade_date": d, "close_idx": 100 + i} for i, d in enumerate(days)
        ],
        "prices": prices,
        "suspensions": {},
    }
    evidence = {
        "securities": {
            "000001.SZ": {
                "status": "updated",
                "audit": {"asset_type": "a_share", "list_date": "2020-01-01"},
            }
        }
    }
    assert (
        new.calculate_sector_candidates(
            {"sector_name": "A", "availability": "partial"}, facts, target, 2, evidence
        )["candidates"]
        == []
    )
    evidence["securities"]["000001.SZ"]["status"] = "pending"
    result = new.calculate_sector_candidates(
        {"sector_name": "A", "availability": "partial"}, facts, target, 2, evidence
    )
    assert result["candidates"] == [] and result["quarantined_count"] == 1


@pytest.mark.parametrize("distance", [None, 0, 0.2, 0.4, 1, 2, float("nan")])
def test_old_risk_penalty_parity(distance):
    assert new.calc_extension_penalty(distance) == old.calc_extension_penalty(distance)


@pytest.mark.parametrize(
    "features",
    [
        {"risk_penalty": 0.5, "candidate_score": 0.7},
        {
            "risk_penalty": 0,
            "candidate_score": 0.4,
            "alpha_strength": 0.3,
            "breakout20": True,
        },
        {"risk_penalty": 0, "candidate_score": 0.2, "strong_pullback": True},
        {
            "risk_penalty": 0,
            "candidate_score": 0.4,
            "alpha_strength": 0.2,
            "limit_up_streak": 2,
            "hot_leader_source": "verified",
        },
        {"risk_penalty": 0, "candidate_score": None},
    ],
)
def test_old_classification_parity(features):
    assert new.classify_candidate(
        features, config=new.TrendAlphaConfig()
    ) == old.classify_candidate(features, config=old.TrendAlphaConfig())


def test_old_structure_and_shifted_breakout():
    s = pd.Series([10 + i * 0.1 for i in range(80)])
    for window in (20, 60):
        pd.testing.assert_series_equal(
            new.calc_prev_high(s, window), old.calc_prev_high(s, window)
        )
    assert new.calc_breakout_flags(
        s, new.calc_prev_high(s, 20), new.calc_prev_high(s, 60)
    ) == old.calc_breakout_flags(
        s, old.calc_prev_high(s, 20), old.calc_prev_high(s, 60)
    )
    frame = pd.DataFrame(
        [
            {
                "ma_stack": True,
                "breakout20": True,
                "breakout60": False,
                "strong_pullback": False,
            }
        ]
    )
    assert (
        new.score_trend_structure(frame).iloc[0]["trend_structure"]
        == old.score_trend_structure(frame).iloc[0]["trend_structure"]
    )


def test_old_scoring_components_and_ranking_parity():
    frame = pd.DataFrame(
        [
            {
                "as_of_date": "2026-12-03",
                "sector_name": "A",
                "rr_5": i * 0.02,
                "rr_10": i * 0.01,
                "rr_20": i * 0.03,
                "er": 0.2 + i * 0.1,
                "adx": 10 + i * 2,
                "ma_stack": i > 0,
                "breakout20": i == 2,
                "breakout60": False,
                "strong_pullback": False,
                "amount_20d_median": 1e7 * (i + 1),
                "volatility_20d": 0.2 + i * 0.02,
            }
            for i in range(3)
        ]
    )
    pd.testing.assert_frame_equal(
        new.score_alpha_strength(frame), old.score_alpha_strength(frame)
    )
    pd.testing.assert_frame_equal(
        new.score_trend_quality(frame), old.score_trend_quality(frame)
    )
    pd.testing.assert_frame_equal(
        new.score_trend_structure(frame), old.score_trend_structure(frame)
    )
    pd.testing.assert_series_equal(
        new.calc_stock_liquidity(frame), old.calc_stock_liquidity(frame)
    )
    pd.testing.assert_series_equal(
        new.calc_volatility_penalty(frame), old.calc_volatility_penalty(frame)
    )


def test_old_and_corrected_fields_are_intentionally_distinct():
    row = {
        "as_of_date": "2026-12-03",
        "sector_name": "A",
        "alpha_strength": 0.4,
        "alpha_persistence": 0.2,
        "trend_quality": 0.4,
        "trend_structure": 0.8,
        "liquidity": 0.4,
        "hot_leader_bonus": 0.0,
        "risk_penalty": 0.1,
    }
    legacy = old.score_trend_candidates(
        pd.DataFrame([row]), config=old.TrendAlphaConfig()
    ).iloc[0]["candidate_score"]
    fixed = new.score_trend_candidates(
        pd.DataFrame(
            [
                {
                    **row,
                    "persistence": row["alpha_persistence"],
                    "structure": row["trend_structure"],
                }
            ]
        ),
        config=new.TrendAlphaConfig(),
    ).iloc[0]["candidate_score"]
    assert fixed != legacy
    assert fixed == pytest.approx(
        (0.35 * 0.4 + 0.20 * 0.2 + 0.20 * 0.4 + 0.10 * 0.8 + 0.10 * 0.4 - 0.1) / 2
    )


def test_history_gaps_ties_and_observation_boundaries():
    from datetime import date, timedelta

    days = [date(2026, 1, 1) + timedelta(days=i) for i in range(20)]
    sector = {d: 100 + i for i, d in enumerate(days)}
    closes = {d: 10 + i * 0.1 for i, d in enumerate(days)}
    prices = {"A": closes.copy(), "B": closes.copy()}
    members = [
        {"stock_code": "A", "in_date": days[0], "out_date": None},
        {"stock_code": "B", "in_date": days[0], "out_date": days[-1]},
    ]
    result = new.rr5_percentile_history(prices, sector, members, days[-1])
    assert result["A"][-1] == 0 and len(result["B"]) == 9
    del prices["A"][days[-2]]
    result = new.rr5_percentile_history(prices, sector, members, days[-1])
    assert len(result["A"]) == 9
    assert new.corrected_persistence([0.2] * 10) == 1
    assert new.corrected_persistence([0.2] * 3 + [0.19] * 3) == 0


@pytest.mark.parametrize(
    "distance", [0.1999, 0.2001, 0.9999, 1.0001, float("inf"), -float("inf")]
)
def test_extension_thresholds_match_legacy(distance):
    assert new.calc_extension_penalty(distance) == old.calc_extension_penalty(distance)


@pytest.mark.parametrize(
    "source,streak",
    [("unavailable", 5), ("verified", None), ("verified", 1), ("verified", 2)],
)
def test_hot_leader_evidence_matches_legacy(source, streak):
    assert new.calc_hot_leader_bonus(
        source=source, streak=streak
    ) == old.calc_hot_leader_bonus(source=source, streak=streak)


@pytest.mark.parametrize(
    "features, expected",
    [
        (
            {"risk_penalty": 0.4001, "candidate_score": 0.8, "strong_pullback": True},
            "risk_watch",
        ),
        (
            {
                "risk_penalty": 0.4,
                "candidate_score": 0.3,
                "limit_up_streak": 2,
                "hot_leader_source": "verified",
                "alpha_strength": 0.1,
                "strong_pullback": True,
            },
            "hot_leader",
        ),
        (
            {
                "risk_penalty": 0,
                "candidate_score": 0.3,
                "strong_pullback": True,
                "breakout20": True,
            },
            "trend_pullback",
        ),
        (
            {
                "risk_penalty": 0,
                "candidate_score": 0.3,
                "breakout20": True,
                "alpha_strength": 0.1,
            },
            "trend_leader",
        ),
        (
            {
                "risk_penalty": 0,
                "candidate_score": 0.2999,
                "breakout20": True,
                "alpha_strength": 0.1,
            },
            "risk_watch",
        ),
        ({"risk_penalty": 0, "candidate_score": float("nan")}, "risk_watch"),
    ],
)
def test_classification_priority_and_boundaries(features, expected):
    assert new.classify_candidate(features, config=new.TrendAlphaConfig()) == expected
    assert old.classify_candidate(features, config=old.TrendAlphaConfig()) == expected


def test_missing_risk_keeps_legacy_denominator():
    rows = pd.DataFrame(
        [
            {
                "as_of_date": "2026-12-03",
                "sector_name": "A",
                "alpha_strength": 0.4,
                "risk_penalty": None,
            },
            {
                "as_of_date": "2026-12-03",
                "sector_name": "A",
                "alpha_strength": 0.4,
                "risk_penalty": 0.0,
            },
        ]
    )
    actual = new.score_trend_candidates(rows, config=new.TrendAlphaConfig())
    reference = old.score_trend_candidates(rows, config=old.TrendAlphaConfig())
    pd.testing.assert_frame_equal(actual, reference)
    assert actual.iloc[0].candidate_score == pytest.approx(0.4)
    assert actual.iloc[1].candidate_score == pytest.approx(0.14 / 1.35)

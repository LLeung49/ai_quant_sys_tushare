"""Wave fixtures from the fixed legacy implementation, without network access."""

import json
import importlib.util
from pathlib import Path

from morning_conference.sector_rotation2.api.kline import detect_rising_waves


def test_fixed_legacy_wave_fixture():
    fixture = json.loads(
        (Path(__file__).parents[1] / "fixtures/c09/replay_kline.json").read_text()
    )
    assert detect_rising_waves(fixture["bars"]) == fixture["expected_waves"]
    assert (
        detect_rising_waves(fixture["bars"][:3])
        == fixture["expected_unconfirmed_waves"]
    )


def test_wave_algorithm_matches_fixed_legacy_source_on_same_inputs():
    path = Path(__file__).parents[1] / "fixtures/c09/legacy_sector_waves.py"
    spec = importlib.util.spec_from_file_location("c09_legacy_sector_waves", path)
    legacy = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(legacy)
    fixture = json.loads((path.parent / "replay_kline.json").read_text())
    bars = fixture["bars"]
    for count in range(len(bars) + 1):
        assert detect_rising_waves(bars[:count]) == legacy.detect_rising_waves(
            bars[:count]
        )
    for closes in (
        [100, 100, 108, 102.6],
        [100, 100, 107.99, 102],
        [100, 100, 110, 104.5, 95, 105, 99],
        [100, 100, 110, 104.51],
    ):
        sample = [
            {
                "trade_date": f"2026-11-{day:02d}",
                "timestamp": day,
                "close": close,
                "low": close - 1,
                "high": close + 1,
            }
            for day, close in enumerate(closes, 1)
        ]
        assert detect_rising_waves(sample) == legacy.detect_rising_waves(sample)


def test_clean_bars_rejects_future_duplicate_and_invalid_values():
    from morning_conference.sector_rotation2.api.kline import clean_bars

    row = {
        "trade_date": "2026-12-01",
        "open": 10,
        "high": 12,
        "low": 9,
        "close": 11,
        "volume": 100,
        "amount": 1000,
    }
    rows = [
        row,
        dict(row),
        dict(row, trade_date="2026-12-02"),
        dict(row, trade_date="2026-11-30", high=8),
    ]
    bars, skipped = clean_bars(rows, "2026-12-01")
    assert len(bars) == 1
    assert bars[0]["timestamp"] == 1796054400000
    assert skipped == 3


def test_wave_leaders_require_membership_at_both_boundaries_and_matching_anchor():
    from morning_conference.sector_rotation2.api.kline import eligible_wave_leaders

    wave = {"base_date": "2026-11-25", "end_date": "2026-11-27"}
    members = [
        {"stock_code": "A", "in_date": "2026-01-01", "out_date": None},
        {"stock_code": "B", "in_date": "2026-01-01", "out_date": "2026-11-27"},
        {"stock_code": "C", "in_date": "2026-01-01", "out_date": None},
    ]
    prices = [
        {
            "stock_code": code,
            "trade_date": day,
            "close": value,
            "rebuild_source": "ts_stock_ratio_v1",
            "rebuild_validation_status": "valid",
            "adjustment_asof": anchor,
        }
        for code in ("A", "B", "C")
        for day, value, anchor in [
            ("2026-11-25", 10, "2026-12-01"),
            ("2026-11-27", 11, "2026-12-02" if code == "C" else "2026-12-01"),
        ]
    ]
    leaders, excluded = eligible_wave_leaders(wave, members, prices)
    assert [row["stock_code"] for row in leaders] == ["A"]
    assert excluded == 2
    for row in prices:
        if row["stock_code"] == "A":
            row["rebuild_source"] = None
    assert eligible_wave_leaders(wave, members, prices)[0] == []


def test_clean_bars_reports_invalid_nan_and_negative_volume():
    from morning_conference.sector_rotation2.api.kline import clean_bars

    row = {
        "trade_date": "2026-12-01",
        "open": 10,
        "high": 12,
        "low": 9,
        "close": 11,
        "volume": 100,
        "amount": 1000,
    }
    bars, skipped = clean_bars(
        [dict(row, close=float("nan")), dict(row, volume=-1)], "2026-12-01"
    )
    assert bars == []
    assert skipped == 2


def test_leaders_rank_only_valid_boundaries_and_limit_to_three():
    from morning_conference.sector_rotation2.api.kline import rank_wave_leaders

    wave = {"base_date": "2026-11-25", "end_date": "2026-11-27"}
    rows = []
    for code, end in [("A", 11), ("B", 14), ("C", 12), ("D", 13)]:
        rows.extend(
            [
                {"stock_code": code, "trade_date": "2026-11-25", "close": 10},
                {"stock_code": code, "trade_date": "2026-11-27", "close": end},
            ]
        )
    rows.append({"stock_code": "missing", "trade_date": "2026-11-25", "close": 1})
    assert [r["stock_code"] for r in rank_wave_leaders(wave, rows)] == ["B", "D", "C"]


def test_invalid_prices_amount_and_missing_boundary_are_excluded():
    from morning_conference.sector_rotation2.api.kline import (
        clean_bars,
        eligible_wave_leaders,
    )

    good = {
        "trade_date": "2026-12-01",
        "open": 10,
        "high": 12,
        "low": 9,
        "close": 11,
        "volume": 100,
        "amount": 1000,
    }
    invalid = [
        dict(good, close=0),
        dict(good, low=12),
        dict(good, amount=-1),
        dict(good, open=float("inf")),
    ]
    assert clean_bars(invalid, "2026-12-01") == ([], 4)
    wave = {"base_date": "2026-11-25", "end_date": "2026-11-27"}
    members = [{"stock_code": "A", "in_date": "2026-11-25", "out_date": None}]
    prices = [
        {
            "stock_code": "A",
            "trade_date": "2026-11-25",
            "close": 10,
            "rebuild_source": "ts_stock_ratio_v1",
            "rebuild_validation_status": "valid",
            "adjustment_asof": "2026-12-01",
        }
    ]
    assert eligible_wave_leaders(wave, members, prices) == ([], 1)


def test_wave_repository_reads_names_without_changing_price_rows(monkeypatch):
    from morning_conference.sector_rotation2.api import repository

    queries = []

    def fake_query(sql, params):
        queries.append(sql)
        if len(queries) == 1:
            return [
                {"stock_code": "600000.SH", "in_date": "2020-01-01", "out_date": None}
            ]
        return [
            {
                "stock_code": "600000.SH",
                "stock_name": "浦发银行",
                "trade_date": "2026-12-01",
                "close": 10,
            }
        ]

    monkeypatch.setattr(repository, "execute_query", fake_query)
    members, prices = repository.SectorRotationRepository().wave_inputs(
        "801780.SI", 1, "2026-12-01", "2026-12-03"
    )
    assert members[0]["stock_code"] == prices[0]["stock_code"]
    assert "LEFT JOIN trade_stock_status" in queries[1]
    assert "stock_name" in queries[1]
    assert prices[0]["stock_name"] == "浦发银行"


def test_wave_leader_name_and_code_fallback_do_not_change_order():
    from morning_conference.sector_rotation2.api.kline import rank_wave_leaders

    wave = {"base_date": "2026-11-25", "end_date": "2026-11-27"}
    rows = [
        {"stock_code": code, "stock_name": name, "trade_date": day, "close": close}
        for code, name, end in (("A", "甲公司", 12), ("B", None, 11))
        for day, close in (("2026-11-25", 10), ("2026-11-27", end))
    ]
    result = rank_wave_leaders(wave, rows)
    assert [(x["stock_code"], x["stock_name"], x["change_pct"]) for x in result] == [
        ("A", "甲公司", 20.0),
        ("B", "B", 10.0),
    ]

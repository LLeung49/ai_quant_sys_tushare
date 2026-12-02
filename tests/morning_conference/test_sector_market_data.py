from datetime import date
from decimal import Decimal

import pytest


def test_empty_members_are_unknown_not_complete():
    from morning_conference.sector_rotation.sector_market_data import (
        compute_member_statistics,
    )

    stats = compute_member_statistics((), [])
    assert stats.coverage_status == "partial"
    assert "membership_empty_unverified" in stats.coverage_reasons


def test_null_target_close_is_not_a_valid_kline():
    from morning_conference.sector_rotation.sector_market_data import (
        compute_member_statistics,
    )

    rows = _rows()
    rows[1]["close"] = None
    stats = compute_member_statistics(("000998.SZ", "600313.SH"), rows)
    assert stats.kline_stock_count == 1
    assert stats.rise_count + stats.fall_count + stats.flat_count == 1


def test_duplicate_member_bar_cannot_silently_replace_another():
    from morning_conference.sector_rotation.sector_market_data import (
        compute_member_statistics,
    )

    rows = _rows()
    with pytest.raises(ValueError, match="member_bar_duplicate"):
        compute_member_statistics(("000998.SZ", "600313.SH"), rows + [rows[0]])


def test_fixed_legacy_builder_fixture_produces_1025():
    import json
    from pathlib import Path
    from morning_conference.sector_rotation.sector_index_builder import (
        aggregate_sector_one_day,
    )

    fixture = json.loads(
        (Path(__file__).parents[1] / "fixtures/c06/sector_market.json").read_text()
    )
    day = date.fromisoformat(fixture["trade_date"])
    previous = date.fromisoformat(fixture["previous_trade_date"])
    panel = {}
    for row in fixture["members"]:
        code = row["stock_code"]
        panel[code, previous] = {"close": float(row["previous_close"])}
        panel[code, day] = dict.fromkeys(
            ("open", "high", "low", "close"), float(row["close"])
        )
        panel[code, day].update(volume=int(row["volume"]), amount=float(row["amount"]))
    result = aggregate_sector_one_day(
        fixture["industry_name"],
        2,
        [row["stock_code"] for row in fixture["members"]],
        day,
        previous,
        float(fixture["previous_index"]),
        panel,
    )
    assert result["close_idx"] == 1025
    assert (result["rise_count"], result["fall_count"]) == (1, 1)
    assert result["total_amount"] == 3000000


def _rows():
    return [
        {
            "stock_code": "000998.SZ",
            "previous_close": Decimal("10"),
            "close": Decimal("11"),
            "volume": Decimal("1000"),
            "amount": Decimal("1000000"),
        },
        {
            "stock_code": "600313.SH",
            "previous_close": Decimal("20"),
            "close": Decimal("19"),
            "volume": Decimal("2000"),
            "amount": Decimal("2000000"),
        },
    ]


def test_member_statistics_preserve_old_thresholds_and_denominators():
    from morning_conference.sector_rotation.sector_market_data import (
        compute_member_statistics,
    )

    stats = compute_member_statistics(("000998.SZ", "600313.SH"), _rows())
    assert (stats.rise_count, stats.fall_count, stats.flat_count) == (1, 1, 0)
    assert stats.valid_previous_close_count == 2
    assert stats.total_volume == Decimal("3000")
    assert stats.total_amount == Decimal("3000000")
    assert stats.top_stock == "000998.SZ"
    assert stats.coverage_status == "complete"


def test_missing_previous_close_is_partial_and_never_flat():
    from morning_conference.sector_rotation.sector_market_data import (
        compute_member_statistics,
    )

    rows = _rows()
    rows[1]["previous_close"] = None
    stats = compute_member_statistics(("000998.SZ", "600313.SH"), rows)
    assert stats.valid_previous_close_count == 1
    assert stats.flat_count == 0
    assert stats.coverage_status == "partial"
    assert "missing_previous_close" in stats.coverage_reasons


def test_command_rejects_implicit_or_unbounded_scope():
    from morning_conference.sector_rotation.sector_market_data import (
        SectorMarketCommand,
    )

    with pytest.raises(ValueError, match="industry_scope_invalid"):
        SectorMarketCommand(date(2026, 11, 19), date(2026, 11, 19), (), "tushare")
    with pytest.raises(ValueError, match="date_range_invalid"):
        SectorMarketCommand(
            date(2026, 11, 20), date(2026, 11, 19), ("801016.SI",), "tushare"
        )


def test_missing_amount_is_partial_and_total_is_null():
    from morning_conference.sector_rotation.sector_market_data import (
        compute_member_statistics,
    )

    rows = _rows()
    rows[0]["amount"] = None
    stats = compute_member_statistics(("000998.SZ", "600313.SH"), rows)
    assert stats.coverage_status == "partial"
    assert "missing_amount" in stats.coverage_reasons
    assert stats.total_amount is None


def test_baseline_entry_refuses_formal_schema_before_any_io(monkeypatch):
    from morning_conference.sector_rotation import sector_market_data as service

    monkeypatch.setattr(
        service, "_connection_options", lambda: {"database": "ai_quant_sys_tushare"}
    )
    command = service.SectorMarketCommand(
        date(2026, 9, 18), date(2026, 9, 18), ("801125.SI",), "akshare_baseline"
    )
    with pytest.raises(ValueError, match="akshare_baseline_schema_required"):
        service.prepare_sector_market_data(command)


def test_known_partial_industry_and_l1_child_gap_never_become_complete():
    from morning_conference.sector_rotation import sector_market_data as service

    class Connection:
        pass

    def query(_connection, sql, params=()):
        if "industry_code=%s" in sql:
            return [
                {
                    "industry_code": params[0],
                    "industry_name": "农林牧渔",
                    "industry_level": 1,
                    "parent_code": None,
                    "is_published": 1,
                    "source_observed_at": __import__("datetime").datetime(2026, 11, 25),
                }
            ]
        if "industry_level=2" in sql:
            return [{"industry_code": "801016.SI"}, {"industry_code": "801217.SI"}]
        if "MAX(source_observed_at)" in sql:
            return (
                [{"observed_at": None}]
                if params[0] == "801217.SI"
                else [{"observed_at": __import__("datetime").datetime(2026, 11, 25)}]
            )
        return [{"stock_code": "000998.SZ"}]

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(service, "_query", query)
    members, _, reasons, _ = service._members_for_industry(
        Connection(), "801010.SI", date(2026, 11, 19)
    )
    monkeypatch.undo()
    assert members == ("000998.SZ",)
    assert "membership_empty_unverified" in reasons
    assert "membership_observed_after_target" in reasons


def test_known_801992_partial_reason_is_preserved():
    from morning_conference.sector_rotation import sector_market_data as service

    observed = __import__("datetime").datetime(2026, 11, 19)

    def query(_connection, sql, params=()):
        if "FROM trade_sw_industry WHERE" in sql:
            return [
                {
                    "industry_code": "801992.SI",
                    "industry_name": "航运港口",
                    "industry_level": 2,
                    "parent_code": "801980.SI",
                    "is_published": 1,
                    "source_observed_at": observed,
                }
            ]
        if "MAX(source_observed_at)" in sql:
            return [{"observed_at": observed}]
        return [{"stock_code": "600018.SH"}]

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(service, "_query", query)
    _, _, reasons, _ = service._members_for_industry(
        object(), "801992.SI", date(2026, 11, 19)
    )
    monkeypatch.undo()
    assert "membership_partial_known" in reasons


def test_prepare_rolls_back_and_closes_on_publish_failure(monkeypatch):
    from morning_conference.sector_rotation import sector_market_data as service

    events = []

    class Connection:
        def commit(self):
            events.append("commit")

        def rollback(self):
            events.append("rollback")

        def close(self):
            events.append("close")

    connection = Connection()
    monkeypatch.setattr(
        service, "_connection_options", lambda: {"database": "ai_quant_sys_tushare"}
    )
    monkeypatch.setattr(service, "get_connection", lambda: connection)
    monkeypatch.setattr(service, "_ensure_sector_table", lambda _: events.append("ddl"))
    monkeypatch.setattr(
        service,
        "_prepare_tushare",
        lambda *_: (_ for _ in ()).throw(RuntimeError("boom")),
    )
    command = service.SectorMarketCommand(
        date(2026, 11, 19), date(2026, 11, 19), ("801016.SI",), "tushare"
    )
    with pytest.raises(RuntimeError, match="boom"):
        service.prepare_sector_market_data(command)
    assert events == ["ddl", "rollback", "close"]


def test_normal_tushare_batch_intersects_listing_intervals_once(monkeypatch):
    from datetime import datetime
    from data_ingestion.stock_listing_source import StockListingInterval
    from data_ingestion.sw_daily_source import SectorDailyBar
    from morning_conference.sector_rotation import sector_market_data as service

    calls, published = [], []
    day = date(2026, 11, 19)
    bar = SectorDailyBar(
        "801016.SI",
        "种植业",
        day,
        *([Decimal("1000")] * 4),
        Decimal("1"),
        Decimal("100"),
        Decimal("1000"),
        source_observed_at=datetime(2026, 11, 25),
    )
    monkeypatch.setattr(service, "fetch_sw_daily", lambda *_: (bar, bar))
    monkeypatch.setattr(
        service,
        "_members_for_industry",
        lambda *_: (
            ("000001.SZ", "000002.SZ"),
            "种植业",
            ("membership_observed_after_target",),
            {"industry_level": 2},
        ),
    )

    def listings(codes):
        calls.append(codes)
        return {
            c: StockListingInterval(
                c,
                date(2000, 1, 1),
                date(2026, 11, 13) if c == "000001.SZ" else None,
                datetime(2026, 11, 25),
            )
            for c in codes
        }

    monkeypatch.setattr(service, "fetch_stock_listing_intervals", listings)
    monkeypatch.setattr(service, "_member_rows", lambda conn, members, day: [])
    monkeypatch.setattr(
        service,
        "_persist_rows",
        lambda conn, bars, stats, levels: published.extend(stats),
    )
    monkeypatch.setattr(service, "_readback", lambda *_: None)
    service._prepare_tushare(
        service.SectorMarketCommand(day, day, ("801016.SI",), "tushare"), object()
    )
    assert len(calls) == 1 and set(calls[0]) == {"000001.SZ", "000002.SZ"}
    assert all(
        s.stock_count == 1
        and s.kline_stock_count == 0
        and s.coverage_status == "partial"
        for s in published
    )
    monkeypatch.setattr(service, "fetch_stock_listing_intervals", lambda *_: {})
    published.clear()
    with pytest.raises(ValueError, match="listing_reference_incomplete"):
        service._prepare_tushare(
            service.SectorMarketCommand(day, day, ("801016.SI",), "tushare"), object()
        )
    assert published == []


def test_sector_member_statistics_consume_consistent_adjusted_closes():
    from data_ingestion.tushare_market_provider import _project_stock_from_raw
    from morning_conference.sector_rotation.sector_market_data import (
        compute_member_statistics,
    )

    first, target = date(2026, 11, 20), date(2026, 11, 23)
    rows = tuple(
        {
            "stock_code": "600475.SH",
            "trade_date": day.isoformat(),
            "open_price": Decimal("10.93"),
            "high_price": Decimal("10.93"),
            "low_price": Decimal("10.93"),
            "close_price": Decimal("10.93"),
            "volume": Decimal("1"),
            "amount": Decimal("1"),
        }
        for day in (first, target)
    )
    batch = _project_stock_from_raw(
        rows, {first: Decimal("5.3347"), target: Decimal("5.3347")}, target
    )
    a, b = batch.rows_by_mode["front"]
    stats = compute_member_statistics(
        ("600475.SH",),
        [
            {
                "stock_code": "600475.SH",
                "previous_close": a["close_price"],
                "close": b["close_price"],
                "volume": b["volume"],
                "amount": b["amount"],
            }
        ],
    )
    assert (stats.rise_count, stats.fall_count, stats.flat_count) == (0, 0, 1)

from copy import deepcopy
from datetime import date, datetime
from decimal import Decimal
import importlib.util
import json
from pathlib import Path

import pytest

from data_ingestion.stock_listing_source import StockListingInterval
from morning_conference.sector_rotation import sector_market_data as service

FIXTURE = Path(__file__).parents[1] / "fixtures/c06/listed_membership_intervals.json"


def snapshot():
    fixture = json.loads(FIXTURE.read_text())
    observed = datetime(2026, 11, 25)
    catalog = [
        dict(r, source_observed_at=observed, is_published=True)
        for r in fixture["catalog"]
    ]
    membership = []
    for row in fixture["membership"]:
        membership.append(
            dict(
                row,
                in_date=date.fromisoformat(row["in_date"]),
                out_date=date.fromisoformat(row["out_date"])
                if row["out_date"]
                else None,
                source_observed_at=observed,
            )
        )
    listings = {
        r["stock_code"]: StockListingInterval(
            r["stock_code"],
            date.fromisoformat(r["list_date"]),
            date.fromisoformat(r["delist_date"]) if r["delist_date"] else None,
            observed,
        )
        for r in fixture["listings"]
    }
    bars = [
        dict(r, trade_date=date.fromisoformat(r["trade_date"])) for r in fixture["qfq"]
    ]
    rows = []
    for day in fixture["trade_dates"]:
        for cat in catalog:
            r = dict.fromkeys(service._COLUMNS)
            r.update(
                sector_name=cat["industry_name"],
                sector_level=cat["industry_level"],
                trade_date=date.fromisoformat(day),
                sector_code=cat["industry_code"],
                classification_version="SW2021",
                data_source="tushare_sw_daily_v1",
                stock_count=4,
                kline_stock_count=1,
                coverage_status="partial",
                source_observed_at=observed,
                open_idx=Decimal("1000"),
                high_idx=Decimal("1000"),
                low_idx=Decimal("1000"),
                close_idx=Decimal("1000"),
                top_stock="000002.SZ",
                top_stock_name="保留名称",
                limit_up=3,
                avg_turnover=Decimal("1.25"),
            )
            rows.append(r)
    # The expected top stock of L1/L2A is 000001 on its first listed date.
    for row in rows:
        row["top_stock_name"] = None
    return (
        {
            "catalog": catalog,
            "membership": membership,
            "qfq": bars,
            "rows": rows,
            "trade_dates": tuple(date.fromisoformat(s) for s in fixture["trade_dates"]),
            "previous_trade_date": date(2026, 8, 18),
        },
        listings,
        fixture,
    )


def test_daily_recalculation_uses_real_fixture_and_keeps_missing_members():
    data, listings, fixture = snapshot()
    result = service._calculate_member_recalculation(data, listings)
    rows = {(r["sector_code"], r["trade_date"]): r for r in result["member_statistics"]}
    for expected in fixture["expected"]:
        row = rows["801011.SI", expected["trade_date"]]
        assert row["new"]["stock_count"] == expected["stock_count"]
        assert row["new"]["kline_stock_count"] == expected["kline_stock_count"]
        assert row["new"]["coverage_status"] == "partial"
        assert (
            rows["801010.SI", expected["trade_date"]]["new"]["stock_count"]
            == expected["stock_count"]
        )
    assert rows["801011.SI", "2026-11-12"]["new"]["stock_count"] == 3
    assert rows["801011.SI", "2026-11-13"]["new"]["stock_count"] == 2
    assert rows["801012.SI", "2026-11-10"]["new"]["stock_count"] == 0
    assert rows["801012.SI", "2026-11-10"]["coverage_ratio"] is None
    assert rows["801012.SI", "2026-11-10"]["new"]["top_stock"] is None
    assert {r["reason"] for r in result["member_exclusions"]} == {
        "not_yet_listed",
        "delisted_before_or_on_day",
    }
    assert any(r["stock_code"] == "000003.SZ" for r in result["missing_member_bars"])


def test_unknown_listing_and_stale_nonnull_name_fail_before_write():
    data, listings, _ = snapshot()
    with pytest.raises(ValueError, match="listing_reference_incomplete"):
        service._calculate_member_recalculation(data, {})
    row = next(
        r
        for r in data["rows"]
        if r["sector_code"] == "801011.SI" and r["trade_date"] == date(2026, 8, 20)
    )
    row["top_stock_name"] = "原名称"
    with pytest.raises(ValueError, match="top_stock_name_would_be_stale"):
        service._calculate_member_recalculation(data, listings)


def test_invalid_quality_is_missing_and_missing_previous_never_flat():
    data, listings, _ = snapshot()
    for row in data["qfq"]:
        if row["stock_code"] == "000002.SZ":
            row["rebuild_validation_status"] = "invalid"
    report = service._calculate_member_recalculation(data, listings)
    first = next(
        r
        for r in report["member_statistics"]
        if r["sector_code"] == "801011.SI" and r["trade_date"] == "2026-08-19"
    )
    assert first["new"]["stock_count"] == 2 and first["new"]["kline_stock_count"] == 0
    assert first["new"]["flat_count"] == 0


class Connection:
    def __init__(self):
        self.events = []

    def rollback(self):
        self.events.append("rollback")

    def commit(self):
        self.events.append("commit")

    def close(self):
        self.events.append("close")


@pytest.fixture
def configured(monkeypatch, tmp_path):
    data, listings, _ = snapshot()
    connection = Connection()
    monkeypatch.setattr(service, "_RECALC_OUTPUT_DIRECTORY", tmp_path)
    monkeypatch.setattr(service, "get_connection", lambda: connection)
    monkeypatch.setattr(
        service, "_connection_options", lambda: {"database": "ai_quant_sys_tushare"}
    )
    monkeypatch.setattr(service, "_begin_member_recalculation", lambda *_: None)
    monkeypatch.setattr(
        service, "_load_member_recalculation_snapshot", lambda *_: deepcopy(data)
    )
    monkeypatch.setattr(
        service, "_load_listing_evidence", lambda *_: (listings, "frozen")
    )
    monkeypatch.setattr(
        service,
        "fetch_stock_listing_intervals",
        lambda *_: pytest.fail("unexpected source IO"),
    )
    return data, listings, connection, tmp_path


def test_preview_is_zero_write_and_execute_requires_matching_preview(
    configured, monkeypatch
):
    data, _, connection, _ = configured
    preview = service.recalculate_sector_member_statistics(
        service.SectorMemberRecalculationCommand()
    )
    assert preview.status == "previewed" and preview.updated_industry_days == 0
    assert "commit" not in connection.events
    data["rows"][0]["stock_count"] = 999
    monkeypatch.setattr(
        service, "_update_member_statistics", lambda *_: pytest.fail("write on drift")
    )
    with pytest.raises(RuntimeError, match="recalculation_input_changed"):
        service.recalculate_sector_member_statistics(
            service.SectorMemberRecalculationCommand(execute=True)
        )
    assert "rollback" in connection.events


def test_execute_without_preview_fails(configured):
    with pytest.raises(ValueError, match="successful_preview_required"):
        service.recalculate_sector_member_statistics(
            service.SectorMemberRecalculationCommand(execute=True)
        )


@pytest.mark.parametrize("field", ["catalog", "membership", "qfq"])
def test_each_source_input_is_fingerprinted(configured, monkeypatch, field):
    data, _, _, _ = configured
    service.recalculate_sector_member_statistics(
        service.SectorMemberRecalculationCommand()
    )
    data[field][0]["changed"] = "drift"
    monkeypatch.setattr(
        service, "_update_member_statistics", lambda *_: pytest.fail("write on drift")
    )
    with pytest.raises(RuntimeError, match="recalculation_input_changed"):
        service.recalculate_sector_member_statistics(
            service.SectorMemberRecalculationCommand(execute=True)
        )


def test_execute_rollback_on_readback_failure(configured, monkeypatch):
    _, _, connection, _ = configured
    service.recalculate_sector_member_statistics(
        service.SectorMemberRecalculationCommand()
    )
    monkeypatch.setattr(
        service,
        "_update_member_statistics",
        lambda *_: (_ for _ in ()).throw(RuntimeError("readback_failed")),
    )
    with pytest.raises(RuntimeError, match="readback_failed"):
        service.recalculate_sector_member_statistics(
            service.SectorMemberRecalculationCommand(execute=True)
        )
    assert "rollback" in connection.events and "commit" not in connection.events


def test_missing_frozen_evidence_fails_without_network(tmp_path, monkeypatch):
    monkeypatch.setattr(service, "_RECALC_OUTPUT_DIRECTORY", tmp_path)
    with pytest.raises(ValueError, match="listing_evidence_missing"):
        service._load_listing_evidence(("000001.SZ",))


def test_command_and_cli_modes(monkeypatch, capsys):
    with pytest.raises(ValueError, match="target_date_invalid"):
        service.SectorMemberRecalculationCommand(date(2026, 11, 20))
    path = Path(__file__).parents[2] / "scripts/recalculate_c06_sector_members.py"
    spec = importlib.util.spec_from_file_location("c06_recalc_cli", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    monkeypatch.setattr(
        module,
        "recalculate_sector_member_statistics",
        lambda *_: service.SectorMemberRecalculationResult(
            "preview", "previewed", 0, 0, {}, {}
        ),
    )
    assert module.main([]) == 0
    assert json.loads(capsys.readouterr().out)["status"] == "previewed"
    with pytest.raises(SystemExit):
        module.main(["--execute", "--refresh-listing-evidence"])
    assert module.main(["--target-date", "2026-11-20"]) != 0


def test_failed_preview_cannot_leave_an_old_successful_audit(configured, monkeypatch):
    _, _, _, directory = configured
    service.recalculate_sector_member_statistics(
        service.SectorMemberRecalculationCommand()
    )

    def denied():
        raise RuntimeError("database_connection_failed")

    monkeypatch.setattr(service, "get_connection", denied)
    with pytest.raises(RuntimeError, match="database_connection_failed"):
        service.recalculate_sector_member_statistics(
            service.SectorMemberRecalculationCommand()
        )
    audit = json.loads(
        (directory / "c06_member_recalculation_2026-11-19_preview.json").read_text()
    )
    assert audit["status"] == "failed"


def test_changed_frozen_listing_fingerprint_rejects_execute(configured, monkeypatch):
    _, listings, connection, _ = configured
    service.recalculate_sector_member_statistics(
        service.SectorMemberRecalculationCommand()
    )
    monkeypatch.setattr(
        service, "_load_listing_evidence", lambda *_: (listings, "refreshed")
    )
    monkeypatch.setattr(
        service,
        "_update_member_statistics",
        lambda *_: pytest.fail("write on evidence drift"),
    )
    with pytest.raises(RuntimeError, match="recalculation_input_changed"):
        service.recalculate_sector_member_statistics(
            service.SectorMemberRecalculationCommand(execute=True)
        )
    assert "commit" not in connection.events

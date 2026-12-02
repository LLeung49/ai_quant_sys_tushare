from datetime import date, timedelta

import pytest

from morning_conference.sector_rotation.sector_market_data import (
    SectorWindowBackfillCommand,
    audit_sector_window_readiness,
    backfill_sector_windows,
    derive_sector_window_context,
    fetch_sector_window_bars,
)


def test_command_defaults_to_two_levels_and_target():
    command = SectorWindowBackfillCommand()
    assert command.target_date == date(2026, 11, 19)
    assert command.sector_levels == (1, 2)
    assert command.observations == 61
    assert command.execute is False


def test_command_rejects_non_target_date():
    with pytest.raises(ValueError, match="target_date_invalid"):
        SectorWindowBackfillCommand(target_date=date(2026, 11, 20))


def test_context_freezes_calendar_catalog_and_audit_keys():
    q = {
        "trade_dates": [date(2026, 8, 19), date(2026, 11, 19)],
        "catalog": {1: ["801010.SI"], 2: ["801011.SI"]},
    }
    context = derive_sector_window_context(q, observations=2)
    assert context.trade_dates == tuple(q["trade_dates"])
    assert context.catalog_counts == {1: 1, 2: 1}
    assert context.audit_key_count == 4
    assert context.request_budget == 2


def test_context_requires_full_window():
    with pytest.raises(ValueError, match="trade_window_insufficient"):
        derive_sector_window_context(
            {"trade_dates": [date(2026, 11, 19)], "catalog": {1: [], 2: []}}
        )


def test_formal_context_requires_exact_two_level_catalog(monkeypatch):
    from morning_conference.sector_rotation import sector_market_data as service

    monkeypatch.setattr(
        service,
        "_query",
        lambda _connection, sql, params=(): (
            [{"trade_date": date(2026, 11, 19)}] * 61
            if "trade_stock_daily_qfq" in sql
            else [{"industry_code": "801010.SI", "industry_level": 1}]
        ),
    )
    with pytest.raises(RuntimeError, match="industry_catalog_count_mismatch"):
        service.load_sector_window_context(object(), SectorWindowBackfillCommand())


def test_fetch_records_empty_source_without_fake_bars():
    result = fetch_sector_window_bars(
        ["801010.SI"],
        lambda codes, start, end: [],
        date(2026, 8, 19),
        date(2026, 11, 19),
        expected_observations=61,
    )
    assert result.bars == ()
    assert result.gaps[(1, "801010.SI")] == "source_empty"


def test_window_progress_counts_each_expected_key_for_available_and_gap_sources():
    days = tuple(date(2026, 8, day) for day in range(1, 4))

    class Bar:
        def __init__(self, code, day):
            self.sector_code = code
            self.trade_date = day

    events = []
    result = fetch_sector_window_bars(
        ("801010.SI", "801011.SI"),
        lambda codes, *_: (
            [Bar(codes[0], day) for day in days] if codes[0] == "801010.SI" else []
        ),
        days[0],
        days[-1],
        expected_observations=3,
        level=1,
        expected_dates=days,
        on_work_item=lambda level, code, day, state: events.append(
            (level, code, day, state)
        ),
    )
    assert len(events) == 6
    assert len({(level, code, day) for level, code, day, _ in events}) == 6
    assert [state for _, code, _, state in events if code == "801010.SI"] == [
        "available"
    ] * 3
    assert [state for _, code, _, state in events if code == "801011.SI"] == [
        "unavailable"
    ] * 3
    assert result.gaps == {(1, "801011.SI"): "source_empty"}


def test_window_progress_conserves_10065_keys_and_preserves_partial_readiness():
    days = tuple(date(2026, 1, 1) + timedelta(days=offset) for offset in range(61))
    codes = tuple(f"80{n:04d}.SI" for n in range(165))
    rejected = set(codes[-10:])

    class Bar:
        def __init__(self, code, day):
            self.sector_code, self.trade_date = code, day

    terminal = []

    def fetcher(scope, *_):
        code = scope[0]
        return [] if code in rejected else [Bar(code, day) for day in days]

    result = fetch_sector_window_bars(
        codes,
        fetcher,
        days[0],
        days[-1],
        expected_observations=61,
        expected_dates=days,
        on_work_item=lambda level, code, day, state: terminal.append(
            (code, day, state)
        ),
    )
    assert len(terminal) == 10065
    assert len({(code, day) for code, day, _ in terminal}) == 10065
    assert sum(state == "available" for _, _, state in terminal) == 9455
    assert sum(state == "unavailable" for _, _, state in terminal) == 610
    readiness = audit_sector_window_readiness(
        {1: {code: 61 for code in codes if code not in rejected}, 2: {}},
        {1: 1.0, 2: 0.0},
        minimum_industries=200,
    )
    assert readiness[1].status == "PARTIAL"
    assert len(result.gaps) == 10


def test_readiness_is_evaluated_per_level():
    audits = audit_sector_window_readiness(
        {1: {f"a{i}": 61 for i in range(20)}, 2: {f"b{i}": 61 for i in range(19)}},
        target_date_coverage={1: 1.0, 2: 1.0},
    )
    assert audits[1].status == "READY"
    assert audits[2].status == "PARTIAL"


def test_readiness_excludes_target_member_coverage_below_threshold():
    audits = audit_sector_window_readiness(
        {1: {f"a{i}": 61 for i in range(20)}, 2: {}},
        target_date_coverage={
            1: {f"a{i}": (0.79 if i == 0 else 0.80) for i in range(20)},
            2: {},
        },
    )
    assert audits[1].eligible_industries == 19
    assert audits[1].status == "PARTIAL"


def test_preview_reads_context_without_fetching_or_writing(monkeypatch):
    from morning_conference.sector_rotation import sector_market_data as service

    events = []

    class Connection:
        def close(self):
            events.append("close")

        def commit(self):
            events.append("commit")

        def rollback(self):
            events.append("rollback")

    dates = [date(2026, 8, 19), date(2026, 8, 20)]
    context = derive_sector_window_context(
        {"trade_dates": dates, "catalog": {1: ["801010.SI"], 2: ["801011.SI"]}},
        observations=2,
    )
    monkeypatch.setattr(
        service, "_connection_options", lambda: {"database": "ai_quant_sys_tushare"}
    )
    monkeypatch.setattr(service, "get_connection", lambda: Connection())
    monkeypatch.setattr(service, "load_sector_window_context", lambda *_: context)

    result = backfill_sector_windows(
        SectorWindowBackfillCommand(observations=61),
        fetcher=lambda *_: events.append("fetch"),
    )
    assert result.mode == "preview"
    assert result.context is context
    assert events == ["close"]


def test_complete_source_requires_exact_expected_dates():
    class Bar:
        def __init__(self, day):
            self.trade_date = day

    expected = (date(2026, 11, 18), date(2026, 11, 19))
    result = fetch_sector_window_bars(
        ["801010.SI"],
        lambda *_: [Bar(expected[1])],
        expected[0],
        expected[1],
        expected_observations=2,
        expected_dates=expected,
    )
    assert result.bars == ()
    assert result.gaps[(1, "801010.SI")] == "source_gap"


def test_fetcher_receives_one_code_tuple_per_request():
    calls = []
    fetch_sector_window_bars(
        ["801010.SI"],
        lambda codes, *_: calls.append(codes) or [],
        date(2026, 8, 19),
        date(2026, 11, 19),
    )
    assert calls == [("801010.SI",)]


def test_execute_collects_before_single_transaction_and_commits(monkeypatch):
    from morning_conference.sector_rotation import sector_market_data as service

    events = []

    class Connection:
        def commit(self):
            events.append("commit")

        def rollback(self):
            events.append("rollback")

        def close(self):
            events.append("close")

    context = derive_sector_window_context(
        {
            "trade_dates": [date(2026, 11, 19)],
            "catalog": {1: ["801010.SI"], 2: ["801011.SI"]},
        },
        observations=1,
    )
    collected = service.SectorWindowPreparedRows(
        (), (), (), {(2, "801011.SI"): "source_empty"}
    )
    monkeypatch.setattr(
        service, "_connection_options", lambda: {"database": "ai_quant_sys_tushare"}
    )
    monkeypatch.setattr(service, "get_connection", lambda: Connection())
    monkeypatch.setattr(service, "load_sector_window_context", lambda *_: context)
    monkeypatch.setattr(
        service,
        "_collect_sector_window_rows",
        lambda *_: (events.append("collect"), collected)[1],
    )
    monkeypatch.setattr(
        service, "_ensure_sector_table", lambda *_: events.append("ensure")
    )
    monkeypatch.setattr(service, "_persist_rows", lambda *_: events.append("persist"))
    monkeypatch.setattr(service, "_readback", lambda *_: events.append("readback"))

    result = backfill_sector_windows(SectorWindowBackfillCommand(execute=True))
    assert result.mode == "execute"
    assert result.gaps == {(2, "801011.SI"): "source_empty"}
    assert events == ["collect", "ensure", "persist", "readback", "commit", "close"]


def test_execute_rolls_back_on_publish_failure(monkeypatch):
    from morning_conference.sector_rotation import sector_market_data as service

    events = []

    class Connection:
        def commit(self):
            events.append("commit")

        def rollback(self):
            events.append("rollback")

        def close(self):
            events.append("close")

    context = derive_sector_window_context(
        {"trade_dates": [date(2026, 11, 19)], "catalog": {1: [], 2: []}},
        observations=1,
    )
    collected = service.SectorWindowPreparedRows((), (), (), {})
    monkeypatch.setattr(
        service, "_connection_options", lambda: {"database": "ai_quant_sys_tushare"}
    )
    monkeypatch.setattr(service, "get_connection", lambda: Connection())
    monkeypatch.setattr(service, "load_sector_window_context", lambda *_: context)
    monkeypatch.setattr(service, "_collect_sector_window_rows", lambda *_: collected)
    monkeypatch.setattr(service, "_ensure_sector_table", lambda *_: None)
    monkeypatch.setattr(
        service,
        "_persist_rows",
        lambda *_: (_ for _ in ()).throw(RuntimeError("write_failed")),
    )

    with pytest.raises(RuntimeError, match="write_failed"):
        backfill_sector_windows(SectorWindowBackfillCommand(execute=True))
    assert events == ["rollback", "close"]


def test_cli_defaults_to_preview_and_rejects_other_anchor(monkeypatch, capsys):
    import importlib.util
    from pathlib import Path

    from morning_conference.sector_rotation import sector_market_data as service

    path = Path(__file__).parents[2] / "scripts/backfill_c06_sector_windows.py"
    spec = importlib.util.spec_from_file_location("c06_window_cli", path)
    cli = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(cli)

    context = derive_sector_window_context(
        {"trade_dates": [date(2026, 11, 19)], "catalog": {1: [], 2: []}},
        observations=1,
    )
    seen = []
    monkeypatch.setattr(
        cli,
        "backfill_sector_windows",
        lambda command, **kwargs: (
            seen.append(command)
            or service.SectorWindowBackfillResult("preview", context, gaps={})
        ),
    )
    assert cli.main([]) == 0
    assert seen[0].execute is False
    output = capsys.readouterr().out
    assert '"mode": "preview"' in output
    assert '"bar_count": 0' in output
    assert '"catalog"' not in output
    with pytest.raises(ValueError, match="target_date_invalid"):
        cli.main(["--target-date", "2026-11-20"])


def test_window_batch_uses_one_listing_reference_and_daily_boundaries(monkeypatch):
    from datetime import datetime
    from decimal import Decimal
    from data_ingestion.stock_listing_source import StockListingInterval
    from data_ingestion.sw_daily_source import SectorDailyBar
    from morning_conference.sector_rotation import sector_market_data as service

    days = (date(2026, 11, 12), date(2026, 11, 13))
    observed = datetime(2026, 11, 25)
    catalog = {
        "801010.SI": {
            "industry_code": "801010.SI",
            "industry_name": "父",
            "industry_level": 1,
            "source_observed_at": observed,
        },
        "801011.SI": {
            "industry_code": "801011.SI",
            "industry_name": "子",
            "industry_level": 2,
            "parent_code": "801010.SI",
            "source_observed_at": observed,
        },
    }
    inputs = service.SectorWindowInputs(
        catalog,
        {"801010.SI": ("801011.SI",)},
        (
            {
                "stock_code": "000001.SZ",
                "l2_code": "801011.SI",
                "in_date": date(2000, 1, 1),
                "out_date": None,
            },
        ),
        {},
        dict(zip(days, (date(2026, 11, 11), days[0]))),
    )
    context = service.derive_sector_window_context(
        {"trade_dates": days, "catalog": {1: ["801010.SI"], 2: ["801011.SI"]}},
        observations=2,
    )
    monkeypatch.setattr(service, "_load_sector_window_inputs", lambda *_: inputs)
    calls = []

    def fetch_listings(codes):
        calls.append(codes)
        return {
            "000001.SZ": StockListingInterval(
                "000001.SZ", date(2000, 1, 1), days[1], observed
            )
        }

    monkeypatch.setattr(service, "fetch_stock_listing_intervals", fetch_listings)

    def fetcher(codes, start, end):
        code = codes[0]
        return [
            SectorDailyBar(
                code,
                catalog[code]["industry_name"],
                day,
                *([Decimal("1000")] * 4),
                Decimal("1"),
                Decimal("100"),
                Decimal("1000"),
                source_observed_at=observed,
            )
            for day in days
        ]

    result = service._collect_sector_window_rows(object(), context, fetcher)
    assert len(calls) == 1
    assert [r.stock_count for r in result.statistics] == [1, 0, 1, 0]
    assert all(r.coverage_status == "partial" for r in result.statistics)
    monkeypatch.setattr(service, "fetch_stock_listing_intervals", lambda *_: {})
    with pytest.raises(ValueError, match="listing_reference_incomplete"):
        service._collect_sector_window_rows(object(), context, fetcher)

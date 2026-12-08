import importlib.util
from pathlib import Path


def _module():
    p = Path(__file__).parents[2] / "scripts/daily_local.py"
    spec = importlib.util.spec_from_file_location("daily_local", p)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_coverage_separates_bj_and_rejects_partial_tracks():
    m = _module()
    assets = {
        "000001.SZ": {"asset_type": "a_share"},
        "510300.SH": {"asset_type": "exchange_etf"},
        "830001.BJ": {"asset_type": "a_share"},
    }
    sets = [
        {"000001.SZ", "510300.SH"},
        {"000001.SZ", "510300.SH"},
        {"000001.SZ", "510300.SH"},
    ]
    assert m.coverage(assets, sets)["ready"] is True
    sets[2].remove("000001.SZ")
    assert m.coverage(assets, sets)["ready"] is False


def test_plan_is_default_and_does_not_execute(monkeypatch, capsys):
    m = _module()
    monkeypatch.setattr(
        m,
        "run_step",
        lambda *args: (_ for _ in ()).throw(AssertionError("must not execute")),
    )
    assert m.main(["--date", "2026-12-01"]) == 0
    assert "计划" in capsys.readouterr().out


def test_future_date_is_rejected():
    m = _module()
    assert m.main(["--date", "2999-12-01", "--execute"]) == 2


def test_execution_runs_selected_steps_in_order_and_stops_on_failure(monkeypatch):
    m = _module()
    seen = []

    def run(step, target):
        seen.append((step, target.isoformat()))
        if step == "macd":
            raise RuntimeError("example failure")

    monkeypatch.setattr(m, "run_step", run)
    assert m.main(["--date", "2026-12-01", "--execute"]) == 1
    assert seen == [
        ("market", "2026-12-01"),
        ("pattern", "2026-12-01"),
        ("macd", "2026-12-01"),
    ]


def test_single_step_uses_target_date(monkeypatch):
    m = _module()
    seen = []
    monkeypatch.setattr(
        m, "run_step", lambda step, target: seen.append((step, target.isoformat()))
    )
    assert m.main(["--date", "2026-12-01", "--step", "medium", "--execute"]) == 0
    assert seen == [("medium", "2026-12-01")]


def test_short_step_runs_both_levels_on_target_and_accepts_partial(monkeypatch, capsys):
    from datetime import date
    from types import SimpleNamespace
    import data_ingestion.db_config as db_config
    from morning_conference.sector_rotation2 import short_term_rotation

    m = _module()
    monkeypatch.setattr(
        db_config, "_connection_options", lambda: {"database": "ai_quant_sys_tushare"}
    )
    monkeypatch.setattr(m, "check_market", lambda target: None)
    calls = []

    def run(command, *, persist=False):
        calls.append(
            (command.as_of_date, command.sector_level, command.source_stage, persist)
        )
        return SimpleNamespace(
            availability="partial",
            eligible_sector_count=21,
            skipped_sector_count=1,
            total_sector_count=22,
            coverage_notes=("example",),
            run_id="run",
        )

    monkeypatch.setattr(short_term_rotation, "run_short_term_rotation", run)
    m.run_step("short", date(2026, 12, 1))
    assert calls == [
        (date(2026, 12, 1), 1, "tushare", True),
        (date(2026, 12, 1), 2, "tushare", True),
    ]
    assert "partial" in capsys.readouterr().out


def test_short_step_stops_when_first_level_unavailable(monkeypatch):
    from datetime import date
    from types import SimpleNamespace
    import pytest
    import data_ingestion.db_config as db_config
    from morning_conference.sector_rotation2 import short_term_rotation

    m = _module()
    monkeypatch.setattr(
        db_config, "_connection_options", lambda: {"database": "ai_quant_sys_tushare"}
    )
    monkeypatch.setattr(m, "check_market", lambda target: None)
    calls = []

    def run(command, *, persist=False):
        calls.append(command.sector_level)
        return SimpleNamespace(
            availability="not_available",
            eligible_sector_count=0,
            skipped_sector_count=31,
            total_sector_count=31,
            coverage_notes=("window",),
            run_id=None,
        )

    monkeypatch.setattr(short_term_rotation, "run_short_term_rotation", run)
    with pytest.raises(RuntimeError, match="短期轮动"):
        m.run_step("short", date(2026, 12, 1))
    assert calls == [1]


def test_all_plan_includes_short_after_industry(monkeypatch):
    m = _module()
    seen = []
    monkeypatch.setattr(m, "run_step", lambda step, target: seen.append(step))
    assert m.main(["--date", "2026-12-01", "--execute"]) == 0
    assert seen[-4:] == ["industry", "macd_pool", "medium", "short"]
    assert m.main(["--date", "2026-12-01", "--step", "short"]) == 0


def test_short_second_level_failure_propagates(monkeypatch):
    from datetime import date
    from types import SimpleNamespace
    import pytest
    import data_ingestion.db_config as db_config
    from morning_conference.sector_rotation2 import short_term_rotation

    m = _module()
    monkeypatch.setattr(
        db_config, "_connection_options", lambda: {"database": "ai_quant_sys_tushare"}
    )
    monkeypatch.setattr(m, "check_market", lambda target: None)
    calls = []

    def run(command, *, persist=False):
        calls.append(command.sector_level)
        if command.sector_level == 2:
            raise RuntimeError("provider_failed")
        return SimpleNamespace(
            availability="partial",
            eligible_sector_count=21,
            skipped_sector_count=1,
            total_sector_count=22,
            coverage_notes=(),
            run_id="committed",
        )

    monkeypatch.setattr(short_term_rotation, "run_short_term_rotation", run)
    with pytest.raises(RuntimeError, match="provider_failed"):
        m.run_step("short", date(2026, 12, 1))
    assert calls == [1, 2]


def test_default_all_skips_members_and_opt_in_inserts_it(monkeypatch):
    m = _module()
    seen = []
    monkeypatch.setattr(m, "run_step", lambda step, target: seen.append(step))
    assert m.main(["--date", "2026-12-01", "--execute"]) == 0
    assert "members" not in seen
    seen.clear()
    assert m.main(["--date", "2026-12-01", "--refresh-members", "--execute"]) == 0
    assert seen.index("members") + 1 == seen.index("industry")


def test_windows_clamped_and_grouped_to_five():
    from datetime import date, timedelta

    m = _module()
    target = date(2026, 12, 4)
    rows = [{"industry_code": f"801{i:03d}.SI", "industry_level": 2} for i in range(7)]
    rows += [{"industry_code": "801078.SI", "industry_level": 2}]
    latest = {(row["industry_code"], 2): target - timedelta(days=40) for row in rows}
    plan = m.plan_industry_windows(target, rows, latest)
    assert len(plan["isolated"]) == 1
    assert sorted(len(batch["codes"]) for batch in plan["batches"]) == [2, 2, 5, 5]
    assert all((b["end"] - b["start"]).days + 1 <= 31 for b in plan["batches"])
    assert all(b["start"] >= target - timedelta(days=61) for b in plan["batches"])


def test_window_boundaries_and_older_gap():
    from datetime import date, timedelta

    m = _module()
    target = date(2026, 12, 4)
    for gap in (31, 32, 62, 63):
        row = {"industry_code": "801001.SI", "industry_level": 1}
        plan = m.plan_industry_windows(
            target, [row], {("801001.SI", 1): target - timedelta(days=gap)}
        )
        dates = [b for b in plan["batches"]]
        assert sum((x["end"] - x["start"]).days + 1 for x in dates) == min(gap, 62)
        assert bool(plan["older_gaps"]) == (gap > 62)


def test_inventory_preview_is_only_read_only(monkeypatch, capsys):
    m = _module()
    monkeypatch.setattr(m, "inventory_preview", lambda target: {"only": "read"})
    monkeypatch.setattr(
        m, "run_step", lambda *x: (_ for _ in ()).throw(AssertionError())
    )
    assert m.main(["--date", "2026-12-04", "--inventory-preview"]) == 0
    assert "read" in capsys.readouterr().out


def test_industry_batches_stop_on_unknown_failure_and_continue_explicit_missing():
    from datetime import date
    from types import SimpleNamespace
    import pytest

    m = _module()
    day = date(2026, 12, 4)
    plan = {
        "batches": [
            {"start": day, "end": day, "codes": ("A", "B")},
            {"start": day, "end": day, "codes": ("C",)},
        ],
        "isolated": [],
        "older_gaps": [],
        "unknown_history": [],
    }
    calls = []

    def run(batch):
        calls.append(batch["codes"])
        return SimpleNamespace(
            coverage_status="complete",
            bars=[SimpleNamespace(sector_code="A")]
            if len(calls) == 1
            else [SimpleNamespace(sector_code="C")],
        )

    result = m.execute_industry_batches(plan, run)
    assert calls == [("A", "B"), ("C",)]
    assert result == [
        {"code": "B", "start": day, "end": day, "reason": "source_no_bar_in_result"}
    ]
    calls.clear()

    def fail(batch):
        calls.append(batch["codes"])
        raise RuntimeError("provider_failed")

    with pytest.raises(RuntimeError, match="provider_failed"):
        m.execute_industry_batches(plan, fail)
    assert calls == [("A", "B")]


def test_inventory_uses_read_only_transaction_and_source_identity(monkeypatch):
    from datetime import date
    import data_ingestion.db_config as db

    m = _module()

    class Cursor:
        def __init__(self):
            self.queries = []

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def execute(self, sql, params=None):
            assert sql.startswith(("SET TRANSACTION", "START TRANSACTION", "SELECT "))
            self.queries.append((sql, params))

        def fetchall(self):
            if "trade_sw_industry" in self.queries[-1][0]:
                return [{"industry_code": "801001.SI", "industry_level": 1}]
            return [
                {
                    "sector_code": "801001.SI",
                    "sector_level": 1,
                    "latest": date(2026, 12, 3),
                }
            ]

        def fetchone(self):
            sql = self.queries[-1][0]
            if "trade_sw_member_history" in sql:
                return {"latest_observation": None, "member_rows": 1}
            if "COUNT(*)" in sql:
                return {"target_rows": 0}
            return {"latest": date(2026, 12, 3)}

    class Connection:
        def __init__(self):
            self.cur = Cursor()
            self.closed = False

        def cursor(self, *args):
            return self.cur

        def close(self):
            self.closed = True

    conn = Connection()
    monkeypatch.setattr(
        db, "_connection_options", lambda: {"database": "ai_quant_sys_tushare"}
    )
    monkeypatch.setattr(db, "get_connection", lambda: conn)
    plan = m.inventory_preview(date(2026, 12, 4))
    assert conn.closed and len(plan["batches"]) == 1
    assert conn.cur.queries[1][0] == "SET TRANSACTION READ ONLY"
    latest_sql, params = next(
        (q, p)
        for q, p in conn.cur.queries
        if "MAX(trade_date)" in q and "trade_sector_daily" in q
    )
    assert "classification_version=%s" in latest_sql and "data_source=%s" in latest_sql
    assert params[:2] == ("SW2021", "tushare_sw_daily_v1")


def test_source_empty_batch_can_isolate_only_after_other_industry_succeeds():
    from datetime import date
    from types import SimpleNamespace
    import pytest

    m = _module()
    day = date(2026, 12, 4)
    plan = {
        "batches": [{"start": day, "end": day, "codes": ("A", "B")}],
        "isolated": [],
        "older_gaps": [],
        "unknown_history": [],
    }
    calls = []

    def run(batch):
        calls.append(batch["codes"])
        if batch["codes"] in (("A", "B"), ("B",)):
            raise ValueError("source_empty")
        return SimpleNamespace(
            coverage_status="complete", bars=[SimpleNamespace(sector_code="A")]
        )

    missing = m.execute_industry_batches(plan, run)
    assert calls == [("A", "B"), ("A",), ("B",)]
    assert [x["code"] for x in missing] == ["B"]
    with pytest.raises(ValueError, match="source_empty"):
        m.execute_industry_batches(
            plan, lambda batch: (_ for _ in ()).throw(ValueError("source_empty"))
        )


def test_preview_flags_reject_conflicts():
    import pytest

    m = _module()
    for args in (
        ["--date", "2026-12-04", "--step", "market", "--refresh-members"],
        ["--date", "2026-12-04", "--execute", "--inventory-preview"],
        ["--date", "2026-12-04", "--step", "short", "--inventory-preview"],
    ):
        with pytest.raises(SystemExit) as error:
            m.main(args)
        assert error.value.code == 2


def test_target_existing_unknown_history_and_explicit_member_step(monkeypatch):
    from datetime import date

    m = _module()
    target = date(2026, 12, 4)
    catalog = [
        {"industry_code": "801001.SI", "industry_level": 1},
        {"industry_code": "801002.SI", "industry_level": 1},
    ]
    plan = m.plan_industry_windows(target, catalog, {("801001.SI", 1): target})
    assert all("801001.SI" not in b["codes"] for b in plan["batches"])
    assert plan["unknown_history"][0]["code"] == "801002.SI"
    seen = []
    monkeypatch.setattr(m, "run_step", lambda step, day: seen.append((step, day)))
    assert m.main(["--date", "2026-12-04", "--step", "members", "--execute"]) == 0
    assert seen == [("members", target)]


def test_both_known_industries_are_isolated_and_healthy_kept():
    from datetime import date

    m = _module()
    target = date(2026, 12, 4)
    catalog = [
        {"industry_code": c, "industry_level": level}
        for c, level in (("801078.SI", 2), ("801890.SI", 1), ("801001.SI", 1))
    ]
    latest = {
        (r["industry_code"], r["industry_level"]): date(2026, 12, 3) for r in catalog
    }
    plan = m.plan_industry_windows(target, catalog, latest)
    assert {r["code"] for r in plan["isolated"]} == {"801078.SI", "801890.SI"}
    assert [b["codes"] for b in plan["batches"]] == [("801001.SI",)]
    assert all("301661.SZ" in r["reason"] for r in plan["isolated"])


def test_system_failures_never_retry_or_continue():
    from datetime import date
    import pytest

    m = _module()
    day = date(2026, 12, 4)
    plan = {
        "batches": [
            {"start": day, "end": day, "codes": ("A", "B")},
            {"start": day, "end": day, "codes": ("C",)},
        ]
    }
    for error in (
        RuntimeError("rate_limited"),
        RuntimeError("authentication_failed"),
        RuntimeError("database_failed"),
        ValueError("unknown"),
    ):
        called = []

        def fail(batch):
            called.append(batch["codes"])
            raise error

        with pytest.raises(type(error)):
            m.execute_industry_batches(plan, fail)
        assert called == [("A", "B")]


def test_market_coverage_threshold_and_no_cross_track_relaxation():
    m = _module()
    assets = {f"{n:06d}.SZ": {"asset_type": "a_share"} for n in range(100)}
    assets.update({f"{n:06d}.SH": {"asset_type": "exchange_etf"} for n in range(100)})
    codes = set(assets)
    missing_stock = "000000.SZ"
    missing_etf = "000000.SH"
    valid = codes - {missing_stock, missing_etf}
    assert m.coverage(assets, [valid, valid, valid])["ready"]
    assert not m.coverage(assets, [valid, valid, valid | {missing_stock}])["ready"]
    invalid = valid - {"000001.SZ"}
    assert not m.coverage(assets, [invalid, invalid, invalid])["ready"]


def test_missing_members_stops_industry_without_writes(monkeypatch):
    from datetime import date
    import pytest
    from data_ingestion import db_config
    from morning_conference.sector_rotation import sector_market_data

    m = _module()
    monkeypatch.setattr(
        db_config, "_connection_options", lambda: {"database": "ai_quant_sys_tushare"}
    )
    monkeypatch.setattr(m, "check_market", lambda target: None)
    monkeypatch.setattr(
        m,
        "inventory_preview",
        lambda target: {
            "catalog_count": 2,
            "member_observation": {"member_rows": 0},
            "batches": [],
            "isolated": [],
            "older_gaps": [],
            "unknown_history": [],
        },
    )
    monkeypatch.setattr(
        sector_market_data,
        "prepare_sector_market_data",
        lambda command: pytest.fail("must not write"),
    )
    with pytest.raises(RuntimeError, match="成员证据"):
        m.run_step("industry", date(2026, 12, 4))


def test_observed_member_times_are_reported_without_pit_assumption(monkeypatch):
    from datetime import date, datetime
    import data_ingestion.db_config as db

    m = _module()

    class Cursor:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def execute(self, sql, params=None):
            self.sql = sql

        def fetchall(self):
            return []

        def fetchone(self):
            if "trade_sw_member_history" in self.sql:
                return {
                    "earliest_observation": datetime(2026, 12, 1),
                    "latest_observation": datetime(2026, 12, 5),
                    "member_rows": 1,
                }
            if "COUNT(*)" in self.sql:
                return {"target_rows": 0}
            return {"latest": None}

    class Conn:
        def cursor(self, *args):
            return Cursor()

        def close(self):
            pass

    monkeypatch.setattr(
        db, "_connection_options", lambda: {"database": "ai_quant_sys_tushare"}
    )
    monkeypatch.setattr(db, "get_connection", lambda: Conn())
    result = m.inventory_preview(date(2026, 12, 4))
    assert result["member_observation"]["earliest_observation"].date() < date(
        2026, 12, 4
    )
    assert result["member_observation"]["latest_observation"].date() > date(2026, 12, 4)


def test_market_closed_and_scanner_failure_stop_steps(monkeypatch):
    from datetime import date
    from types import SimpleNamespace
    import pytest
    from data_ingestion import db_config, market_update

    m = _module()
    monkeypatch.setattr(
        db_config, "_connection_options", lambda: {"database": "ai_quant_sys_tushare"}
    )
    monkeypatch.setattr(
        market_update,
        "_create_market_update_progress",
        lambda stream: SimpleNamespace(close=lambda: None),
    )
    monkeypatch.setattr(
        market_update,
        "_update_market_history",
        lambda *a, **kw: SimpleNamespace(
            status="closed", report_path=None, securities=[]
        ),
    )
    monkeypatch.setattr(m, "check_market", lambda target: None)
    with pytest.raises(RuntimeError, match="非交易日"):
        m.run_step("market", date(2026, 12, 4))
    fake = SimpleNamespace(
        MacdScannerRequest=lambda **kw: kw,
        scan_macd_market=lambda request: SimpleNamespace(
            status="failed",
            scanned_count=0,
            skipped_count=0,
            failed_count=1,
            report_path=None,
            stock_csv=None,
            etf_csv=None,
        ),
    )
    monkeypatch.setattr(m, "scanner", lambda *args: fake)
    with pytest.raises(RuntimeError, match="扫描失败"):
        m.run_step("macd", date(2026, 12, 4))


def test_closed_or_incomplete_calendar_is_not_treated_as_trading_day(monkeypatch):
    from datetime import date
    import pytest
    from data_ingestion import market_universe, market_update

    day = date(2026, 12, 6)
    monkeypatch.setattr(
        market_universe,
        "_reference_rows",
        lambda *args: [{"exchange": "SSE", "cal_date": "20261206", "is_open": 0}],
    )
    assert market_update._sessions("tushare", day, day) == []
    monkeypatch.setattr(market_universe, "_reference_rows", lambda *args: [])
    with pytest.raises(ValueError, match="calendar_incomplete"):
        market_update._sessions("tushare", day, day)


def test_medium_second_level_unavailable_stops_after_first_commit(monkeypatch):
    from datetime import date
    from types import SimpleNamespace
    import pytest
    from data_ingestion import db_config
    from morning_conference.sector_rotation2 import medium_term_rotation

    m = _module()
    monkeypatch.setattr(
        db_config, "_connection_options", lambda: {"database": "ai_quant_sys_tushare"}
    )
    monkeypatch.setattr(m, "check_market", lambda target: None)
    seen = []

    def run(query, persist):
        seen.append((query.sector_level, persist))
        return SimpleNamespace(
            availability="partial" if len(seen) == 1 else "not_available",
            rows=[],
            coverage_notes=(),
        )

    monkeypatch.setattr(medium_term_rotation, "load_medium_term_rotation", run)
    with pytest.raises(RuntimeError, match="中期轮动"):
        m.run_step("medium", date(2026, 12, 4))
    assert seen == [(1, True), (2, True)]


def test_pattern_failure_is_reported_and_stops(monkeypatch):
    from datetime import date
    from types import SimpleNamespace
    import pytest
    from data_ingestion import db_config

    m = _module()
    monkeypatch.setattr(
        db_config, "_connection_options", lambda: {"database": "ai_quant_sys_tushare"}
    )
    monkeypatch.setattr(m, "check_market", lambda target: None)
    fake = SimpleNamespace(
        PatternRadarRequest=lambda **kw: kw,
        _new_pattern_radar_progress=lambda stream: None,
        scan_pattern_radar=lambda req, **kwargs: SimpleNamespace(
            status="failed",
            scanned_count=0,
            skipped_count=0,
            failed_count=1,
            stock_csv=None,
            etf_csv=None,
        ),
        _write_pattern_radar_report=lambda result: "fixture",
    )
    monkeypatch.setattr(m, "scanner", lambda *args: fake)
    with pytest.raises(RuntimeError, match="形态雷达失败"):
        m.run_step("pattern", date(2026, 12, 4))


def test_pattern_progress_closed_and_summary_mode(monkeypatch):
    from datetime import date
    from types import SimpleNamespace
    from data_ingestion import db_config

    m = _module()
    monkeypatch.setattr(
        db_config, "_connection_options", lambda: {"database": "ai_quant_sys_tushare"}
    )
    monkeypatch.setattr(m, "check_market", lambda target: None)
    events = []
    observer = SimpleNamespace(
        finish=lambda: events.append("finish"), close=lambda: events.append("close")
    )

    def scan(req, *, progress, show_details):
        assert progress is observer and show_details is False
        return SimpleNamespace(
            status="partial",
            scanned_count=1,
            skipped_count=0,
            failed_count=0,
            stock_csv="a",
            etf_csv=None,
        )

    fake = SimpleNamespace(
        PatternRadarRequest=lambda **kw: kw,
        _new_pattern_radar_progress=lambda stream: observer,
        scan_pattern_radar=scan,
        _write_pattern_radar_report=lambda result: "report",
    )
    monkeypatch.setattr(m, "scanner", lambda *args: fake)
    m.run_step("pattern", date(2026, 12, 7))
    assert events == ["finish", "close"]


def test_industry_progress_counts_original_batches_without_log_flood(capsys):
    from datetime import date
    from types import SimpleNamespace
    import io

    m = _module()
    stream = io.StringIO()
    batches = [
        {
            "start": date(2026, 12, 7),
            "end": date(2026, 12, 7),
            "codes": (f"{i:06d}.SI",),
        }
        for i in range(31)
    ]
    progress = m._IndustryProgress(31, stream=stream, clock=lambda: 0)
    missing = m.execute_industry_batches(
        {"batches": batches},
        lambda b: SimpleNamespace(
            coverage_status="complete" if b in batches[-2:] else "partial",
            bars=[SimpleNamespace(sector_code=b["codes"][0])],
        ),
        progress=progress,
    )
    progress.finish()
    assert missing == []
    out = stream.getvalue()
    assert (
        "completed=31 total=31" in out and "partial=29" in out and "complete=2" in out
    )
    assert len(out.splitlines()) <= 5 and "\r" not in out
    assert "行业日线:" not in capsys.readouterr().out


def test_market_coverage_display_dedup_keeps_all_checks(monkeypatch, capsys):
    from data_ingestion import db_config, market_universe
    from datetime import date

    m = _module()
    assets = {
        "000001.SZ": {"asset_type": "a_share"},
        "510300.SH": {"asset_type": "exchange_etf"},
    }
    monkeypatch.setattr(
        market_universe,
        "_read_universe_snapshot",
        lambda target: {"securities": assets},
    )
    calls = []

    def query(sql, params):
        calls.append(sql)
        return [{"stock_code": c} for c in assets]

    monkeypatch.setattr(db_config, "execute_query", query)
    m.check_market(date(2026, 12, 7))
    m.check_market(date(2026, 12, 7))
    assert len(calls) == 6
    assert capsys.readouterr().out.count("目标日三轨覆盖:") == 1


def test_industry_progress_retry_counts_one_batch_and_reports_missing():
    from datetime import date
    from types import SimpleNamespace
    import io

    m = _module()
    day = date(2026, 12, 7)
    batch = {"start": day, "end": day, "codes": ("801001.SI", "801002.SI")}
    calls = []

    def run(item):
        calls.append(item["codes"])
        if len(item["codes"]) == 2 or item["codes"] == ("801002.SI",):
            raise ValueError("source_empty")
        return SimpleNamespace(
            coverage_status="complete", bars=[SimpleNamespace(sector_code="801001.SI")]
        )

    stream = io.StringIO()
    p = m._IndustryProgress(1, stream=stream, clock=lambda: 0)
    missing = m.execute_industry_batches({"batches": [batch]}, run, progress=p)
    p.finish()
    assert calls == [("801001.SI", "801002.SI"), ("801001.SI",), ("801002.SI",)]
    assert missing[0]["code"] == "801002.SI"
    assert "completed=1 total=1 complete=0 partial=1" in stream.getvalue()


def test_pattern_observer_closed_on_interrupt(monkeypatch):
    from datetime import date
    from types import SimpleNamespace
    from data_ingestion import db_config
    import pytest

    m = _module()
    monkeypatch.setattr(
        db_config, "_connection_options", lambda: {"database": "ai_quant_sys_tushare"}
    )
    monkeypatch.setattr(m, "check_market", lambda target: None)
    events = []
    observer = SimpleNamespace(
        finish=lambda: events.append("finish"), close=lambda: events.append("close")
    )

    def interrupted(*args, **kwargs):
        raise KeyboardInterrupt()

    fake = SimpleNamespace(
        PatternRadarRequest=lambda **kw: kw,
        _new_pattern_radar_progress=lambda stream: observer,
        scan_pattern_radar=interrupted,
    )
    monkeypatch.setattr(m, "scanner", lambda *args: fake)
    with pytest.raises(KeyboardInterrupt):
        m.run_step("pattern", date(2026, 12, 7))
    assert events == ["close"]


def test_industry_progress_close_on_exception(monkeypatch):
    import io
    import pytest

    m = _module()
    stream = io.StringIO()
    p = m._IndustryProgress(1, stream=stream, clock=lambda: 0)
    with pytest.raises(RuntimeError):
        try:
            m.execute_industry_batches(
                {"batches": [{"codes": ("A",)}]},
                lambda batch: (_ for _ in ()).throw(RuntimeError("failed")),
                progress=p,
            )
        finally:
            p.close()
    assert (
        "completed=0 total=1" in stream.getvalue()
        and "phase=interrupted" in stream.getvalue()
    )


def test_industry_progress_tty_close():
    import io

    m = _module()

    class Tty(io.StringIO):
        def isatty(self):
            return True

    stream = Tty()
    p = m._IndustryProgress(2, stream=stream)
    p.advance(False)
    p.advance(True)
    p.finish()
    p.close()
    assert p.completed == 2 and p.complete_count == 1 and p.partial == 1
    assert "2/2" in stream.getvalue()


def test_changed_or_failed_market_coverage_is_never_hidden(monkeypatch, capsys):
    from datetime import date
    from data_ingestion import db_config, market_universe
    import pytest

    m = _module()
    assets = {
        "000001.SZ": {"asset_type": "a_share"},
        "510300.SH": {"asset_type": "exchange_etf"},
    }
    monkeypatch.setattr(
        market_universe,
        "_read_universe_snapshot",
        lambda target: {"securities": assets},
    )
    full = [{"stock_code": c} for c in assets]
    results = [full] * 3 + [full, full, [{"stock_code": "000001.SZ"}]]
    monkeypatch.setattr(db_config, "execute_query", lambda *args: results.pop(0))
    m.check_market(date(2026, 12, 7))
    with pytest.raises(RuntimeError):
        m.check_market(date(2026, 12, 7))
    assert capsys.readouterr().out.count("目标日三轨覆盖:") == 2


def test_short_level_two_failure_shows_first_commit(monkeypatch, capsys):
    from datetime import date
    from types import SimpleNamespace
    from data_ingestion import db_config
    from morning_conference.sector_rotation2 import short_term_rotation
    import pytest

    m = _module()
    monkeypatch.setattr(
        db_config, "_connection_options", lambda: {"database": "ai_quant_sys_tushare"}
    )
    monkeypatch.setattr(m, "check_market", lambda target: None)

    def run(command, *, persist):
        if command.sector_level == 2:
            raise RuntimeError("level2 failed")
        return SimpleNamespace(
            availability="partial",
            eligible_sector_count=1,
            skipped_sector_count=0,
            total_sector_count=1,
            coverage_notes=(),
            run_id="run-1",
        )

    monkeypatch.setattr(short_term_rotation, "run_short_term_rotation", run)
    with pytest.raises(RuntimeError, match="level2 failed"):
        m.run_step("short", date(2026, 12, 7))
    out = capsys.readouterr().out
    assert "1 级已写入" in out and "run-1" in out and "开始 2 级" in out


def test_inventory_preview_prefix_and_full_json_unchanged(monkeypatch, capsys):
    import json

    m = _module()
    plan = {
        "batches": [{"codes": ["801001.SI", "801002.SI"]}],
        "isolated": ["801078.SI"],
    }
    monkeypatch.setattr(m, "inventory_preview", lambda target: plan)
    assert m.main(["--date", "2026-12-07", "--inventory-preview"]) == 0
    lines = capsys.readouterr().out.splitlines()
    encoded = next(
        line.removeprefix("只读库存预演: ")
        for line in lines
        if line.startswith("只读库存预演: ")
    )
    assert json.loads(encoded) == plan


def test_industry_progress_time_trigger_and_no_carriage_return():
    import io

    m = _module()
    now = [0]
    output = io.StringIO()
    progress = m._IndustryProgress(2, stream=output, clock=lambda: now[0])
    now[0] = 61
    progress.advance(False)
    progress.finish()
    assert "phase=running" in output.getvalue()
    assert "\r" not in output.getvalue() and "\x1b" not in output.getvalue()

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

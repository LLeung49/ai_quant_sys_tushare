"""Offline command and progress-rendering tests for C05/C06."""

import importlib.util
from dataclasses import dataclass
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[2]


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_c05_requires_explicit_finite_scope_before_service_call(monkeypatch, capsys):
    cli = _load("c05_cli", "scripts/sync_c05_industry_members.py")
    called = []
    monkeypatch.setattr(
        cli, "sync_sw_industry_members", lambda *a, **k: called.append(1)
    )
    with pytest.raises(SystemExit):
        cli.main([])
    with pytest.raises(SystemExit, match="industry_scope_invalid"):
        cli.main(["--as-of-date", "2026-11-19", "--industry-code", "bad"])
    with pytest.raises(SystemExit, match="industry_scope_invalid"):
        cli.main(
            [
                "--as-of-date",
                "2026-11-19",
                "--industry-code",
                "801016.SI",
                "--industry-code",
                "801016.SI",
            ]
        )
    assert called == []
    assert capsys.readouterr().out == ""


def test_c05_stdout_json_and_progress_stderr_with_business_outcome(monkeypatch, capsys):
    cli = _load("c05_cli_json", "scripts/sync_c05_industry_members.py")
    seen = []

    @dataclass
    class Result:
        coverage_status: str = "partial"
        industries: tuple = ("801016.SI",)
        current_members: tuple = ("000001.SZ",)
        members_as_of: tuple = ()
        coverage_counts: dict = None
        source_provenance: str = "fixture"

        def __post_init__(self):
            self.coverage_counts = {"801016.SI": 1}

    def sync(command, *, on_industry_collected):
        seen.append(command)
        on_industry_collected("801016.SI")
        return Result()

    monkeypatch.setattr(cli, "sync_sw_industry_members", sync)
    assert cli.main(["--as-of-date", "2026-11-19", "--industry-code", "801016.SI"]) == 0
    captured = capsys.readouterr()
    assert '"coverage_status": "partial"' in captured.out
    assert "c05_progress state=started" in captured.err
    assert "c05_progress state=source_collected" in captured.err
    assert seen[0].source_stage == "tushare"


def test_c05_transaction_failure_returns_nonzero_and_does_not_claim_finished(
    monkeypatch, capsys
):
    cli = _load("c05_cli_fail", "scripts/sync_c05_industry_members.py")
    monkeypatch.setattr(
        cli,
        "sync_sw_industry_members",
        lambda *a, **k: (_ for _ in ()).throw(RuntimeError("secret")),
    )
    assert cli.main(["--as-of-date", "2026-11-19", "--industry-code", "801016.SI"]) == 1
    captured = capsys.readouterr()
    assert '"reason": "industry_sync_failed"' in captured.out
    assert "secret" not in captured.out + captured.err
    assert "source_collected" not in captured.err


def test_c06_cli_preserves_json_stdout_and_stderr_progress(monkeypatch, capsys):
    cli = _load("c06_cli_progress", "scripts/backfill_c06_sector_windows.py")
    from morning_conference.sector_rotation.sector_market_data import (
        SectorWindowBackfillResult,
        derive_sector_window_context,
    )
    from datetime import date

    context = derive_sector_window_context(
        {"trade_dates": [date(2026, 11, 19)], "catalog": {1: [], 2: []}},
        observations=1,
    )
    seen = []

    def backfill(command, *, on_work_item):
        seen.append(on_work_item)
        for _ in range(10065):
            on_work_item(1, "801010.SI", date(2026, 11, 19), "available")
        return SectorWindowBackfillResult("execute", context, gaps={})

    monkeypatch.setattr(cli, "backfill_sector_windows", backfill)
    assert cli.main(["--execute"]) == 0
    captured = capsys.readouterr()
    assert '"mode": "execute"' in captured.out
    assert "c06_progress state=started" in captured.err
    assert "c06_progress state=finished" in captured.err
    assert callable(seen[0])


def test_c06_cli_closes_progress_without_finished_on_service_error(monkeypatch, capsys):
    cli = _load("c06_cli_error", "scripts/backfill_c06_sector_windows.py")
    monkeypatch.setattr(
        cli,
        "backfill_sector_windows",
        lambda *args, **kwargs: (_ for _ in ()).throw(RuntimeError("business error")),
    )
    with pytest.raises(RuntimeError, match="business error"):
        cli.main(["--execute"])
    captured = capsys.readouterr()
    assert "c06_progress state=started" in captured.err
    assert "c06_progress state=finished" not in captured.err


class FakeTextStream:
    def __init__(self, tty=False, fail=False):
        self.tty, self.fail, self.text = tty, fail, ""

    def isatty(self):
        return self.tty

    def write(self, value):
        if self.fail:
            raise OSError("stream failed")
        self.text += value

    def flush(self):
        if self.fail:
            raise OSError("stream failed")


def test_non_tty_progress_snapshots_every_100_and_close_is_idempotent(monkeypatch):
    cli = _load("c05_cli_clock", "scripts/sync_c05_industry_members.py")
    now = [0]
    monkeypatch.setattr(cli.time, "monotonic", lambda: now[0])
    stream = FakeTextStream()
    progress = cli._Progress(201, stream)
    for _ in range(100):
        progress.advance("801016.SI")
    now[0] = 60
    progress.advance("801016.SI")
    for _ in range(100):
        progress.advance("801016.SI")
    progress.close(success=True)
    progress.close(success=True)
    assert "state=started" in stream.text
    assert "state=running done=100" in stream.text
    assert "state=running done=101" in stream.text
    assert stream.text.count("state=source_collected") == 1


def test_progress_write_failure_is_suppressed_and_never_finishes(capsys):
    cli = _load("c05_cli_write_fail", "scripts/sync_c05_industry_members.py")
    stream = FakeTextStream(fail=True)
    progress = cli._Progress(1, stream)
    progress.advance("801016.SI")
    progress.close(success=True)
    assert progress.closed


def test_tty_progress_uses_one_dynamic_instance(monkeypatch):
    import tqdm as tqdm_module

    cli = _load("c05_cli_tty", "scripts/sync_c05_industry_members.py")
    instances = []

    class FakeTqdm:
        def __init__(self, **kwargs):
            instances.append(self)
            self.updated = 0
            self.closed = False

        def update(self, amount):
            self.updated += amount

        def close(self):
            self.closed = True

    monkeypatch.setattr(tqdm_module, "tqdm", FakeTqdm)
    stream = FakeTextStream(tty=True)
    progress = cli._Progress(2, stream)
    progress.advance("801016.SI")
    progress.close(success=True)
    assert len(instances) == 1
    assert instances[0].updated == 1
    assert instances[0].closed
    assert stream.text == ""


def test_empty_progress_range_has_no_false_completion():
    cli = _load("c05_cli_empty", "scripts/sync_c05_industry_members.py")
    stream = FakeTextStream()
    progress = cli._Progress(0, stream)
    progress.close(success=True)
    assert "done=0 total=0" in stream.text
    assert "running" not in stream.text

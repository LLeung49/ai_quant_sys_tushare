"""C02 daily monitor parses new snapshots and historical loop logs."""

import importlib.util
from pathlib import Path


def _load_monitor():
    path = Path(__file__).parents[2] / "scripts/monitor_c02_daily.py"
    spec = importlib.util.spec_from_file_location("c02_daily_monitor_test", path)
    monitor = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(monitor)
    return monitor


def test_new_progress_parser_uses_last_run_and_skips_broken_lines():
    monitor = _load_monitor()
    lines = [
        "daily_progress completed=0 total=99 updated=0 unchanged=0 suspended=0 pending=0 failed=0 current=none phase=started",
        "daily_progress completed=99 total=99 updated=99 unchanged=0 suspended=0 pending=0 failed=0 current=old.SZ phase=finished",
        "daily_progress completed=broken total=3 phase=running",
        "daily_batch_prefetch seconds=1.2 stock_days=2 etf_days=1 stock_signals=4 etf_signals=2",
        "daily_progress completed=0 total=3 updated=0 unchanged=0 suspended=0 pending=0 failed=0 current=none phase=started",
        "daily_progress completed=2 total=3 updated=1 unchanged=0 suspended=0 pending=1 failed=0 current=000002.SZ phase=running",
    ]

    parsed = monitor.parse_collection_progress(lines)

    assert parsed == {
        "format": "snapshot",
        "completed": 2,
        "total": 3,
        "updated": 1,
        "unchanged": 0,
        "suspended": 0,
        "pending": 1,
        "failed": 0,
        "current": "000002.SZ",
        "phase": "running",
        "prefetch": "daily_batch_prefetch seconds=1.2 stock_days=2 etf_days=1 stock_signals=4 etf_signals=2",
    }


def test_progress_parser_falls_back_to_historical_start_done_pairs():
    monitor = _load_monitor()
    lines = [
        "daily_batch_prefetch seconds=2.0 stock_days=1 etf_days=0 stock_signals=1 etf_signals=0",
        "daily_security_start code=000001.SZ reason=scheduled_reconciliation market=batch",
        "daily_security_done code=000001.SZ status=updated reason=none",
        "daily_security_start code=000002.SZ reason=initial_or_gap market=per_security",
        "malformed value",
    ]

    parsed = monitor.parse_collection_progress(lines)

    assert parsed["format"] == "legacy"
    assert parsed["completed"] == 1
    assert parsed["by_market"] == {"batch": 1, "per_security": 0}
    assert parsed["reconciliation_done"] == 1
    assert parsed["current"] == "000002.SZ"

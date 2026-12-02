"""The daily universe snapshot must not silently disappear or be replaced."""

import json
import threading
from datetime import date, datetime, timedelta, timezone

import pytest

from data_ingestion import market_universe


def test_snapshot_persists_codes_and_observation_time(tmp_path):
    assets = {
        "600519.SH": {
            "asset_type": "a_share",
            "name": "贵州茅台",
            "list_date": date(2001, 8, 27),
        },
        "510300.SH": {
            "asset_type": "exchange_etf",
            "name": "沪深300ETF",
            "list_date": None,
        },
    }
    assert hasattr(market_universe, "_save_universe_snapshot")
    path = market_universe._save_universe_snapshot(
        assets,
        date(2026, 9, 18),
        directory=tmp_path,
        observed_at=datetime(2026, 9, 18, 10, tzinfo=timezone.utc),
    )
    content = json.loads(path.read_text(encoding="utf-8"))
    assert content["target_date"] == "2026-09-18"
    assert content["observed_at_utc"] == "2026-09-18T10:00:00+00:00"
    assert content["securities"]["600519.SH"]["list_date"] == "2001-08-27"
    assert content["securities"]["510300.SH"]["list_date"] is None
    assert content["completeness"] == "unverified"


def test_rejected_empty_universe_does_not_overwrite_prior_file(tmp_path):
    prior = tmp_path / "universe_2026-09-17.json"
    prior.write_text('{"keep": true}', encoding="utf-8")
    assert hasattr(market_universe, "_save_universe_snapshot")
    with pytest.raises(ValueError):
        market_universe._save_universe_snapshot(
            {}, date(2026, 9, 18), directory=tmp_path
        )
    assert prior.read_text(encoding="utf-8") == '{"keep": true}'


def test_failed_serialization_does_not_leave_partial_snapshot(tmp_path, monkeypatch):
    assets = {
        "600519.SH": {"asset_type": "a_share", "name": "贵州茅台", "list_date": None}
    }

    def fail_dump(*args, **kwargs):
        raise OSError("disk_error")

    monkeypatch.setattr(market_universe.json, "dump", fail_dump)
    with pytest.raises(OSError, match="disk_error"):
        market_universe._save_universe_snapshot(
            assets, date(2026, 9, 18), directory=tmp_path
        )
    assert list(tmp_path.iterdir()) == []


def test_cleanup_only_removes_old_snapshots_and_preserves_latest_and_protected(
    tmp_path,
):
    assets = {
        "600519.SH": {"asset_type": "a_share", "name": "贵州茅台", "list_date": None}
    }
    now = datetime(2026, 11, 18, 10, tzinfo=timezone.utc)
    old = market_universe._save_universe_snapshot(
        assets,
        date(2026, 9, 18),
        directory=tmp_path,
        observed_at=now - timedelta(days=61),
    )
    protected = market_universe._save_universe_snapshot(
        assets,
        date(2026, 9, 19),
        directory=tmp_path,
        observed_at=now - timedelta(days=60),
    )
    latest = market_universe._save_universe_snapshot(
        assets,
        date(2026, 10, 1),
        directory=tmp_path,
        observed_at=now - timedelta(days=48),
    )
    unrelated = tmp_path / "notes.json"
    unrelated.write_text("{}", encoding="utf-8")
    assert hasattr(market_universe, "_cleanup_universe_snapshots")
    market_universe._cleanup_universe_snapshots(
        tmp_path, now=now, protected=(protected,)
    )
    assert not old.exists()
    assert protected.exists() and latest.exists() and unrelated.exists()


def test_automatic_real_update_persists_observed_universe(monkeypatch):
    from data_ingestion import market_update

    target = date(2026, 9, 18)
    assets = {
        "600519.SH": {"asset_type": "a_share", "name": "贵州茅台", "list_date": None}
    }
    monkeypatch.setattr(market_universe, "_tushare_universe", lambda _: (assets, 0))
    monkeypatch.setattr(market_update, "_sessions", lambda *_: [target])
    monkeypatch.setattr(market_update, "_stored_codes", lambda *_: [])
    calls = []
    monkeypatch.setattr(
        market_universe,
        "_save_universe_snapshot",
        lambda records, day: calls.append((records, day)),
    )
    market_update.update_market_history(
        market_update.MarketUpdateRequest(target_date=target, dry_run=False)
    )
    assert calls == [(assets, target)]


def test_snapshot_failure_stops_automatic_update_before_collection(monkeypatch):
    from data_ingestion import market_update

    target = date(2026, 9, 18)
    assets = {
        "600519.SH": {"asset_type": "a_share", "name": "贵州茅台", "list_date": None}
    }
    monkeypatch.setattr(market_universe, "_tushare_universe", lambda _: (assets, 0))
    monkeypatch.setattr(market_update, "_sessions", lambda *_: [target])

    def fail_save(*args):
        raise OSError("disk_error")

    monkeypatch.setattr(market_universe, "_save_universe_snapshot", fail_save)
    monkeypatch.setattr(
        market_update,
        "_stored_codes",
        lambda *_: (_ for _ in ()).throw(AssertionError("collection_started")),
    )
    with pytest.raises(OSError, match="disk_error"):
        market_update.update_market_history(
            market_update.MarketUpdateRequest(target_date=target, dry_run=False)
        )


def test_reader_uses_latest_valid_snapshot_for_target_only(tmp_path):
    assets = {
        "600519.SH": {"asset_type": "a_share", "name": "贵州茅台", "list_date": None}
    }
    target = date(2026, 9, 18)
    older = datetime(2026, 9, 18, 10, tzinfo=timezone.utc)
    market_universe._save_universe_snapshot(
        assets, target, directory=tmp_path, observed_at=older
    )
    newer = dict(
        assets,
        **{
            "510300.SH": {
                "asset_type": "exchange_etf",
                "name": "ETF",
                "list_date": None,
            }
        },
    )
    market_universe._save_universe_snapshot(
        newer, target, directory=tmp_path, observed_at=older + timedelta(hours=1)
    )
    assert hasattr(market_universe, "_read_universe_snapshot")
    result = market_universe._read_universe_snapshot(target, directory=tmp_path)
    assert set(result["securities"]) == set(newer)
    assert result["completeness"] == "unverified"
    assert (
        market_universe._read_universe_snapshot(date(2026, 9, 19), directory=tmp_path)
        is None
    )


def test_snapshot_rejects_etf_outside_shanghai_and_shenzhen(tmp_path):
    assets = {
        "920001.BJ": {"asset_type": "exchange_etf", "name": "示例", "list_date": None}
    }
    with pytest.raises(ValueError, match="invalid_security_code"):
        market_universe._save_universe_snapshot(
            assets, date(2026, 9, 18), directory=tmp_path
        )
    assert list(tmp_path.iterdir()) == []


def test_reader_rejects_corrupt_snapshot_instead_of_silent_fallback(tmp_path):
    target = date(2026, 9, 18)
    assets = {
        "600519.SH": {"asset_type": "a_share", "name": "贵州茅台", "list_date": None}
    }
    market_universe._save_universe_snapshot(assets, target, directory=tmp_path)
    corrupt = tmp_path / ("universe_2026-09-18_" + "0" * 32 + ".json")
    corrupt.write_text("{", encoding="utf-8")
    with pytest.raises(ValueError, match="invalid_universe_snapshot"):
        market_universe._read_universe_snapshot(target, directory=tmp_path)


def test_reader_cannot_see_snapshot_before_atomic_publication(tmp_path, monkeypatch):
    target = date(2026, 9, 18)
    assets = {
        "600519.SH": {"asset_type": "a_share", "name": "贵州茅台", "list_date": None}
    }
    entered, finish = threading.Event(), threading.Event()
    real_dump = market_universe.json.dump

    def paused_dump(*args, **kwargs):
        entered.set()
        assert finish.wait(timeout=5)
        return real_dump(*args, **kwargs)

    monkeypatch.setattr(market_universe.json, "dump", paused_dump)
    errors = []

    def write():
        try:
            market_universe._save_universe_snapshot(assets, target, directory=tmp_path)
        except Exception as exc:
            errors.append(exc)

    worker = threading.Thread(target=write)
    worker.start()
    try:
        assert entered.wait(timeout=5)
        assert (
            market_universe._read_universe_snapshot(target, directory=tmp_path) is None
        )
    finally:
        finish.set()
        worker.join(timeout=5)
    assert not worker.is_alive()
    assert not errors
    assert (
        market_universe._read_universe_snapshot(target, directory=tmp_path)["count"]
        == 1
    )


def test_automatic_update_cleans_only_after_snapshot_is_saved(monkeypatch):
    from data_ingestion import market_update

    target = date(2026, 9, 18)
    assets = {
        "600519.SH": {"asset_type": "a_share", "name": "贵州茅台", "list_date": None}
    }
    monkeypatch.setattr(market_universe, "_tushare_universe", lambda _: (assets, 0))
    monkeypatch.setattr(market_update, "_sessions", lambda *_: [target])
    monkeypatch.setattr(market_update, "_stored_codes", lambda *_: [])
    calls = []
    monkeypatch.setattr(
        market_universe, "_save_universe_snapshot", lambda *_: calls.append("save")
    )
    monkeypatch.setattr(
        market_universe, "_cleanup_universe_snapshots", lambda *_: calls.append("clean")
    )
    market_update.update_market_history(
        market_update.MarketUpdateRequest(target_date=target, dry_run=False)
    )
    assert calls == ["save", "clean"]


def test_cleanup_waits_for_active_snapshot_reader(tmp_path, monkeypatch):
    now = datetime(2026, 11, 18, tzinfo=timezone.utc)
    assets = {
        "600519.SH": {"asset_type": "a_share", "name": "贵州茅台", "list_date": None}
    }
    old = market_universe._save_universe_snapshot(
        assets,
        date(2026, 9, 18),
        directory=tmp_path,
        observed_at=now - timedelta(days=40),
    )
    market_universe._save_universe_snapshot(
        assets, date(2026, 11, 17), directory=tmp_path, observed_at=now
    )
    entered, finish, cleaned = threading.Event(), threading.Event(), threading.Event()
    original = market_universe.json.load

    def paused(handle, *args, **kwargs):
        if threading.current_thread().name == "reader":
            entered.set()
            assert finish.wait(5)
        return original(handle, *args, **kwargs)

    monkeypatch.setattr(market_universe.json, "load", paused)
    reader = threading.Thread(
        name="reader",
        target=lambda: market_universe._read_universe_snapshot(
            date(2026, 9, 18), directory=tmp_path
        ),
    )
    cleaner = threading.Thread(
        target=lambda: (
            market_universe._cleanup_universe_snapshots(tmp_path, now=now),
            cleaned.set(),
        )
    )
    reader.start()
    try:
        assert entered.wait(5)
        cleaner.start()
        assert not cleaned.wait(0.2)
        assert old.exists()
    finally:
        finish.set()
        reader.join(5)
        if cleaner.ident is not None:
            cleaner.join(5)
    assert cleaned.is_set()
    assert not old.exists()


def test_snapshot_lock_blocks_cleanup_in_a_separate_process(tmp_path):
    import subprocess
    import sys
    from pathlib import Path

    now = datetime(2026, 11, 18, tzinfo=timezone.utc)
    assets = {"600519.SH": {"asset_type": "a_share", "name": "示例", "list_date": None}}
    old = market_universe._save_universe_snapshot(
        assets,
        date(2026, 9, 18),
        directory=tmp_path,
        observed_at=now - timedelta(days=40),
    )
    market_universe._save_universe_snapshot(
        assets, date(2026, 11, 17), directory=tmp_path, observed_at=now
    )
    root = Path(__file__).parents[2]
    worker = (
        "import sys; from pathlib import Path; sys.path.insert(0, str(Path.cwd()/'src')); "
        "from data_ingestion.market_universe import _snapshot_access_lock; "
        "lock=_snapshot_access_lock(Path(sys.argv[1])); lock.__enter__(); "
        "print('locked', flush=True); sys.stdin.readline(); lock.__exit__(None,None,None)"
    )
    process = subprocess.Popen(
        [sys.executable, "-c", worker, str(tmp_path)],
        cwd=root,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    done = threading.Event()
    cleaner = threading.Thread(
        target=lambda: (
            market_universe._cleanup_universe_snapshots(tmp_path, now=now),
            done.set(),
        )
    )
    try:
        assert process.stdout.readline().strip() == "locked"
        cleaner.start()
        assert not done.wait(0.2)
        assert old.exists()
    finally:
        process.communicate(input="release\n", timeout=5)
        if cleaner.ident is not None:
            cleaner.join(5)
    assert process.returncode == 0
    assert done.is_set() and not old.exists()


def test_current_universe_uses_one_request_per_exchange_without_offset_pagination():
    """The relay's stock order is unstable; do not silently splice offset pages."""
    codes = {
        ("stock_basic", "SSE"): "600001.SH",
        ("stock_basic", "SZSE"): "000001.SZ",
        ("stock_basic", "BSE"): "430001.BJ",
        ("etf_basic", "SH"): "510300.SH",
        ("etf_basic", "SZ"): "159919.SZ",
    }

    class Transport:
        def __init__(self):
            self.calls = []

        def request(self, api, params, fields):
            self.calls.append((api, params.copy()))
            row = {
                "ts_code": codes[(api, params["exchange"])],
                "name": "测试股票",
                "csname": "测试ETF",
                "extname": "测试ETF",
                "list_date": None,
                "delist_date": None,
                "list_status": "L",
                "exchange": params["exchange"],
            }
            return {"fields": list(fields), "items": [[row[f] for f in fields]]}

    transport = Transport()
    observed, excluded = market_universe._tushare_universe(transport)
    assert len(observed) == 5 and excluded == 0
    assert len(transport.calls) == 5
    assert all(
        set(params) == {"exchange", "list_status"} for _, params in transport.calls
    )


def test_quality_checks_each_market_and_flags_abrupt_drop(tmp_path):
    def assets(count):
        result = {}
        for suffix, prefix, category in (
            ("SH", "60", "a_share"),
            ("SZ", "00", "a_share"),
            ("BJ", "43", "a_share"),
            ("SH", "51", "exchange_etf"),
            ("SZ", "15", "exchange_etf"),
        ):
            for i in range(count):
                result[f"{prefix}{i:04d}.{suffix}"] = {
                    "asset_type": category,
                    "name": "示例",
                    "list_date": None,
                }
        return result

    before = datetime(2026, 11, 18, 1, tzinfo=timezone.utc)
    first = market_universe._save_universe_snapshot(
        assets(10), date(2026, 11, 18), directory=tmp_path, observed_at=before
    )
    assert json.loads(first.read_text())["quality"]["status"] == "baseline_unavailable"
    second = market_universe._save_universe_snapshot(
        assets(9),
        date(2026, 11, 19),
        directory=tmp_path,
        observed_at=before + timedelta(days=1),
    )
    quality = json.loads(second.read_text())["quality"]
    assert quality["status"] == "passed"
    assert quality["counts"] == {
        "stock_sh": 9,
        "stock_sz": 9,
        "stock_bj": 9,
        "etf_sh": 9,
        "etf_sz": 9,
    }
    dropped = market_universe._save_universe_snapshot(
        assets(5),
        date(2026, 11, 20),
        directory=tmp_path,
        observed_at=before + timedelta(days=2),
    )
    dropped_quality = json.loads(dropped.read_text())["quality"]
    assert dropped_quality["status"] == "anomalous"
    assert dropped_quality["anomalies"]["stock_sh"] == [
        "count_decreased",
        "low_retention",
    ]
    tampered = json.loads(dropped.read_text())
    tampered["quality"]["status"] = "passed"
    dropped.write_text(json.dumps(tampered))
    with pytest.raises(ValueError, match="invalid_universe_snapshot"):
        market_universe._read_universe_snapshot(date(2026, 11, 20), directory=tmp_path)
    expanded = market_universe._save_universe_snapshot(
        assets(15),
        date(2026, 11, 20),
        directory=tmp_path,
        observed_at=before + timedelta(days=2, hours=1),
    )
    assert json.loads(expanded.read_text())["quality"]["status"] == "anomalous"
    missing = assets(10)
    missing = {
        code: value for code, value in missing.items() if not code.startswith("15")
    }
    incomplete = market_universe._save_universe_snapshot(
        missing,
        date(2026, 11, 21),
        directory=tmp_path,
        observed_at=before + timedelta(days=3),
    )
    assert json.loads(incomplete.read_text())["quality"]["status"] == "incomplete"


def test_reader_rejects_inconsistent_quality_counts(tmp_path):
    assets = {"600519.SH": {"asset_type": "a_share", "name": "示例", "list_date": None}}
    target = date(2026, 11, 17)
    path = market_universe._save_universe_snapshot(assets, target, directory=tmp_path)
    payload = json.loads(path.read_text())
    payload["quality"]["counts"]["stock_sh"] = 999
    path.write_text(json.dumps(payload))
    with pytest.raises(ValueError, match="invalid_universe_snapshot"):
        market_universe._read_universe_snapshot(target, directory=tmp_path)


def test_same_count_but_replaced_codes_is_anomalous(tmp_path):
    def assets(start):
        result = {}
        for suffix, prefix, category in (
            ("SH", "60", "a_share"),
            ("SZ", "00", "a_share"),
            ("BJ", "43", "a_share"),
            ("SH", "51", "exchange_etf"),
            ("SZ", "15", "exchange_etf"),
        ):
            for i in range(start, start + 10):
                result[f"{prefix}{i:04d}.{suffix}"] = {
                    "asset_type": category,
                    "name": "示例",
                    "list_date": None,
                }
        return result

    before = datetime(2026, 11, 18, tzinfo=timezone.utc)
    market_universe._save_universe_snapshot(
        assets(0), date(2026, 11, 18), directory=tmp_path, observed_at=before
    )
    path = market_universe._save_universe_snapshot(
        assets(100),
        date(2026, 11, 19),
        directory=tmp_path,
        observed_at=before + timedelta(days=1),
    )
    assert json.loads(path.read_text())["quality"]["status"] == "anomalous"


def test_quality_baseline_age_and_threshold_boundaries(tmp_path):
    def assets(count):
        result = {}
        for suffix, prefix, category in (
            ("SH", "60", "a_share"),
            ("SZ", "00", "a_share"),
            ("BJ", "43", "a_share"),
            ("SH", "51", "exchange_etf"),
            ("SZ", "15", "exchange_etf"),
        ):
            for index in range(count):
                result[f"{prefix}{index:04d}.{suffix}"] = {
                    "asset_type": category,
                    "name": "示例",
                    "list_date": None,
                }
        return result

    observed = datetime(2026, 1, 1, tzinfo=timezone.utc)
    market_universe._save_universe_snapshot(
        assets(10), date(2026, 1, 1), directory=tmp_path, observed_at=observed
    )
    exactly_thirty = market_universe._universe_quality(
        assets(8), date(2026, 1, 31), observed + timedelta(days=30), tmp_path
    )
    assert exactly_thirty["status"] == "passed"
    assert exactly_thirty["anomalies"] == {}
    too_old = market_universe._universe_quality(
        assets(10),
        date(2026, 2, 1),
        observed + timedelta(days=30, seconds=1),
        tmp_path,
    )
    assert too_old["status"] == "baseline_unavailable"
    below_threshold = market_universe._universe_quality(
        assets(7), date(2026, 1, 31), observed + timedelta(days=30), tmp_path
    )
    assert below_threshold["status"] == "anomalous"
    assert below_threshold["anomalies"]["etf_sz"] == [
        "count_decreased",
        "low_retention",
    ]

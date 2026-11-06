from dataclasses import replace
from datetime import date
from decimal import Decimal

import pytest

from quant_sys.market import CanonicalBar
from quant_sys.storage import SQLiteReleaseStore, StorageError

DAY = date(2026, 10, 28)
KEY = ("000001.SZ", DAY)
PROVENANCE = {
    "provider": "synthetic",
    "interface": "fixture",
    "fetched_at": "2026-10-29T00:00:00+00:00",
    "available_at": None,
    "availability_basis": "unknown",
}


def bars():
    return tuple(
        CanonicalBar(
            "000001.SZ",
            DAY,
            Decimal("1.123456789012345678901"),
            Decimal("2"),
            Decimal("1"),
            Decimal("1.5"),
            Decimal("0.0001"),
            Decimal("1E+30"),
            mode,
            "lot",
            "CNY",
            "synthetic",
            "v1",
            DAY,
        )
        for mode in ("raw", "qfq", "hfq")
    )


def batch(store, key="a", scope="stock"):
    return store.create_batch(key, scope, (KEY,), PROVENANCE)


def release(store, key="a", previous=None):
    bid = batch(store, key)
    store.stage(bid, bars())
    assert store.validate(bid).complete
    return store.publish(bid, previous)


def test_persistent_exact_release_and_staging_hidden(tmp_path):
    path = tmp_path / "store.db"
    store = SQLiteReleaseStore(path)
    bid = batch(store)
    store.stage(bid, bars()[:1])
    assert store.current("stock") is None
    report = store.validate(bid)
    assert not report.complete and len(report.missing) == 2
    with pytest.raises(StorageError):
        store.publish(bid, None)
    store.stage(bid, bars()[1:])
    assert store.validate(bid).complete
    result = store.publish(bid, None)
    store.close()
    store = SQLiteReleaseStore(path)
    window = store.load_window(("000001.SZ", "000002.SZ"), DAY, 1, "qfq", result.release_id)
    assert window.rows["000001.SZ"] == (bars()[1],)
    assert window.skipped["000002.SZ"] == "no_data"
    assert store.get_release(result.release_id).provenance == PROVENANCE
    assert store.publish(bid, None) == result
    with pytest.raises(StorageError):
        store.stage(bid, bars())


def test_idempotency_collision_and_atomic_stage(tmp_path):
    store = SQLiteReleaseStore(tmp_path / "store.db")
    bid = batch(store)
    assert batch(store) == bid
    with pytest.raises(StorageError):
        store.create_batch("a", "stock", (("000002.SZ", DAY),), PROVENANCE)
    store.stage(bid, bars()[:1])
    with pytest.raises(StorageError):
        store.stage(bid, (bars()[1], replace(bars()[0], close_price=Decimal("1.6"))))
    assert len(store.validate(bid).missing) == 2


def test_checkpoint_reopen_and_stale_writer(tmp_path):
    path = tmp_path / "store.db"
    store = SQLiteReleaseStore(path)
    bid = batch(store)
    assert store.save_checkpoint(bid, "daily", "page:2", expected_revision=0) == 1
    store.close()
    store = SQLiteReleaseStore(path)
    assert store.checkpoint(bid, "daily") == ("page:2", 1)
    with pytest.raises(StorageError):
        store.save_checkpoint(bid, "daily", "page:1", expected_revision=0)
    assert store.checkpoint(bid, "daily") == ("page:2", 1)


def test_cas_rollback_and_immutable_read(tmp_path):
    path = tmp_path / "store.db"
    first = SQLiteReleaseStore(path)
    r1 = release(first)
    second = SQLiteReleaseStore(path)
    bid = batch(second, "b")
    second.stage(bid, bars())
    second.validate(bid)
    with pytest.raises(StorageError):
        second.publish(bid, None)
    assert second.current("stock") == r1.release_id
    r2 = second.publish(bid, r1.release_id)
    with pytest.raises(StorageError):
        first.rollback(r1.release_id, r1.release_id)
    assert first.rollback(r1.release_id, r2.release_id) == r1
    assert second.get_release(r2.release_id) == r2
    assert first.current("stock") == r1.release_id


def test_exclusions_require_evidence_and_unexpected_rows_block(tmp_path):
    store = SQLiteReleaseStore(tmp_path / "store.db")
    bid = batch(store)
    store.exclude(bid, KEY, "suspended", "fixture:suspension")
    report = store.validate(bid)
    assert report.complete and report.obtained == 0 and report.expected == 3
    store.stage(bid, bars())
    assert not store.validate(bid).complete


def test_window_stale_insufficient_and_future_cutoff(tmp_path):
    store = SQLiteReleaseStore(tmp_path / "store.db")
    result = release(store)
    w = store.load_window(("000001.SZ",), DAY, 2, "raw", result.release_id)
    assert w.skipped == {"000001.SZ": "insufficient_history"}
    w = store.load_window(("000001.SZ",), date(2026, 10, 29), 1, "raw", result.release_id)
    assert w.skipped == {"000001.SZ": "stale_target_date"}
    w = store.load_window(("000001.SZ",), date(2026, 10, 27), 1, "raw", result.release_id)
    assert not w.rows["000001.SZ"]

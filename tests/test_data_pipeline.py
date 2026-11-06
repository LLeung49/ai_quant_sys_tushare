from datetime import date, datetime, timezone
from dataclasses import replace
from decimal import Decimal

import httpx
import pytest

from quant_sys.ingestion import IngestionError, fetch_sharded
from quant_sys.market import CanonicalBar
from quant_sys.pipeline import ingest_price_window, publish_projected
from quant_sys.projection import AdjustmentFactor
from quant_sys.reference import (
    expected_on,
    normalize_calendar,
    normalize_memberships,
    normalize_securities,
    normalize_sw_memberships,
)
from quant_sys.storage import SQLiteReleaseStore, StorageError
from quant_sys.transport import TushareTransport, TransportError


D1, D2 = date(2026, 10, 27), date(2026, 10, 28)
PROVENANCE = {
    "provider": "fixture",
    "interface": "daily+adj_factor",
    "fetched_at": "2026-10-29T00:00:00+00:00",
    "available_at": None,
    "availability_basis": "unknown",
}


def bar(day):
    return CanonicalBar(
        "000001.SZ",
        day,
        Decimal("10"),
        Decimal("11"),
        Decimal("9"),
        Decimal("10"),
        Decimal("1.25"),
        Decimal("1250"),
        "raw",
        "lot",
        "CNY",
        "fixture",
        "raw-v1",
        day,
    )


def factors():
    return (
        AdjustmentFactor("000001.SZ", D1, Decimal("2"), "fixture"),
        AdjustmentFactor("000001.SZ", D2, Decimal("4"), "fixture"),
    )


def publish(store, key, previous, fs=None):
    return publish_projected(
        store,
        scope="stock",
        request_key=key,
        expected_keys=(("000001.SZ", D1), ("000001.SZ", D2)),
        raw_bars=(bar(D1), bar(D2)),
        factors=factors() if fs is None else fs,
        qfq_anchor=D2,
        hfq_base=D1,
        raw_version="raw-v1",
        factor_version="factor-v1",
        provenance=PROVENANCE,
        expected_current=previous,
    )


def test_end_to_end_publish_restart_replay_and_rollback(tmp_path):
    path = tmp_path / "releases.sqlite"
    store = SQLiteReleaseStore(path)
    first = publish(store, "v1", None)
    assert store.current("stock") == first.release_id
    assert store.load_window(("000001.SZ",), D2, 2, "qfq", first.release_id).rows["000001.SZ"][
        0
    ].close_price == Decimal("5")
    assert publish(store, "v1", None) == first
    with pytest.raises(StorageError, match="idempotency_conflict"):
        publish(
            store,
            "v1",
            None,
            fs=(factors()[0], replace(factors()[1], factor=Decimal("5"))),
        )
    with pytest.raises(ValueError, match="missing_adjustment_factor"):
        publish(store, "broken", first.release_id, fs=factors()[:1])
    assert store.current("stock") == first.release_id
    second = publish(store, "v2", first.release_id)
    store.close()
    reopened = SQLiteReleaseStore(path)
    assert reopened.current("stock") == second.release_id
    assert reopened.rollback(first.release_id, second.release_id) == first
    assert reopened.current("stock") == first.release_id


def test_missing_expected_key_blocks_current_release(tmp_path):
    store = SQLiteReleaseStore(tmp_path / "releases.sqlite")
    first = publish(store, "v1", None)
    with pytest.raises(StorageError, match="quality_gate_failed"):
        publish_projected(
            store,
            scope="stock",
            request_key="partial",
            expected_keys=(("000001.SZ", D1), ("000001.SZ", D2), ("000002.SZ", D1)),
            raw_bars=(bar(D1), bar(D2)),
            factors=factors(),
            qfq_anchor=D2,
            hfq_base=D1,
            raw_version="raw-v1",
            factor_version="factor-v1",
            provenance=PROVENANCE,
            expected_current=first.release_id,
        )
    assert store.current("stock") == first.release_id


def test_mock_transport_to_window_release(tmp_path):
    import json

    store = SQLiteReleaseStore(tmp_path / "pipeline.sqlite")
    calls = []

    def response(request):
        payload = json.loads(request.content)
        calls.append(payload["api_name"])
        params = payload["params"]
        dates = [
            day
            for day in ("20261027", "20261028")
            if params["start_date"] <= day <= params["end_date"]
        ]
        if payload["api_name"] == "daily":
            fields = list(
                ("ts_code", "trade_date", "open", "high", "low", "close", "vol", "amount")
            )
            rows = [["000001.SZ", day, 10, 11, 9, 10, "1.25", "1.25"] for day in dates]
        else:
            fields = ["ts_code", "trade_date", "adj_factor"]
            rows = [["000001.SZ", day, "2" if day == "20261027" else "4"] for day in dates]
        return httpx.Response(200, json={"code": 0, "data": {"fields": fields, "items": rows}})

    with TushareTransport(
        "fixture-secret", "https://example.test/", backend=httpx.MockTransport(response)
    ) as transport:
        release = ingest_price_window(
            transport,
            store,
            kind="stock",
            scope="stock",
            request_key="mock-window",
            expected_keys=(("000001.SZ", D1), ("000001.SZ", D2)),
            qfq_anchor=D2,
            hfq_base=D1,
            raw_version="mock-raw-v1",
            factor_version="mock-factors-v1",
            provenance=PROVENANCE,
            expected_current=None,
            row_limit=2,
        )
    assert store.current("stock") == release.release_id
    window = store.load_window(("000001.SZ",), D2, 2, "qfq", release.release_id)
    assert [bar.close_price for bar in window.rows["000001.SZ"]] == [Decimal("5"), Decimal("10")]
    assert "daily" in calls and "adj_factor" in calls


def test_shard_split_checkpoint_resume_and_duplicate_detection(tmp_path):
    store = SQLiteReleaseStore(tmp_path / "shards.sqlite")
    batch = store.create_batch("ingest", "stock", (("000001.SZ", D1),), PROVENANCE)
    calls = []

    def response(request):
        import json

        params = json.loads(request.content)["params"]
        calls.append(params)
        days = (
            ["20261027", "20261028"]
            if params["start_date"] != params["end_date"]
            else [params["start_date"]]
        )
        return httpx.Response(
            200,
            json={
                "code": 0,
                "data": {
                    "fields": ["ts_code", "trade_date"],
                    "items": [["000001.SZ", d] for d in days],
                },
            },
        )

    with TushareTransport(
        "fixture-secret", "https://example.test/", backend=httpx.MockTransport(response)
    ) as transport:
        result = fetch_sharded(
            transport,
            store,
            batch,
            "daily",
            D1,
            D2,
            ("000001.SZ",),
            ("ts_code", "trade_date"),
            row_limit=2,
        )
    assert len(result.rows) == 2 and result.completed_shards == 2
    assert len(calls) == 3
    with TushareTransport(
        "fixture-secret",
        "https://example.test/",
        backend=httpx.MockTransport(lambda _: pytest.fail("completed shards must be replayed")),
    ) as transport:
        again = fetch_sharded(
            transport,
            store,
            batch,
            "daily",
            D1,
            D2,
            ("000001.SZ",),
            ("ts_code", "trade_date"),
            row_limit=2,
        )
    assert again.rows == result.rows


def test_unsplittable_full_page_is_failure(tmp_path):
    store = SQLiteReleaseStore(tmp_path / "shards.sqlite")
    batch = store.create_batch("ingest", "stock", (("000001.SZ", D1),), PROVENANCE)
    with TushareTransport(
        "fixture-secret",
        "https://example.test/",
        backend=httpx.MockTransport(
            lambda _: httpx.Response(
                200,
                json={
                    "code": 0,
                    "data": {
                        "fields": ["ts_code", "trade_date"],
                        "items": [["000001.SZ", "20261027"], ["000001.SZ", "20261027"]],
                    },
                },
            )
        ),
    ) as transport:
        with pytest.raises(IngestionError, match="unsplittable_full_page"):
            fetch_sharded(
                transport,
                store,
                batch,
                "daily",
                D1,
                D1,
                ("000001.SZ",),
                ("ts_code", "trade_date"),
                row_limit=2,
            )


def test_large_security_pool_splits_request_and_uses_bounded_checkpoint_keys(tmp_path):
    import json

    store = SQLiteReleaseStore(tmp_path / "large.sqlite")
    codes = tuple(f"{i:06d}.SZ" for i in range(100))
    batch = store.create_batch("large", "stock", ((code, D1) for code in codes), PROVENANCE)

    def response(request):
        params = json.loads(request.content)["params"]
        items = [[code, "20261027"] for code in params["ts_code"].split(",")]
        return httpx.Response(
            200,
            json={
                "code": 0,
                "data": {"fields": ["ts_code", "trade_date"], "items": items},
            },
        )

    with TushareTransport(
        "fixture-secret", "https://example.test/", backend=httpx.MockTransport(response)
    ) as transport:
        result = fetch_sharded(
            transport,
            store,
            batch,
            "daily",
            D1,
            D1,
            codes,
            ("ts_code", "trade_date"),
            row_limit=200,
        )
    assert len(result.rows) == 100
    assert max(len(row[0]) for row in store.db.execute("SELECT shard FROM qs_checkpoints")) <= 128


def test_partial_shard_failure_resumes_without_repeating_completed_leaf(tmp_path):
    import json

    store = SQLiteReleaseStore(tmp_path / "resume.sqlite")
    batch = store.create_batch("resume", "stock", (("000001.SZ", D1),), PROVENANCE)
    calls = []
    fail_once = [True]

    def response(request):
        params = json.loads(request.content)["params"]
        day = params["start_date"]
        calls.append(day)
        if day == "20261028" and fail_once[0]:
            fail_once[0] = False
            return httpx.Response(403)
        days = ["20261027", "20261028"] if day != params["end_date"] else [day]
        return httpx.Response(
            200,
            json={
                "code": 0,
                "data": {
                    "fields": ["ts_code", "trade_date"],
                    "items": [["000001.SZ", d] for d in days],
                },
            },
        )

    with TushareTransport(
        "fixture-secret", "https://example.test/", backend=httpx.MockTransport(response)
    ) as transport:
        with pytest.raises(TransportError, match="http_rejected"):
            fetch_sharded(
                transport,
                store,
                batch,
                "daily",
                D1,
                D2,
                ("000001.SZ",),
                ("ts_code", "trade_date"),
                row_limit=2,
            )
    store.close()
    store = SQLiteReleaseStore(tmp_path / "resume.sqlite")
    with TushareTransport(
        "fixture-secret", "https://example.test/", backend=httpx.MockTransport(response)
    ) as transport:
        result = fetch_sharded(
            transport,
            store,
            batch,
            "daily",
            D1,
            D2,
            ("000001.SZ",),
            ("ts_code", "trade_date"),
            row_limit=2,
        )
    assert len(result.rows) == 2
    assert calls == ["20261027", "20261027", "20261028", "20261028"]


def test_release_integrity_checked_on_read(tmp_path):
    store = SQLiteReleaseStore(tmp_path / "integrity.sqlite")
    release = publish(store, "first", None)
    store.db.execute(
        "UPDATE qs_bars SET payload=? WHERE batch_id=? AND mode='raw' AND trade_date=?",
        ("{}", release.batch_id, D1.isoformat()),
    )
    with pytest.raises(StorageError, match="release_integrity_failed"):
        store.load_window(("000001.SZ",), D2, 2, "qfq", release.release_id)


def test_reference_cutoffs_and_membership_intervals():
    cal = normalize_calendar(
        {
            "fields": ["exchange", "cal_date", "is_open", "pretrade_date"],
            "items": [["SSE", "20261028", 1, "20261027"]],
        }
    )
    assert cal[0].is_open and cal[0].previous_open == D1
    observed = datetime(2026, 10, 29, tzinfo=timezone.utc)
    securities = normalize_securities(
        {
            "fields": ["ts_code", "name", "list_date", "delist_date"],
            "items": [["000001.SZ", "fixture", "19910403", None]],
        },
        kind="stock",
        observed_at=observed,
    )
    assert expected_on(securities, D2, observed_at=observed) == ("000001.SZ",)
    assert not expected_on(securities, D2, observed_at=datetime(2026, 10, 28, tzinfo=timezone.utc))
    memberships = normalize_memberships(
        {
            "fields": ["index_code", "ts_code", "in_date", "out_date"],
            "items": [["801010.SI", "000001.SZ", "20261027", "20261028"]],
        },
        available_at=observed,
    )
    assert memberships[0].visible_on(D2, observed)
    assert not memberships[0].visible_on(D1, datetime(2026, 10, 28, tzinfo=timezone.utc))
    assert not memberships[0].visible_on(date(2026, 10, 29), observed)
    sw = normalize_sw_memberships(
        {
            "fields": ["l1_code", "ts_code", "in_date", "out_date"],
            "items": [["801010.SI", "000001.SZ", "20261027", None]],
        },
        level=1,
        available_at=observed,
    )
    assert sw[0].index_code == "801010.SI"

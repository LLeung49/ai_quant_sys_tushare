import json
from datetime import date

import httpx

from quant_sys.stock_publish import publish_stock_day
from quant_sys.storage import SQLiteReleaseStore, StorageError
from quant_sys.transport import TushareTransport


DAY = date(2025, 10, 30)
CODES = ("000001.SZ",)


def test_publish_stock_day_creates_three_modes(tmp_path):
    def handler(request):
        body = json.loads(request.content)
        api = body["api_name"]
        fields = body["fields"].split(",")
        row = {
            "daily": ["000001.SZ", "20251030", "10", "11", "9", "10", "1", "10"],
            "daily_basic": ["000001.SZ", "20251030", "1.25"],
            "adj_factor": ["000001.SZ", "20251030", "1"],
        }[api]
        return httpx.Response(200, json={"code": 0, "data": {"fields": fields, "items": [row]}})

    store = SQLiteReleaseStore(tmp_path / "store.sqlite")
    with TushareTransport(
        "fixture", "https://example.test/", backend=httpx.MockTransport(handler)
    ) as t:
        release = publish_stock_day(t, store, DAY, CODES, request_key="one", source="fixture")
    assert store.current("stock") == release.release_id
    assert {
        row.price_mode
        for row in store.load_window(CODES, DAY, 1, "qfq", release.release_id).rows[CODES[0]]
    } == {"qfq"}
    store.close()


def test_publish_stock_day_rejects_missing_daily_basic(tmp_path):
    def handler(request):
        body = json.loads(request.content)
        fields = body["fields"].split(",")
        rows = [] if body["api_name"] == "daily_basic" else [["000001.SZ", "20251030", "1"]]
        if body["api_name"] == "daily":
            rows = [["000001.SZ", "20251030", "10", "11", "9", "10", "1", "10"]]
        return httpx.Response(200, json={"code": 0, "data": {"fields": fields, "items": rows}})

    store = SQLiteReleaseStore(tmp_path / "store.sqlite")
    with TushareTransport(
        "fixture", "https://example.test/", backend=httpx.MockTransport(handler)
    ) as t:
        try:
            publish_stock_day(t, store, DAY, CODES, request_key="one", source="fixture")
        except StorageError as error:
            assert str(error) == "daily_basic_quality_gate_failed"
        else:
            raise AssertionError("expected quality gate failure")
    assert store.current("stock") is None
    store.close()

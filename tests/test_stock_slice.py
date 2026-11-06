from datetime import date
from decimal import Decimal

import httpx
import pytest

from quant_sys.transport import TushareTransport, TransportError
from quant_sys.adapters.stock import merge_turnover_rates, normalize_daily
from quant_sys.adapters.daily_basic import normalize_daily_basic

FIELDS = ["ts_code", "trade_date", "open", "high", "low", "close", "vol", "amount"]
ROW = ["000001.SZ", "20261028", "10", "11", "9", "10.5", "100.25", "105.125"]


def test_retry_and_request():
    seen = []

    def handler(request):
        seen.append(request)
        return httpx.Response(
            429 if len(seen) == 1 else 200,
            json={"code": 0, "data": {"fields": FIELDS, "items": [ROW]}},
        )

    with TushareTransport(
        "synthetic-secret",
        "https://example.test/",
        backend=httpx.MockTransport(handler),
        sleep=lambda _: None,
    ) as t:
        result = t.request("daily", {"trade_date": "20261028"}, tuple(FIELDS))
    assert len(seen) == 2
    assert result["items"] == [ROW]


@pytest.mark.parametrize("status", [301, 302, 401, 403])
def test_no_redirect_or_permission_retry(status):
    calls = []

    def handler(request):
        calls.append(request)
        return httpx.Response(status, headers={"location": "https://other.test/secret"})

    with TushareTransport(
        "synthetic-secret", "https://example.test/", backend=httpx.MockTransport(handler)
    ) as t:
        with pytest.raises(TransportError) as error:
            t.request("daily", {}, ())
    assert len(calls) == 1
    assert "secret" not in str(error.value)


def test_timeout_bounded_and_safe():
    calls = []

    def handler(request):
        calls.append(request)
        raise httpx.ReadTimeout("synthetic-secret")

    with TushareTransport(
        "synthetic-secret",
        "https://example.test/",
        max_retries=2,
        backend=httpx.MockTransport(handler),
        sleep=lambda _: None,
    ) as t:
        with pytest.raises(TransportError) as error:
            t.request("daily", {}, ())
    assert len(calls) == 3
    assert "synthetic-secret" not in str(error.value)
    assert error.value.__suppress_context__


@pytest.mark.parametrize(
    "payload", [{"code": 2002, "msg": "synthetic-secret"}, [], {"code": 0, "data": None}]
)
def test_bad_response_safe(payload):
    with TushareTransport(
        "secret",
        "https://example.test/",
        backend=httpx.MockTransport(lambda _: httpx.Response(200, json=payload)),
    ) as t:
        with pytest.raises(TransportError):
            t.request("daily", {}, ())


def test_units_and_missing():
    result = normalize_daily(
        {"fields": FIELDS, "items": [ROW]},
        date(2026, 10, 28),
        {"000001.SZ", "000002.SZ"},
        source="synthetic",
    )
    assert result.bars[0].amount == Decimal("105125")
    assert result.bars[0].volume == Decimal("100.25")
    assert result.bars[0].turnover_rate is None
    assert result.missing == ("000002.SZ",)
    assert not result.complete


@pytest.mark.parametrize("kind", ["duplicate", "date", "schema", "nan", "envelope", "null"])
def test_bad_rows_fail_closed(kind):
    fields, row = FIELDS.copy(), ROW.copy()
    items = [row]
    if kind == "duplicate":
        items.append(row.copy())
    if kind == "date":
        row[1] = "20261027"
    if kind == "schema":
        fields[0] = "unknown"
    if kind == "nan":
        row[2] = "NaN"
    if kind == "envelope":
        row[3] = "1"
    if kind == "null":
        row[2] = None
    result = normalize_daily(
        {"fields": fields, "items": items}, date(2026, 10, 28), {"000001.SZ"}, source="synthetic"
    )
    assert not result.complete
    assert result.issues


def test_cap_and_empty():
    for rows in ([ROW], [ROW, ROW]):
        result = normalize_daily(
            {"fields": FIELDS, "items": rows},
            date(2026, 10, 28),
            {"000001.SZ"},
            source="synthetic",
            row_limit=1,
        )
        assert not result.complete
        assert "row_limit_reached" in result.issues
    result = normalize_daily(
        {"fields": FIELDS, "items": []}, date(2026, 10, 28), {"000001.SZ"}, source="synthetic"
    )
    assert result.missing == ("000001.SZ",)
    assert not result.complete


@pytest.mark.parametrize(
    "url",
    [
        "http://example.test/",
        "https://user:pass@example.test/",
        "https://example.test/?token=secret",
        "https://example.test/#secret",
    ],
)
def test_unsafe_endpoint(url):
    with pytest.raises(TransportError):
        TushareTransport("synthetic-secret", url)


def test_end_to_end_stock_day():
    import json
    from quant_sys.adapters.stock import fetch_stock_day

    def handler(request):
        body = json.loads(request.content)
        assert body["api_name"] == "daily"
        assert body["params"] == {"trade_date": "20261028"}
        assert body["fields"].split(",") == FIELDS
        return httpx.Response(200, json={"code": 0, "data": {"fields": FIELDS, "items": [ROW]}})

    with TushareTransport(
        "synthetic-secret", "https://example.test/", backend=httpx.MockTransport(handler)
    ) as transport:
        result = fetch_stock_day(transport, date(2026, 10, 28), {"000001.SZ"}, source="synthetic")
    assert result.complete
    assert result.bars[0].amount == Decimal("105125")


def test_daily_basic_preserves_null_turnover_and_reports_missing():
    result = normalize_daily_basic(
        {
            "fields": ["ts_code", "trade_date", "turnover_rate"],
            "items": [
                ["000001.SZ", "20261028", "1.25"],
                ["000002.SZ", "20261028", None],
            ],
        },
        date(2026, 10, 28),
        {"000001.SZ", "000002.SZ", "000003.SZ"},
    )
    assert result.turnover_by_code == {"000001.SZ": Decimal("1.25"), "000002.SZ": None}
    assert result.missing == ("000003.SZ",)
    assert result.issues == ()
    assert not result.complete


@pytest.mark.parametrize("value", ["NaN", "-0.01"])
def test_daily_basic_rejects_invalid_turnover(value):
    result = normalize_daily_basic(
        {
            "fields": ["ts_code", "trade_date", "turnover_rate"],
            "items": [["000001.SZ", "20261028", value]],
        },
        date(2026, 10, 28),
        {"000001.SZ"},
    )
    assert result.missing == ("000001.SZ",)
    assert result.issues == ("invalid_row",)


def test_daily_basic_turnover_merges_without_changing_raw_prices():
    bars = normalize_daily(
        {"fields": FIELDS, "items": [ROW]},
        date(2026, 10, 28),
        {"000001.SZ"},
        source="synthetic",
    )
    basic = normalize_daily_basic(
        {
            "fields": ["ts_code", "trade_date", "turnover_rate"],
            "items": [["000001.SZ", "20261028", "1.25"]],
        },
        date(2026, 10, 28),
        {"000001.SZ"},
    )
    merged = merge_turnover_rates(bars, basic)
    assert merged.bars[0].turnover_rate == Decimal("1.25")
    assert merged.bars[0].close_price == bars.bars[0].close_price
    assert merged.complete

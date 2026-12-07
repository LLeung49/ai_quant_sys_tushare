from datetime import date, datetime, timezone
import json
from pathlib import Path

import pytest

from data_ingestion import stock_listing_source as source

FIELDS = ("ts_code", "list_date", "delist_date", "list_status", "exchange")


def transport(monkeypatch, responses=None, failure=None):
    calls = []
    responses = responses or {
        ("SZSE", "L"): [["000002.SZ", "20000101", None, "L", "SZSE"]],
        ("SZSE", "D"): [["000001.SZ", "20260820", "20261113", "D", "SZSE"]],
    }

    def request(self, api, params, fields):
        assert api == "stock_basic"
        calls.append(dict(params))
        if failure:
            raise RuntimeError(failure)
        value = responses.get((params["exchange"], params["list_status"]), [])
        return {"fields": list(FIELDS), "items": value}

    monkeypatch.setattr(source.TushareTransport, "request", request)
    return calls


def test_listing_intervals_use_daily_boundaries_and_fixture(monkeypatch):
    calls = transport(monkeypatch)
    intervals = source.fetch_stock_listing_intervals(("000001.SZ", "000002.SZ"))
    assert len(calls) == 6
    assert all(x["list_status"] in {"L", "D"} for x in calls)
    fixture = json.loads(
        (
            Path(__file__).parents[1] / "fixtures/c06/listed_membership_intervals.json"
        ).read_text()
    )
    assert len(fixture["trade_dates"]) == len(fixture["expected"]) == 61
    assert len(fixture["audited_securities"]) == 66
    for day, expected in [
        ("2026-08-19", False),
        ("2026-08-20", True),
        ("2026-11-12", True),
        ("2026-11-13", False),
        ("2026-11-19", False),
    ]:
        assert (
            source.is_listed_on(intervals["000001.SZ"], date.fromisoformat(day))
            is expected
        )
    assert source.is_listed_on(intervals["000002.SZ"], date(2026, 11, 19))
    assert isinstance(intervals["000001.SZ"].observed_at, datetime)


@pytest.mark.parametrize(
    "row,error",
    [
        (["000001.SZ", "20260820", None, "D", "SZSE"], "delist_date_missing"),
        (
            ["000001.SZ", "20261120", "20261113", "D", "SZSE"],
            "listing_interval_invalid",
        ),
        (["000001.SZ", "bad", "20261113", "D", "SZSE"], "listing_interval_invalid"),
        (
            ["000001.SH", "20260820", "20261113", "D", "SZSE"],
            "listing_exchange_invalid",
        ),
        (["000001.SZ", "20260820", "20261113", "D", "SSE"], "listing_exchange_invalid"),
        (["000001.SZ", None, "20261113", "D", "SZSE"], "listing_interval_invalid"),
    ],
)
def test_reference_errors_fail_closed(monkeypatch, row, error):
    transport(monkeypatch, {("SZSE", "D"): [row]})
    with pytest.raises(ValueError, match=error):
        source.fetch_stock_listing_intervals(("000001.SZ",))


def test_unknown_code_only_requests_relevant_exchange_p(monkeypatch):
    calls = transport(
        monkeypatch, {("SZSE", "P"): [["000001.SZ", "20000101", None, "P", "SZSE"]]}
    )
    assert (
        source.fetch_stock_listing_intervals(("000001.SZ",))["000001.SZ"].delist_date
        is None
    )
    assert len(calls) == 7 and calls[-1] == {"exchange": "SZSE", "list_status": "P"}


def test_missing_code_saturated_page_duplicate_and_failed_source(monkeypatch):
    transport(monkeypatch, {("SSE", "L"): []})
    with pytest.raises(ValueError, match="listing_reference_incomplete"):
        source.fetch_stock_listing_intervals(("000001.SZ",))
    row = ["000001.SZ", "20000101", None, "L", "SZSE"]
    transport(monkeypatch, {("SZSE", "L"): [row] * 6000})
    with pytest.raises(ValueError, match="listing_reference_saturated"):
        source.fetch_stock_listing_intervals(("000001.SZ",))
    transport(monkeypatch, {("SZSE", "L"): [row, row]})
    with pytest.raises(ValueError, match="listing_reference_duplicate"):
        source.fetch_stock_listing_intervals(("000001.SZ",))
    transport(monkeypatch, failure="provider_failed")
    with pytest.raises(RuntimeError, match="provider_failed"):
        source.fetch_stock_listing_intervals(("000001.SZ",))


def test_missing_fields_and_malformed_row_rejected(monkeypatch):
    monkeypatch.setattr(
        source.TushareTransport,
        "request",
        lambda *_: {"fields": ["ts_code"], "items": []},
    )
    with pytest.raises(ValueError, match="listing_reference_fields"):
        source.fetch_stock_listing_intervals(("000001.SZ",))
    transport(monkeypatch, {("SZSE", "L"): [["000001.SZ"]]})
    with pytest.raises(ValueError, match="listing_reference_row"):
        source.fetch_stock_listing_intervals(("000001.SZ",))


def test_value_object_rejects_bad_interval():
    with pytest.raises(ValueError, match="listing_interval_invalid"):
        source.StockListingInterval(
            "000001.SZ",
            date(2026, 11, 19),
            date(2026, 11, 1),
            datetime.now(timezone.utc),
        )


def test_actual_transport_retries_are_counted_without_changing_shared_policy(
    monkeypatch,
):
    from data_ingestion import tushare_transport as transport_module

    calls = []
    slept = []
    monkeypatch.setattr(
        transport_module,
        "dotenv_values",
        lambda *_: {
            "TUSHARE_TOKEN": "fixture",
            "TUSHARE_API_URL": "https://fixture.invalid",
        },
    )
    monkeypatch.setattr(
        transport_module, "_reserve_request_slot", lambda: calls.append("slot")
    )
    monkeypatch.setattr(transport_module.time, "sleep", slept.append)
    original_slot = transport_module._reserve_request_slot

    class Client:
        def __init__(self, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def post(self, endpoint, json):
            import json as codec

            if len(calls) == 1:
                body = {"code": 429}
            else:
                params = json["params"]
                rows = (
                    [["000001.SZ", "20000101", None, "L", "SZSE"]]
                    if params == {"exchange": "SZSE", "list_status": "L"}
                    else []
                )
                body = {"code": 0, "data": {"fields": list(FIELDS), "items": rows}}
            return type(
                "Response",
                (),
                {"status_code": 200, "content": codec.dumps(body).encode()},
            )()

    monkeypatch.setattr(transport_module.httpx, "Client", Client)
    result = source.fetch_stock_listing_intervals(("000001.SZ",))
    assert result.request_count == 7 and result.retry_count == 1
    assert slept == [60]
    assert transport_module._reserve_request_slot is original_slot


def test_historical_prefixed_reference_identity_is_never_merged_into_live_code(
    monkeypatch,
):
    transport(
        monkeypatch,
        {
            ("SSE", "L"): [["600018.SH", "20061026", None, "L", "SSE"]],
            ("SSE", "D"): [["T600018.SH", "20000719", "20061020", "D", "SSE"]],
        },
    )
    result = source.fetch_stock_listing_intervals(("600018.SH",))
    assert set(result) == {"600018.SH"}
    assert result["600018.SH"].delist_date is None
    assert result["600018.SH"].list_date == date(2006, 10, 26)
    assert source.is_listed_on(result["600018.SH"], date(2026, 11, 19))


def test_optional_partial_listing_keeps_unknown_codes_unresolved(monkeypatch):
    def request(self, api, params, fields):
        if params == {"exchange": "SZSE", "list_status": "L"}:
            return {
                "fields": list(FIELDS),
                "items": [["000002.SZ", "20000101", None, "L", "SZSE"]],
            }
        if params["list_status"] == "P":
            return {"fields": [], "items": []}
        return {"fields": list(FIELDS), "items": []}

    monkeypatch.setattr(source.TushareTransport, "request", request)
    with pytest.raises(ValueError, match="listing_reference_fields"):
        source.fetch_stock_listing_intervals(("000001.SZ", "000002.SZ"))
    result = source.fetch_stock_listing_intervals(
        ("000001.SZ", "000002.SZ"), allow_incomplete=True
    )
    assert set(result) == {"000002.SZ"}
    assert result.unresolved_codes == ("000001.SZ",)


def test_partial_mode_still_rejects_malformed_nonempty_response(monkeypatch):
    monkeypatch.setattr(
        source.TushareTransport,
        "request",
        lambda *_: {"fields": ["ts_code"], "items": [["000001.SZ"]]},
    )
    with pytest.raises(ValueError, match="listing_reference_fields"):
        source.fetch_stock_listing_intervals(("000001.SZ",), allow_incomplete=True)


def test_listed_with_future_delist_uses_shanghai_observation_date():
    from datetime import date, datetime, timezone
    import pytest
    from data_ingestion.stock_listing_source import _parse_row, is_listed_on

    row = {
        "ts_code": "688496.SH",
        "exchange": "SSE",
        "list_status": "L",
        "list_date": "20221228",
        "delist_date": "20261211",
    }
    observed = datetime(2026, 12, 6, 8, 0, tzinfo=timezone.utc)
    interval = _parse_row(row, observed)
    assert is_listed_on(interval, date(2026, 12, 4))
    assert not is_listed_on(interval, date(2026, 12, 11))
    for status, end in (("L", "20261206"), ("L", "20261205"), ("P", "20261211")):
        with pytest.raises(ValueError, match="listing_status_date_conflict"):
            _parse_row({**row, "list_status": status, "delist_date": end}, observed)
    # At 16:30 UTC Shanghai has crossed into 12-07, so 12-07 is not future.
    with pytest.raises(ValueError, match="listing_status_date_conflict"):
        _parse_row(
            {**row, "delist_date": "20261207"},
            datetime(2026, 12, 6, 16, 30, tzinfo=timezone.utc),
        )
    with pytest.raises(ValueError, match="listing_interval_invalid"):
        _parse_row({**row, "delist_date": "invalid"}, observed)

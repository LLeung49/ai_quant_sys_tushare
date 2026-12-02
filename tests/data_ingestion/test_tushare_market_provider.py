"""Independent fixtures for direct stock prices and necessary ETF adjustment."""

from datetime import date
from decimal import Decimal
import importlib

import httpx
import pytest

START, END = date(2026, 9, 17), date(2026, 9, 18)
BASE = ["ts_code", "trade_date", "open", "high", "low", "close", "vol", "amount"]
ETF_BASE = BASE + ["pre_close"]
STOCK = BASE + [
    f"{f}_{m}" for m in ("qfq", "hfq") for f in ("open", "high", "low", "close")
]


def _stock():
    return {
        "fields": list(STOCK),
        "items": [
            [
                "600519.SH",
                f"202609{d}",
                10,
                11,
                9,
                10,
                "123.45",
                "6.789",
                5,
                6,
                4,
                5,
                20,
                22,
                18,
                20,
            ]
            for d in (17, 18)
        ],
    }


def _etf():
    return {
        "fund_daily": {
            "fields": list(ETF_BASE),
            "items": [
                ["510300.SH", f"202609{d}", 4, 5, 3, 4, "100.25", "1.234", 4]
                for d in (17, 18)
            ],
        },
        "fund_adj": {
            "fields": ["ts_code", "trade_date", "adj_factor"],
            "items": [
                ["510300.SH", "20260917", "1.2"],
                ["510300.SH", "20260918", "1.5"],
            ],
        },
    }


def _provider(responses, asset="a_share", callback=None):
    module = importlib.import_module("data_ingestion.tushare_market_provider")
    calls = []

    class Transport:
        def request(self, api_name, parameters, fields):
            calls.append((api_name, dict(parameters), fields))
            if callback:
                return callback(api_name, parameters, fields)
            assert api_name in responses, "unapproved_api_requested"
            return responses[api_name]

    code = "600519.SH" if asset == "a_share" else "510300.SH"
    return module.TushareMarketProvider(Transport(), {code: asset}), calls, code


def test_stock_three_prices_are_supplied_values_not_recalculated():
    p, calls, code = _provider({"stk_factor_pro": _stock()})
    batch = p.fetch_batch(code, START, END)
    assert batch.is_complete
    assert [
        batch.rows_by_mode[m][0]["close_price"] for m in ("none", "front", "back")
    ] == [Decimal("10"), Decimal("5"), Decimal("20")]
    for mode in ("none", "front", "back"):
        assert batch.rows_by_mode[mode][0]["volume"] == Decimal("123.450000")
        assert batch.rows_by_mode[mode][0]["amount"] == Decimal("6789.0000")
    assert [call[0] for call in calls] == ["stk_factor_pro"]
    assert batch.provenance["source_adjustment_reference_date"] is None
    assert batch.provenance["price_acquisition"] == "direct"
    assert batch.provenance["snapshot_observed_at"]


@pytest.mark.parametrize(
    ("source_error", "expected"),
    [
        ("duplicate_date", "duplicate_date"),
        ("synthetic_sensitive_token", "provider_failed"),
    ],
)
def test_provider_audit_exposes_only_allowlisted_error_codes(source_error, expected):
    def fail(*_):
        raise ValueError(source_error)

    provider, _, code = _provider({}, callback=fail)
    batch = provider.fetch_batch(code, START, END)
    assert not batch.is_complete
    assert batch.provenance["safe_error_code"] == expected
    assert batch.failures == {"batch": "provider_failed"}


def test_etf_uses_target_ratio_and_original_hfq_factor_scale():
    p, calls, code = _provider(_etf(), "exchange_etf")
    batch = p.fetch_batch(code, START, END)
    assert batch.is_complete
    assert [
        batch.rows_by_mode[m][0]["close_price"] for m in ("none", "front", "back")
    ] == [Decimal("4"), Decimal("3.2"), Decimal("4.8")]
    assert batch.rows_by_mode["back"][1]["close_price"] == Decimal("6")
    assert batch.rows_by_mode["none"][0]["volume"] == Decimal("100.25")
    assert batch.rows_by_mode["none"][0]["amount"] == Decimal("1234")
    assert {c[0] for c in calls} == {"fund_daily", "fund_adj"}
    assert batch.provenance["source_adjustment_reference_date"] == END
    assert len(batch.provenance["factor_hash"]) == 64


def test_etf_factor_extra_date_without_price_bar_is_audited_not_filled():
    responses = _etf()
    responses["fund_adj"]["items"].insert(0, ["510300.SH", "20260916", "1.2"])
    provider, _, code = _provider(responses, "exchange_etf")
    batch = provider.fetch_batch(code, date(2026, 9, 16), END)
    assert batch.is_complete
    assert [row["trade_date"] for row in batch.rows_by_mode["none"]] == [
        "2026-09-17",
        "2026-09-18",
    ]
    assert batch.provenance["factor_only_dates"] == ("2026-09-16",)


def test_etf_zero_turnover_placeholder_is_audited_not_saved_as_price():
    responses = _etf()
    responses["fund_daily"]["items"][0] = [
        "510300.SH",
        "20260917",
        0,
        0,
        0,
        4,
        0,
        0,
        4,
    ]
    provider, _, code = _provider(responses, "exchange_etf")
    batch = provider.fetch_batch(code, START, END)
    assert batch.is_complete
    assert [row["trade_date"] for row in batch.rows_by_mode["none"]] == ["2026-09-18"]
    assert batch.provenance["no_trade_placeholder_dates"] == ("2026-09-17",)
    responses["fund_daily"]["items"][0][6] = 1
    provider, _, code = _provider(responses, "exchange_etf")
    assert not provider.fetch_batch(code, START, END).is_complete


def test_etf_valid_historical_price_still_requires_its_factor():
    responses = _etf()
    responses["fund_adj"]["items"].pop(0)
    provider, _, code = _provider(responses, "exchange_etf")
    assert not provider.fetch_batch(code, START, END).is_complete


@pytest.mark.parametrize(
    "field,value",
    [
        ("close_qfq", None),
        ("vol", "-1"),
        ("vol", "0.0000001"),
        ("amount", "0.00000001"),
        ("amount", "100000000000000000"),
        ("close", "0"),
        ("close", "0.0000004"),
        ("close", "NaN"),
        ("high", "8"),
        ("close", "100000000000000"),
    ],
)
def test_invalid_numbers_fail_the_whole_security(field, value):
    response = _stock()
    response["items"][0][response["fields"].index(field)] = value
    p, _, code = _provider({"stk_factor_pro": response})
    assert not p.fetch_batch(code, START, END).is_complete


@pytest.mark.parametrize(
    "change",
    [
        "missing_field",
        "duplicate_field",
        "short_row",
        "duplicate_day",
        "wrong_code",
        "outside_range",
    ],
)
def test_malformed_response_is_not_accepted(change):
    r = _stock()
    if change == "missing_field":
        r["fields"][2] = "unknown"
    if change == "duplicate_field":
        r["fields"][2] = r["fields"][3]
    if change == "short_row":
        r["items"][0].pop()
    if change == "duplicate_day":
        r["items"][1][1] = "20260917"
    if change == "wrong_code":
        r["items"][0][0] = "000001.SZ"
    if change == "outside_range":
        r["items"][0][1] = "20260916"
    p, _, code = _provider({"stk_factor_pro": r})
    assert not p.fetch_batch(code, START, END).is_complete


@pytest.mark.parametrize("factor", ["0", "-1", None, "NaN"])
def test_etf_invalid_factor_cannot_default_to_one(factor):
    r = _etf()
    r["fund_adj"]["items"][0][2] = factor
    p, _, code = _provider(r, "exchange_etf")
    assert not p.fetch_batch(code, START, END).is_complete


def test_etf_missing_target_factor_fails():
    r = _etf()
    r["fund_adj"]["items"].pop()
    p, _, code = _provider(r, "exchange_etf")
    assert not p.fetch_batch(code, START, END).is_complete


def test_price_rounding_is_half_up_at_six_places():
    r = _stock()
    r["items"][0][2] = "10.0000005"
    p, _, code = _provider({"stk_factor_pro": r})
    b = p.fetch_batch(code, START, END)
    assert b.rows_by_mode["none"][0]["open_price"] == Decimal("10.000001")


@pytest.mark.parametrize(
    "asset,api,cap",
    [
        ("a_share", "stk_factor_pro", 10000),
        ("exchange_etf", "fund_daily", 5000),
        ("exchange_etf", "fund_adj", 2000),
    ],
)
def test_saturated_single_day_fails_in_bounded_requests(asset, api, cap):
    def response(name, params, fields):
        r = _stock() if name == "stk_factor_pro" else _etf()[name]
        if name == api:
            return {"fields": r["fields"], "items": [r["items"][0]] * cap}
        return r

    p, calls, code = _provider({}, asset, callback=response)
    assert not p.fetch_batch(code, START, START).is_complete
    assert len(calls) <= 2


def test_full_page_is_split_by_date_and_never_silently_truncated():
    def response(api, params, fields):
        r = _stock()
        if params["start_date"] != params["end_date"]:
            return {"fields": r["fields"], "items": [r["items"][0]] * 10000}
        d = params["start_date"]
        return {
            "fields": r["fields"],
            "items": [row for row in r["items"] if row[1] == d],
        }

    p, calls, code = _provider({}, callback=response)
    b = p.fetch_batch(code, START, END)
    assert b.is_complete and len(b.rows_by_mode["none"]) == 2
    assert len(calls) == 3


def test_repeated_saturated_page_does_not_loop():
    r = _stock()
    r["items"] = [r["items"][0]] * 10000
    p, calls, code = _provider({"stk_factor_pro": r})
    assert not p.fetch_batch(code, START, END).is_complete
    assert len(calls) <= 3


@pytest.mark.parametrize(
    "code,asset", [("510300.OF", "exchange_etf"), ("510300.BJ", "exchange_etf")]
)
def test_invalid_exchange_etf_codes_fail_before_request(code, asset):
    module = importlib.import_module("data_ingestion.tushare_market_provider")
    with pytest.raises(ValueError):
        module.TushareMarketProvider(object(), {code: asset})


@pytest.mark.parametrize("status,expected", [(429, 3), (503, 3), (302, 1), (401, 1)])
def test_transport_is_bounded_no_redirect_and_redacts_errors(
    monkeypatch, status, expected
):
    module = importlib.import_module("data_ingestion.tushare_transport")
    calls = []
    real_client = httpx.Client

    def handler(request):
        calls.append(request)
        return httpx.Response(
            status,
            text="synthetic_sensitive_token",
            headers={"Location": "https://example.invalid"},
        )

    monkeypatch.setenv("TUSHARE_TOKEN", "synthetic_sensitive_token")
    monkeypatch.setenv("TUSHARE_API_URL", "https://example.invalid/")
    monkeypatch.setattr(module, "_reserve_request_slot", lambda: None)
    monkeypatch.setattr(module, "_record_shared_cooldown", lambda _: None)
    monkeypatch.setattr(module.time, "sleep", lambda _: None)

    def client(**kwargs):
        assert kwargs["follow_redirects"] is False
        assert kwargs["timeout"] == 30
        return real_client(transport=httpx.MockTransport(handler), **kwargs)

    monkeypatch.setattr(module.httpx, "Client", client)
    with pytest.raises(RuntimeError) as error:
        module.TushareTransport().request("fund_adj", {}, ("ts_code",))
    assert "synthetic_sensitive_token" not in str(error.value)
    assert len(calls) == expected


def test_transport_preserves_decimal_json_and_rejects_unapproved_api(monkeypatch):
    module = importlib.import_module("data_ingestion.tushare_transport")
    real_client = httpx.Client
    monkeypatch.setenv("TUSHARE_TOKEN", "fixture")
    monkeypatch.setenv("TUSHARE_API_URL", "https://example.invalid/")

    def handler(request):
        return httpx.Response(
            200, content=b'{"code":0,"data":{"fields":["vol"],"items":[[123.456789]]}}'
        )

    monkeypatch.setattr(
        module.httpx,
        "Client",
        lambda **kw: real_client(transport=httpx.MockTransport(handler), **kw),
    )
    t = module.TushareTransport()
    assert t.request("fund_daily", {}, ("vol",))["items"][0][0] == Decimal("123.456789")
    with pytest.raises(ValueError):
        t.request("daily_basic", {}, ())


def test_batch_validation_compares_tushare_amounts_without_float_loss():
    from data_ingestion.market_row_validation import validate_projection_batch

    row = dict(
        stock_code="600519.SH",
        trade_date="2026-09-18",
        open_price=10,
        high_price=11,
        low_price=9,
        close_price=10,
        volume=Decimal("9007199254740992.000000"),
        amount=Decimal("1000.0000"),
        data_source="tushare",
    )
    batch = {m: [dict(row)] for m in ("none", "front", "back")}
    batch["front"][0]["volume"] = Decimal("9007199254740992.000001")
    assert not validate_projection_batch(batch).is_valid


def test_timeout_retries_are_bounded_and_do_not_echo_raw_exception(monkeypatch):
    from data_ingestion import tushare_transport as module

    calls = []
    real_client = httpx.Client
    monkeypatch.setenv("TUSHARE_TOKEN", "fixture")
    monkeypatch.setenv("TUSHARE_API_URL", "https://example.invalid/")

    def handler(request):
        calls.append(request)
        raise httpx.ReadTimeout("synthetic_secret_in_error")

    monkeypatch.setattr(
        module.httpx,
        "Client",
        lambda **kw: real_client(transport=httpx.MockTransport(handler), **kw),
    )
    with pytest.raises(RuntimeError) as error:
        module.TushareTransport().request("fund_adj", {}, ())
    assert len(calls) == 3 and "synthetic_secret_in_error" not in str(error.value)


def test_negative_stock_qfq_is_preserved_with_research_quarantine():
    r = _stock()
    r["items"][0][8:12] = [-5, -4, -6, -5]
    p, _, code = _provider({"stk_factor_pro": r})
    batch = p.fetch_batch(code, START, END)
    assert batch.is_complete and batch.rows_by_mode["front"][0][
        "close_price"
    ] == Decimal("-5")
    assert batch.quarantines
    assert batch.quarantines[0]["code"] == "negative_adjusted_price"


def test_large_decimal_ohlc_does_not_lose_sixth_decimal_in_float_conversion():
    r = _stock()
    r["items"][0][2:6] = [
        "1000000000000.000001",
        "1000000000000.000000",
        "999999999999",
        "1000000000000",
    ]
    p, _, code = _provider({"stk_factor_pro": r})
    assert not p.fetch_batch(code, START, END).is_complete


def test_writer_rejects_invalid_large_decimal_ohlc_before_connect(monkeypatch):
    from data_ingestion import price_projection_store as store

    row = dict(
        stock_code="600519.SH",
        trade_date="2026-09-18",
        open_price=Decimal("1000000000000.000001"),
        high_price=Decimal("1000000000000.000000"),
        low_price=Decimal("999999999999"),
        close_price=Decimal("1000000000000"),
        volume=Decimal("1"),
        amount=Decimal("1"),
        data_source="tushare",
        rebuild_source="ts_stk_factor_pro_v1",
    )
    monkeypatch.setattr(
        store, "get_connection", lambda: pytest.fail("database_must_not_be_opened")
    )
    with pytest.raises(ValueError, match="invalid_ohlc"):
        store.write_projection_batch(
            {mode: [dict(row)] for mode in ("none", "front", "back")}, None
        )


@pytest.mark.parametrize("asset", ["a_share", "exchange_etf"])
def test_long_window_within_single_response_limit_preserves_c01_limit(asset):
    from datetime import timedelta

    responses = {"stk_factor_pro": _stock()} if asset == "a_share" else _etf()
    provider, calls, code = _provider(responses, asset)
    start = END - timedelta(days=366)
    with pytest.raises(ValueError, match="scope_rejected"):
        provider.fetch_batch(code, start, END)
    batch = provider._fetch_extended_batch(code, start, END)
    assert batch.is_complete
    assert len(calls) == (1 if asset == "a_share" else 2)


def test_long_window_saturated_response_is_not_split_into_mixed_snapshots():
    from datetime import timedelta

    saturated = _stock()
    saturated["items"] = [saturated["items"][0]] * 10000
    provider, calls, code = _provider({"stk_factor_pro": saturated})
    result = provider._fetch_extended_batch(code, END - timedelta(days=366), END)
    assert not result.is_complete
    assert len(calls) == 1


@pytest.mark.parametrize("asset,limit", [("a_share", 3650), ("exchange_etf", 3650)])
def test_extended_windows_beyond_safe_single_page_limit_reject_without_network(
    asset, limit
):
    from datetime import timedelta

    provider, calls, code = _provider({}, asset)
    with pytest.raises(ValueError, match="scope_rejected"):
        provider._fetch_extended_batch(code, END - timedelta(days=limit), END)
    assert calls == []


def test_etf_single_response_window_covers_five_calendar_years():
    provider, calls, code = _provider(_etf(), "exchange_etf")
    batch = provider._fetch_extended_batch(code, date(2021, 9, 18), END)
    assert batch.is_complete
    assert len(calls) == 2


def test_etf_history_longer_than_1999_days_can_use_one_unsaturated_response():
    provider, calls, code = _provider(_etf(), "exchange_etf")
    batch = provider._fetch_extended_batch(code, date(2020, 1, 1), END)
    assert batch.is_complete
    assert len(calls) == 2


def test_etf_saturated_factor_response_is_not_split():
    responses = _etf()
    responses["fund_adj"]["items"] = [responses["fund_adj"]["items"][0]] * 2000
    provider, calls, code = _provider(responses, "exchange_etf")
    batch = provider._fetch_extended_batch(code, date(2020, 1, 1), END)
    assert not batch.is_complete
    assert [call[0] for call in calls] == ["fund_daily", "fund_adj"]


@pytest.mark.parametrize("api", ["dividend", "fund_div", "adj_factor", "daily"])
def test_transport_allows_confirmed_action_and_factor_interfaces(monkeypatch, api):
    from data_ingestion import tushare_transport as module

    real_client = httpx.Client
    monkeypatch.setenv("TUSHARE_TOKEN", "fixture")
    monkeypatch.setenv("TUSHARE_API_URL", "https://example.invalid/")
    seen = []

    def handler(request):
        import json

        seen.append(json.loads(request.content)["api_name"])
        return httpx.Response(
            200, json={"code": 0, "data": {"fields": ["ts_code"], "items": []}}
        )

    monkeypatch.setattr(
        module.httpx,
        "Client",
        lambda **kw: real_client(transport=httpx.MockTransport(handler), **kw),
    )
    assert (
        module.TushareTransport().request(api, {"ts_code": "600519.SH"}, ("ts_code",))[
            "items"
        ]
        == []
    )
    assert seen == [api]


@pytest.mark.parametrize(
    "api,field",
    [
        ("index_classify", "index_code"),
        ("index_member_all", "index_code"),
        ("sw_daily", "ts_code"),
    ],
)
def test_transport_allows_only_confirmed_sw_interfaces(monkeypatch, api, field):
    from data_ingestion import tushare_transport as module

    real_client = httpx.Client
    seen = []
    monkeypatch.setenv("TUSHARE_TOKEN", "fixture")
    monkeypatch.setenv("TUSHARE_API_URL", "https://example.invalid/")
    monkeypatch.setattr(module, "_reserve_request_slot", lambda: seen.append("slot"))

    def handler(request):
        import json

        seen.append(json.loads(request.content)["api_name"])
        return httpx.Response(
            200, json={"code": 0, "data": {"fields": [field], "items": []}}
        )

    monkeypatch.setattr(
        module.httpx,
        "Client",
        lambda **kw: real_client(transport=httpx.MockTransport(handler), **kw),
    )
    assert module.TushareTransport().request(api, {}, (field,))["items"] == []
    with pytest.raises(ValueError, match="unapproved_interface"):
        module.TushareTransport().request("daily_basic", {}, ())
    assert seen == ["slot", api]


def test_transport_waits_for_shared_slot_and_backs_off_after_rate_limit(monkeypatch):
    from data_ingestion import tushare_transport as module

    events = []
    real_client = httpx.Client
    monkeypatch.setenv("TUSHARE_TOKEN", "fixture")
    monkeypatch.setenv("TUSHARE_API_URL", "https://example.invalid/")
    monkeypatch.setattr(module, "_reserve_request_slot", lambda: events.append("slot"))
    monkeypatch.setattr(
        module,
        "_record_shared_cooldown",
        lambda seconds: events.append(("cooldown", seconds)),
    )
    monkeypatch.setattr(
        module.time, "sleep", lambda seconds: events.append(("sleep", seconds))
    )
    responses = iter([429, 200])

    def handler(request):
        events.append("request")
        status = next(responses)
        return httpx.Response(
            status, json={"code": 0, "data": {"fields": [], "items": []}}
        )

    monkeypatch.setattr(
        module.httpx,
        "Client",
        lambda **kw: real_client(transport=httpx.MockTransport(handler), **kw),
    )
    module.TushareTransport().request("fund_adj", {}, ())
    assert events == [
        "slot",
        "request",
        ("cooldown", 60),
        ("sleep", 60),
        "slot",
        "request",
    ]


def test_transport_retries_business_code_429_without_exposing_body(monkeypatch):
    from data_ingestion import tushare_transport as module

    events = []
    real_client = httpx.Client
    monkeypatch.setenv("TUSHARE_TOKEN", "fixture")
    monkeypatch.setenv("TUSHARE_API_URL", "https://example.invalid/")
    monkeypatch.setattr(module, "_reserve_request_slot", lambda: events.append("slot"))
    monkeypatch.setattr(
        module,
        "_record_shared_cooldown",
        lambda seconds: events.append(("cooldown", seconds)),
    )
    monkeypatch.setattr(
        module.time, "sleep", lambda seconds: events.append(("sleep", seconds))
    )
    replies = iter(
        [
            {"code": 429, "msg": "synthetic_sensitive_token"},
            {"code": 0, "data": {"fields": ["ts_code"], "items": []}},
        ]
    )

    def handler(request):
        events.append("request")
        return httpx.Response(200, json=next(replies))

    monkeypatch.setattr(
        module.httpx,
        "Client",
        lambda **kw: real_client(transport=httpx.MockTransport(handler), **kw),
    )
    result = module.TushareTransport().request("fund_adj", {}, ("ts_code",))
    assert result["items"] == []
    assert events == [
        "slot",
        "request",
        ("cooldown", 60),
        ("sleep", 60),
        "slot",
        "request",
    ]


def test_transport_bounded_business_code_429_stays_redacted(monkeypatch):
    from data_ingestion import tushare_transport as module

    calls = []
    real_client = httpx.Client
    monkeypatch.setenv("TUSHARE_TOKEN", "fixture")
    monkeypatch.setenv("TUSHARE_API_URL", "https://example.invalid/")
    monkeypatch.setattr(module, "_reserve_request_slot", lambda: calls.append("slot"))
    monkeypatch.setattr(module, "_record_shared_cooldown", lambda _: None)
    monkeypatch.setattr(module.time, "sleep", lambda seconds: calls.append(seconds))

    def handler(request):
        calls.append("request")
        return httpx.Response(
            200, json={"code": 429, "msg": "synthetic_sensitive_token"}
        )

    monkeypatch.setattr(
        module.httpx,
        "Client",
        lambda **kw: real_client(transport=httpx.MockTransport(handler), **kw),
    )
    with pytest.raises(RuntimeError) as error:
        module.TushareTransport().request("fund_adj", {}, ("ts_code",))
    assert str(error.value) == "provider_failed"
    assert calls == ["slot", "request", 60, "slot", "request", 60, "slot", "request"]


def test_shared_rate_slot_serializes_independent_processes(tmp_path):
    import subprocess
    import sys
    from pathlib import Path

    root = Path(__file__).resolve().parents[2]
    lock = tmp_path / "shared.lock"
    worker = (
        "import sys,time; from pathlib import Path; sys.path.insert(0, str(Path.cwd() / 'src')); "
        "from data_ingestion import tushare_transport as t; "
        "t._RATE_LOCK_PATH=Path(sys.argv[1]); t._reserve_request_slot(); "
        "print(time.monotonic(), flush=True)"
    )
    processes = [
        subprocess.Popen(
            [sys.executable, "-c", worker, str(lock)],
            cwd=root,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        for _ in range(3)
    ]
    results = [process.communicate(timeout=10) for process in processes]
    assert all(process.returncode == 0 for process in processes), results
    timestamps = sorted(float(stdout.strip()) for stdout, _ in results)
    assert timestamps[1] - timestamps[0] >= 0.37
    assert timestamps[2] - timestamps[1] >= 0.37


@pytest.mark.parametrize("stored", ["not-a-timestamp", "9999999999"])
def test_shared_rate_slot_rejects_invalid_persisted_state(
    tmp_path, monkeypatch, stored
):
    from data_ingestion import tushare_transport as module

    lock = tmp_path / "shared.lock"
    lock.write_text(stored, encoding="ascii")
    monkeypatch.setattr(module, "_RATE_LOCK_PATH", lock)

    with pytest.raises(RuntimeError, match="rate_state_invalid"):
        module._reserve_request_slot()


def test_transport_counts_attempts_and_shared_business_429_cooldown(monkeypatch):
    from data_ingestion import tushare_transport as module

    real_client = httpx.Client
    events = []
    replies = iter(
        [
            {"code": 429, "msg": "redact-this"},
            {"code": 0, "data": {"fields": ["ts_code"], "items": []}},
        ]
    )
    monkeypatch.setenv("TUSHARE_TOKEN", "fixture")
    monkeypatch.setenv("TUSHARE_API_URL", "https://example.invalid/")
    monkeypatch.setattr(module, "_reserve_request_slot", lambda: events.append("slot"))
    monkeypatch.setattr(
        module,
        "_record_shared_cooldown",
        lambda seconds: events.append(("cooldown", seconds)),
    )
    monkeypatch.setattr(
        module.time, "sleep", lambda seconds: events.append(("sleep", seconds))
    )
    monkeypatch.setattr(
        module.httpx,
        "Client",
        lambda **kw: real_client(
            transport=httpx.MockTransport(
                lambda request: httpx.Response(200, json=next(replies))
            ),
            **kw,
        ),
    )
    transport = module.TushareTransport()

    transport.request("fund_adj", {}, ("ts_code",))

    assert transport._request_attempt_count == 2
    assert transport._request_retry_count == 1
    assert events == ["slot", ("cooldown", 60), ("sleep", 60), "slot"]


def test_transport_does_not_start_retry_after_soft_request_budget(monkeypatch):
    from data_ingestion import tushare_transport as module

    real_client = httpx.Client
    replies = iter([503, 200])
    ticks = iter([100.0, 191.0])
    monkeypatch.setenv("TUSHARE_TOKEN", "fixture")
    monkeypatch.setenv("TUSHARE_API_URL", "https://example.invalid/")
    monkeypatch.setattr(module, "_reserve_request_slot", lambda: None)
    monkeypatch.setattr(module.time, "monotonic", lambda: next(ticks))
    monkeypatch.setattr(module.time, "sleep", lambda _: None)
    monkeypatch.setattr(
        module.httpx,
        "Client",
        lambda **kw: real_client(
            transport=httpx.MockTransport(
                lambda request: httpx.Response(next(replies))
            ),
            **kw,
        ),
    )
    transport = module.TushareTransport()

    with pytest.raises(RuntimeError, match="provider_failed"):
        transport.request("fund_adj", {}, ("ts_code",))

    assert transport._request_attempt_count == 1
    assert transport._request_retry_count == 0
    assert transport._last_error_category == "upstream_unavailable"


def test_stock_adjustment_projects_raw_with_one_explicit_target_factor():
    from data_ingestion.tushare_market_provider import _project_stock_from_raw

    rows = tuple(
        {
            "stock_code": "600475.SH",
            "trade_date": day,
            "open_price": Decimal("10.93"),
            "high_price": Decimal("10.93"),
            "low_price": Decimal("10.93"),
            "close_price": Decimal("10.93"),
            "volume": Decimal("1"),
            "amount": Decimal("1"),
        }
        for day in ("2026-11-20", "2026-11-23")
    )
    factors = {
        date(2026, 11, 20): Decimal("5.3347"),
        date(2026, 11, 23): Decimal("5.3347"),
        date(2026, 11, 26): Decimal("5.384"),
    }
    batch = _project_stock_from_raw(rows, factors, date(2026, 11, 26))
    assert batch.is_complete
    assert [x["close_price"] for x in batch.rows_by_mode["front"]] == [
        Decimal("10.829917"),
        Decimal("10.829917"),
    ]
    assert batch.rows_by_mode["back"][0]["close_price"] == Decimal("58.308271")


def test_stock_adjustment_requires_factor_for_every_raw_day_and_target():
    from data_ingestion.tushare_market_provider import _project_stock_from_raw

    rows = ({"stock_code": "600475.SH", "trade_date": "2026-11-20"},)
    with pytest.raises(ValueError):
        _project_stock_from_raw(rows, {}, date(2026, 11, 26))


def test_stock_projection_factor_scale_changes_hfq_but_not_qfq():
    from data_ingestion.tushare_market_provider import _project_stock_from_raw

    rows = (
        {
            "stock_code": "600475.SH",
            "trade_date": "2026-11-20",
            "open_price": Decimal("10.93"),
            "high_price": Decimal("10.93"),
            "low_price": Decimal("10.93"),
            "close_price": Decimal("10.93"),
            "volume": Decimal("1"),
            "amount": Decimal("1"),
        },
    )
    day, target = date(2026, 11, 20), date(2026, 11, 26)
    first = _project_stock_from_raw(
        rows, {day: Decimal("5.3347"), target: Decimal("5.384")}, target
    )
    scaled = _project_stock_from_raw(
        rows, {day: Decimal("10.6694"), target: Decimal("10.768")}, target
    )
    assert (
        first.rows_by_mode["front"][0]["close_price"]
        == scaled.rows_by_mode["front"][0]["close_price"]
    )
    assert first.rows_by_mode["back"][0]["close_price"] == Decimal("58.308271")
    assert scaled.rows_by_mode["back"][0]["close_price"] == Decimal("116.616542")
    assert first.provenance["factor_hash"] != scaled.provenance["factor_hash"]


def test_stock_history_factors_reads_bounded_window_and_requires_target():
    from data_ingestion.tushare_market_provider import _fetch_stock_history_factors

    class Transport:
        def request(self, api, params, fields):
            assert api == "adj_factor"
            return {
                "fields": list(fields),
                "items": [
                    ["600519.SH", "20260917", "2"],
                    ["600519.SH", "20260918", "2.1"],
                ],
            }

    factors = _fetch_stock_history_factors(Transport(), "600519.SH", START, END)
    assert factors == {START: Decimal("2"), END: Decimal("2.1")}

    class Missing(Transport):
        def request(self, api, params, fields):
            result = super().request(api, params, fields)
            result["items"].pop()
            return result

    with pytest.raises(ValueError):
        _fetch_stock_history_factors(Missing(), "600519.SH", START, END)

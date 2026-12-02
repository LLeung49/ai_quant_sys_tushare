from datetime import date

import pytest

from data_ingestion.market_universe import _akshare_codes, _calendar_window


def test_akshare_lists_stocks_and_etfs_with_exchange_codes():
    stocks = [{"code": "600519", "name": "股票"}, {"code": "000001", "name": "股票"}]
    etfs = [{"代码": "sh510300", "名称": "ETF"}, {"代码": "sz159919", "名称": "ETF"}]
    assert _akshare_codes(stocks, etfs) == {
        "600519.SH": "a_share",
        "000001.SZ": "a_share",
        "510300.SH": "exchange_etf",
        "159919.SZ": "exchange_etf",
    }


@pytest.mark.parametrize(
    "stocks,etfs",
    [
        ([], [{"代码": "sh510300", "名称": "ETF"}]),
        ([{"code": "bad", "name": "x"}], [{"代码": "sh510300", "名称": "ETF"}]),
        ([{"code": "600519", "name": "x"}], [{"代码": "000001.OF", "名称": "场外"}]),
        (
            [{"code": "600519", "name": "x"}, {"code": "600519", "name": "y"}],
            [{"代码": "sh510300", "名称": "ETF"}],
        ),
    ],
)
def test_akshare_invalid_or_empty_lists_fail(stocks, etfs):
    with pytest.raises(ValueError):
        _akshare_codes(stocks, etfs)


def test_calendar_window_covers_target_and_exact_number_of_sessions():
    days = [date(2026, 9, n) for n in (14, 15, 16, 17, 18)]
    assert _calendar_window(days, date(2026, 9, 18), None, count=3) == days[-3:]
    with pytest.raises(ValueError):
        _calendar_window(days, date(2026, 9, 19), None, count=3)
    with pytest.raises(ValueError):
        _calendar_window(days, date(2026, 9, 18), None, count=6)


def test_b_share_is_not_an_a_share():
    with pytest.raises(ValueError):
        _akshare_codes(
            [{"code": "900901", "name": "B股"}], [{"代码": "sh510300", "名称": "ETF"}]
        )


def test_tushare_etf_filters_of_and_preserves_missing_metadata():
    from data_ingestion.market_universe import _tushare_rows

    rows = [
        {
            "ts_code": "510300.SH",
            "csname": "",
            "extname": "",
            "list_date": "",
            "exchange": "SH",
            "list_status": "L",
        },
        {
            "ts_code": "000001.OF",
            "csname": "场外",
            "extname": "",
            "list_date": "",
            "exchange": "SH",
            "list_status": "L",
        },
    ]
    selected, excluded = _tushare_rows(rows, "exchange_etf", "SH", 5000)
    assert excluded == 1
    assert selected["510300.SH"]["name"] == "510300.SH"
    assert selected["510300.SH"]["list_date"] is None


def test_tushare_etf_rejects_saturated_and_bad_date():
    from data_ingestion.market_universe import _tushare_rows

    row = {
        "ts_code": "510300.SH",
        "csname": "ETF",
        "extname": "",
        "list_date": "20261301",
        "exchange": "SH",
        "list_status": "L",
    }
    with pytest.raises(ValueError):
        _tushare_rows([row], "exchange_etf", "SH", 5000)
    row["list_date"] = "20260101"
    with pytest.raises(ValueError):
        _tushare_rows([row], "exchange_etf", "SH", 1)


def test_transport_allows_only_the_four_c02_reference_endpoints(monkeypatch):
    import httpx
    from data_ingestion import tushare_transport as module

    real_client = httpx.Client
    monkeypatch.setenv("TUSHARE_TOKEN", "fixture")
    monkeypatch.setenv("TUSHARE_API_URL", "https://example.invalid/")

    def handler(request):
        return httpx.Response(
            200, json={"code": 0, "data": {"fields": ["ts_code"], "items": []}}
        )

    monkeypatch.setattr(
        module.httpx,
        "Client",
        lambda **kw: real_client(transport=httpx.MockTransport(handler), **kw),
    )
    transport = module.TushareTransport()
    for api in ("stock_basic", "etf_basic", "trade_cal", "suspend_d"):
        assert transport.request(api, {}, ("ts_code",))["items"] == []
    with pytest.raises(ValueError):
        transport.request("unapproved", {}, ())


def test_suspension_requires_full_day_exact_identity():
    from data_ingestion.market_universe import _full_day_suspension

    class Transport:
        def __init__(self, records):
            self.records = records

        def request(self, api, params, fields):
            return {"fields": list(fields), "items": self.records}

    day = date(2026, 9, 18)
    assert _full_day_suspension(
        Transport([["600519.SH", "20260918", "", "S"]]), "600519.SH", day
    )
    assert not _full_day_suspension(
        Transport([["600519.SH", "20260918", "09:30-10:30", "S"]]), "600519.SH", day
    )
    assert not _full_day_suspension(Transport([]), "600519.SH", day)
    assert not _full_day_suspension(
        Transport([["600519.SH", "20260918", "", "R"]]), "600519.SH", day
    )
    with pytest.raises(ValueError):
        _full_day_suspension(
            Transport([["000001.SZ", "20260918", "", "S"]]), "600519.SH", day
        )


def test_range_suspension_requires_complete_unambiguous_full_day_evidence():
    from data_ingestion.market_universe import _full_day_suspensions_in_range

    class Transport:
        def __init__(self, records):
            self.records = records
            self.calls = []

        def request(self, api, params, fields):
            self.calls.append((api, params))
            return {"fields": list(fields), "items": self.records}

    days = (date(2026, 9, 17), date(2026, 9, 18))
    transport = Transport(
        [["600519.SH", "20260917", None, "S"], ["600519.SH", "20260918", "", "S"]]
    )
    assert _full_day_suspensions_in_range(transport, "600519.SH", days) == set(days)

    class EmptyTransport:
        def request(self, *_):
            return {"fields": [], "items": []}

    assert _full_day_suspensions_in_range(EmptyTransport(), "600519.SH", days) == set()
    assert len(transport.calls) == 1
    assert transport.calls[0][1]["start_date"] == "20260917"
    assert transport.calls[0][1]["end_date"] == "20260918"
    assert _full_day_suspensions_in_range(
        Transport(
            [
                ["600519.SH", "20260917", None, "S"],
                ["600519.SH", "20260918", None, "S"],
                ["600519.SH", "20260917", None, "R"],
            ]
        ),
        "600519.SH",
        days,
    ) == {date(2026, 9, 18)}
    assert (
        _full_day_suspensions_in_range(
            Transport(
                [
                    ["600519.SH", "20260917", None, "S"],
                    ["600519.SH", "20260917", None, "R"],
                ]
            ),
            "600519.SH",
            (date(2026, 9, 17),),
        )
        == set()
    )
    assert (
        _full_day_suspensions_in_range(
            Transport([["600519.SH", "20260917", "09:30-10:00", "S"]]),
            "600519.SH",
            days,
        )
        == set()
    )
    with pytest.raises(ValueError):
        _full_day_suspensions_in_range(
            Transport([["000001.SZ", "20260917", None, "S"]]),
            "600519.SH",
            days,
        )
    with pytest.raises(ValueError):
        _full_day_suspensions_in_range(
            Transport([["600519.SH", "20260917", None, "S"]] * 5000),
            "600519.SH",
            days,
        )


def test_etf_whitespace_name_falls_back_to_code():
    from data_ingestion.market_universe import _tushare_rows

    row = {
        "ts_code": "510300.SH",
        "csname": "  ",
        "extname": "",
        "list_date": None,
        "exchange": "SH",
        "list_status": "L",
    }
    selected, _ = _tushare_rows([row], "exchange_etf", "SH", 5000)
    assert selected["510300.SH"]["name"] == "510300.SH"


def test_stock_list_rejects_unlisted_rows_even_if_exchange_is_correct():
    from data_ingestion.market_universe import _tushare_rows

    row = {
        "ts_code": "600519.SH",
        "name": "股票",
        "list_date": "20010827",
        "list_status": "D",
        "delist_date": "20260101",
    }
    with pytest.raises(ValueError):
        _tushare_rows([row], "a_share", "SSE", 6000)


def test_daily_suspension_list_rejects_saturated_or_wrong_date():
    from data_ingestion.market_universe import _suspended_codes

    class Transport:
        def __init__(self, rows):
            self.rows = rows

        def request(self, api, params, fields):
            return {"fields": list(fields), "items": self.rows}

    row = ["600519.SH", "20260918", "", "S"]
    with pytest.raises(ValueError, match="incomplete"):
        _suspended_codes(Transport([row] * 5000), date(2026, 9, 18))
    with pytest.raises(ValueError, match="invalid"):
        _suspended_codes(Transport([row]), date(2026, 9, 19))


def test_calendar_helper_can_select_120_sessions():
    from datetime import timedelta

    days = [date(2025, 1, 1) + timedelta(days=n) for n in range(140)]
    assert _calendar_window(days, days[-1], None, count=120) == days[-120:]


@pytest.mark.parametrize(
    "exchange,code", [("SSE", "600519.SH"), ("SZSE", "000001.SZ"), ("BSE", "830001.BJ")]
)
def test_tushare_stock_partition_identity(exchange, code):
    from data_ingestion.market_universe import _tushare_rows

    row = {
        "ts_code": code,
        "name": "股票",
        "list_date": "20010827",
        "list_status": "L",
        "delist_date": "",
    }
    selected, excluded = _tushare_rows([row], "a_share", exchange, 6000)
    assert set(selected) == {code}
    assert excluded == 0
    with pytest.raises(ValueError):
        _tushare_rows([row, row], "a_share", exchange, 6000)

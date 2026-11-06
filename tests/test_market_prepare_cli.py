from quant_sys.cli import main


def test_bounded_then_local_daily_and_empty_retry(monkeypatch, tmp_path, capsys):
    class Transport:
        def __init__(self, *args, **kwargs):
            self.calls = []

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def request(self, api, params, fields):
            self.calls.append(api)
            if api == "trade_cal":
                items = [["SSE", "20251029", 1, "20251028"], ["SSE", "20251030", 1, "20251029"]]
            elif api == "stock_basic":
                items = [["600000.SH", "合成名称"]]
            elif api == "daily":
                items = [
                    ["600000.SH", day, 10, 11, 9, 10, 100, 100] for day in ("20251029", "20251030")
                ]
            else:
                items = [["600000.SH", day, 1] for day in ("20251029", "20251030")]
            return {"fields": list(fields), "items": items}

    monkeypatch.setattr("quant_sys.market_prepare_cli.TushareTransport", Transport)
    db = str(tmp_path / "market.sqlite")
    common = ["prepare-market", "--asset-type", "a_share", "--date", "2025-10-30", "--sqlite", db]
    assert main(common + ["--code", "600000.SH", "--start", "2025-10-29"]) == 2
    from datetime import date

    from quant_sys.scanner_market_source import TushareMarketHistorySource
    from quant_sys.storage import SQLiteReleaseStore

    store = SQLiteReleaseStore(db)
    TushareMarketHistorySource(None, store, trading_days=()).save_universe(
        "a_share", ("600000.SH",), date(2025, 10, 30)
    )
    store.close()
    assert main(common) == 2
    assert main(common + ["--retry-missing"]) == 0
    assert "nothing_to_retry" in capsys.readouterr().out


def test_daily_local_universe_allows_more_than_ten_without_history_download(
    monkeypatch, tmp_path, capsys
):
    from types import SimpleNamespace

    codes = tuple(f"{number:06d}.SZ" for number in range(1, 12))

    class Transport:
        def __init__(self, *args, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def request(self, api, params, fields):
            if api == "trade_cal":
                items = [["SSE", "20251030", 1, "20251029"]]
            else:
                items = [[params["ts_code"], "合成名称"]]
            return {"fields": list(fields), "items": items}

    class Source:
        def __init__(self, *args, **kwargs):
            pass

        def selected_codes_for_date(self, asset_type, target):
            return codes

    def prepare(request, source):
        assert request.operation == "daily_update"
        assert request.security_codes is None
        assert len(source.security_names) == 11
        return SimpleNamespace(
            target_date=request.target_date,
            status="partial",
            prepared_codes=codes,
            missing_target_codes=(),
            errors=(),
            coverage_complete=False,
            confirmed_suspensions=(),
        )

    monkeypatch.setattr("quant_sys.market_prepare_cli.TushareTransport", Transport)
    monkeypatch.setattr("quant_sys.market_prepare_cli.TushareMarketHistorySource", Source)
    monkeypatch.setattr("quant_sys.market_prepare_cli.prepare_market_history", prepare)
    assert (
        main(
            [
                "prepare-market",
                "--asset-type",
                "a_share",
                "--date",
                "2025-10-30",
                "--sqlite",
                str(tmp_path / "market.sqlite"),
            ]
        )
        == 2
    )
    assert "成功 11" in capsys.readouterr().out


def test_missing_calendar_target_fails_before_market_requests(monkeypatch, tmp_path, capsys):
    class Transport:
        def __init__(self, *args, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def request(self, api, params, fields):
            assert api == "trade_cal"
            return {"fields": list(fields), "items": []}

    monkeypatch.setattr("quant_sys.market_prepare_cli.TushareTransport", Transport)
    assert (
        main(
            [
                "prepare-market",
                "--asset-type",
                "a_share",
                "--date",
                "2025-10-30",
                "--sqlite",
                str(tmp_path / "market.sqlite"),
            ]
        )
        == 1
    )
    assert "失败" in capsys.readouterr().out


def test_refresh_stock_universe_persists_reference_snapshot(monkeypatch, tmp_path, capsys):
    from quant_sys.scanner_market_source import TushareMarketHistorySource
    from quant_sys.storage import SQLiteReleaseStore

    class Transport:
        def __init__(self, *args, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def request(self, api, params, fields):
            assert api == "stock_basic"
            assert params["list_status"] == "L"
            return {
                "fields": list(fields),
                "items": [
                    ["600000.SH", "合成银行", "19991110", None, "主板", "CNY"],
                    ["900001.SH", "合成B股", "19991110", None, "主板", "USD"],
                    ["689001.SH", "合成CDR", "19991110", None, "CDR", "CNY"],
                ]
                if params["exchange"] == "SSE"
                else [],
            }

    monkeypatch.setattr("quant_sys.market_prepare_cli.TushareTransport", Transport)
    db = tmp_path / "universe.sqlite"
    assert main(["refresh-universe", "--sqlite", str(db)]) == 0
    assert "股票名单已保存 1 只" in capsys.readouterr().out
    store = SQLiteReleaseStore(db)
    source = TushareMarketHistorySource(None, store, trading_days=())
    assert source.selected_codes("a_share") == ("600000.SH",)
    store.close()


def test_failed_universe_refresh_preserves_previous_snapshot(monkeypatch, tmp_path):
    from datetime import date

    from quant_sys.scanner_market_source import TushareMarketHistorySource
    from quant_sys.storage import SQLiteReleaseStore

    class EmptyTransport:
        def __init__(self, *args, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def request(self, api, params, fields):
            return {"fields": list(fields), "items": []}

    db = tmp_path / "universe.sqlite"
    store = SQLiteReleaseStore(db)
    source = TushareMarketHistorySource(None, store, trading_days=())
    source.save_universe("a_share", ("600000.SH",), date(2025, 10, 30))
    store.close()
    monkeypatch.setattr("quant_sys.market_prepare_cli.TushareTransport", EmptyTransport)
    assert main(["refresh-universe", "--sqlite", str(db)]) == 1
    store = SQLiteReleaseStore(db)
    source = TushareMarketHistorySource(None, store, trading_days=())
    assert source.selected_codes("a_share") == ("600000.SH",)
    store.close()


def test_refresh_etf_universe_uses_etf_specific_reference(monkeypatch, tmp_path, capsys):
    from quant_sys.scanner_market_source import TushareMarketHistorySource
    from quant_sys.storage import SQLiteReleaseStore

    class Transport:
        def __init__(self, *args, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def request(self, api, params, fields):
            assert api == "etf_basic"
            assert params == {"list_status": "L"}
            return {
                "fields": list(fields),
                "items": [["510300.SH", "合成 ETF", "20120528", "L", "SH"]],
            }

    monkeypatch.setattr("quant_sys.market_prepare_cli.TushareTransport", Transport)
    db = tmp_path / "etf.sqlite"
    assert main(["refresh-universe", "--asset-type", "exchange_etf", "--sqlite", str(db)]) == 0
    assert "ETF 名单已保存 1 只" in capsys.readouterr().out
    store = SQLiteReleaseStore(db)
    source = TushareMarketHistorySource(None, store, trading_days=())
    assert source.selected_codes("exchange_etf") == ("510300.SH",)
    store.close()


def test_segmented_transport_renews_bounded_sessions():
    from quant_sys.market_prepare_cli import _SegmentedTransport

    sessions = []

    class Transport:
        def __init__(self, *args, **kwargs):
            self.count = 0
            self.closed = False
            sessions.append(self)

        def __enter__(self):
            return self

        def __exit__(self, *args):
            self.closed = True

        def request(self, api, params, fields):
            self.count += 1
            return {"fields": list(fields), "items": []}

    with _SegmentedTransport("token", "endpoint", factory=Transport, segment_requests=2) as source:
        for _ in range(5):
            source.request("daily", {}, ("ts_code",))
    assert [session.count for session in sessions] == [2, 2, 1]
    assert all(session.closed for session in sessions)


def test_segmented_transport_enforces_total_request_budget():
    import pytest

    from quant_sys.market_prepare_cli import _SegmentedTransport
    from quant_sys.transport import TransportError

    source = _SegmentedTransport("unused", "unused", factory=object)
    source.total = 20000
    with pytest.raises(TransportError, match="request_budget_exhausted"):
        source.request("daily", {}, ())


def test_large_local_daily_renews_transport_and_publishes_all(monkeypatch, tmp_path, capsys):
    from datetime import date

    from quant_sys.scanner_market_source import TushareMarketHistorySource
    from quant_sys.storage import SQLiteReleaseStore

    codes = tuple(f"{number:06d}.SZ" for number in range(1, 351))
    sessions = []

    class Transport:
        def __init__(self, *args, **kwargs):
            self.count = 0
            sessions.append(self)

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def request(self, api, params, fields):
            self.count += 1
            if api == "trade_cal":
                items = [["SSE", "20251030", 1, "20251029"]]
            elif api == "stock_basic":
                items = [[params["ts_code"], "合成股票"]]
            elif api == "daily":
                items = [[params["ts_code"], "20251030", 10, 11, 9, 10, 100, 100]]
            else:
                items = [[params["ts_code"], "20251030", 1]]
            return {"fields": list(fields), "items": items}

    db = tmp_path / "large.sqlite"
    store = SQLiteReleaseStore(db)
    source = TushareMarketHistorySource(None, store, trading_days=())
    source.save_universe("a_share", codes, date(2025, 10, 30))
    store.close()
    monkeypatch.setattr("quant_sys.market_prepare_cli.TushareTransport", Transport)
    assert (
        main(
            [
                "prepare-market",
                "--asset-type",
                "a_share",
                "--date",
                "2025-10-30",
                "--sqlite",
                str(db),
            ]
        )
        == 2
    )
    assert "成功 350" in capsys.readouterr().out
    assert len(sessions) >= 6
    assert sum(session.count for session in sessions) == 1051
    store = SQLiteReleaseStore(db)
    source = TushareMarketHistorySource(None, store, trading_days=())
    assert source.prepared_codes("a_share") == codes
    store.close()


def test_segmented_transport_counts_provider_retry_attempts():
    from quant_sys.market_prepare_cli import _SegmentedTransport

    class RetryingTransport:
        def __init__(self, *args, **kwargs):
            self.request_count = 0

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def request(self, *args):
            self.request_count += 3
            return {}

    with _SegmentedTransport("unused", "unused", factory=RetryingTransport) as source:
        source.request("daily", {}, ())
        assert source.total == 3


def test_saturated_stock_reference_does_not_replace_saved_universe(monkeypatch, tmp_path):
    from datetime import date

    from quant_sys.scanner_market_source import TushareMarketHistorySource
    from quant_sys.storage import SQLiteReleaseStore

    class Transport:
        def __init__(self, *args, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def request(self, api, params, fields):
            return {
                "fields": list(fields),
                "items": [
                    [f"{index:06d}.SZ", "合成", "19991110", None, "主板", "CNY"]
                    for index in range(6000)
                ],
            }

    db = tmp_path / "saturated.sqlite"
    store = SQLiteReleaseStore(db)
    source = TushareMarketHistorySource(None, store, trading_days=())
    source.save_universe("a_share", ("000001.SZ",), date(2025, 10, 30))
    store.close()
    monkeypatch.setattr("quant_sys.market_prepare_cli.TushareTransport", Transport)
    assert main(["refresh-universe", "--sqlite", str(db)]) == 1
    store = SQLiteReleaseStore(db)
    assert TushareMarketHistorySource(None, store, trading_days=()).selected_codes("a_share") == (
        "000001.SZ",
    )
    store.close()


def test_stock_universe_refresh_queries_all_three_exchanges(monkeypatch, tmp_path):
    from quant_sys.scanner_market_source import TushareMarketHistorySource
    from quant_sys.storage import SQLiteReleaseStore

    calls = []
    samples = {"SSE": "600000.SH", "SZSE": "000001.SZ", "BSE": "430001.BJ"}

    class Transport:
        def __init__(self, *args, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def request(self, api, params, fields):
            exchange = params["exchange"]
            calls.append(exchange)
            code = samples[exchange]
            market = "北交所" if exchange == "BSE" else "主板"
            return {
                "fields": list(fields),
                "items": [[code, "合成", "20200101", None, market, "CNY"]],
            }

    monkeypatch.setattr("quant_sys.market_prepare_cli.TushareTransport", Transport)
    db = tmp_path / "three-exchanges.sqlite"
    assert main(["refresh-universe", "--sqlite", str(db)]) == 0
    assert calls == ["SSE", "SZSE", "BSE"]
    store = SQLiteReleaseStore(db)
    assert TushareMarketHistorySource(None, store, trading_days=()).selected_codes(
        "a_share"
    ) == tuple(sorted(samples.values()))
    store.close()


def test_later_exchange_failure_preserves_previous_universe(monkeypatch, tmp_path):
    from datetime import date

    from quant_sys.scanner_market_source import TushareMarketHistorySource
    from quant_sys.storage import SQLiteReleaseStore
    from quant_sys.transport import TransportError

    class Transport:
        def __init__(self, *args, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def request(self, api, params, fields):
            if params["exchange"] == "BSE":
                raise TransportError("provider_rejected")
            code = "600000.SH" if params["exchange"] == "SSE" else "000001.SZ"
            return {
                "fields": list(fields),
                "items": [[code, "合成", "20200101", None, "主板", "CNY"]],
            }

    db = tmp_path / "failed-exchange.sqlite"
    store = SQLiteReleaseStore(db)
    TushareMarketHistorySource(None, store, trading_days=()).save_universe(
        "a_share", ("600111.SH",), date(2025, 10, 30)
    )
    store.close()
    monkeypatch.setattr("quant_sys.market_prepare_cli.TushareTransport", Transport)
    assert main(["refresh-universe", "--sqlite", str(db)]) == 1
    store = SQLiteReleaseStore(db)
    assert TushareMarketHistorySource(None, store, trading_days=()).selected_codes("a_share") == (
        "600111.SH",
    )
    store.close()

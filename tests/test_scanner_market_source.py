from datetime import date
from decimal import Decimal

import pytest

from quant_sys.scanner_market_data import MarketHistorySourceError
from quant_sys.scanner_market_data import PrepareMarketHistory, prepare_market_history
from quant_sys.scanner_market_source import TushareMarketHistorySource
from quant_sys.storage import SQLiteReleaseStore
from quant_sys.transport import TransportError


def test_real_source_publishes_per_security_and_preserves_history(tmp_path):
    first, second = date(2025, 10, 29), date(2025, 10, 30)

    class Transport:
        def request(self, api, params, fields):
            code = params["ts_code"]
            dates = [
                d
                for d in (first, second)
                if params["start_date"] <= d.strftime("%Y%m%d") <= params["end_date"]
            ]
            if code == "000001.SZ":
                dates = []
            if api == "daily":
                return {
                    "fields": list(fields),
                    "items": [[code, d.strftime("%Y%m%d"), 10, 11, 9, 10, 100, 100] for d in dates],
                }
            return {
                "fields": list(fields),
                "items": [[code, d.strftime("%Y%m%d"), 1 if d == first else 2] for d in dates],
            }

    store = SQLiteReleaseStore(tmp_path / "test.sqlite")
    source = TushareMarketHistorySource(Transport(), store, trading_days=(first, second))
    assert source.fetch_and_save("a_share", "600000.SH", first, first) == "prepared"
    assert source.selected_codes("a_share") == ()
    with pytest.raises(MarketHistorySourceError, match="universe_unavailable"):
        source.missing_codes("a_share", second)
    assert source.fetch_and_save("a_share", "600000.SH", second, second) == "prepared"
    with pytest.raises(MarketHistorySourceError, match="universe_unavailable"):
        source.missing_codes("a_share", second)
    window = source.load_window("a_share", "600000.SH", second, 120)
    assert len(window) == 2
    assert [b.close_price for b in window] == [Decimal("5"), Decimal("10")]
    release = store.current("scanner:a_share:600000.SH")
    assert source.fetch_and_save("a_share", "600000.SH", second, second) == "prepared"
    assert store.current("scanner:a_share:600000.SH") == release
    assert source.fetch_and_save("a_share", "000001.SZ", first, second) == "missing_target"
    assert len(source.load_window("a_share", "600000.SH", second, 120)) == 2


def test_missing_factor_does_not_replace_existing_release(tmp_path):
    target = date(2025, 10, 30)

    class Transport:
        broken = False

        def request(self, api, params, fields):
            if api == "daily":
                items = [["600000.SH", "20251030", 10, 11, 9, 10, 100, 100]]
            else:
                items = [] if self.broken else [["600000.SH", "20251030", 1]]
            return {"fields": list(fields), "items": items}

    store = SQLiteReleaseStore(tmp_path / "test.sqlite")
    transport = Transport()
    source = TushareMarketHistorySource(
        transport, store, trading_days=(target,), security_names={"600000.SH": "示例股票"}
    )
    source.fetch_and_save("a_share", "600000.SH", target, target)
    assert source.security_name("a_share", "600000.SH", date(2099, 1, 1)) == "示例股票"
    assert source.security_name("a_share", "600000.SH", target) is None
    prior = store.current("scanner:a_share:600000.SH")
    transport.broken = True
    with pytest.raises(MarketHistorySourceError):
        source.fetch_and_save("a_share", "600000.SH", target, target)
    assert store.current("scanner:a_share:600000.SH") == prior
    assert source.load_window("a_share", "600000.SH", target, 1)[0].close_price == Decimal("10")


def test_global_provider_failure_does_not_publish_prior_staged_security(tmp_path):
    target = date(2025, 10, 30)

    class Transport:
        def request(self, api, params, fields):
            code = params["ts_code"]
            if code == "600001.SH":
                raise TransportError("provider_rejected")
            items = (
                [[code, "20251030", 10, 11, 9, 10, 100, 100]]
                if api == "daily"
                else [[code, "20251030", 1]]
            )
            return {"fields": list(fields), "items": items}

    store = SQLiteReleaseStore(tmp_path / "test.sqlite")
    source = TushareMarketHistorySource(Transport(), store, trading_days=(target,))
    request = PrepareMarketHistory(
        "a_share", target_date=target, security_codes=("600000.SH", "600001.SH")
    )
    result = prepare_market_history(request, source)
    assert result.status == "failed"
    assert store.current("scanner:a_share:600000.SH") is None


def test_fixture_partial_publication_and_adjustment(tmp_path):
    import json
    from pathlib import Path

    fixture = json.loads((Path(__file__).parent / "fixtures/scanner_market_data.json").read_text())
    first, target = date(2025, 10, 29), date.fromisoformat(fixture["target_date"])

    class Transport:
        def request(self, api, params, fields):
            records = fixture["daily"] if api == "daily" else fixture["factors"]
            items = [
                [row[field] for field in fields]
                for row in records
                if row["ts_code"] == params["ts_code"]
                and params["start_date"] <= row["trade_date"] <= params["end_date"]
            ]
            return {"fields": list(fields), "items": items}

    store = SQLiteReleaseStore(tmp_path / "fixture.sqlite")
    source = TushareMarketHistorySource(Transport(), store, trading_days=(first, target))
    result = prepare_market_history(
        PrepareMarketHistory(
            "a_share", "bounded_history", target, tuple(fixture["securities"]), first
        ),
        source,
    )
    assert result.status == "partial"
    assert result.prepared_codes == ("600000.SH",)
    assert result.missing_target_codes == ("000001.SZ",)
    assert not result.coverage_complete
    bars = source.load_window("a_share", "600000.SH", target, 2)
    assert [bar.close_price for bar in bars] == [Decimal("5"), Decimal("20")]
    assert [bar.amount for bar in bars] == [Decimal("100000"), Decimal("400000")]


def test_incomplete_refresh_never_replaces_existing_history(tmp_path):
    first, target = date(2025, 10, 29), date(2025, 10, 30)

    class Transport:
        incomplete = False

        def request(self, api, params, fields):
            days = ["20251030"] if self.incomplete else ["20251029", "20251030"]
            items = [
                ["600000.SH", day, 10, 11, 9, 10, 100, 100]
                if api == "daily"
                else ["600000.SH", day, 1]
                for day in days
            ]
            return {"fields": list(fields), "items": items}

    transport = Transport()
    store = SQLiteReleaseStore(tmp_path / "refresh.sqlite")
    source = TushareMarketHistorySource(transport, store, trading_days=(first, target))
    assert source.fetch_and_save("a_share", "600000.SH", first, target) == "prepared"
    previous = store.current("scanner:a_share:600000.SH")
    transport.incomplete = True
    with pytest.raises(MarketHistorySourceError):
        source.fetch_and_save("a_share", "600000.SH", first, target)
    assert store.current("scanner:a_share:600000.SH") == previous
    assert len(source.load_window("a_share", "600000.SH", target, 2)) == 2


def test_retry_tracks_unsaved_missing_security_across_source_restart(tmp_path):
    target = date(2025, 10, 30)

    class Transport:
        missing = True
        calls = []

        def request(self, api, params, fields):
            code = params["ts_code"]
            self.calls.append(code)
            if code == "000001.SZ" and self.missing:
                items = []
            elif api == "daily":
                items = [[code, "20251030", 10, 11, 9, 10, 100, 100]]
            else:
                items = [[code, "20251030", 1]]
            return {"fields": list(fields), "items": items}

    path = tmp_path / "missing.sqlite"
    transport = Transport()
    store = SQLiteReleaseStore(path)
    source = TushareMarketHistorySource(transport, store, trading_days=(target,))
    request = PrepareMarketHistory(
        "a_share", target_date=target, security_codes=("600000.SH", "000001.SZ")
    )
    assert prepare_market_history(request, source).missing_target_codes == ("000001.SZ",)
    store.close()
    store = SQLiteReleaseStore(path)
    source = TushareMarketHistorySource(transport, store, trading_days=(target,))
    assert source.missing_codes("a_share", target) == ("000001.SZ",)
    transport.missing = False
    transport.calls.clear()
    result = prepare_market_history(
        PrepareMarketHistory("a_share", "retry_missing", target), source
    )
    assert result.prepared_codes == ("000001.SZ",)
    assert set(transport.calls) == {"000001.SZ"}
    assert source.missing_codes("a_share", target) == ()


def test_global_failure_preserves_recorded_retry_list(tmp_path):
    target = date(2025, 10, 30)

    class Transport:
        fail = False

        def request(self, api, params, fields):
            if self.fail:
                raise TransportError("provider_rejected")
            return {"fields": list(fields), "items": []}

    store = SQLiteReleaseStore(tmp_path / "gaps.sqlite")
    transport = Transport()
    source = TushareMarketHistorySource(transport, store, trading_days=(target,))
    request = PrepareMarketHistory("a_share", target_date=target, security_codes=("000001.SZ",))
    assert prepare_market_history(request, source).missing_target_codes == ("000001.SZ",)
    transport.fail = True
    retry = prepare_market_history(PrepareMarketHistory("a_share", "retry_missing", target), source)
    assert retry.status == "failed"
    assert source.missing_codes("a_share", target) == ("000001.SZ",)


def test_gap_write_failure_rolls_back_publication(tmp_path):
    target = date(2025, 10, 30)

    class Transport:
        def request(self, api, params, fields):
            code = params["ts_code"]
            items = (
                [[code, "20251030", 10, 11, 9, 10, 100, 100]]
                if api == "daily"
                else [[code, "20251030", 1]]
            )
            return {"fields": list(fields), "items": items}

    store = SQLiteReleaseStore(tmp_path / "rollback.sqlite")
    source = TushareMarketHistorySource(Transport(), store, trading_days=(target,))
    store.db.execute(
        "CREATE TRIGGER fail_gap_write BEFORE INSERT ON qs_scanner_gaps "
        "BEGIN SELECT RAISE(ABORT, 'simulated failure'); END"
    )
    result = prepare_market_history(
        PrepareMarketHistory("a_share", target_date=target, security_codes=("600000.SH",)), source
    )
    assert result.status == "failed"
    assert result.prepared_codes == ()
    assert store.current("scanner:a_share:600000.SH") is None


def test_local_universe_is_independent_of_prepared_history(tmp_path):
    target = date(2025, 10, 30)
    store = SQLiteReleaseStore(tmp_path / "universe.sqlite")
    source = TushareMarketHistorySource(None, store, trading_days=(target,))
    source.save_universe("a_share", ("000001.SZ", "600000.SH"), target)
    store.close()
    store = SQLiteReleaseStore(tmp_path / "universe.sqlite")
    source = TushareMarketHistorySource(None, store, trading_days=(target,))
    assert source.selected_codes("a_share", target) == ("000001.SZ", "600000.SH")
    with pytest.raises(MarketHistorySourceError, match="universe_unavailable"):
        source.selected_codes("a_share", date(2025, 10, 29))


def test_empty_expected_trading_days_cannot_prove_coverage(tmp_path):
    target = date(2025, 10, 30)

    class Transport:
        def request(self, api, params, fields):
            items = (
                [["600000.SH", "20251030", 10, 11, 9, 10, 100, 100]]
                if api == "daily"
                else [["600000.SH", "20251030", 1]]
            )
            return {"fields": list(fields), "items": items}

    store = SQLiteReleaseStore(tmp_path / "coverage.sqlite")
    source = TushareMarketHistorySource(
        Transport(), store, trading_days=(target,), expected_days={"600000.SH": ()}
    )
    result = prepare_market_history(
        PrepareMarketHistory("a_share", target_date=target, security_codes=("600000.SH",)), source
    )
    assert result.status == "partial"
    assert not result.coverage_complete


@pytest.mark.parametrize("mode", ["duplicate", "bad_ohlc", "missing_factor", "schema"])
def test_invalid_security_input_does_not_publish(tmp_path, mode):
    target = date(2025, 10, 30)

    class Transport:
        def request(self, api, params, fields):
            if mode == "schema":
                return {"fields": ["unexpected"], "items": []}
            if api == "daily":
                row = [
                    "600000.SH",
                    "20251030",
                    10,
                    11,
                    12 if mode == "bad_ohlc" else 9,
                    10,
                    100,
                    100,
                ]
                items = [row, row] if mode == "duplicate" else [row]
            else:
                items = [] if mode == "missing_factor" else [["600000.SH", "20251030", 1]]
            return {"fields": list(fields), "items": items}

    store = SQLiteReleaseStore(tmp_path / "invalid.sqlite")
    source = TushareMarketHistorySource(Transport(), store, trading_days=(target,))
    result = prepare_market_history(
        PrepareMarketHistory("a_share", target_date=target, security_codes=("600000.SH",)), source
    )
    assert result.status == "failed"
    assert store.current("scanner:a_share:600000.SH") is None
    assert result.errors


def test_historical_factor_revision_reprojects_all_saved_bars(tmp_path):
    first, target = date(2025, 10, 29), date(2025, 10, 30)

    class Transport:
        revised = False

        def request(self, api, params, fields):
            code = params["ts_code"]
            if api == "daily":
                items = [[code, day, 10, 11, 9, 10, 100, 100] for day in ("20251029", "20251030")]
            else:
                items = [[code, "20251029", 1 if self.revised else 2], [code, "20251030", 2]]
            return {"fields": list(fields), "items": items}

    store = SQLiteReleaseStore(tmp_path / "factor_revision.sqlite")
    transport = Transport()
    source = TushareMarketHistorySource(transport, store, trading_days=(first, target))
    assert source.fetch_and_save("a_share", "600000.SH", first, target) == "prepared"
    prior = store.current("scanner:a_share:600000.SH")
    assert [b.close_price for b in source.load_window("a_share", "600000.SH", target, 2)] == [
        Decimal("10"),
        Decimal("10"),
    ]
    transport.revised = True
    assert source.fetch_and_save("a_share", "600000.SH", target, target) == "prepared"
    assert store.current("scanner:a_share:600000.SH") != prior
    assert [b.close_price for b in source.load_window("a_share", "600000.SH", target, 2)] == [
        Decimal("5"),
        Decimal("10"),
    ]


def test_saturated_single_day_is_reported_not_published(tmp_path):
    target = date(2025, 10, 30)

    class Transport:
        def request(self, api, params, fields):
            row = ["600000.SH", "20251030", 10, 11, 9, 10, 100, 100]
            return {"fields": list(fields), "items": [row, row]}

    from quant_sys.adapters.stock import FIELDS

    store = SQLiteReleaseStore(tmp_path / "truncated.sqlite")
    source = TushareMarketHistorySource(Transport(), store, trading_days=(target,))
    with pytest.raises(MarketHistorySourceError, match="truncated_response"):
        source._fetch("daily", "600000.SH", target, target, FIELDS, limit=2)
    assert store.current("scanner:a_share:600000.SH") is None


@pytest.mark.parametrize(
    ("items", "expected"),
    [
        ([["600000.SH", "20251030", "S", None]], "tushare_compatible:suspend_d"),
        ([["600000.SH", "20251030", "S", "09:30-10:00"]], None),
        ([["600000.SH", "20251030", "R", None]], None),
        ([], None),
    ],
)
def test_only_explicit_full_day_suspension_is_evidence(tmp_path, items, expected):
    target = date(2025, 10, 30)

    class Transport:
        def request(self, api, params, fields):
            assert api == "suspend_d"
            return {"fields": list(fields), "items": items}

    store = SQLiteReleaseStore(tmp_path / "suspension.sqlite")
    source = TushareMarketHistorySource(Transport(), store, trading_days=(target,))
    assert source.confirmed_suspension("a_share", "600000.SH", target) == expected
    assert source.confirmed_suspension("exchange_etf", "510300.SH", target) is None


def test_suspension_permission_failure_remains_unknown(tmp_path):
    target = date(2025, 10, 30)

    class Transport:
        def request(self, api, params, fields):
            raise TransportError("provider_rejected")

    store = SQLiteReleaseStore(tmp_path / "permission.sqlite")
    source = TushareMarketHistorySource(Transport(), store, trading_days=(target,))
    assert source.confirmed_suspension("a_share", "600000.SH", target) is None


def test_historical_reprepare_does_not_replace_newer_published_history(tmp_path):
    first, latest = date(2025, 10, 29), date(2025, 10, 30)

    class Transport:
        def request(self, api, params, fields):
            code = params["ts_code"]
            dates = [
                day
                for day in ("20251029", "20251030")
                if params["start_date"] <= day <= params["end_date"]
            ]
            items = (
                [[code, day, 10, 11, 9, 10, 100, 100] for day in dates]
                if api == "daily"
                else [[code, day, 1] for day in dates]
            )
            return {"fields": list(fields), "items": items}

    store = SQLiteReleaseStore(tmp_path / "historical.sqlite")
    source = TushareMarketHistorySource(Transport(), store, trading_days=(first, latest))
    assert source.fetch_and_save("a_share", "600000.SH", first, latest) == "prepared"
    previous = store.current("scanner:a_share:600000.SH")
    historical = prepare_market_history(
        PrepareMarketHistory("a_share", "bounded_history", first, ("600000.SH",), first), source
    )
    assert historical.prepared_codes == ("600000.SH",)
    assert store.current("scanner:a_share:600000.SH") == previous
    assert len(source.load_window("a_share", "600000.SH", latest, 2)) == 2
    assert [bar.trade_date for bar in source.load_window("a_share", "600000.SH", first, 1)] == [
        first
    ]


def test_pre_listing_dates_are_not_treated_as_missing_when_reference_is_known(tmp_path):
    start, listed, target = date(2025, 10, 28), date(2025, 10, 29), date(2025, 10, 30)

    class Transport:
        def request(self, api, params, fields):
            code = params["ts_code"]
            items = (
                [[code, day, 10, 11, 9, 10, 100, 100] for day in ("20251029", "20251030")]
                if api == "daily"
                else [[code, day, 1] for day in ("20251029", "20251030")]
            )
            return {"fields": list(fields), "items": items}

    store = SQLiteReleaseStore(tmp_path / "listing.sqlite")
    source = TushareMarketHistorySource(
        Transport(),
        store,
        trading_days=(start, listed, target),
        expected_days={"600000.SH": (listed, target)},
    )
    result = prepare_market_history(
        PrepareMarketHistory("a_share", "bounded_history", target, ("600000.SH",), start), source
    )
    assert result.status == "success"
    assert result.coverage_complete
    assert [bar.trade_date for bar in source.load_window("a_share", "600000.SH", target, 3)] == [
        listed,
        target,
    ]


def test_raw_revision_is_saved_even_when_qfq_prices_are_unchanged(tmp_path):
    first, target = date(2025, 10, 29), date(2025, 10, 30)
    code = "600000.SH"

    class Transport:
        revised = False

        def request(self, api, params, fields):
            if api == "daily":
                items = [
                    [code, "20251029", 5, 5.5, 4.5, 5, 100, 100]
                    if self.revised
                    else [code, "20251029", 10, 11, 9, 10, 100, 100],
                    [code, "20251030", 20, 22, 18, 20, 200, 400],
                ]
            else:
                items = [
                    [code, "20251029", 2 if self.revised else 1],
                    [code, "20251030", 2],
                ]
            return {"fields": list(fields), "items": items}

    store = SQLiteReleaseStore(tmp_path / "raw_revision.sqlite")
    transport = Transport()
    source = TushareMarketHistorySource(transport, store, trading_days=(first, target))
    request = PrepareMarketHistory("a_share", "bounded_history", target, (code,), first)
    assert prepare_market_history(request, source).prepared_codes == (code,)
    scope = f"scanner:a_share:{code}"
    previous = store.current(scope)
    qfq_before = source.load_window("a_share", code, target, 2)
    transport.revised = True
    assert prepare_market_history(request, source).prepared_codes == (code,)
    current = store.current(scope)
    assert current != previous
    qfq_after = source.load_window("a_share", code, target, 2)
    assert [bar.close_price for bar in qfq_after] == [bar.close_price for bar in qfq_before]
    assert qfq_after[0].projection_version != qfq_before[0].projection_version
    raw = store.load_window((code,), target, 2, "raw", current).rows[code]
    hfq = store.load_window((code,), target, 2, "hfq", current).rows[code]
    assert [bar.close_price for bar in raw] == [Decimal("5"), Decimal("20")]
    assert [bar.close_price for bar in hfq] == [Decimal("5"), Decimal("20")]
    old_raw = store.load_window((code,), target, 2, "raw", previous).rows[code]
    assert old_raw[0].close_price == Decimal("10")
    # A truly unchanged three-track refresh still must be idempotent.
    assert prepare_market_history(request, source).prepared_codes == (code,)
    assert store.current(scope) == current
    store.close()


def test_listing_suspension_and_unknown_share_one_prepare_and_retry_flow(tmp_path):
    """Known listing dates and suspension evidence never certify unknown peers."""
    start, listed, target = date(2025, 10, 28), date(2025, 10, 29), date(2025, 10, 30)
    active, suspended, unknown = "600000.SH", "000001.SZ", "000002.SZ"

    class Transport:
        recovered = False

        def __init__(self):
            self.daily_calls = []

        def request(self, api, params, fields):
            code = params["ts_code"]
            if api == "suspend_d":
                items = [[code, "20251030", "S", None]] if code == suspended else []
            elif api == "daily":
                self.daily_calls.append(code)
                days = ("20251029", "20251030") if code == active else ()
                if self.recovered and code == unknown:
                    days = ("20251030",)
                items = [[code, day, 10, 11, 9, 10, 100, 100] for day in days]
            else:
                assert api == "adj_factor"
                days = ("20251029", "20251030") if code == active else ("20251030",)
                items = [[code, day, 1] for day in days]
            return {"fields": list(fields), "items": items}

    store = SQLiteReleaseStore(tmp_path / "combined_status.sqlite")
    transport = Transport()
    # Only the active security has supplied point-in-time evidence: listed on
    # Oct 29, so Oct 28 is not a missing trading bar. No claim for its peers.
    source = TushareMarketHistorySource(
        transport,
        store,
        trading_days=(start, listed, target),
        expected_days={active: (listed, target)},
    )
    result = prepare_market_history(
        PrepareMarketHistory(
            "a_share", "bounded_history", target, (active, suspended, unknown), start
        ),
        source,
    )
    assert result.status == "partial"
    assert result.prepared_codes == (active,)
    assert result.missing_target_codes == (suspended, unknown)
    assert result.confirmed_suspensions == ((suspended, "tushare_compatible:suspend_d"),)
    assert not result.coverage_complete
    assert [(e.security_code, e.code) for e in result.errors] == [(None, "coverage_unverified")]
    assert [b.trade_date for b in source.load_window("a_share", active, target, 3)] == [
        listed,
        target,
    ]
    for code in (suspended, unknown):
        assert source.load_window("a_share", code, target, 3) == ()
    active_release = store.current(f"scanner:a_share:{active}")
    store.close()

    # Restart the source and database connection: retry scope must be persisted,
    # must not re-fetch active, and must not turn suspension into a scannable bar.
    store = SQLiteReleaseStore(tmp_path / "combined_status.sqlite")
    restarted = TushareMarketHistorySource(transport, store, trading_days=(target,))
    transport.daily_calls.clear()
    transport.recovered = True
    retry = prepare_market_history(
        PrepareMarketHistory("a_share", "retry_missing", target), restarted
    )
    assert transport.daily_calls == [suspended, unknown]
    assert retry.status == "partial"
    assert retry.prepared_codes == (unknown,)
    assert retry.missing_target_codes == (suspended,)
    assert retry.confirmed_suspensions == result.confirmed_suspensions
    assert not retry.coverage_complete
    assert restarted.missing_codes("a_share", target) == (suspended,)
    assert store.current(f"scanner:a_share:{active}") == active_release
    assert restarted.load_window("a_share", suspended, target, 1) == ()
    assert restarted.load_window("a_share", unknown, target, 1)[0].trade_date == target
    store.close()


def test_historical_name_comes_from_the_historical_release(tmp_path):
    first, latest = date(2099, 10, 29), date(2099, 10, 30)

    class Transport:
        def request(self, api, params, fields):
            code, day = params["ts_code"], params["end_date"]
            items = [[code, day, 10, 11, 9, 10, 100, 100]] if api == "daily" else [[code, day, 1]]
            return {"fields": list(fields), "items": items}

    store = SQLiteReleaseStore(tmp_path / "history_names.sqlite")
    source = TushareMarketHistorySource(
        Transport(), store, trading_days=(first, latest), security_names={"600000.SH": "新名称"}
    )
    assert source.fetch_and_save("a_share", "600000.SH", latest, latest) == "prepared"
    source.security_names["600000.SH"] = "历史名称"
    assert source.fetch_and_save("a_share", "600000.SH", first, first) == "prepared"
    assert source.security_name("a_share", "600000.SH", first) == "历史名称"
    assert source.security_name("a_share", "600000.SH", latest) == "新名称"


def test_explicit_etf_requires_etf_reference_before_fund_history(tmp_path):
    target = date(2025, 10, 30)

    class Transport:
        def __init__(self):
            self.calls = []

        def request(self, api, params, fields):
            self.calls.append(api)
            if api == "etf_basic":
                return {"fields": list(fields), "items": []}
            raise AssertionError("fund history must not run for an unverified instrument")

    transport = Transport()
    store = SQLiteReleaseStore(tmp_path / "etf_reference.sqlite")
    source = TushareMarketHistorySource(transport, store, trading_days=(target,))
    result = prepare_market_history(
        PrepareMarketHistory("exchange_etf", target_date=target, security_codes=("160001.SZ",)),
        source,
    )
    assert result.status == "failed"
    assert [(problem.security_code, problem.code) for problem in result.errors] == [
        ("160001.SZ", "universe_unavailable"),
        (None, "coverage_unverified"),
    ]
    assert transport.calls == ["etf_basic"]
    assert store.current("scanner:exchange_etf:160001.SZ") is None


def test_verified_etf_reference_allows_bounded_history(tmp_path):
    target = date(2025, 10, 30)

    class Transport:
        def request(self, api, params, fields):
            code = params["ts_code"]
            if api == "etf_basic":
                items = [[code, "SH", "20120528", "L"]]
            elif api == "fund_daily":
                items = [[code, "20251030", 4, 5, 3, 4, 100, 100]]
            else:
                items = [[code, "20251030", 1]]
            return {"fields": list(fields), "items": items}

    store = SQLiteReleaseStore(tmp_path / "etf_verified.sqlite")
    source = TushareMarketHistorySource(Transport(), store, trading_days=(target,))
    result = prepare_market_history(
        PrepareMarketHistory("exchange_etf", target_date=target, security_codes=("510300.SH",)),
        source,
    )
    assert result.prepared_codes == ("510300.SH",)
    assert result.status == "partial"
    assert source.load_window("exchange_etf", "510300.SH", target, 1)


def test_etf_before_listing_remains_missing_without_downloading_history(tmp_path):
    target = date(2025, 10, 30)

    class Transport:
        def request(self, api, params, fields):
            assert api == "etf_basic"
            return {"fields": list(fields), "items": [["510300.SH", "SH", "20251101", "P"]]}

    store = SQLiteReleaseStore(tmp_path / "etf_prelisting.sqlite")
    source = TushareMarketHistorySource(Transport(), store, trading_days=(target,))
    result = prepare_market_history(
        PrepareMarketHistory("exchange_etf", target_date=target, security_codes=("510300.SH",)),
        source,
    )
    assert result.missing_target_codes == ("510300.SH",)
    assert not result.confirmed_suspensions
    assert not result.coverage_complete

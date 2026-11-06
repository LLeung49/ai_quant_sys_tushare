from datetime import date

import pytest

from quant_sys.scanner_market_data import (
    MarketHistorySourceError,
    PrepareMarketHistory,
    prepare_market_history,
)


def test_partial_result_keeps_success_and_identifies_missing():
    target = date(2025, 10, 30)

    class Source:
        def is_trading_day(self, day):
            return day == target

        def selected_codes(self, asset_type):
            return ("600000.SH", "000001.SZ")

        def fetch_and_save(self, asset_type, code, start, end):
            return "missing_target" if code == "000001.SZ" else "prepared"

        def missing_codes(self, asset_type, day):
            return ("000001.SZ",)

        def coverage_verified(self, asset_type, codes, start, end):
            return True

    result = prepare_market_history(PrepareMarketHistory("a_share", target_date=target), Source())
    assert result.status == "partial"
    assert result.prepared_codes == ("600000.SH",)
    assert result.missing_target_codes == ("000001.SZ",)
    assert not result.coverage_complete


def test_missing_only_empty_has_no_network():
    class Source:
        def is_trading_day(self, day):
            return True

        def missing_codes(self, asset_type, day):
            return ()

    result = prepare_market_history(
        PrepareMarketHistory("a_share", "retry_missing", date(2025, 10, 30)), Source()
    )
    assert result.status == "nothing_to_retry"


def test_global_provider_error_stops_without_exposing_exception():
    class Source:
        def is_trading_day(self, day):
            return True

        def fetch_and_save(self, asset_type, code, start, end):
            raise MarketHistorySourceError("private-sensitive-value", global_failure=True)

    result = prepare_market_history(
        PrepareMarketHistory(
            "a_share", target_date=date(2025, 10, 30), security_codes=("600000.SH",)
        ),
        Source(),
    )
    assert result.status == "failed"
    assert result.errors[0].code == "source_failure"
    assert "private-sensitive-value" not in repr(result)


def test_bounded_history_requires_explicit_codes_before_io():
    with pytest.raises(ValueError, match="invalid_request"):
        prepare_market_history(
            PrepareMarketHistory("a_share", "bounded_history", date(2025, 10, 30)), object()
        )


def test_confirmed_suspension_is_explicit_and_unknown_is_not_inferred():
    target = date(2025, 10, 30)

    class Source:
        def is_trading_day(self, day):
            return True

        def fetch_and_save(self, asset_type, code, start, end):
            return "missing_target"

        def confirmed_suspension(self, asset_type, code, day):
            return "tushare_compatible:suspend_d" if code == "000001.SZ" else None

        def coverage_verified(self, asset_type, codes, start, end):
            return False

    result = prepare_market_history(
        PrepareMarketHistory(
            "a_share", target_date=target, security_codes=("000001.SZ", "600000.SH")
        ),
        Source(),
    )
    assert result.missing_target_codes == ("000001.SZ", "600000.SH")
    assert result.confirmed_suspensions == (("000001.SZ", "tushare_compatible:suspend_d"),)
    assert not result.coverage_complete


@pytest.mark.parametrize(
    "market_request",
    [
        PrepareMarketHistory(
            "a_share", target_date=date(2025, 10, 30), security_codes=("INVALID",)
        ),
        PrepareMarketHistory("a_share", "retry_missing", date(2025, 10, 30), ("600000.SH",)),
        PrepareMarketHistory("a_share", "bounded_history", date(2025, 10, 30), ("600000.SH",)),
        PrepareMarketHistory(
            "a_share", target_date=date(2025, 10, 30), history_start_date=date(2025, 10, 31)
        ),
    ],
)
def test_invalid_requests_are_rejected_before_any_io(market_request):
    with pytest.raises(ValueError, match="invalid_request"):
        prepare_market_history(market_request, object())


def test_daily_default_looks_back_ten_calendar_days():
    target = date(2025, 10, 30)

    class Source:
        def is_trading_day(self, day):
            return True

        def fetch_and_save(self, asset_type, code, start, end):
            assert (start, end) == (date(2025, 10, 20), target)
            return "prepared"

        def coverage_verified(self, asset_type, codes, start, end):
            return True

    result = prepare_market_history(
        PrepareMarketHistory("a_share", target_date=target, security_codes=("600000.SH",)), Source()
    )
    assert result.status == "success"


def test_unknown_source_outcome_is_global_failure_and_aborts_staged_run():
    target = date(2025, 10, 30)

    class Source:
        aborted = False
        committed = False

        def is_trading_day(self, day):
            return True

        def start_run(self):
            pass

        def abort_run(self):
            self.aborted = True

        def commit_run(self):
            self.committed = True

        def fetch_and_save(self, asset_type, code, start, end):
            return "prepared" if code == "000001.SZ" else "unexpected_outcome"

    source = Source()
    result = prepare_market_history(
        PrepareMarketHistory(
            "a_share", target_date=target, security_codes=("000001.SZ", "600000.SH")
        ),
        source,
    )
    assert result.status == "failed"
    assert not result.prepared_codes
    assert result.errors[0].code == "schema_mismatch"
    assert source.aborted and not source.committed


def test_empty_local_universe_reports_unavailable_without_fetch():
    class Source:
        def is_trading_day(self, day):
            return True

        def selected_codes(self, asset_type):
            return ()

        def fetch_and_save(self, *args):
            pytest.fail("empty universe must not fetch")

    result = prepare_market_history(
        PrepareMarketHistory("a_share", target_date=date(2025, 10, 30)), Source()
    )
    assert result.status == "failed"
    assert result.errors[0].code == "universe_unavailable"


def test_non_trading_day_fails_before_universe_or_fetch():
    class Source:
        def is_trading_day(self, day):
            return False

        def selected_codes(self, asset_type):
            pytest.fail("non-trading day must not select securities")

    result = prepare_market_history(
        PrepareMarketHistory("a_share", target_date=date(2025, 11, 1)), Source()
    )
    assert result.status == "failed"
    assert result.errors[0].code == "non_trading_day"

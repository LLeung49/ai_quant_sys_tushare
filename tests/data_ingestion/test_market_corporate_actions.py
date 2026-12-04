from datetime import date

import pytest

from data_ingestion.market_corporate_actions import _action_signal


def test_effective_event_triggers_full_refresh_with_exchange_code():
    event = {"ts_code": "510300.SH", "ex_date": "20260119", "div_proc": "实施"}
    result = _action_signal("510300.SH", date(2026, 9, 18), [event], limit=2000)
    assert result == ("refresh", (date(2026, 1, 19),))


def test_empty_or_future_events_are_not_evidence_of_unchanged_history():
    event = {"ts_code": "600519.SH", "ex_date": "20270101", "div_proc": "实施"}
    assert _action_signal("600519.SH", date(2026, 9, 18), [], limit=2000) == (
        "unknown",
        (),
    )
    assert _action_signal("600519.SH", date(2026, 9, 18), [event], limit=2000) == (
        "unknown",
        (),
    )


def test_duplicate_dates_collapse_but_never_infer_cancellation():
    event = {"ts_code": "600519.SH", "ex_date": "20260626", "div_proc": "实施"}
    assert _action_signal(
        "600519.SH", date(2026, 9, 18), [event, event], limit=2000
    ) == ("refresh", (date(2026, 6, 26),))


@pytest.mark.parametrize(
    "event",
    [
        {"ts_code": "510300.OF", "ex_date": "20260119", "div_proc": "实施"},
        {"ts_code": "510300.SH", "ex_date": "20260230", "div_proc": "实施"},
        {"ts_code": "510300.SH", "ex_date": None, "div_proc": "实施"},
    ],
)
def test_invalid_or_missing_events_do_not_establish_safety(event):
    with pytest.raises(ValueError):
        _action_signal("510300.SH", date(2026, 9, 18), [event], limit=2000)


def test_saturated_response_is_not_assumed_complete():
    event = {"ts_code": "510300.SH", "ex_date": "20260119", "div_proc": "实施"}
    with pytest.raises(ValueError):
        _action_signal("510300.SH", date(2026, 9, 18), [event], limit=1)


def test_proposals_without_ex_date_are_not_errors_or_effective_events():
    rows = [
        {"ts_code": "600519.SH", "ex_date": None, "div_proc": "预案"},
        {"ts_code": "600519.SH", "ex_date": "", "div_proc": "股东大会通过"},
    ]
    assert _action_signal("600519.SH", date(2026, 9, 18), rows, limit=2000) == (
        "unknown",
        (),
    )


def test_unknown_progress_is_not_mistaken_for_an_implemented_event():
    rows = [{"ts_code": "600519.SH", "ex_date": "20260626", "div_proc": "不明"}]
    with pytest.raises(ValueError):
        _action_signal("600519.SH", date(2026, 9, 18), rows, limit=2000)


def test_known_old_events_do_not_force_daily_refresh():
    row = {"ts_code": "600519.SH", "ex_date": "20260626", "div_proc": "实施"}
    assert _action_signal(
        "600519.SH",
        date(2026, 9, 18),
        [row],
        limit=2000,
        since_date=date(2026, 9, 17),
    ) == ("unknown", ())


def test_event_after_last_success_including_target_requires_refresh():
    row = {"ts_code": "600519.SH", "ex_date": "20260918", "div_proc": "实施"}
    assert _action_signal(
        "600519.SH",
        date(2026, 9, 18),
        [row],
        limit=2000,
        since_date=date(2026, 9, 17),
    ) == ("refresh", (date(2026, 9, 18),))


def test_daily_signal_checks_events_and_factors_and_preserves_etf_code():
    from data_ingestion.market_corporate_actions import _daily_action_check

    class Fake:
        calls = []

        def request(self, api, params, fields):
            self.calls.append((api, params))
            if api == "fund_div":
                items = []
            else:
                items = [
                    ["510300.SH", "20260917", "1.25"],
                    ["510300.SH", "20260918", "1.25"],
                ]
            return {"fields": list(fields), "items": items}

    source = Fake()
    evidence = {}
    result = _daily_action_check(
        source,
        "510300.SH",
        "exchange_etf",
        date(2026, 9, 17),
        date(2026, 9, 18),
        factor_evidence=evidence,
    )
    assert result == ("unchanged", ())
    assert str(evidence[date(2026, 9, 17)]) == "1.25"
    assert str(evidence[date(2026, 9, 18)]) == "1.25"
    assert all(params["ts_code"] == "510300.SH" for _, params in source.calls)


def test_factor_change_triggers_reprojection():
    from data_ingestion.market_corporate_actions import _daily_action_check

    class Fake:
        def request(self, api, params, fields):
            items = (
                []
                if api == "dividend"
                else [["600519.SH", "20260917", "1"], ["600519.SH", "20260918", "2"]]
            )
            return {"fields": list(fields), "items": items}

    assert _daily_action_check(
        Fake(), "600519.SH", "a_share", date(2026, 9, 17), date(2026, 9, 18)
    ) == ("refresh", ())


def test_missing_or_invalid_factor_is_not_no_change():
    from data_ingestion.market_corporate_actions import _daily_action_check

    class Fake:
        def request(self, api, params, fields):
            return {"fields": list(fields), "items": []}

    with pytest.raises(ValueError):
        _daily_action_check(
            Fake(), "600519.SH", "a_share", date(2026, 9, 17), date(2026, 9, 18)
        )


def test_missing_event_in_partial_response_does_not_claim_cancellation():
    assert _action_signal(
        "600519.SH", date(2026, 9, 18), [], limit=2000, since_date=date(2026, 9, 17)
    ) == ("unknown", ())


def test_late_historical_event_is_left_for_reconciliation():
    row = {"ts_code": "600519.SH", "ex_date": "20260916", "div_proc": "实施"}
    assert _action_signal(
        "600519.SH", date(2026, 9, 18), [row], limit=2000, since_date=date(2026, 9, 17)
    ) == ("unknown", ())


def test_batch_stock_signals_use_five_date_requests_and_fall_back_per_code():
    from data_ingestion.market_corporate_actions import _batch_stock_action_signals

    previous, middle, target = (date(2026, 11, n) for n in (17, 18, 19))
    codes = ("000001.SZ", "000002.SZ", "000003.SZ")

    class Fake:
        def __init__(self):
            self.calls = []

        def request(self, api, params, fields):
            self.calls.append((api, dict(params)))
            day = params.get("trade_date") or params.get("ex_date")
            if api == "dividend":
                rows = [[codes[0], day, "实施"]] if day == "20261118" else []
            else:
                rows = [
                    [codes[0], day, "1"],
                    [codes[1], day, "2" if day == "20261119" else "1"],
                ]
                if day != "20261117":
                    rows.append([codes[2], day, "1"])
            return {"fields": list(fields), "items": rows}

    source = Fake()
    signals = _batch_stock_action_signals(source, codes, (previous, middle), target)
    assert len(source.calls) == 5
    assert signals[(codes[0], previous)] == ("refresh", (middle,))
    assert signals[(codes[0], middle)] == ("unchanged", ())
    assert signals[(codes[1], previous)] == ("refresh", ())
    assert signals[(codes[2], middle)] == ("unchanged", ())
    assert (codes[2], previous) not in signals


def test_batch_stock_signals_reject_duplicate_factor_or_partial_event_page():
    from data_ingestion.market_corporate_actions import _batch_stock_action_signals

    previous, target = date(2026, 11, 18), date(2026, 11, 19)
    code = "000001.SZ"

    class Fake:
        def __init__(self, bad):
            self.bad = bad

        def request(self, api, params, fields):
            day = params.get("trade_date") or params.get("ex_date")
            if api == "dividend":
                if self.bad == "source_error":
                    raise RuntimeError("synthetic_provider_error")
                rows = [[code, day, "实施"]] * (2000 if self.bad == "full" else 0)
            else:
                rows = [[code, day, "1"]] * (2 if self.bad == "duplicate" else 1)
                if self.bad == "wrong_date":
                    rows[0][1] = "20261101"
                if self.bad == "bad_factor":
                    rows[0][2] = "NaN"
            return {"fields": list(fields), "items": rows}

    for bad in ("full", "duplicate", "wrong_date", "bad_factor", "source_error"):
        assert (
            _batch_stock_action_signals(Fake(bad), (code,), (previous,), target) == {}
        )


def test_batch_etf_signals_use_paged_factors_and_date_events():
    from data_ingestion.market_corporate_actions import _batch_etf_action_signals

    previous, target = date(2026, 11, 18), date(2026, 11, 19)
    codes = ("510300.SH", "159919.SZ", "512000.SH")
    factors = {
        previous: {
            codes[0]: {"adj_factor": "1"},
            codes[1]: {"adj_factor": "1"},
        },
        target: {
            codes[0]: {"adj_factor": "1"},
            codes[1]: {"adj_factor": "2"},
            codes[2]: {"adj_factor": "1"},
        },
    }

    class Fake:
        def request(self, api, params, fields):
            assert api == "fund_div" and params == {"ex_date": "20261119"}
            return {"fields": list(fields), "items": [[codes[0], "20261119", "实施"]]}

    result = _batch_etf_action_signals(Fake(), codes, (previous,), target, factors)
    assert result[(codes[0], previous)] == ("refresh", (target,))
    assert result[(codes[1], previous)] == ("refresh", ())
    assert (codes[2], previous) not in result


def test_expired_batch_action_budget_makes_no_source_requests():
    from data_ingestion.market_corporate_actions import (
        _batch_etf_action_signals,
        _batch_stock_action_signals,
    )

    class NoRequest:
        def request(self, *args):
            raise AssertionError("budget_should_stop_before_request")

    previous, target = date(2026, 11, 18), date(2026, 11, 19)
    assert (
        _batch_stock_action_signals(
            NoRequest(), ("600519.SH",), (previous,), target, deadline=0
        )
        == {}
    )
    assert (
        _batch_etf_action_signals(
            NoRequest(),
            ("510300.SH",),
            (previous,),
            target,
            {previous: {}, target: {}},
            deadline=0,
        )
        == {}
    )


@pytest.mark.parametrize(
    "code,asset", [("920067.BJ", "a_share"), ("158900.SZ", "exchange_etf")]
)
@pytest.mark.parametrize("complete_factors", [False, True])
def test_successful_empty_event_schema_still_requires_factor_evidence(
    code, asset, complete_factors
):
    from data_ingestion.market_corporate_actions import _daily_action_check

    class Transport:
        def request(self, api, params, fields):
            if api in ("dividend", "fund_div"):
                return {"fields": [], "items": []}
            return {
                "fields": ["ts_code", "trade_date", "adj_factor"],
                "items": [
                    *(
                        [[code, "20261125", 1], [code, "20261126", 1]]
                        if complete_factors
                        else []
                    )
                ],
            }

    if complete_factors:
        assert _daily_action_check(
            Transport(), code, asset, date(2026, 11, 25), date(2026, 11, 26)
        ) == ("unchanged", ())
    else:
        with pytest.raises(ValueError, match="factor_response_incomplete"):
            _daily_action_check(
                Transport(), code, asset, date(2026, 11, 25), date(2026, 11, 26)
            )

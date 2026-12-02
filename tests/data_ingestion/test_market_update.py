from datetime import date, datetime, timedelta, timezone

import pytest

from data_ingestion.market_update import _missing_dates, _coverage_window
from data_ingestion.market_update import (
    _observe_and_reconcile_suspensions as real_suspension_observer,
)


@pytest.fixture(autouse=True)
def offline_suspension_store(monkeypatch):
    """Existing orchestration fixtures represent no previously saved evidence."""
    from data_ingestion import market_suspension_store, market_universe, market_update

    monkeypatch.setattr(
        market_suspension_store,
        "read_confirmed_suspension_dates",
        lambda codes, start, end: {code: frozenset() for code in codes},
    )

    def legacy_evidence(transport, code, days):
        if len(days) == 1:
            return (
                frozenset(days)
                if market_universe._full_day_suspension(transport, code, days[0])
                else frozenset()
            )
        return frozenset(
            market_universe._full_day_suspensions_in_range(transport, code, days)
        )

    monkeypatch.setattr(
        market_update, "_observe_and_reconcile_suspensions", legacy_evidence
    )


def test_detects_internal_and_cross_projection_gaps():
    days = [date(2026, 9, n) for n in (16, 17, 18)]
    present = {"raw": {days[0], days[2]}, "qfq": set(days), "bfq": {days[0], days[1]}}
    assert _missing_dates(days, present) == (days[1], days[2])


def test_batch_window_includes_recent_inventory_overlap_for_catchup():
    from data_ingestion import market_update

    days = [date(2026, 10, 1) + timedelta(days=i) for i in range(40)]
    prior = days[-5]
    inventory = (
        ("600519.SH", {mode: {days[0], prior} for mode in ("raw", "qfq", "bfq")}),
    )
    assert market_update._daily_prefetch_sessions(days, inventory) == tuple(days[-5:])


def test_batch_window_does_not_expand_to_old_or_inconsistent_inventory():
    from data_ingestion import market_update

    days = [date(2026, 10, 1) + timedelta(days=i) for i in range(40)]
    old = {mode: {days[0]} for mode in ("raw", "qfq", "bfq")}
    unequal = {"raw": {days[-6]}, "qfq": {days[-5]}, "bfq": {days[-6]}}
    assert market_update._daily_prefetch_sessions(
        days, (("600519.SH", old), ("000001.SZ", unequal))
    ) == tuple(days[-3:])


def test_batch_window_prioritizes_common_tail_over_isolated_old_inventory():
    from data_ingestion import market_update

    days = [date(2026, 10, 1) + timedelta(days=i) for i in range(40)]
    common = {mode: {days[0], days[-5]} for mode in ("raw", "qfq", "bfq")}
    isolated = {mode: {days[0], days[-12]} for mode in ("raw", "qfq", "bfq")}
    inventory = (("000001.SZ", common), ("000002.SZ", common), ("600519.SH", isolated))
    assert market_update._daily_prefetch_sessions(days, inventory) == tuple(days[-5:])


def test_confirmed_suspension_requires_successful_persistence(monkeypatch):
    from data_ingestion import (
        market_update as service,
        market_suspension_store as store,
    )

    target = date(2026, 9, 18)
    recorded = []

    def save(facts, *, target_date):
        recorded.append((facts, target_date))
        return store.SuspensionWriteResult(
            (), (target,), (), 0, 0, 0, "suspension_store_failed"
        )

    monkeypatch.setattr(store, "persist_confirmed_suspensions", save)
    audit = {"suspension_observed_at": {target.isoformat(): datetime.now(timezone.utc)}}
    assert (
        service._persist_suspension_days("600519.SH", (target,), target, audit) is False
    )
    assert recorded[0][0][0].trade_date == target


def test_persistence_uses_source_observation_time_not_later_save_time(monkeypatch):
    from data_ingestion import (
        market_suspension_store as store,
        market_update as service,
    )

    target = date(2026, 9, 18)
    observed = datetime(2026, 9, 18, 8, tzinfo=timezone.utc)
    captured = []

    def save(facts, *, target_date):
        captured.extend(facts)
        return store.SuspensionWriteResult((target,), (), (), 1, 0, 0, None)

    monkeypatch.setattr(store, "persist_confirmed_suspensions", save)
    audit = {"suspension_observed_at": {target.isoformat(): observed}}
    assert service._persist_suspension_days("600519.SH", (target,), target, audit)
    assert captured[0].observed_at == observed


def test_persistence_rejects_missing_observation_time(monkeypatch):
    from data_ingestion import (
        market_suspension_store as store,
        market_update as service,
    )

    target = date(2026, 9, 18)
    monkeypatch.setattr(
        store,
        "persist_confirmed_suspensions",
        lambda *args, **kwargs: pytest.fail("missing source time must not be saved"),
    )
    audit = {}
    assert not service._persist_suspension_days("600519.SH", (target,), target, audit)
    assert (
        audit["suspension_persistence_reason"] == "suspension_observation_time_missing"
    )


def test_suspension_persistence_preserves_precise_baseline_failure(monkeypatch):
    from data_ingestion import (
        market_update as service,
        market_suspension_store as store,
    )

    target = date(2026, 9, 18)
    monkeypatch.setattr(
        store,
        "persist_confirmed_suspensions",
        lambda *args, **kwargs: store.SuspensionWriteResult(
            (), (target,), (), 0, 0, 0, "history_start_mismatch"
        ),
    )
    audit = {"suspension_observed_at": {target.isoformat(): datetime.now(timezone.utc)}}
    assert not service._persist_suspension_days("600519.SH", (target,), target, audit)
    assert audit["suspension_persistence_reason"] == "history_start_mismatch"


def test_suspended_security_is_pending_if_fact_cannot_be_saved(monkeypatch):
    from data_ingestion import market_update as service, market_universe

    previous, target = date(2026, 9, 17), date(2026, 9, 18)
    code = "600519.SH"
    monkeypatch.setattr(
        market_universe,
        "_tushare_universe",
        lambda *_: ({code: {"asset_type": "a_share"}}, 0),
    )
    monkeypatch.setattr(service, "_sessions", lambda *_: [previous, target])
    monkeypatch.setattr(
        service,
        "_stored_dates",
        lambda _: {mode: {previous} for mode in ("raw", "qfq", "bfq")},
    )
    monkeypatch.setattr(
        service,
        "_collect_one",
        lambda *args, **kwargs: ("suspended", "confirmed_full_day_suspension"),
    )
    monkeypatch.setattr(service, "_persist_suspension_days", lambda *_: False)
    result = service._update_market_history(
        service.MarketUpdateRequest(target, previous, (code,), False), "tushare"
    )
    assert result.securities[0].status == "pending"
    assert result.securities[0].reason == "suspension_store_failed"


def test_mixed_suspension_save_results_are_attributed_per_security(monkeypatch):
    from data_ingestion import market_suspension_store as store, market_universe
    from data_ingestion import market_update as service

    previous, target = date(2026, 9, 17), date(2026, 9, 18)
    success, failure = "000001.SZ", "600519.SH"
    codes = (success, failure)
    monkeypatch.setattr(
        market_universe,
        "_tushare_universe",
        lambda *_: ({code: {"asset_type": "a_share"} for code in codes}, 0),
    )
    monkeypatch.setattr(service, "_sessions", lambda *_: [previous, target])
    monkeypatch.setattr(
        service,
        "_stored_dates",
        lambda _: {mode: {previous} for mode in ("raw", "qfq", "bfq")},
    )

    def collect(*args, **kwargs):
        kwargs["audit"]["suspension_observed_at"] = {
            target.isoformat(): datetime.now(timezone.utc).isoformat()
        }
        return "suspended", "confirmed_full_day_suspension"

    def save(facts, *, target_date):
        if facts[0].stock_code == failure:
            return store.SuspensionWriteResult(
                (), (target,), (), 0, 0, 0, "suspension_store_failed"
            )
        return store.SuspensionWriteResult((target,), (), (), 1, 0, 0, None)

    monkeypatch.setattr(service, "_collect_one", collect)
    monkeypatch.setattr(store, "persist_confirmed_suspensions", save)
    result = service._update_market_history(
        service.MarketUpdateRequest(target, previous, codes, False), "tushare"
    )
    by_code = {item.security_code: item for item in result.securities}
    assert by_code[success].status == "suspended"
    assert by_code[failure].status == "pending"
    assert by_code[failure].reason == "suspension_store_failed"


def test_etf_suspended_result_never_creates_stock_suspension_fact(monkeypatch):
    from data_ingestion import market_update as service, market_universe

    previous, target = date(2026, 9, 17), date(2026, 9, 18)
    code = "510300.SH"
    monkeypatch.setattr(
        market_universe,
        "_tushare_universe",
        lambda *_: ({code: {"asset_type": "exchange_etf"}}, 0),
    )
    monkeypatch.setattr(service, "_sessions", lambda *_: [previous, target])
    monkeypatch.setattr(
        service,
        "_stored_dates",
        lambda _: {mode: {previous} for mode in ("raw", "qfq", "bfq")},
    )
    monkeypatch.setattr(
        service,
        "_collect_one",
        lambda *args, **kwargs: ("suspended", "confirmed_full_day_suspension"),
    )
    monkeypatch.setattr(
        service,
        "_persist_suspension_days",
        lambda *_: pytest.fail("ETF evidence not verified"),
    )
    result = service._update_market_history(
        service.MarketUpdateRequest(target, previous, (code,), False), "tushare"
    )
    assert result.securities[0].status == "pending"


def test_daily_write_fact_is_retained_when_suspension_save_fails(monkeypatch, tmp_path):
    import json
    from pathlib import Path
    from data_ingestion import (
        market_update as service,
        market_universe,
        price_projection_store,
        market_corporate_actions,
    )

    days = [date(2026, 9, day) for day in (16, 17, 18)]
    code = "600519.SH"
    monkeypatch.setattr(
        market_universe,
        "_tushare_universe",
        lambda *_: ({code: {"asset_type": "a_share", "list_date": days[0]}}, 0),
    )
    monkeypatch.setattr(service, "_sessions", lambda *_: days)
    monkeypatch.setattr(
        service,
        "_stored_dates",
        lambda _: {mode: {days[0]} for mode in ("raw", "qfq", "bfq")},
    )
    monkeypatch.setattr(price_projection_store, "_read_incremental_state", lambda _: [])
    monkeypatch.setattr(
        market_corporate_actions, "_daily_action_check", lambda *_: ("unchanged", ())
    )
    monkeypatch.setattr(service, "_persist_suspension_days", lambda *_: False)

    def collect(*args, **kwargs):
        kwargs["audit"]["confirmed_suspension_dates"] = [days[1].isoformat()]
        return "updated", None

    monkeypatch.setattr(service, "_collect_one", collect)
    result = service._update_market_history(
        service.MarketUpdateRequest(days[-1], days[0], (code,), False),
        "tushare",
        report_dir=tmp_path,
    )
    assert result.securities[0].status == "pending"
    assert result.securities[0].reason == "suspension_store_failed"
    report = json.loads(Path(result.report_path).read_text())
    assert report["securities"][0]["audit"]["daily_update_status"] == "updated"


def test_persisted_target_suspension_is_reused_without_source_query(monkeypatch):
    from data_ingestion import (
        market_update as service,
        market_universe,
        market_suspension_store as store,
    )

    previous, target = date(2026, 9, 17), date(2026, 9, 18)
    code = "600519.SH"
    monkeypatch.setattr(
        market_universe,
        "_tushare_universe",
        lambda *_: ({code: {"asset_type": "a_share"}}, 0),
    )
    monkeypatch.setattr(service, "_sessions", lambda *_: [previous, target])
    monkeypatch.setattr(
        service,
        "_stored_dates",
        lambda _: {mode: {previous} for mode in ("raw", "qfq", "bfq")},
    )
    monkeypatch.setattr(
        store,
        "read_confirmed_suspension_dates",
        lambda codes, start, end: {code: frozenset({target})},
    )
    monkeypatch.setattr(
        service, "_collect_one", lambda *args, **kwargs: pytest.fail("must not fetch")
    )
    monkeypatch.setattr(
        service, "_persist_suspension_days", lambda *_: pytest.fail("already stored")
    )
    result = service._update_market_history(
        service.MarketUpdateRequest(target, previous, (code,), False), "tushare"
    )
    assert result.securities[0].status == "suspended"


def test_required_suspension_read_failure_prevents_collection(monkeypatch):
    from data_ingestion import market_suspension_store as store, market_universe
    from data_ingestion import market_update as service

    previous, target = date(2026, 9, 17), date(2026, 9, 18)
    code = "600519.SH"
    monkeypatch.setattr(
        market_universe,
        "_tushare_universe",
        lambda *_: ({code: {"asset_type": "a_share"}}, 0),
    )
    monkeypatch.setattr(service, "_sessions", lambda *_: [previous, target])
    monkeypatch.setattr(
        service,
        "_stored_dates",
        lambda _: {mode: {previous} for mode in ("raw", "qfq", "bfq")},
    )

    def fail(*args):
        raise RuntimeError("suspension_store_failed")

    monkeypatch.setattr(store, "read_confirmed_suspension_dates", fail)
    monkeypatch.setattr(
        service, "_collect_one", lambda *args, **kwargs: pytest.fail("must not collect")
    )
    result = service._update_market_history(
        service.MarketUpdateRequest(target, previous, (code,), False), "tushare"
    )
    assert result.securities[0].status == "pending"
    assert result.securities[0].reason == "suspension_store_failed"


def test_dry_run_does_not_read_write_or_request_suspension_evidence(monkeypatch):
    from data_ingestion import market_suspension_store as store, market_universe
    from data_ingestion import market_update as service

    previous, target = date(2026, 9, 17), date(2026, 9, 18)
    code = "600519.SH"
    monkeypatch.setattr(
        market_universe,
        "_tushare_universe",
        lambda *_: ({code: {"asset_type": "a_share"}}, 0),
    )
    monkeypatch.setattr(service, "_sessions", lambda *_: [previous, target])
    monkeypatch.setattr(
        service,
        "_stored_dates",
        lambda _: {mode: {previous} for mode in ("raw", "qfq", "bfq")},
    )

    def fail(*args, **kwargs):
        pytest.fail("dry run must not read, write or request suspension evidence")

    monkeypatch.setattr(store, "read_confirmed_suspension_dates", fail)
    monkeypatch.setattr(store, "persist_confirmed_suspensions", fail)
    monkeypatch.setattr(service, "_observe_and_reconcile_suspensions", fail)
    monkeypatch.setattr(market_universe, "_suspended_codes", fail)
    result = service._update_market_history(
        service.MarketUpdateRequest(target, previous, (code,), True), "tushare"
    )
    assert result.securities[0].status == "pending"


def test_suspension_recovery_does_not_depend_on_previous_report(monkeypatch, tmp_path):
    from data_ingestion import (
        market_update as service,
        market_universe,
        market_suspension_store as store,
    )

    previous, target = date(2026, 9, 17), date(2026, 9, 18)
    code = "600519.SH"
    old_report = tmp_path / "market_update_old.json"
    old_report.write_text("{}")
    old_report.unlink()
    monkeypatch.setattr(
        market_universe,
        "_tushare_universe",
        lambda *_: ({code: {"asset_type": "a_share"}}, 0),
    )
    monkeypatch.setattr(service, "_sessions", lambda *_: [previous, target])
    monkeypatch.setattr(
        service,
        "_stored_dates",
        lambda _: {mode: {previous} for mode in ("raw", "qfq", "bfq")},
    )
    monkeypatch.setattr(
        store,
        "read_confirmed_suspension_dates",
        lambda codes, start, end: {code: frozenset({target})},
    )
    monkeypatch.setattr(
        service, "_collect_one", lambda *args, **kwargs: pytest.fail("must not fetch")
    )
    result = service._update_market_history(
        service.MarketUpdateRequest(target, previous, (code,), False),
        "tushare",
        report_dir=tmp_path,
    )
    assert result.securities[0].status == "suspended"


def test_persisted_historical_suspension_is_not_a_missing_price_day(monkeypatch):
    from data_ingestion import (
        market_update as service,
        market_universe,
        market_suspension_store as store,
    )

    previous, halted, target = (date(2026, 9, day) for day in (16, 17, 18))
    code = "600519.SH"
    monkeypatch.setattr(
        market_universe,
        "_tushare_universe",
        lambda *_: ({code: {"asset_type": "a_share"}}, 0),
    )
    monkeypatch.setattr(service, "_sessions", lambda *_: [previous, halted, target])
    monkeypatch.setattr(
        service,
        "_stored_dates",
        lambda _: {mode: {previous} for mode in ("raw", "qfq", "bfq")},
    )
    monkeypatch.setattr(
        store,
        "read_confirmed_suspension_dates",
        lambda codes, start, end: {code: frozenset({halted})},
    )
    captured = []

    def collect(*args, **kwargs):
        captured.append(kwargs["expected_days"])
        return "updated", None

    monkeypatch.setattr(service, "_collect_one", collect)
    result = service._update_market_history(
        service.MarketUpdateRequest(target, previous, (code,), False), "tushare"
    )
    assert result.securities[0].status == "updated"
    assert halted not in captured[0]
    assert target in captured[0]


def test_persisted_history_is_read_when_target_price_already_exists(monkeypatch):
    from data_ingestion import (
        market_update as service,
        market_universe,
        market_suspension_store as store,
    )

    days = [date(2026, 9, day) for day in (16, 17, 18)]
    code = "600519.SH"
    monkeypatch.setattr(
        market_universe,
        "_tushare_universe",
        lambda *_: ({code: {"asset_type": "a_share"}}, 0),
    )
    monkeypatch.setattr(service, "_sessions", lambda *_: days)
    monkeypatch.setattr(
        service,
        "_stored_dates",
        lambda _: {mode: {days[0], days[2]} for mode in ("raw", "qfq", "bfq")},
    )
    calls = []
    monkeypatch.setattr(
        store,
        "read_confirmed_suspension_dates",
        lambda codes, start, end: (
            calls.append((start, end)) or {code: frozenset({days[1]})}
        ),
    )
    result = service._update_market_history(
        service.MarketUpdateRequest(days[-1], days[0], (code,), False), "tushare"
    )
    assert calls == [(days[0], days[-1])]
    assert days[1] not in result.securities[0].missing_dates


def test_reversal_observation_is_applied_without_second_source_request(monkeypatch):
    from datetime import datetime, timezone
    from data_ingestion import (
        market_update as service,
        market_suspension_store as store,
    )

    monkeypatch.setattr(
        service, "_observe_and_reconcile_suspensions", real_suspension_observer
    )

    day = date(2026, 9, 18)
    observed = datetime(2026, 9, 19, tzinfo=timezone.utc)
    calls = []
    monkeypatch.setattr(
        store,
        "_observe_suspensions",
        lambda transport, code, days: store._SuspensionObservation(
            frozenset(), frozenset({day}), observed
        ),
    )
    monkeypatch.setattr(
        store,
        "_apply_reversals",
        lambda code, days, observed_at: calls.append((code, days, observed_at)),
    )
    assert (
        service._observe_and_reconcile_suspensions(object(), "600519.SH", (day,))
        == frozenset()
    )
    assert calls == [("600519.SH", frozenset({day}), observed)]


def test_collect_one_uses_validated_source_and_reconciles_reversal(monkeypatch):
    from types import SimpleNamespace
    from data_ingestion import (
        db_config,
        market_update as service,
        market_universe,
        market_row_validation,
        market_suspension_store,
        price_projection_store,
        tushare_market_provider,
    )

    days = [date(2026, 9, day) for day in (16, 17, 18)]
    monkeypatch.setattr(
        service, "_observe_and_reconcile_suspensions", real_suspension_observer
    )
    monkeypatch.setattr(
        db_config, "_connection_options", lambda: {"database": "ai_quant_sys_tushare"}
    )
    monkeypatch.setattr(
        market_row_validation,
        "validate_projection_batch",
        lambda *_: SimpleNamespace(is_valid=True),
    )
    rows = {
        mode: [{"trade_date": str(days[0])}, {"trade_date": str(days[2])}]
        for mode in ("none", "front", "back")
    }
    monkeypatch.setattr(
        tushare_market_provider,
        "TushareMarketProvider",
        lambda *_: SimpleNamespace(
            fetch_batch=lambda *_: SimpleNamespace(
                is_complete=True, rows_by_mode=rows, provenance={}
            )
        ),
    )
    calls = []
    monkeypatch.setattr(
        market_universe,
        "_reference_rows",
        lambda transport, api, params, fields: (
            calls.append((api, params))
            or [
                {
                    "ts_code": "600519.SH",
                    "trade_date": "20260917",
                    "suspend_type": "R",
                    "suspend_timing": None,
                }
            ]
        ),
    )
    reversals = []
    monkeypatch.setattr(
        market_suspension_store,
        "_apply_reversals",
        lambda code, days, observed: reversals.append((code, days)),
    )
    monkeypatch.setattr(price_projection_store, "write_projection_batch", lambda *_: 0)
    status, _ = service._collect_one(
        "tushare",
        "600519.SH",
        days[0],
        days[-1],
        "a_share",
        False,
        expected_days=days,
        audit={},
    )
    assert status == "updated"
    assert reversals == [("600519.SH", frozenset({days[1]}))]
    assert len(calls) == 1


def test_suspension_reconciliation_store_error_blocks_historical_write(monkeypatch):
    from types import SimpleNamespace
    from data_ingestion import (
        db_config,
        market_update as service,
        market_row_validation,
        price_projection_store,
        tushare_market_provider,
    )

    days = [date(2026, 9, day) for day in (16, 17, 18)]
    monkeypatch.setattr(
        db_config, "_connection_options", lambda: {"database": "ai_quant_sys_tushare"}
    )
    monkeypatch.setattr(
        market_row_validation,
        "validate_projection_batch",
        lambda *_: SimpleNamespace(is_valid=True),
    )
    rows = {
        mode: [{"trade_date": str(days[0])}, {"trade_date": str(days[2])}]
        for mode in ("none", "front", "back")
    }
    monkeypatch.setattr(
        tushare_market_provider,
        "TushareMarketProvider",
        lambda *_: SimpleNamespace(
            fetch_batch=lambda *_: SimpleNamespace(is_complete=True, rows_by_mode=rows)
        ),
    )
    monkeypatch.setattr(
        service,
        "_observe_and_reconcile_suspensions",
        lambda *_: (_ for _ in ()).throw(RuntimeError("suspension_store_failed")),
    )
    monkeypatch.setattr(
        price_projection_store,
        "write_projection_batch",
        lambda *_: pytest.fail("cannot write"),
    )
    status, reason = service._collect_one(
        "tushare",
        "600519.SH",
        days[0],
        days[-1],
        "a_share",
        False,
        expected_days=days,
        audit={},
    )
    assert (status, reason) == ("pending", "suspension_store_failed")


def test_new_code_has_every_session_missing():
    days = [date(2026, 9, n) for n in (17, 18)]
    assert _missing_dates(days, {"raw": set(), "qfq": set(), "bfq": set()}) == tuple(
        days
    )


def test_coverage_never_drops_older_stored_dates():
    assert _coverage_window(
        date(2026, 9, 16),
        date(2026, 9, 18),
        {"raw": {date(2025, 1, 2)}, "qfq": set(), "bfq": set()},
    ) == (date(2025, 1, 2), date(2026, 9, 18))


def test_explicit_dry_run_reports_new_security_missing_without_writes(monkeypatch):
    from data_ingestion import market_update as service, market_universe

    monkeypatch.setattr(
        market_universe,
        "_tushare_universe",
        lambda *_: ({"600519.SH": {"asset_type": "a_share"}}, 0),
    )
    days = [date(2026, 9, n) for n in (17, 18)]
    monkeypatch.setattr(service, "_sessions", lambda provider, target, start: days)
    monkeypatch.setattr(
        service,
        "_stored_dates",
        lambda code: {"raw": set(), "qfq": set(), "bfq": set()},
    )
    monkeypatch.setattr(
        service,
        "_collect_one",
        lambda *args: (_ for _ in ()).throw(AssertionError("wrote")),
    )
    request = service.MarketUpdateRequest(
        target_date=days[-1], start_date=days[0], security_codes=("600519.SH",)
    )
    result = service.update_market_history(request)
    assert result.status == "partial"
    assert result.securities[0].status == "pending"
    assert result.securities[0].missing_dates == tuple(days)


def test_execute_never_replaces_a_newer_persisted_window(monkeypatch):
    from data_ingestion import market_update as service, market_universe

    monkeypatch.setattr(
        market_universe,
        "_tushare_universe",
        lambda *_: ({"600519.SH": {"asset_type": "a_share"}}, 0),
    )
    day = date(2026, 9, 18)
    monkeypatch.setattr(service, "_sessions", lambda provider, target, start: [day])
    monkeypatch.setattr(
        service,
        "_stored_dates",
        lambda code: {"raw": {date(2026, 9, 21)}, "qfq": set(), "bfq": set()},
    )
    monkeypatch.setattr(
        service,
        "_collect_one",
        lambda *args: (_ for _ in ()).throw(AssertionError("wrote")),
    )
    request = service.MarketUpdateRequest(
        target_date=day, start_date=day, security_codes=("600519.SH",), dry_run=False
    )
    result = service.update_market_history(request)
    assert result.status == "partial"
    assert result.securities[0].reason == "newer_history_target_missing"


@pytest.mark.parametrize(
    ("target_present", "expected_reason", "expected_tracks"),
    [
        (False, "newer_history_target_missing", ["raw", "qfq", "bfq"]),
        (True, "newer_history_target_quality_unverified", []),
    ],
)
def test_older_target_reports_missing_tracks_separately_from_unverified_rows(
    monkeypatch, tmp_path, target_present, expected_reason, expected_tracks
):
    import json
    from pathlib import Path
    from data_ingestion import market_update as service, market_universe

    target, newer = date(2026, 9, 18), date(2026, 9, 21)
    code = "600519.SH"
    tracks = ("raw", "qfq", "bfq")
    stored = {mode: ({target, newer} if target_present else {newer}) for mode in tracks}
    monkeypatch.setattr(
        market_universe,
        "_tushare_universe",
        lambda *_: ({code: {"asset_type": "a_share", "list_date": target}}, 0),
    )
    monkeypatch.setattr(service, "_sessions", lambda *_: [target])
    monkeypatch.setattr(service, "_stored_dates", lambda _: stored)
    monkeypatch.setattr(
        service,
        "_collect_one",
        lambda *args, **kwargs: pytest.fail("older target must not be overwritten"),
    )
    result = service._update_market_history(
        service.MarketUpdateRequest(target, target, (code,), False),
        "tushare",
        report_dir=tmp_path,
    )

    assert result.securities[0].reason == expected_reason
    report = json.loads(Path(result.report_path).read_text())
    audit = report["securities"][0]["audit"]
    assert audit["older_target_check"] == (
        "target_missing" if expected_tracks else "target_rows_quality_unverified"
    )
    assert audit["older_target_missing_tracks"] == expected_tracks
    assert audit["newer_history_max_date"] == newer.isoformat()


def test_akshare_missing_session_never_writes_any_projection(monkeypatch):
    from types import SimpleNamespace
    from data_ingestion import (
        akshare_market_provider,
        db_config,
        market_update,
        price_projection_store,
    )

    monkeypatch.setattr(
        db_config,
        "_connection_options",
        lambda: {"database": "ai_quant_sys_tushare_akshare_baseline"},
    )
    monkeypatch.setattr(
        market_update, "_sessions", lambda *_: [date(2026, 9, 17), date(2026, 9, 18)]
    )
    monkeypatch.setattr(
        price_projection_store,
        "write_projection_batch",
        lambda *_: (_ for _ in ()).throw(AssertionError("wrote")),
    )
    rows = {
        "none": [{"trade_date": "2026-09-18"}],
        "front": [{"trade_date": "2026-09-18"}],
        "back": [{"trade_date": "2026-09-18"}],
    }
    monkeypatch.setattr(
        akshare_market_provider,
        "AKShareMarketProvider",
        lambda: SimpleNamespace(
            fetch_batch=lambda *_: SimpleNamespace(is_complete=True, rows_by_mode=rows)
        ),
    )
    from data_ingestion import market_row_validation

    monkeypatch.setattr(
        market_row_validation,
        "validate_projection_batch",
        lambda *_: SimpleNamespace(is_valid=True),
    )
    assert market_update._collect_one(
        "akshare", "600519.SH", date(2026, 9, 17), date(2026, 9, 18)
    ) == ("pending", "missing_dates")


def test_tushare_preview_does_not_claim_complete_snapshot_without_refresh(monkeypatch):
    from data_ingestion import market_universe, market_update

    day = date(2026, 9, 18)
    monkeypatch.setattr(
        market_universe,
        "_tushare_universe",
        lambda *_: ({"600519.SH": {"asset_type": "a_share"}}, 0),
    )
    monkeypatch.setattr(market_update, "_sessions", lambda *_: [day])
    monkeypatch.setattr(
        market_update,
        "_stored_dates",
        lambda _: {"raw": {day}, "qfq": {day}, "bfq": {day}},
    )
    result = market_update.update_market_history(
        market_update.MarketUpdateRequest(day, day, ("600519.SH",))
    )
    assert result.status == "partial"
    assert result.securities[0].reason == "snapshot_refresh_required"


def test_closed_day_does_not_request_universe_or_read_database(monkeypatch):
    from data_ingestion import market_update

    monkeypatch.setattr(market_update, "_sessions", lambda *_: [])
    monkeypatch.setattr(
        market_update,
        "_akshare_universe",
        lambda: (_ for _ in ()).throw(AssertionError("universe_called")),
    )
    monkeypatch.setattr(
        market_update,
        "_stored_dates",
        lambda *_: (_ for _ in ()).throw(AssertionError("database_called")),
    )
    day = date(2026, 9, 19)
    result = market_update._update_market_history(
        market_update.MarketUpdateRequest(day), "akshare"
    )
    assert result.status == "closed"
    assert result.securities == ()


def test_target_suspension_is_confirmed_without_treating_prior_gap_as_closed(
    monkeypatch,
):
    from types import SimpleNamespace
    from data_ingestion import (
        db_config,
        market_row_validation,
        market_universe,
        market_update,
        price_projection_store,
        tushare_market_provider,
    )

    monkeypatch.setattr(
        db_config, "_connection_options", lambda: {"database": "ai_quant_sys_tushare"}
    )
    days = [date(2026, 9, 17), date(2026, 9, 18)]
    monkeypatch.setattr(market_update, "_sessions", lambda *_: days)
    monkeypatch.setattr(
        price_projection_store,
        "write_projection_batch",
        lambda *_: (_ for _ in ()).throw(AssertionError("wrote")),
    )
    monkeypatch.setattr(market_universe, "_full_day_suspension", lambda *_: True)
    monkeypatch.setattr(
        market_row_validation,
        "validate_projection_batch",
        lambda *_: SimpleNamespace(is_valid=True),
    )
    rows = {mode: [{"trade_date": "2026-09-17"}] for mode in ("none", "front", "back")}
    monkeypatch.setattr(
        tushare_market_provider,
        "TushareMarketProvider",
        lambda *_: SimpleNamespace(
            fetch_batch=lambda *_: SimpleNamespace(is_complete=True, rows_by_mode=rows)
        ),
    )
    assert market_update._collect_one(
        "tushare", "600519.SH", days[0], days[1], "a_share"
    ) == ("suspended", "confirmed_full_day_suspension")
    rows["front"] = []
    assert market_update._collect_one(
        "tushare", "600519.SH", days[0], days[1], "a_share"
    ) == ("pending", "missing_dates")


@pytest.mark.parametrize("day_count", [3, 12])
def test_multiple_stock_suspensions_use_one_verified_range_before_writing(
    monkeypatch, day_count
):
    from types import SimpleNamespace
    from data_ingestion import (
        db_config,
        market_row_validation,
        market_universe,
        market_update,
        price_projection_store,
        tushare_market_provider,
    )

    days = [date(2026, 9, 1) + timedelta(days=i) for i in range(day_count)]
    missing = set(days[:-1])
    monkeypatch.setattr(
        db_config, "_connection_options", lambda: {"database": "ai_quant_sys_tushare"}
    )
    monkeypatch.setattr(market_update, "_sessions", lambda *_: days)
    monkeypatch.setattr(
        market_row_validation,
        "validate_projection_batch",
        lambda *_: SimpleNamespace(is_valid=True),
    )
    rows = {
        mode: [{"trade_date": days[-1].isoformat()}]
        for mode in ("none", "front", "back")
    }
    monkeypatch.setattr(
        tushare_market_provider,
        "TushareMarketProvider",
        lambda *_: SimpleNamespace(
            fetch_batch=lambda *_: SimpleNamespace(
                is_complete=True, rows_by_mode=rows, provenance={}
            )
        ),
    )
    monkeypatch.setattr(
        market_universe,
        "_full_day_suspension",
        lambda *_: (_ for _ in ()).throw(AssertionError("per_day_called")),
    )
    range_calls = []
    monkeypatch.setattr(
        market_universe,
        "_full_day_suspensions_in_range",
        lambda transport, code, dates: (
            range_calls.append((code, tuple(dates))) or missing
        ),
        raising=False,
    )
    written = []
    monkeypatch.setattr(
        price_projection_store,
        "write_projection_batch",
        lambda batch, basis: written.append(batch),
    )
    assert market_update._collect_one(
        "tushare", "600519.SH", days[0], days[-1], "a_share"
    ) == ("updated", "confirmed_historical_suspensions")
    assert range_calls == [("600519.SH", tuple(sorted(missing)))]
    assert len(written) == 1


def test_confirmed_suspension_does_not_hide_existing_historical_gap(monkeypatch):
    from data_ingestion import market_universe, market_update

    days = [date(2026, 9, 17), date(2026, 9, 18)]
    monkeypatch.setattr(
        market_universe,
        "_tushare_universe",
        lambda *_: ({"600519.SH": {"asset_type": "a_share"}}, 0),
    )
    monkeypatch.setattr(market_update, "_sessions", lambda *_: days)
    monkeypatch.setattr(
        market_update,
        "_stored_dates",
        lambda *_: {"raw": set(), "qfq": set(), "bfq": set()},
    )
    monkeypatch.setattr(
        market_update,
        "_collect_one",
        lambda *_, **__: ("suspended", "confirmed_full_day_suspension"),
    )
    result = market_update.update_market_history(
        market_update.MarketUpdateRequest(days[-1], days[0], ("600519.SH",), False)
    )
    assert result.status == "partial"
    assert result.securities[0].status == "pending"
    assert result.securities[0].missing_dates == (days[0],)


def test_all_missing_stock_days_with_full_suspension_evidence_are_not_gaps(monkeypatch):
    from data_ingestion import market_universe, market_update

    monkeypatch.setattr(market_update, "_persist_suspension_days", lambda *_: True)

    days = [date(2026, 9, n) for n in range(17, 23)]
    code = "600519.SH"
    monkeypatch.setattr(
        market_universe,
        "_tushare_universe",
        lambda *_: ({code: {"asset_type": "a_share", "list_date": days[0]}}, 0),
    )
    monkeypatch.setattr(market_update, "_sessions", lambda *_: days)
    monkeypatch.setattr(
        market_update,
        "_stored_dates",
        lambda *_: {mode: {days[0]} for mode in ("raw", "qfq", "bfq")},
    )
    monkeypatch.setattr(
        market_universe,
        "_full_day_suspensions_in_range",
        lambda transport, stock_code, missing: set(missing),
    )
    monkeypatch.setattr(
        market_universe, "_suspended_codes", lambda transport, target: {code}
    )
    monkeypatch.setattr(
        market_update,
        "_collect_one",
        lambda *_, **__: pytest.fail("confirmed suspension must not rewrite prices"),
    )
    result = market_update.update_market_history(
        market_update.MarketUpdateRequest(days[-1], days[0], (code,), False)
    )
    assert result.status == "complete"
    assert result.securities[0].status == "suspended"
    assert result.securities[0].missing_dates == ()


def test_known_listing_date_excludes_pre_listing_sessions(monkeypatch):
    from data_ingestion import market_universe, market_update

    days = [date(2026, 9, 16), date(2026, 9, 17), date(2026, 9, 18)]
    monkeypatch.setattr(
        market_universe,
        "_tushare_universe",
        lambda *_: (
            {"510300.SH": {"asset_type": "exchange_etf", "list_date": days[1]}},
            0,
        ),
    )
    monkeypatch.setattr(market_update, "_sessions", lambda *_: days)
    monkeypatch.setattr(
        market_update,
        "_stored_dates",
        lambda *_: {"raw": set(), "qfq": set(), "bfq": set()},
    )
    result = market_update.update_market_history(
        market_update.MarketUpdateRequest(days[-1], days[0], ("510300.SH",))
    )
    assert result.securities[0].missing_dates == (days[1], days[2])


def test_guard_refusal_is_pending_and_does_not_leak_exception(monkeypatch):
    from data_ingestion import market_universe, market_update

    day = date(2026, 9, 18)
    monkeypatch.setattr(
        market_universe,
        "_tushare_universe",
        lambda *_: ({"600519.SH": {"asset_type": "a_share"}}, 0),
    )
    monkeypatch.setattr(market_update, "_sessions", lambda *_: [day])
    monkeypatch.setattr(
        market_update,
        "_stored_dates",
        lambda *_: {"raw": set(), "qfq": set(), "bfq": set()},
    )
    monkeypatch.setattr(
        market_update,
        "_collect_one",
        lambda *_, **__: (_ for _ in ()).throw(
            ValueError("requires_full_reprojection")
        ),
    )
    result = market_update.update_market_history(
        market_update.MarketUpdateRequest(day, day, ("600519.SH",), False)
    )
    assert result.securities[0].status == "pending"
    assert result.securities[0].reason == "requires_full_reprojection"
    assert result.securities[0].missing_dates == (day,)


def test_library_request_rejects_invalid_scope_before_any_external_calls(monkeypatch):
    from data_ingestion import market_update

    monkeypatch.setattr(
        market_update,
        "_sessions",
        lambda *_: (_ for _ in ()).throw(AssertionError("external_called")),
    )
    day = date(2026, 9, 18)
    import pytest

    with pytest.raises(ValueError, match="scope_rejected"):
        market_update.update_market_history(
            market_update.MarketUpdateRequest(
                day, day, ("600519.SH", "600519.SH"), False
            )
        )
    with pytest.raises(ValueError, match="scope_rejected"):
        market_update.update_market_history(
            market_update.MarketUpdateRequest(
                day, day, tuple(f"{n:06}.SZ" for n in range(11)), False
            )
        )


def test_report_records_status_counts_without_configuration(tmp_path):
    import json
    from data_ingestion import market_update

    day = date(2026, 9, 18)
    entries = (
        market_update.SecurityUpdateResult(
            "600519.SH", "pending", (day,), "missing_dates"
        ),
    )
    result = market_update.MarketUpdateResult(day, day, "partial", entries, None)
    saved = market_update._write_report(result, "tushare", tmp_path, {"excluded_of": 2})
    body = json.loads(saved.read_text())
    assert body["provider"] == "tushare"
    assert body["counts"]["pending"] == 1
    assert body["universe"]["excluded_of"] == 2
    assert body["securities"][0]["missing_dates"] == ["2026-09-18"]
    assert "DATABASE_URL" not in saved.read_text()


def test_etf_empty_response_is_pending_without_treating_as_suspended(monkeypatch):
    from types import SimpleNamespace
    from data_ingestion import (
        db_config,
        market_universe,
        market_update,
        tushare_market_provider,
    )

    monkeypatch.setattr(
        db_config, "_connection_options", lambda: {"database": "ai_quant_sys_tushare"}
    )
    day = date(2026, 9, 18)
    monkeypatch.setattr(market_update, "_sessions", lambda *_: [day])
    monkeypatch.setattr(
        tushare_market_provider,
        "TushareMarketProvider",
        lambda *_: SimpleNamespace(
            fetch_batch=lambda *_: SimpleNamespace(is_complete=False)
        ),
    )
    monkeypatch.setattr(market_universe, "_reference_rows", lambda *_: [])
    assert market_update._collect_one(
        "tushare", "510300.SH", day, day, "exchange_etf"
    ) == ("pending", "missing_target_date")


def test_real_etf_empty_response_replay_is_pending_without_suspension_write(
    monkeypatch,
):
    from types import SimpleNamespace
    from data_ingestion import (
        db_config,
        market_suspension_store,
        market_universe,
        market_update,
        tushare_market_provider,
        tushare_transport,
    )

    previous, target = date(2026, 11, 12), date(2026, 11, 13)
    code = "158088.SZ"
    calls = []

    class Transport:
        def request(self, api, params, fields):
            calls.append((api, params, fields))
            return {"fields": [], "items": []}

    monkeypatch.setattr(
        db_config, "_connection_options", lambda: {"database": "ai_quant_sys_tushare"}
    )
    monkeypatch.setattr(tushare_transport, "TushareTransport", Transport)
    monkeypatch.setattr(
        tushare_market_provider,
        "TushareMarketProvider",
        lambda *_: SimpleNamespace(
            fetch_batch=lambda *_: SimpleNamespace(is_complete=False)
        ),
    )
    monkeypatch.setattr(
        market_universe,
        "_tushare_universe",
        lambda *_: ({code: {"asset_type": "exchange_etf"}}, 0),
    )
    monkeypatch.setattr(market_update, "_sessions", lambda *_: [previous, target])
    monkeypatch.setattr(
        market_update,
        "_stored_dates",
        lambda _: {mode: {previous} for mode in ("raw", "qfq", "bfq")},
    )
    monkeypatch.setattr(
        market_suspension_store,
        "persist_confirmed_suspensions",
        lambda *args, **kwargs: pytest.fail("ETF empty response must not be saved"),
    )
    result = market_update._update_market_history(
        market_update.MarketUpdateRequest(target, previous, (code,), False), "tushare"
    )
    assert result.securities[0].status == "pending"
    assert result.securities[0].reason == "missing_target_date"
    assert calls == [
        (
            "fund_daily",
            {"ts_code": code, "start_date": "20261113", "end_date": "20261113"},
            ("ts_code", "trade_date"),
        )
    ]


def test_tushare_start_on_weekend_uses_next_open_session(monkeypatch):
    from data_ingestion import market_universe, market_update

    rows = [
        {
            "exchange": "SSE",
            "cal_date": "20260919",
            "is_open": 0,
            "pretrade_date": "20260918",
        },
        {
            "exchange": "SSE",
            "cal_date": "20260920",
            "is_open": 0,
            "pretrade_date": "20260918",
        },
        {
            "exchange": "SSE",
            "cal_date": "20260921",
            "is_open": 1,
            "pretrade_date": "20260918",
        },
    ]
    monkeypatch.setattr(market_universe, "_reference_rows", lambda *_: rows)
    assert market_update._sessions("tushare", date(2026, 9, 21), date(2026, 9, 19)) == [
        date(2026, 9, 21)
    ]


def test_bulk_dates_reads_three_tables_once_for_a_group(monkeypatch):
    from data_ingestion import db_config, market_update

    calls = []

    def query(sql, args):
        calls.append((sql, args))
        return [{"stock_code": "600519.SH", "trade_date": date(2026, 9, 18)}]

    monkeypatch.setattr(db_config, "execute_query", query)
    result = market_update._stored_dates_batch(("600519.SH", "510300.SH"))
    assert len(calls) == 3
    assert result["600519.SH"]["qfq"] == {date(2026, 9, 18)}
    assert result["510300.SH"]["raw"] == set()
    assert all(args == ("600519.SH", "510300.SH") for _, args in calls)


def test_unknown_etf_listing_date_allows_contiguous_available_bars_but_marks_gap(
    monkeypatch,
):
    from types import SimpleNamespace
    from data_ingestion import (
        db_config,
        market_row_validation,
        market_update,
        price_projection_store,
        tushare_market_provider,
    )

    days = [date(2026, 9, 16), date(2026, 9, 17), date(2026, 9, 18)]
    monkeypatch.setattr(
        db_config, "_connection_options", lambda: {"database": "ai_quant_sys_tushare"}
    )
    monkeypatch.setattr(market_update, "_sessions", lambda *_: days)
    written = []
    monkeypatch.setattr(
        price_projection_store,
        "write_projection_batch",
        lambda rows, basis: written.append((rows, basis)),
    )
    monkeypatch.setattr(
        market_row_validation,
        "validate_projection_batch",
        lambda *_: SimpleNamespace(is_valid=True),
    )
    rows = {
        mode: [{"trade_date": day.isoformat()} for day in days[1:]]
        for mode in ("none", "front", "back")
    }
    batch = SimpleNamespace(
        is_complete=True,
        rows_by_mode=rows,
        provenance={"source_adjustment_reference_date": days[-1]},
    )
    monkeypatch.setattr(
        tushare_market_provider,
        "TushareMarketProvider",
        lambda *_: SimpleNamespace(fetch_batch=lambda *_: batch),
    )
    assert market_update._collect_one(
        "tushare", "510300.SH", days[0], days[-1], "exchange_etf", True
    ) == ("pending", "listing_date_unknown")
    assert len(written) == 1
    written.clear()
    for mode in rows:
        rows[mode] = [{"trade_date": day.isoformat()} for day in (days[0], days[-1])]
    assert market_update._collect_one(
        "tushare", "510300.SH", days[0], days[-1], "exchange_etf", True
    ) == ("pending", "missing_dates")
    assert written == []


@pytest.mark.parametrize("target_has_bar", [True, False])
def test_etf_available_bar_days_are_audited_without_inventing_prices(
    monkeypatch, target_has_bar
):
    from types import SimpleNamespace
    from data_ingestion import (
        db_config,
        market_row_validation,
        market_update,
        price_projection_store,
        tushare_market_provider,
    )

    days = [date(2026, 9, n) for n in (16, 17, 18)]
    actual = (days[0], days[2]) if target_has_bar else (days[0], days[1])
    rows = {
        mode: [{"trade_date": day.isoformat()} for day in actual]
        for mode in ("none", "front", "back")
    }
    batch = SimpleNamespace(
        is_complete=True,
        rows_by_mode=rows,
        provenance={
            "source_adjustment_reference_date": days[-1],
            "factor_only_dates": (days[1].isoformat(),),
            "no_trade_placeholder_dates": (),
        },
    )
    monkeypatch.setattr(
        db_config, "_connection_options", lambda: {"database": "ai_quant_sys_tushare"}
    )
    monkeypatch.setattr(
        market_row_validation,
        "validate_projection_batch",
        lambda *_: SimpleNamespace(is_valid=True),
    )
    monkeypatch.setattr(
        tushare_market_provider,
        "TushareMarketProvider",
        lambda *_: SimpleNamespace(fetch_batch=lambda *_: batch),
    )
    written = []
    monkeypatch.setattr(
        price_projection_store,
        "write_projection_batch",
        lambda *args: written.append(args),
    )
    audit = {}
    result = market_update._collect_one(
        "tushare",
        "510300.SH",
        days[0],
        days[-1],
        "exchange_etf",
        False,
        expected_days=days,
        audit=audit,
    )
    if target_has_bar:
        assert result == ("updated", None)
        assert len(written) == 1
        assert audit["no_valid_bar_dates"] == [days[1].isoformat()]
        assert audit["actual_source"]["factor_only_dates"] == (days[1].isoformat(),)
    else:
        assert result == ("pending", "missing_target_date")
        assert written == []


def test_automatic_execution_updates_only_existing_complete_history(monkeypatch):
    from data_ingestion import market_universe, market_update

    days = [date(2026, 9, 17), date(2026, 9, 18)]
    assets = {
        "600519.SH": {"asset_type": "a_share", "list_date": date(2001, 8, 27)},
        "510300.SH": {"asset_type": "exchange_etf", "list_date": None},
    }
    monkeypatch.setattr(market_universe, "_tushare_universe", lambda *_: (assets, 0))
    monkeypatch.setattr(market_update, "_sessions", lambda *_: days)

    def storage(codes):
        return {
            code: {
                mode: ({days[0]} if code == "600519.SH" else set())
                for mode in ("raw", "qfq", "bfq")
            }
            for code in codes
        }

    monkeypatch.setattr(market_update, "_stored_dates_batch", storage)
    collected = []

    def collect(provider, code, start, end, *args, **kwargs):
        collected.append(code)
        return "updated", None

    monkeypatch.setattr(market_update, "_collect_one", collect)
    result = market_update.update_market_history(
        market_update.MarketUpdateRequest(days[-1], days[0], None, False)
    )
    assert collected == ["600519.SH"]
    by_code = {item.security_code: item for item in result.securities}
    assert by_code["600519.SH"].status == "updated"
    assert by_code["510300.SH"].reason == "history_backfill_requires_explicit_scope"
    assert result.status == "partial"


def test_automatic_execution_catches_up_contiguous_uncollected_tail(
    monkeypatch, tmp_path
):
    from data_ingestion import (
        market_corporate_actions,
        market_universe,
        market_update,
        price_projection_store,
    )

    days = [date(2026, 11, n) for n in (17, 18, 19)]
    code = "600519.SH"
    assets = {
        code: {
            "asset_type": "a_share",
            "list_date": date(2001, 8, 27),
            "name": "贵州茅台",
        }
    }
    monkeypatch.setattr(market_universe, "_tushare_universe", lambda *_: (assets, 0))
    monkeypatch.setattr(market_update, "_sessions", lambda *_: days)
    monkeypatch.setattr(
        market_update,
        "_stored_dates_batch",
        lambda _: {code: {mode: {days[0]} for mode in ("raw", "qfq", "bfq")}},
    )
    monkeypatch.setattr(
        market_universe, "_save_universe_snapshot", lambda *_: tmp_path / "snapshot"
    )
    monkeypatch.setattr(
        market_universe,
        "_read_universe_snapshot",
        lambda *_: {"securities": {code: {}}, "quality": {"status": "passed"}},
    )
    monkeypatch.setattr(market_universe, "_cleanup_universe_snapshots", lambda *_: 0)
    monkeypatch.setattr(market_update, "_reconciliation_plan", lambda *_: (set(), {}))
    monkeypatch.setattr(
        price_projection_store, "_read_incremental_state", lambda *_: "current_state"
    )
    monkeypatch.setattr(
        market_corporate_actions,
        "_daily_action_check",
        lambda *_: ("unchanged", ()),
    )
    suspension_calls = []
    monkeypatch.setattr(
        market_universe,
        "_suspended_codes",
        lambda *args: suspension_calls.append(args) or set(),
    )
    collected = []

    def collect(provider, security_code, start, end, *args, **kwargs):
        collected.append((provider, security_code, start, end, kwargs))
        return "updated", None

    monkeypatch.setattr(market_update, "_collect_one", collect)
    result = market_update._update_market_history(
        market_update.MarketUpdateRequest(days[-1], days[0], None, False),
        "tushare",
        report_dir=tmp_path,
    )
    assert result.status == "complete"
    assert [(x[2], x[3]) for x in collected] == [(days[1], days[-1])]
    assert collected[0][4]["expected_days"] == days[1:]
    assert not suspension_calls


def test_full_backfill_report_counts_as_recent_reconciliation(tmp_path):
    import json

    from data_ingestion.market_update import _reconciliation_plan

    target = date(2026, 11, 17)
    rows = [
        {
            "security_code": code,
            "status": "updated" if complete else "pending",
            "missing_dates": [] if complete else ["2026-11-17"],
            "audit": {
                "requested_start": "2021-11-17",
                "requested_end": "2026-11-17",
            },
        }
        for code, complete in (("000001.SZ", True), ("000002.SZ", False))
    ]
    (tmp_path / "market_update_2026-11-17_backfill.json").write_text(
        json.dumps(
            {
                "provider": "tushare",
                "target_date": target.isoformat(),
                "universe": {"scope": "authorized_full_market_batch"},
                "securities": rows,
            }
        )
    )
    sessions = [date(2026, 10, 20) + timedelta(days=i) for i in range(30)]
    due, known = _reconciliation_plan(("000001.SZ", "000002.SZ"), sessions, tmp_path)

    assert due == {"000002.SZ"}
    assert known["000001.SZ"] == (target, date(2021, 11, 17))


@pytest.mark.parametrize("source_revision", [False, True])
def test_automatic_large_run_uses_overlap_without_event_queries(
    tmp_path, monkeypatch, source_revision
):
    import json
    from pathlib import Path

    from data_ingestion import (
        market_corporate_actions,
        market_daily_batch,
        market_universe,
        market_update,
        price_projection_store,
    )
    from data_ingestion.market_provider import MarketBatch

    previous, middle, target = (date(2026, 11, n) for n in (17, 18, 19))
    stocks = tuple(f"{n:06d}.SZ" for n in range(1, 101))
    etf = "510300.SH"
    codes = (*stocks, etf)
    assets = {
        code: {"asset_type": "a_share" if code in stocks else "exchange_etf"}
        for code in codes
    }
    monkeypatch.setattr(
        market_update, "_sessions", lambda *_: [previous, middle, target]
    )
    monkeypatch.setattr(market_universe, "_tushare_universe", lambda *_: (assets, 0))
    monkeypatch.setattr(
        market_universe, "_save_universe_snapshot", lambda *_: tmp_path / "snapshot"
    )
    monkeypatch.setattr(
        market_universe,
        "_read_universe_snapshot",
        lambda *_: {"securities": assets, "quality": {"status": "passed"}},
    )
    monkeypatch.setattr(market_universe, "_cleanup_universe_snapshots", lambda *_: 0)
    monkeypatch.setattr(market_universe, "_suspended_codes", lambda *_: set())
    monkeypatch.setattr(market_update, "_reconciliation_plan", lambda *_: (set(), {}))
    call_order = []

    def read_inventory(selected, _):
        call_order.append("inventory")
        return iter(
            (code, {mode: {previous} for mode in ("raw", "qfq", "bfq")})
            for code in selected
        )

    monkeypatch.setattr(market_update, "_stored_codes", read_inventory)
    monkeypatch.setattr(
        price_projection_store, "_read_incremental_state", lambda *_: "state"
    )
    batch_calls = []

    class Cache:
        stock_rows = {}
        fund_rows = {}
        fund_factors = {}

        def batch_for(self, code, asset_type, start, end, **kwargs):
            if asset_type != "a_share":
                return None
            return MarketBatch(
                code,
                start,
                end,
                {
                    mode: [
                        {"stock_code": code, "trade_date": day.isoformat()}
                        for day in (previous, middle, target)
                    ]
                    for mode in ("none", "front", "back")
                },
                provenance={"source_interface": "stk_factor_pro"},
            )

    monkeypatch.setattr(
        market_daily_batch,
        "prefetch_daily_market",
        lambda *args, **kwargs: (
            call_order.append("market_batch") or batch_calls.append(args) or Cache()
        ),
    )
    overlap_checks = []
    monkeypatch.setattr(
        market_update,
        "_daily_batch_prior_changes",
        lambda candidates: (
            overlap_checks.append(candidates)
            or {key: source_revision and key[0] == stocks[0] for key in candidates}
        ),
    )
    monkeypatch.setattr(
        market_corporate_actions,
        "_batch_stock_action_signals",
        lambda *args, **kwargs: pytest.fail(
            "daily update must not query event signals"
        ),
    )
    monkeypatch.setattr(
        market_corporate_actions,
        "_batch_etf_action_signals",
        lambda *args, **kwargs: pytest.fail(
            "daily update must not query event signals"
        ),
    )
    fallback_calls = []

    def fallback(_, code, asset_type, *args):
        fallback_calls.append((code, asset_type))
        assert code == etf
        return "unchanged", ()

    monkeypatch.setattr(market_corporate_actions, "_daily_action_check", fallback)
    collected = []
    monkeypatch.setattr(
        market_update,
        "_collect_one",
        lambda *a, **kw: collected.append((a, kw)) or ("updated", None),
    )
    result = market_update._update_market_history(
        market_update.MarketUpdateRequest(target, previous, None, False),
        "tushare",
        report_dir=tmp_path,
    )
    assert result.status == "partial"
    etf_result = next(row for row in result.securities if row.security_code == etf)
    assert etf_result.status == "pending"
    assert etf_result.reason == "increment_candidate_unavailable"
    assert len(batch_calls) == 1
    assert call_order == ["inventory", "market_batch"]
    assert batch_calls[0][1] == stocks
    assert fallback_calls == []
    assert len(overlap_checks) == 1
    assert len(overlap_checks[0]) == len(stocks)
    assert all(
        (kwargs.get("prefetched_batch") is None)
        == (source_revision and args[1] == stocks[0])
        for args, kwargs in collected
        if args[1] in stocks
    )
    assert all(args[1] != etf for args, _ in collected)
    report = json.loads(Path(result.report_path).read_text())
    stock_audits = [
        row["audit"] for row in report["securities"] if row["security_code"] in stocks
    ]
    assert all(
        audit["action_signal_source"] == "validated_increment_overlap"
        for audit in stock_audits
    )
    assert all(
        audit["event_status"] == "unknown" and audit["event_lookup"] == "not_requested"
        for audit in stock_audits
    )
    if source_revision:
        first = next(
            row for row in report["securities"] if row["security_code"] == stocks[0]
        )
        assert first["audit"]["refresh_reason"] == "source_price_revision"
        assert first["audit"]["source_revision_detected"] is True


def test_large_batch_candidate_missing_does_not_fan_out_event_queries(
    tmp_path, monkeypatch
):
    import json
    from pathlib import Path

    from data_ingestion import (
        market_corporate_actions,
        market_daily_batch,
        market_universe,
        market_update,
        price_projection_store,
    )

    previous, target = date(2026, 11, 20), date(2026, 11, 23)
    codes = tuple(f"{number:06d}.SZ" for number in range(1, 101))
    assets = {code: {"asset_type": "a_share"} for code in codes}
    present = {mode: {previous} for mode in ("raw", "qfq", "bfq")}
    monkeypatch.setattr(market_update, "_sessions", lambda *_: [previous, target])
    monkeypatch.setattr(market_universe, "_tushare_universe", lambda *_: (assets, 0))
    monkeypatch.setattr(
        market_universe, "_save_universe_snapshot", lambda *_: tmp_path / "snapshot"
    )
    monkeypatch.setattr(
        market_universe,
        "_read_universe_snapshot",
        lambda *_: {"securities": assets, "quality": {"status": "passed"}},
    )
    monkeypatch.setattr(market_universe, "_cleanup_universe_snapshots", lambda *_: 0)
    monkeypatch.setattr(market_universe, "_suspended_codes", lambda *_: set())
    monkeypatch.setattr(market_update, "_reconciliation_plan", lambda *_: (set(), {}))
    monkeypatch.setattr(
        market_update,
        "_stored_codes",
        lambda selected, _: iter((code, present) for code in selected),
    )
    monkeypatch.setattr(
        price_projection_store, "_read_incremental_state", lambda *_: "state"
    )

    class Cache:
        stock_rows = {}
        fund_rows = {}
        fund_factors = {}

        def batch_for(self, *args, **kwargs):
            return None

        _rejections = {
            (code, previous, target): "stock_batch_unavailable" for code in codes
        }

    monkeypatch.setattr(
        market_daily_batch,
        "prefetch_daily_market",
        lambda *args, **kwargs: Cache(),
    )
    monkeypatch.setattr(
        market_update,
        "_daily_batch_prior_changes",
        lambda candidates: {key: False for key in candidates},
    )
    monkeypatch.setattr(
        market_corporate_actions,
        "_batch_stock_action_signals",
        lambda *args, **kwargs: pytest.fail(
            "daily update must not query event signals"
        ),
    )
    monkeypatch.setattr(
        market_corporate_actions,
        "_batch_etf_action_signals",
        lambda *args, **kwargs: pytest.fail(
            "daily update must not query event signals"
        ),
    )
    fallback_calls = []
    monkeypatch.setattr(
        market_corporate_actions,
        "_daily_action_check",
        lambda *args: (
            fallback_calls.append(args)
            or pytest.fail("large batch failure must not fan out per security")
        ),
    )
    monkeypatch.setattr(
        market_update,
        "_collect_one",
        lambda *args, **kwargs: pytest.fail("insufficient evidence must not write"),
    )

    result = market_update._update_market_history(
        market_update.MarketUpdateRequest(target, previous, None, False),
        "tushare",
        report_dir=tmp_path,
    )

    assert result.status == "partial"
    assert len(result.securities) == len(codes)
    assert all(
        row.reason == "increment_candidate_unavailable" for row in result.securities
    )
    assert fallback_calls == []
    report = json.loads(Path(result.report_path).read_text())
    assert report["counts"]["pending"] == len(codes)
    assert all(
        row["audit"]["increment_candidate_reason"] == "stock_batch_unavailable"
        for row in report["securities"]
    )
    assert all(
        row["reason"] == "increment_candidate_unavailable"
        for row in report["securities"]
    )
    assert all(
        row["audit"]["event_status"] == "unknown"
        and row["audit"]["event_lookup"] == "not_requested"
        for row in report["securities"]
    )


@pytest.mark.parametrize(
    "execute_halted,save_failure", [(False, False), (True, False), (True, True)]
)
def test_automatic_batch_reuses_market_wide_suspension_evidence(
    tmp_path, monkeypatch, execute_halted, save_failure
):
    from types import SimpleNamespace
    from data_ingestion import (
        db_config,
        market_corporate_actions,
        market_daily_batch,
        market_row_validation,
        market_suspension_store,
        market_universe,
        market_update,
        price_projection_store,
    )
    from data_ingestion.market_provider import MarketBatch

    previous, halted, target = (date(2026, 11, day) for day in (17, 18, 19))
    codes = tuple(f"{number:06d}.SZ" for number in range(1, 101))
    halted_code = codes[0]
    assets = {code: {"asset_type": "a_share"} for code in codes}
    present = {mode: {previous} for mode in ("raw", "qfq", "bfq")}
    monkeypatch.setattr(
        market_update, "_sessions", lambda *_: [previous, halted, target]
    )
    monkeypatch.setattr(market_universe, "_tushare_universe", lambda *_: (assets, 0))
    monkeypatch.setattr(
        market_universe, "_save_universe_snapshot", lambda *_: tmp_path / "snapshot"
    )
    monkeypatch.setattr(
        market_universe,
        "_read_universe_snapshot",
        lambda *_: {"securities": assets, "quality": {"status": "passed"}},
    )
    monkeypatch.setattr(market_universe, "_cleanup_universe_snapshots", lambda *_: 0)
    suspension_calls = []
    monkeypatch.setattr(
        market_universe,
        "_suspended_codes",
        lambda _, day: (
            suspension_calls.append(day) or ({halted_code} if day == halted else set())
        ),
    )
    monkeypatch.setattr(market_update, "_reconciliation_plan", lambda *_: (set(), {}))
    monkeypatch.setattr(
        market_update,
        "_stored_codes",
        lambda selected, _: iter((code, present) for code in selected),
    )
    monkeypatch.setattr(
        market_update,
        "_daily_batch_prior_changes",
        lambda candidates: {key: False for key in candidates},
    )
    monkeypatch.setattr(
        price_projection_store, "_read_incremental_state", lambda *_: "state"
    )

    class Cache:
        stock_rows = {
            previous: {code: {"close": 10} for code in codes},
            halted: {code: {"close": 10} for code in codes if code != halted_code},
            target: {code: {"close": 10} for code in codes},
        }
        fund_rows = {}
        fund_factors = {}

        def batch_for(self, code, _asset, start, end, *, confirmed_suspensions=()):
            missing_day = halted if code == halted_code else None
            if missing_day is not None and missing_day not in confirmed_suspensions:
                return None
            actual_days = (
                [previous, target] if missing_day else [previous, halted, target]
            )
            return MarketBatch(
                code,
                start,
                end,
                {
                    mode: [
                        {"stock_code": code, "trade_date": day.isoformat()}
                        for day in actual_days
                    ]
                    for mode in ("none", "front", "back")
                },
                provenance={
                    "source_interface": "stk_factor_pro",
                    "confirmed_full_day_suspensions": (
                        [halted.isoformat()] if missing_day else []
                    ),
                },
            )

    monkeypatch.setattr(
        market_daily_batch, "prefetch_daily_market", lambda *_args, **_kwargs: Cache()
    )
    monkeypatch.setattr(
        market_corporate_actions,
        "_batch_stock_action_signals",
        lambda *_args, **_kwargs: {
            (code, previous): ("unchanged", ()) for code in codes
        },
    )
    monkeypatch.setattr(
        market_corporate_actions,
        "_batch_etf_action_signals",
        lambda *_args, **_kwargs: {},
    )
    collected = []
    saved = []
    real_collect = market_update._collect_one

    def collect(*args, **kwargs):
        collected.append((args, kwargs))
        if execute_halted and args[1] == halted_code:
            return real_collect(*args, **kwargs)
        return "updated", None

    monkeypatch.setattr(
        db_config, "_connection_options", lambda: {"database": "ai_quant_sys_tushare"}
    )
    monkeypatch.setattr(
        market_row_validation,
        "validate_projection_batch",
        lambda *_: SimpleNamespace(is_valid=True),
    )
    monkeypatch.setattr(
        price_projection_store, "_write_projection_batch", lambda *args, **kwargs: 1
    )

    def save(facts, **kwargs):
        saved.extend(facts)
        days = tuple(fact.trade_date for fact in facts)
        if save_failure:
            return market_suspension_store.SuspensionWriteResult(
                (), days, (), 0, 0, 0, "suspension_store_failed"
            )
        return market_suspension_store.SuspensionWriteResult(
            days, (), (), len(facts), 0, 0, None
        )

    monkeypatch.setattr(market_suspension_store, "persist_confirmed_suspensions", save)
    monkeypatch.setattr(
        market_update,
        "_collect_one",
        collect,
    )

    result = market_update._update_market_history(
        market_update.MarketUpdateRequest(target, previous, None, False),
        "tushare",
        report_dir=tmp_path,
    )

    assert result.status == ("partial" if save_failure else "complete")
    assert suspension_calls == [halted]
    candidate = next(
        kwargs["prefetched_batch"]
        for args, kwargs in collected
        if args[1] == halted_code
    )
    assert candidate.provenance["confirmed_full_day_suspensions"] == [
        halted.isoformat()
    ]
    halted_audit = next(
        kwargs["audit"] for args, kwargs in collected if args[1] == halted_code
    )
    assert halted.isoformat() in halted_audit["suspension_observed_at"]
    if execute_halted:
        assert [(fact.stock_code, fact.trade_date) for fact in saved] == [
            (halted_code, halted)
        ]
        security = next(
            item for item in result.securities if item.security_code == halted_code
        )
        assert security.status == ("pending" if save_failure else "updated")


def test_prefetched_target_day_suspension_is_pending_free_and_does_not_write(
    monkeypatch,
):
    from types import SimpleNamespace
    from data_ingestion import (
        db_config,
        market_row_validation,
        market_update,
        price_projection_store,
    )

    previous, target = date(2026, 9, 17), date(2026, 9, 18)
    monkeypatch.setattr(
        db_config, "_connection_options", lambda: {"database": "ai_quant_sys_tushare"}
    )
    monkeypatch.setattr(
        market_row_validation,
        "validate_projection_batch",
        lambda *_: SimpleNamespace(is_valid=True),
    )
    monkeypatch.setattr(
        price_projection_store,
        "write_projection_batch",
        lambda *_: pytest.fail("a confirmed suspension has no price row to write"),
    )
    batch = SimpleNamespace(
        is_complete=True,
        rows_by_mode={
            mode: [{"trade_date": previous.isoformat()}]
            for mode in ("none", "front", "back")
        },
        provenance={"confirmed_full_day_suspensions": [target.isoformat()]},
    )
    assert market_update._collect_one(
        "tushare",
        "600519.SH",
        previous,
        target,
        "a_share",
        expected_days=[previous, target],
        prefetched_batch=batch,
    ) == ("suspended", "confirmed_full_day_suspension")


def test_daily_batch_overlap_detects_raw_or_adjusted_price_revision(monkeypatch):
    from types import SimpleNamespace
    from data_ingestion import db_config, market_update

    prior = date(2026, 11, 17)
    source = {
        mode: [
            {
                "trade_date": prior.isoformat(),
                "open_price": 10,
                "high_price": 11,
                "low_price": 9,
                "close_price": 10,
                "volume": 100,
                "amount": 1000,
                "pre_close": None,
                "suspend_flag": None,
                "turnover_rate": None,
            }
        ]
        for mode in ("none", "front", "back")
    }
    batch = SimpleNamespace(rows_by_mode=source)
    stored_close = {"raw": 10, "qfq": 10, "bfq": 10}

    def query(sql, params):
        assert params == ("600519.SH", prior.isoformat())
        mode = next(
            label for label in stored_close if f"trade_stock_daily_{label}" in sql
        )
        row = dict(source[{"raw": "none", "qfq": "front", "bfq": "back"}[mode]][0])
        row["close_price"] = stored_close[mode]
        return [row]

    monkeypatch.setattr(db_config, "execute_query", query)
    assert not market_update._daily_batch_prior_changed("600519.SH", prior, batch)
    stored_close["qfq"] = 9
    assert market_update._daily_batch_prior_changed("600519.SH", prior, batch)
    stored_close["qfq"] = 10
    stored_close["raw"] = 9
    assert market_update._daily_batch_prior_changed("600519.SH", prior, batch)


def test_daily_batch_prior_comparison_uses_three_group_queries_and_fails_unknown(
    monkeypatch,
):
    from types import SimpleNamespace
    from data_ingestion import db_config, market_update

    prior = date(2026, 11, 20)
    codes = ("600519.SH", "000001.SZ")
    fields = (
        "open_price",
        "high_price",
        "low_price",
        "close_price",
        "volume",
        "amount",
        "pre_close",
        "suspend_flag",
        "turnover_rate",
    )
    candidates = {
        (code, prior): SimpleNamespace(
            rows_by_mode={
                mode: [
                    {
                        "stock_code": code,
                        "trade_date": prior.isoformat(),
                        **{field: 1 for field in fields},
                    }
                ]
                for mode in ("none", "front", "back")
            }
        )
        for code in codes
    }
    calls = []

    def query(sql, params):
        calls.append((sql, params))
        assert params == (prior.isoformat(), *codes)
        selected = sql.split("SELECT ", 1)[1].split(" FROM", 1)[0].split(",")[1:]
        return [
            {"stock_code": code, **{field: 1 for field in selected}} for code in codes
        ]

    monkeypatch.setattr(db_config, "execute_query", query)
    assert market_update._daily_batch_prior_changes(candidates) == {
        (code, prior): False for code in codes
    }
    assert len(calls) == 3
    assert all("stock_code IN (%s,%s)" in sql for sql, _ in calls)

    def unavailable(*_):
        raise RuntimeError("database unavailable")

    monkeypatch.setattr(db_config, "execute_query", unavailable)
    assert market_update._daily_batch_prior_changes(candidates) == {
        (code, prior): None for code in codes
    }


def test_collection_reuses_supplied_calendar_without_refetch(monkeypatch):
    from types import SimpleNamespace
    from data_ingestion import (
        akshare_market_provider,
        db_config,
        market_row_validation,
        market_update,
        price_projection_store,
    )

    day = date(2026, 9, 18)
    monkeypatch.setattr(
        db_config,
        "_connection_options",
        lambda: {"database": "ai_quant_sys_tushare_akshare_baseline"},
    )
    monkeypatch.setattr(
        market_update,
        "_sessions",
        lambda *_: (_ for _ in ()).throw(AssertionError("duplicate_calendar_request")),
    )
    monkeypatch.setattr(
        market_row_validation,
        "validate_projection_batch",
        lambda *_: SimpleNamespace(is_valid=True),
    )
    monkeypatch.setattr(price_projection_store, "write_projection_batch", lambda *_: 1)
    rows = {
        mode: [{"trade_date": day.isoformat()}] for mode in ("none", "front", "back")
    }
    batch = SimpleNamespace(is_complete=True, rows_by_mode=rows, provenance={})
    monkeypatch.setattr(
        akshare_market_provider,
        "AKShareMarketProvider",
        lambda: SimpleNamespace(fetch_batch=lambda *_: batch),
    )
    assert market_update._collect_one(
        "akshare", "600519.SH", day, day, expected_days=[day]
    ) == ("updated", None)


def test_long_tushare_window_uses_single_page_provider_and_preserves_full_range(
    monkeypatch,
):
    from datetime import timedelta
    from types import SimpleNamespace
    from data_ingestion import (
        db_config,
        market_row_validation,
        market_update,
        price_projection_store,
        tushare_market_provider,
    )

    end = date(2026, 9, 18)
    start = end - timedelta(days=366)
    monkeypatch.setattr(
        db_config, "_connection_options", lambda: {"database": "ai_quant_sys_tushare"}
    )
    monkeypatch.setattr(
        market_row_validation,
        "validate_projection_batch",
        lambda *_: SimpleNamespace(is_valid=True),
    )
    writes = []
    monkeypatch.setattr(
        price_projection_store,
        "write_projection_batch",
        lambda *args: writes.append(args),
    )
    rows = {
        mode: [{"trade_date": end.isoformat()}] for mode in ("none", "front", "back")
    }
    batch = SimpleNamespace(
        is_complete=True,
        rows_by_mode=rows,
        provenance={"source_adjustment_reference_date": None},
    )
    calls = []
    provider = SimpleNamespace(
        _fetch_extended_batch=lambda code, left, right: (
            calls.append((code, left, right)) or batch
        )
    )
    monkeypatch.setattr(
        tushare_market_provider, "TushareMarketProvider", lambda *_: provider
    )
    assert market_update._collect_one(
        "tushare", "600519.SH", start, end, "a_share", False, expected_days=[end]
    ) == ("updated", None)
    assert calls == [("600519.SH", start, end)]
    assert len(writes) == 1


def test_very_long_window_refuses_before_fetching_extended_calendar(monkeypatch):
    from data_ingestion import market_universe, market_update

    day = date(2026, 9, 18)
    monkeypatch.setattr(
        market_universe,
        "_tushare_universe",
        lambda *_: ({"510300.SH": {"asset_type": "exchange_etf"}}, 0),
    )
    calendar_calls = []

    def calendar(*args):
        calendar_calls.append(args)
        if len(calendar_calls) > 1:
            raise AssertionError("unnecessary_calendar_fetch")
        return [day]

    monkeypatch.setattr(market_update, "_sessions", calendar)
    monkeypatch.setattr(
        market_update,
        "_stored_dates",
        lambda *_: {mode: {date(2010, 1, 1)} for mode in ("raw", "qfq", "bfq")},
    )
    result = market_update.update_market_history(
        market_update.MarketUpdateRequest(day, day, ("510300.SH",), False)
    )
    assert result.securities[0].status == "pending"
    assert result.securities[0].reason == "requires_full_reprojection"
    assert len(calendar_calls) == 1


def test_verified_historical_full_day_suspension_does_not_block_new_bar(monkeypatch):
    from types import SimpleNamespace
    from data_ingestion import (
        db_config,
        market_row_validation,
        market_universe,
        market_update,
        price_projection_store,
        tushare_market_provider,
    )

    days = [date(2026, 9, n) for n in (16, 17, 18)]
    monkeypatch.setattr(
        db_config, "_connection_options", lambda: {"database": "ai_quant_sys_tushare"}
    )
    monkeypatch.setattr(
        market_row_validation,
        "validate_projection_batch",
        lambda *_: SimpleNamespace(is_valid=True),
    )
    monkeypatch.setattr(
        market_universe,
        "_full_day_suspension",
        lambda _, code, day: code == "600519.SH" and day == days[1],
    )
    written = []
    monkeypatch.setattr(
        price_projection_store,
        "write_projection_batch",
        lambda *args: written.append(args),
    )
    rows = {
        mode: [{"trade_date": day.isoformat()} for day in (days[0], days[2])]
        for mode in ("none", "front", "back")
    }
    batch = SimpleNamespace(
        is_complete=True,
        rows_by_mode=rows,
        provenance={"source_adjustment_reference_date": None},
    )
    monkeypatch.setattr(
        tushare_market_provider,
        "TushareMarketProvider",
        lambda *_: SimpleNamespace(fetch_batch=lambda *_: batch),
    )
    assert market_update._collect_one(
        "tushare", "600519.SH", days[0], days[-1], "a_share", expected_days=days
    ) == ("updated", "confirmed_historical_suspensions")
    assert len(written) == 1


def test_prefetched_full_day_suspension_avoids_per_security_probe(monkeypatch):
    from types import SimpleNamespace
    from data_ingestion import (
        db_config,
        market_row_validation,
        market_universe,
        market_update,
        price_projection_store,
        tushare_market_provider,
    )

    days = [date(2026, 9, n) for n in (16, 17, 18)]
    monkeypatch.setattr(
        db_config, "_connection_options", lambda: {"database": "ai_quant_sys_tushare"}
    )
    monkeypatch.setattr(
        market_row_validation,
        "validate_projection_batch",
        lambda *_: SimpleNamespace(is_valid=True),
    )
    monkeypatch.setattr(
        market_universe,
        "_full_day_suspension",
        lambda *_: pytest.fail("batch suspension evidence should be reused"),
    )
    monkeypatch.setattr(
        tushare_market_provider,
        "TushareMarketProvider",
        lambda *_: pytest.fail("cached rows must avoid another source request"),
    )
    rows = {
        mode: [
            {"stock_code": "600519.SH", "trade_date": day.isoformat()}
            for day in (days[0], days[2])
        ]
        for mode in ("none", "front", "back")
    }
    batch = SimpleNamespace(
        is_complete=True,
        rows_by_mode=rows,
        provenance={
            "source_adjustment_reference_date": None,
            "confirmed_full_day_suspensions": [days[1].isoformat()],
        },
    )
    written = []
    monkeypatch.setattr(
        price_projection_store,
        "write_projection_batch",
        lambda *args: written.append(args),
    )
    audit = {}

    assert market_update._collect_one(
        "tushare",
        "600519.SH",
        days[0],
        days[-1],
        "a_share",
        expected_days=days,
        audit=audit,
        prefetched_batch=batch,
    ) == ("updated", "confirmed_historical_suspensions")
    assert len(written) == 1
    assert audit["suspension_evidence"] == "daily_batch_suspend_d"


def test_qfq_refresh_routes_only_new_raw_hfq_rows_to_mixed_writer(monkeypatch):
    from datetime import datetime
    from types import SimpleNamespace
    from data_ingestion import (
        db_config,
        market_row_validation,
        price_projection_store,
        tushare_market_provider,
        market_update,
    )

    old, new = date(2026, 9, 17), date(2026, 9, 18)
    monkeypatch.setattr(
        db_config, "_connection_options", lambda: {"database": "ai_quant_sys_tushare"}
    )
    monkeypatch.setattr(
        market_row_validation,
        "validate_projection_batch",
        lambda *_: SimpleNamespace(is_valid=True),
    )
    rows = {
        mode: [
            {"stock_code": "600519.SH", "trade_date": day.isoformat()}
            for day in (old, new)
        ]
        for mode in ("none", "front", "back")
    }
    batch = SimpleNamespace(
        is_complete=True,
        rows_by_mode=rows,
        provenance={"source_adjustment_reference_date": None},
    )
    monkeypatch.setattr(
        tushare_market_provider,
        "TushareMarketProvider",
        lambda *_: SimpleNamespace(fetch_batch=lambda *_: batch),
    )
    mixed_calls = []
    monkeypatch.setattr(
        price_projection_store,
        "write_projection_batch",
        lambda *_args, **_kwargs: pytest.fail(
            "refresh must not rewrite raw/hfq history"
        ),
    )
    monkeypatch.setattr(
        price_projection_store,
        "_write_projection_batch",
        lambda *_args, **_kwargs: pytest.fail("refresh must use the mixed writer"),
    )
    monkeypatch.setattr(
        price_projection_store,
        "_write_qfq_refresh_with_increment",
        lambda *args: mixed_calls.append(args) or 2,
    )
    state = [
        [(old, None, "ts_stk_factor_pro_v1", datetime(2026, 9, 17))] for _ in range(3)
    ]
    audit = {"refresh_reason": "source_price_revision"}

    assert market_update._collect_one(
        "tushare",
        "600519.SH",
        old,
        new,
        "a_share",
        expected_days=[old, new],
        audit=audit,
        observed_full_state=state,
    ) == ("updated", None)
    assert len(mixed_calls) == 1
    qfq_rows, raw_new, hfq_new, basis, passed_state, digests = mixed_calls[0]
    assert [row["trade_date"] for row in qfq_rows] == [old.isoformat(), new.isoformat()]
    assert [row["trade_date"] for row in raw_new] == [new.isoformat()]
    assert [row["trade_date"] for row in hfq_new] == [new.isoformat()]
    assert passed_state == state
    assert digests == {}
    assert audit["refresh_write"] == "committed"


def test_stock_available_bar_days_are_audited_without_inventing_prices(
    monkeypatch,
):
    from types import SimpleNamespace
    from data_ingestion import (
        db_config,
        market_row_validation,
        market_universe,
        market_update,
        price_projection_store,
        tushare_market_provider,
    )

    days = [date(2026, 9, n) for n in range(1, 13)]
    monkeypatch.setattr(
        db_config, "_connection_options", lambda: {"database": "ai_quant_sys_tushare"}
    )
    monkeypatch.setattr(
        market_row_validation,
        "validate_projection_batch",
        lambda *_: SimpleNamespace(is_valid=True),
    )
    monkeypatch.setattr(
        market_universe,
        "_full_day_suspension",
        lambda *_: (_ for _ in ()).throw(AssertionError("unbounded_suspension_probe")),
    )
    monkeypatch.setattr(
        market_universe,
        "_full_day_suspensions_in_range",
        lambda *_: set(),
    )
    written = []
    monkeypatch.setattr(
        price_projection_store,
        "write_projection_batch",
        lambda rows_by_mode, basis: written.append((rows_by_mode, basis)),
    )
    rows = {
        mode: [{"trade_date": days[-1].isoformat()}]
        for mode in ("none", "front", "back")
    }
    batch = SimpleNamespace(is_complete=True, rows_by_mode=rows, provenance={})
    monkeypatch.setattr(
        tushare_market_provider,
        "TushareMarketProvider",
        lambda *_: SimpleNamespace(fetch_batch=lambda *_: batch),
    )

    audit = {}
    assert market_update._collect_one(
        "tushare",
        "000670.SZ",
        days[0],
        days[-1],
        "a_share",
        expected_days=days,
        audit=audit,
    ) == ("updated", None)
    assert len(written) == 1
    assert [row["trade_date"] for row in written[0][0]["none"]] == [
        days[-1].isoformat()
    ]
    assert audit["no_valid_bar_dates"] == [day.isoformat() for day in days[:-1]]


def test_stock_without_target_bar_remains_pending_and_does_not_write(monkeypatch):
    from types import SimpleNamespace
    from data_ingestion import (
        db_config,
        market_row_validation,
        market_universe,
        market_update,
        price_projection_store,
        tushare_market_provider,
    )

    days = [date(2026, 9, 17), date(2026, 9, 18)]
    monkeypatch.setattr(
        db_config, "_connection_options", lambda: {"database": "ai_quant_sys_tushare"}
    )
    monkeypatch.setattr(
        market_row_validation,
        "validate_projection_batch",
        lambda *_: SimpleNamespace(is_valid=True),
    )
    monkeypatch.setattr(market_universe, "_full_day_suspension", lambda *_: False)
    monkeypatch.setattr(
        price_projection_store,
        "write_projection_batch",
        lambda *_: pytest.fail("target gap must not write"),
    )
    rows = {
        mode: [{"trade_date": days[0].isoformat()}]
        for mode in ("none", "front", "back")
    }
    batch = SimpleNamespace(is_complete=True, rows_by_mode=rows, provenance={})
    monkeypatch.setattr(
        tushare_market_provider,
        "TushareMarketProvider",
        lambda *_: SimpleNamespace(fetch_batch=lambda *_: batch),
    )
    audit = {}
    assert market_update._collect_one(
        "tushare",
        "600519.SH",
        days[0],
        days[-1],
        "a_share",
        expected_days=days,
        audit=audit,
    ) == ("pending", "missing_target_date")
    assert audit["no_valid_bar_dates"] == [days[-1].isoformat()]


def test_automatic_execution_can_pass_verified_historical_suspension(monkeypatch):
    from data_ingestion import market_universe, market_update

    days = [date(2026, 9, n) for n in (16, 17, 18)]
    assets = {"600519.SH": {"asset_type": "a_share", "list_date": date(2001, 8, 27)}}
    monkeypatch.setattr(market_universe, "_tushare_universe", lambda *_: (assets, 0))
    monkeypatch.setattr(market_update, "_sessions", lambda *_: days)
    monkeypatch.setattr(
        market_update,
        "_stored_dates_batch",
        lambda codes: {
            code: {mode: {days[0]} for mode in ("raw", "qfq", "bfq")} for code in codes
        },
    )
    monkeypatch.setattr(
        market_universe,
        "_suspended_codes",
        lambda _, day: {"600519.SH"} if day == days[1] else set(),
    )
    calls = []
    monkeypatch.setattr(
        market_update,
        "_collect_one",
        lambda *args, **kwargs: (
            calls.append(args[1]) or ("updated", "confirmed_historical_suspensions")
        ),
    )
    result = market_update.update_market_history(
        market_update.MarketUpdateRequest(days[-1], days[0], None, False)
    )
    assert calls == ["600519.SH"]
    assert result.securities[0].status == "updated"


def test_report_contains_per_security_actual_source_and_request_window(tmp_path):
    import json
    from data_ingestion import market_update

    day = date(2026, 9, 18)
    result = market_update.MarketUpdateResult(
        day,
        day,
        "complete",
        (market_update.SecurityUpdateResult("600519.SH", "updated", (), None),),
        None,
    )
    details = {
        "600519.SH": {
            "requested_start": day,
            "requested_end": day,
            "actual_source": {"source_interface": "stk_factor_pro"},
        }
    }
    path = market_update._write_report(result, "tushare", tmp_path, {}, details=details)
    row = json.loads(path.read_text())["securities"][0]
    assert row["audit"]["actual_source"]["source_interface"] == "stk_factor_pro"
    assert row["audit"]["requested_start"] == "2026-09-18"


def test_empty_explicit_tuple_selects_automatic_universe_in_preview(monkeypatch):
    from data_ingestion import market_universe, market_update

    day = date(2026, 9, 18)
    monkeypatch.setattr(market_update, "_sessions", lambda *_: [day])
    monkeypatch.setattr(
        market_universe,
        "_tushare_universe",
        lambda *_: ({"600519.SH": {"asset_type": "a_share"}}, 0),
    )
    monkeypatch.setattr(
        market_update,
        "_stored_dates_batch",
        lambda codes: {
            code: {mode: set() for mode in ("raw", "qfq", "bfq")} for code in codes
        },
    )
    result = market_update.update_market_history(
        market_update.MarketUpdateRequest(day, day, ())
    )
    assert len(result.securities) == 1
    assert result.securities[0].security_code == "600519.SH"


def test_provider_exception_details_do_not_escape_in_result(monkeypatch, tmp_path):
    import json
    from pathlib import Path
    from data_ingestion import market_universe, market_update

    day = date(2026, 9, 18)
    monkeypatch.setattr(
        market_universe,
        "_tushare_universe",
        lambda *_: ({"600519.SH": {"asset_type": "a_share"}}, 0),
    )
    monkeypatch.setattr(market_update, "_sessions", lambda *_: [day])
    monkeypatch.setattr(
        market_update,
        "_stored_dates",
        lambda *_: {mode: set() for mode in ("raw", "qfq", "bfq")},
    )

    def fail(*args, **kwargs):
        raise RuntimeError("synthetic_secret_not_for_output")

    monkeypatch.setattr(market_update, "_collect_one", fail)
    result = market_update._update_market_history(
        market_update.MarketUpdateRequest(day, day, ("600519.SH",), False),
        "tushare",
        report_dir=tmp_path,
    )
    assert result.securities[0].reason == "update_failed"
    assert "synthetic_secret_not_for_output" not in json.dumps(
        result.__dict__, default=str
    )
    assert "synthetic_secret_not_for_output" not in Path(result.report_path).read_text()


def test_closed_day_writes_report_without_universe_or_database(monkeypatch, tmp_path):
    import json
    from pathlib import Path
    from data_ingestion import market_update

    monkeypatch.setattr(market_update, "_sessions", lambda *_: [])
    day = date(2026, 9, 19)
    result = market_update._update_market_history(
        market_update.MarketUpdateRequest(day), "akshare", report_dir=tmp_path
    )
    assert result.status == "closed"
    assert json.loads(Path(result.report_path).read_text())["status"] == "closed"


def test_automatic_cli_prints_counts_not_thousands_of_security_details(
    monkeypatch, capsys
):
    import json
    from data_ingestion import market_update

    day = date(2026, 9, 18)
    entries = tuple(
        market_update.SecurityUpdateResult(
            f"{n:06}.SZ", "pending", (day,), "missing_dates"
        )
        for n in range(11)
    )
    result = market_update.MarketUpdateResult(
        day, day, "partial", entries, "outputs/report.json"
    )
    monkeypatch.setattr(
        market_update, "_update_market_history", lambda *args, **kwargs: result
    )
    assert (
        market_update._main(["--provider", "tushare", "--target-date", "2026-09-18"])
        == 2
    )
    payload = json.loads(capsys.readouterr().out)
    assert payload["counts"]["pending"] == 11
    assert payload["report_path"] == "outputs/report.json"
    assert "securities" not in payload


def test_progress_observer_tracks_each_real_loop_result_without_business_drift(
    monkeypatch,
):
    from data_ingestion import market_universe, market_update

    monkeypatch.setattr(market_update, "_persist_suspension_days", lambda *_: True)

    day = date(2026, 9, 18)
    codes = (
        "000001.SZ",
        "000002.SZ",
        "000003.SZ",
        "000004.SZ",
        "000005.SZ",
    )
    assets = {
        code: {
            "asset_type": "a_share",
            "list_date": date(2020, 1, 1),
        }
        for code in codes
    }
    assets[codes[3]]["list_date"] = date(2026, 9, 19)
    monkeypatch.setattr(market_universe, "_tushare_universe", lambda *_: (assets, 0))
    monkeypatch.setattr(market_update, "_sessions", lambda *_: [day])
    monkeypatch.setattr(
        market_update,
        "_stored_dates",
        lambda _: {mode: set() for mode in ("raw", "qfq", "bfq")},
    )
    calls = []

    def collect(_provider, code, *_args, **_kwargs):
        calls.append(code)
        if code == codes[4]:
            raise RuntimeError("synthetic_secret")
        return {
            codes[0]: ("updated", None),
            codes[1]: ("unchanged", None),
            codes[2]: ("suspended", "confirmed_full_day_suspension"),
        }[code]

    monkeypatch.setattr(market_update, "_collect_one", collect)

    class RecordingProgress:
        def __init__(self):
            self.total = None
            self.completed = []

        def start(self, total):
            self.total = total

        def complete_security(self, result):
            self.completed.append(result)

        def finish(self):
            pass

    request = market_update.MarketUpdateRequest(day, day, codes, False)
    quiet = market_update._update_market_history(request, "tushare")
    progress = RecordingProgress()
    observed = market_update._update_market_history(
        request, "tushare", progress=progress
    )

    assert observed == quiet
    assert calls == [codes[0], codes[1], codes[2], codes[4]] * 2
    assert progress.total == 5
    assert progress.completed == list(observed.securities)
    assert {
        status: sum(row.status == status for row in progress.completed)
        for status in (
            "updated",
            "unchanged",
            "suspended",
            "pending",
            "failed",
        )
    } == {
        "updated": 1,
        "unchanged": 1,
        "suspended": 1,
        "pending": 1,
        "failed": 1,
    }


def test_tqdm_progress_uses_one_bar_and_closes_idempotently():
    from io import StringIO
    from data_ingestion import market_update

    created = []

    class FakeBar:
        def __init__(self, **kwargs):
            self.kwargs = kwargs
            self.n = 0
            self.postfixes = []
            self.messages = []
            self.close_calls = 0
            created.append(self)

        def update(self, amount=1):
            self.n += amount

        def set_postfix(self, values, refresh=False):
            self.postfixes.append((values, refresh))

        def write(self, message, file=None):
            self.messages.append((message, file))

        def close(self):
            self.close_calls += 1

    stream = StringIO()
    progress = market_update._TqdmMarketUpdateProgress(stream, tqdm_factory=FakeBar)
    progress.start(1000)
    statuses = ("updated", "unchanged", "suspended", "pending", "failed")
    for index in range(1000):
        status = statuses[index % len(statuses)]
        progress.complete_security(
            market_update.SecurityUpdateResult(
                f"{index:06}.SZ",
                status,
                (),
                "update_failed" if status == "failed" else "synthetic_secret",
            )
        )
    progress.close()
    progress.close()

    assert len(created) == 1
    bar = created[0]
    assert bar.kwargs["total"] == 1000
    assert bar.kwargs["file"] is stream
    assert bar.kwargs["mininterval"] >= 0.5
    assert bar.n == 1000
    assert bar.postfixes[-1][0] == {
        "current": "000999.SZ",
        "updated": 200,
        "unchanged": 200,
        "suspended": 200,
        "pending": 200,
        "failed": 200,
    }
    assert len(bar.messages) == 200
    assert all("daily_failure" in message for message, _ in bar.messages)
    assert all("synthetic_secret" not in message for message, _ in bar.messages)
    assert all(file is stream for _, file in bar.messages)
    assert bar.close_calls == 1


def test_text_progress_emits_started_thresholds_and_finished_without_controls():
    from io import StringIO
    from data_ingestion import market_update

    stream = StringIO()
    now = [0.0]
    progress = market_update._TextMarketUpdateProgress(stream, monotonic=lambda: now[0])
    progress.start(205)
    for index in range(205):
        if index == 49:
            now[0] = 60.0
        progress.complete_security(
            market_update.SecurityUpdateResult(
                f"{index:06}.SZ",
                "pending" if index < 204 else "failed",
                (),
                "update_failed",
            )
        )
    progress.finish()
    progress.close()

    output = stream.getvalue()
    lines = [line for line in output.splitlines() if line.startswith("daily_progress")]
    assert ["phase=started" in line for line in lines].count(True) == 1
    assert ["phase=finished" in line for line in lines].count(True) == 1
    assert sum("phase=running" in line for line in lines) == 2
    assert "completed=205 total=205" in lines[-1]
    assert "pending=204 failed=1" in lines[-1]
    assert output.count("daily_failure code=000204.SZ reason=update_failed") == 1
    assert "\r" not in output
    assert "\x1b" not in output


def test_cli_selects_stderr_progress_and_always_closes_it(monkeypatch, capsys):
    import json
    from data_ingestion import market_update

    day = date(2026, 9, 18)
    events = []

    class Progress:
        def close(self):
            events.append("closed")

    progress = Progress()
    monkeypatch.setattr(
        market_update, "_create_market_update_progress", lambda stream: progress
    )

    def update(_request, _provider, *, report_dir, progress):
        assert progress is not None
        return market_update.MarketUpdateResult(day, day, "complete", (), None)

    monkeypatch.setattr(market_update, "_update_market_history", update)
    assert (
        market_update._main(["--provider", "tushare", "--target-date", day.isoformat()])
        == 0
    )
    captured = capsys.readouterr()
    assert json.loads(captured.out)["status"] == "complete"
    assert events == ["closed"]

    events.clear()
    monkeypatch.setattr(
        market_update,
        "_update_market_history",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(RuntimeError("secret")),
    )
    assert (
        market_update._main(["--provider", "tushare", "--target-date", day.isoformat()])
        == 1
    )
    captured = capsys.readouterr()
    assert captured.out == "market_update_failed\n"
    assert "secret" not in captured.err
    assert events == ["closed"]

    events.clear()
    monkeypatch.setattr(
        market_update,
        "_update_market_history",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(KeyboardInterrupt()),
    )
    with pytest.raises(KeyboardInterrupt):
        market_update._main(["--provider", "tushare", "--target-date", day.isoformat()])
    assert events == ["closed"]


def test_progress_does_not_claim_finished_when_report_write_fails(
    monkeypatch, tmp_path
):
    from data_ingestion import market_update

    day = date(2026, 9, 18)
    monkeypatch.setattr(market_update, "_sessions", lambda *_: [day])
    monkeypatch.setattr(
        market_update,
        "_stored_dates",
        lambda _: {mode: set() for mode in ("raw", "qfq", "bfq")},
    )
    monkeypatch.setattr(
        market_update, "_collect_one", lambda *_args, **_kwargs: ("updated", None)
    )
    monkeypatch.setattr(
        market_update,
        "_write_report",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(OSError("disk full")),
    )
    events = []

    class Progress:
        def start(self, total):
            events.append(("started", total))

        def complete_security(self, result):
            events.append(("completed", result.status))

        def finish(self):
            events.append(("finished", None))

    with pytest.raises(OSError, match="disk full"):
        market_update._update_market_history(
            market_update.MarketUpdateRequest(day, day, ("510300.SH",), False),
            "akshare",
            report_dir=tmp_path,
            progress=Progress(),
        )
    assert events == [("started", 1), ("completed", "updated")]


def test_default_history_window_spans_five_calendar_years(monkeypatch):
    from datetime import timedelta
    from data_ingestion import market_universe, market_update

    target = date(2026, 11, 18)
    start = date(2021, 11, 18)
    queried = []

    def query(_, api, params, fields):
        queried.append((api, params))
        return [
            {
                "exchange": "SSE",
                "cal_date": day.strftime("%Y%m%d"),
                "is_open": int(day.weekday() < 5),
                "pretrade_date": "",
            }
            for day in (
                start + timedelta(days=n) for n in range((target - start).days + 1)
            )
        ]

    monkeypatch.setattr(market_universe, "_reference_rows", query)
    days = market_update._sessions("tushare", target, None)
    assert queried[0][1]["start_date"] == "20211118"
    assert days[0] == start
    assert days[-1] == target
    assert len(days) > 1200


def test_five_year_start_handles_leap_day():
    from data_ingestion.market_update import _five_year_start

    assert _five_year_start(date(2024, 2, 29)) == date(2019, 2, 28)
    assert _five_year_start(date(2026, 11, 18)) == date(2021, 11, 18)


def test_akshare_baseline_allows_five_calendar_years_in_dedicated_schema(monkeypatch):
    from types import SimpleNamespace
    from data_ingestion import (
        akshare_market_provider,
        db_config,
        market_row_validation,
        market_update,
        price_projection_store,
    )

    start, end = date(2021, 9, 18), date(2026, 9, 18)
    monkeypatch.setattr(
        db_config,
        "_connection_options",
        lambda: {"database": "ai_quant_sys_tushare_akshare_baseline"},
    )
    monkeypatch.setattr(
        market_row_validation,
        "validate_projection_batch",
        lambda *_: SimpleNamespace(is_valid=True),
    )
    written = []
    monkeypatch.setattr(
        price_projection_store,
        "write_projection_batch",
        lambda *args: written.append(args),
    )
    rows = {
        mode: [{"trade_date": end.isoformat()}] for mode in ("none", "front", "back")
    }
    batch = SimpleNamespace(is_complete=True, rows_by_mode=rows, provenance={})
    monkeypatch.setattr(
        akshare_market_provider,
        "AKShareMarketProvider",
        lambda: SimpleNamespace(fetch_batch=lambda *_: batch),
    )
    assert market_update._collect_one(
        "akshare", "510300.SH", start, end, expected_days=[end]
    ) == ("updated", None)
    assert len(written) == 1


def test_five_year_akshare_orchestrator_reaches_collector(monkeypatch):
    from data_ingestion import market_update

    days = [date(2021, 9, 22), date(2026, 9, 18)]
    monkeypatch.setattr(market_update, "_sessions", lambda *_: days)
    monkeypatch.setattr(
        market_update,
        "_stored_dates",
        lambda *_: {mode: set() for mode in ("raw", "qfq", "bfq")},
    )
    called = []

    def collect(*args, **kwargs):
        called.append((args[1], args[2], args[3]))
        return "updated", None

    monkeypatch.setattr(market_update, "_collect_one", collect)
    request = market_update.MarketUpdateRequest(days[-1], None, ("510300.SH",), False)
    result = market_update._update_market_history(request, "akshare")
    assert result.status == "complete"
    assert called == [("510300.SH", days[0], days[-1])]


def test_incomplete_extended_snapshot_stays_pending_without_writing(monkeypatch):
    from types import SimpleNamespace
    from data_ingestion import (
        db_config,
        market_update,
        price_projection_store,
        tushare_market_provider,
    )

    start, end = date(2021, 9, 18), date(2026, 9, 18)
    monkeypatch.setattr(
        db_config, "_connection_options", lambda: {"database": "ai_quant_sys_tushare"}
    )
    monkeypatch.setattr(
        price_projection_store,
        "write_projection_batch",
        lambda *_: (_ for _ in ()).throw(AssertionError("wrote")),
    )
    monkeypatch.setattr(
        tushare_market_provider,
        "TushareMarketProvider",
        lambda *_: SimpleNamespace(
            _fetch_extended_batch=lambda *_: SimpleNamespace(is_complete=False)
        ),
    )
    assert market_update._collect_one(
        "tushare", "510300.SH", start, end, "exchange_etf", expected_days=[end]
    ) == ("pending", "long_window_unverified")


def test_incomplete_extended_etf_with_no_target_bar_is_explicit_gap(monkeypatch):
    from types import SimpleNamespace
    from data_ingestion import db_config, market_universe, market_update
    from data_ingestion import tushare_market_provider

    start, end = date(2021, 9, 18), date(2026, 9, 18)
    monkeypatch.setattr(
        db_config, "_connection_options", lambda: {"database": "ai_quant_sys_tushare"}
    )
    monkeypatch.setattr(
        tushare_market_provider,
        "TushareMarketProvider",
        lambda *_: SimpleNamespace(
            _fetch_extended_batch=lambda *_: SimpleNamespace(
                is_complete=False,
                provenance={"safe_error_code": "factor_coverage_invalid"},
            )
        ),
    )
    monkeypatch.setattr(market_universe, "_reference_rows", lambda *_: [])
    assert market_update._collect_one(
        "tushare", "530080.SH", start, end, "exchange_etf", expected_days=[end]
    ) == ("pending", "missing_target_date")


def test_reconciliation_plan_restarts_if_reports_are_missing_or_corrupt(tmp_path):
    from data_ingestion.market_update import _reconciliation_plan

    codes = tuple(f"{n:06}.SZ" for n in range(40))
    days = [date(2026, 9, n) for n in range(1, 22)]
    (tmp_path / "market_update_corrupt.json").write_text("{")
    selected, known = _reconciliation_plan(codes, days, tmp_path)
    assert len(selected) == 2
    assert selected == set(codes[:2])
    assert not known


def test_reconciliation_plan_trusts_only_successful_complete_reports(tmp_path):
    import json
    from data_ingestion.market_update import _reconciliation_plan

    codes = tuple(f"{n:06}.SZ" for n in range(40))
    days = [date(2026, 9, n) for n in range(1, 22)]
    report = {
        "provider": "tushare",
        "target_date": "2026-09-20",
        "securities": [
            {
                "security_code": codes[0],
                "status": "updated",
                "audit": {
                    "reconciliation_completed": True,
                    "reconciliation_start": "2026-09-01",
                },
            },
            {
                "security_code": codes[1],
                "status": "failed",
                "audit": {"reconciliation_completed": True},
            },
        ],
    }
    (tmp_path / "market_update_fixture.json").write_text(json.dumps(report))
    selected, known = _reconciliation_plan(codes, days, tmp_path)
    assert codes[0] in known
    assert codes[0] not in selected
    assert codes[1] in selected


def test_reconciliation_plan_accepts_full_backfill_from_actual_listing_day(tmp_path):
    import json
    from data_ingestion.market_update import _reconciliation_plan

    listed, unproven = "001270.SZ", "001271.SZ"
    report = {
        "provider": "tushare",
        "target_date": "2026-11-17",
        "universe": {"scope": "authorized_full_market_batch"},
        "securities": [
            {
                "security_code": code,
                "status": "updated",
                "missing_dates": [],
                "audit": {
                    "requested_start": "2022-06-06",
                    "requested_end": "2026-11-17",
                    "list_date": listing,
                },
            }
            for code, listing in ((listed, "2022-06-06"), (unproven, None))
        ],
    }
    (tmp_path / "market_update_listing.json").write_text(json.dumps(report))
    selected, known = _reconciliation_plan(
        (listed, unproven), [date(2026, 11, n) for n in (17, 18, 19)], tmp_path
    )
    assert known.get(listed) == (date(2026, 11, 17), date(2022, 6, 6))
    assert unproven not in known
    assert unproven in selected


def test_daily_no_event_requests_only_new_session_when_recently_reconciled(
    tmp_path, monkeypatch
):
    import json
    from data_ingestion import (
        market_update as service,
        market_universe,
        market_corporate_actions,
        price_projection_store,
    )

    first, previous, target = (date(2026, 9, n) for n in (16, 17, 18))
    code = "600519.SH"
    report = {
        "provider": "tushare",
        "target_date": previous.isoformat(),
        "securities": [
            {
                "security_code": code,
                "status": "updated",
                "audit": {
                    "reconciliation_completed": True,
                    "reconciliation_start": first.isoformat(),
                },
            }
        ],
    }
    (tmp_path / "market_update_previous.json").write_text(json.dumps(report))
    monkeypatch.setattr(service, "_sessions", lambda *_: [first, previous, target])
    monkeypatch.setattr(
        market_universe,
        "_tushare_universe",
        lambda *_: ({code: {"asset_type": "a_share"}}, 0),
    )
    monkeypatch.setattr(
        service,
        "_stored_dates",
        lambda _: {mode: {first, previous} for mode in ("raw", "qfq", "bfq")},
    )
    monkeypatch.setattr(
        market_corporate_actions, "_daily_action_check", lambda *_: ("unchanged", ())
    )
    monkeypatch.setattr(
        price_projection_store,
        "_read_incremental_state",
        lambda _: [[(first,)], [(first,)], [(first,)]],
    )
    calls = []
    monkeypatch.setattr(
        service,
        "_collect_one",
        lambda *args, **kwargs: calls.append((args, kwargs)) or ("updated", None),
    )
    result = service._update_market_history(
        service.MarketUpdateRequest(target, first, (code,), False),
        "tushare",
        report_dir=tmp_path,
    )
    assert result.status == "complete"
    assert calls[0][0][2:4] == (target, target)
    assert calls[0][1]["incremental_state"][0] == previous


def test_failed_event_signal_is_pending_and_never_writes(tmp_path, monkeypatch):
    from data_ingestion import (
        market_update as service,
        market_universe,
        market_corporate_actions,
        price_projection_store,
    )

    previous, target = date(2026, 9, 17), date(2026, 9, 18)
    code = "600519.SH"
    monkeypatch.setattr(service, "_sessions", lambda *_: [previous, target])
    monkeypatch.setattr(
        market_universe,
        "_tushare_universe",
        lambda *_: ({code: {"asset_type": "a_share"}}, 0),
    )
    monkeypatch.setattr(
        service,
        "_stored_dates",
        lambda _: {mode: {previous} for mode in ("raw", "qfq", "bfq")},
    )
    monkeypatch.setattr(
        market_corporate_actions,
        "_daily_action_check",
        lambda *_: (_ for _ in ()).throw(ValueError("failure")),
    )
    monkeypatch.setattr(
        price_projection_store,
        "_read_incremental_state",
        lambda _: [],
    )
    monkeypatch.setattr(
        service, "_collect_one", lambda *a, **kw: pytest.fail("must not write")
    )
    result = service._update_market_history(
        service.MarketUpdateRequest(target, previous, (code,), False),
        "tushare",
        report_dir=tmp_path,
    )
    assert result.securities[0].status == "pending"
    assert result.securities[0].reason == "action_signal_unavailable"


def test_reconciliation_detects_changed_middle_history(monkeypatch):
    from decimal import Decimal
    from data_ingestion import market_update, db_config

    dates = [date(2026, 9, n) for n in (16, 17, 18)]
    stored = [
        {
            "stock_code": "600519.SH",
            "trade_date": day,
            "open_price": Decimal("10"),
            "high_price": Decimal("10"),
            "low_price": Decimal("10"),
            "close_price": Decimal("10"),
            "volume": Decimal("1"),
            "amount": Decimal("1"),
        }
        for day in dates
    ]
    monkeypatch.setattr(db_config, "execute_query", lambda *_: stored)
    rows = {mode: [dict(row) for row in stored] for mode in ("none", "front", "back")}
    rows["front"][1]["close_price"] = Decimal("9")
    assert market_update._history_differences("600519.SH", rows) == {
        "raw": 0,
        "qfq": 1,
        "bfq": 0,
    }


def test_event_refresh_covers_existing_window_and_records_reconciliation(
    tmp_path, monkeypatch
):
    import json
    from pathlib import Path
    from data_ingestion import (
        market_update as service,
        market_universe,
        market_corporate_actions,
        price_projection_store,
    )

    first, previous, target = (date(2026, 9, n) for n in (16, 17, 18))
    code = "600519.SH"
    regular = "600520.SH"
    monkeypatch.setattr(service, "_sessions", lambda *_: [first, previous, target])
    monkeypatch.setattr(
        market_universe,
        "_tushare_universe",
        lambda *_: (
            {item: {"asset_type": "a_share"} for item in (code, regular)},
            0,
        ),
    )
    monkeypatch.setattr(
        service,
        "_stored_dates",
        lambda _: {mode: {first, previous} for mode in ("raw", "qfq", "bfq")},
    )
    monkeypatch.setattr(
        service,
        "_reconciliation_plan",
        lambda *_: ({code}, {regular: (target, first)}),
    )
    monkeypatch.setattr(
        market_corporate_actions,
        "_daily_action_check",
        lambda _transport, selected, *_: (
            ("refresh", (target,)) if selected == code else ("unchanged", ())
        ),
    )
    monkeypatch.setattr(
        price_projection_store,
        "_read_incremental_state",
        lambda _: [[(first,)], [(first,)], [(first,)]],
    )
    calls = []
    monkeypatch.setattr(
        service,
        "_collect_one",
        lambda *args, **kwargs: calls.append((args, kwargs)) or ("updated", None),
    )
    result = service._update_market_history(
        service.MarketUpdateRequest(target, first, (code, regular), False),
        "tushare",
        report_dir=tmp_path,
    )
    assert result.status == "complete"
    assert [call[0][1] for call in calls] == [regular, code]
    assert calls[-1][0][2:4] == (first, target)
    assert "observed_full_state" in calls[-1][1]
    report = json.loads(Path(result.report_path).read_text())
    audit = next(
        row["audit"] for row in report["securities"] if row["security_code"] == code
    )
    assert audit["refresh_reason"] == "event_or_factor"
    assert audit["reconciliation_completed"] is True
    assert audit["reconciliation_start"] == first.isoformat()
    assert report["universe"]["history_maintenance"]["completed"] == 1
    assert report["universe"]["history_maintenance"]["attempted"] == 1
    assert report["universe"]["history_maintenance"]["required_attempted"] == 1
    assert report["universe"]["history_maintenance"]["backlog"] == 0


def test_missing_factor_with_verified_stock_suspension_is_not_failure(
    tmp_path, monkeypatch
):
    from data_ingestion import (
        market_update as service,
        market_universe,
        market_corporate_actions,
        price_projection_store,
    )

    monkeypatch.setattr(service, "_persist_suspension_days", lambda *_: True)

    previous, target = date(2026, 9, 17), date(2026, 9, 18)
    code = "600519.SH"
    monkeypatch.setattr(service, "_sessions", lambda *_: [previous, target])
    monkeypatch.setattr(
        market_universe,
        "_tushare_universe",
        lambda *_: ({code: {"asset_type": "a_share"}}, 0),
    )
    monkeypatch.setattr(
        service,
        "_observe_and_reconcile_suspensions",
        lambda transport, code, days: frozenset(days),
    )
    monkeypatch.setattr(
        service,
        "_stored_dates",
        lambda _: {mode: {previous} for mode in ("raw", "qfq", "bfq")},
    )
    monkeypatch.setattr(price_projection_store, "_read_incremental_state", lambda _: [])
    monkeypatch.setattr(
        market_corporate_actions,
        "_daily_action_check",
        lambda *_: (_ for _ in ()).throw(ValueError("factor_response_incomplete")),
    )
    monkeypatch.setattr(
        service, "_collect_one", lambda *a, **kw: pytest.fail("must not write")
    )
    result = service._update_market_history(
        service.MarketUpdateRequest(target, previous, (code,), False),
        "tushare",
        report_dir=tmp_path,
    )
    assert result.securities[0].status == "suspended"


def test_failed_reconciliation_rotates_to_other_securities(tmp_path):
    import json
    from data_ingestion.market_update import _reconciliation_plan

    codes = tuple(f"{n:06}.SZ" for n in range(40))
    days = [date(2026, 9, n) for n in range(1, 22)]
    payload = {
        "provider": "tushare",
        "target_date": days[-1].isoformat(),
        "securities": [
            {
                "security_code": code,
                "status": "failed",
                "audit": {
                    "reconciliation_attempted": True,
                    "reconciliation_completed": False,
                },
            }
            for code in codes[:2]
        ],
    }
    (tmp_path / "market_update_failed.json").write_text(json.dumps(payload))
    selected, known = _reconciliation_plan(codes, days, tmp_path)
    assert selected == set(codes[2:4])
    assert not known


def test_reconciliation_becomes_due_after_twenty_sessions(tmp_path):
    import json
    from data_ingestion.market_update import _reconciliation_plan

    days = [date(2026, 9, n) for n in range(1, 23)]
    payload = {
        "provider": "tushare",
        "target_date": days[0].isoformat(),
        "securities": [
            {
                "security_code": "600519.SH",
                "status": "updated",
                "audit": {
                    "reconciliation_completed": True,
                    "reconciliation_start": days[0].isoformat(),
                },
            }
        ],
    }
    (tmp_path / "market_update_old.json").write_text(json.dumps(payload))
    selected, known = _reconciliation_plan(("600519.SH",), days, tmp_path)
    assert selected == {"600519.SH"}
    assert known["600519.SH"][0] == days[0]


def test_history_maintenance_prioritizes_required_and_deduplicates_due():
    from data_ingestion.market_update import _history_maintenance_plan

    selected, backlog = _history_maintenance_plan(
        required=("600001.SH", "600002.SH"),
        due=("600002.SH", "600003.SH", "600004.SH"),
        limit=2,
    )

    assert selected == ("600001.SH", "600002.SH")
    assert backlog == ("600003.SH", "600004.SH")


@pytest.mark.parametrize(
    ("universe_size", "expected"), [(0, 0), (1, 1), (20, 1), (21, 2), (40, 2)]
)
def test_history_maintenance_limit_uses_ceil_one_twentieth(universe_size, expected):
    from data_ingestion.market_update import _history_maintenance_limit

    assert _history_maintenance_limit(universe_size) == expected


def test_reconciliation_round_covers_every_security_with_restart(tmp_path):
    import json
    from data_ingestion.market_update import _reconciliation_plan

    codes = tuple(f"{n:06}.SZ" for n in range(40))
    seen = set()
    for target_day in range(1, 21):
        sessions = [date(2026, 9, n) for n in range(1, target_day + 1)]
        selected, _ = _reconciliation_plan(codes, sessions, tmp_path)
        assert not (selected & seen)
        seen.update(selected)
        report = {
            "provider": "tushare",
            "target_date": sessions[-1].isoformat(),
            "securities": [
                {
                    "security_code": code,
                    "status": "updated",
                    "audit": {
                        "reconciliation_attempted": True,
                        "reconciliation_completed": True,
                        "reconciliation_start": "2026-09-01",
                    },
                }
                for code in selected
            ],
        }
        (tmp_path / f"market_update_{target_day}.json").write_text(json.dumps(report))
    assert seen == set(codes)


def test_daily_rerun_with_complete_target_does_not_fetch_five_years(
    tmp_path, monkeypatch
):
    import json
    from data_ingestion import (
        market_update as service,
        market_universe,
        price_projection_store,
    )

    first, target = date(2026, 9, 17), date(2026, 9, 18)
    code = "600519.SH"
    report = {
        "provider": "tushare",
        "target_date": target.isoformat(),
        "securities": [
            {
                "security_code": code,
                "status": "updated",
                "audit": {
                    "reconciliation_completed": True,
                    "reconciliation_start": first.isoformat(),
                },
            }
        ],
    }
    (tmp_path / "market_update_recent.json").write_text(json.dumps(report))
    monkeypatch.setattr(service, "_sessions", lambda *_: [first, target])
    monkeypatch.setattr(
        market_universe,
        "_tushare_universe",
        lambda *_: ({code: {"asset_type": "a_share"}}, 0),
    )
    monkeypatch.setattr(
        service,
        "_stored_dates",
        lambda _: {mode: {first, target} for mode in ("raw", "qfq", "bfq")},
    )
    monkeypatch.setattr(
        price_projection_store,
        "_read_incremental_state",
        lambda _: pytest.fail("unnecessary history read for completed target day"),
    )
    monkeypatch.setattr(
        service,
        "_collect_one",
        lambda *a, **kw: pytest.fail("unnecessary history download"),
    )
    result = service._update_market_history(
        service.MarketUpdateRequest(target, first, (code,), False),
        "tushare",
        report_dir=tmp_path,
    )
    assert result.status == "partial"
    assert result.securities[0].status == "pending"
    assert result.securities[0].reason == "stock_ratio_same_day_unverified"


def test_daily_update_processes_regular_missing_days_before_scheduled_reconciliation(
    tmp_path, monkeypatch
):
    from data_ingestion import market_universe, market_update

    first, target = date(2026, 9, 17), date(2026, 9, 18)
    due, regular = "000001.SZ", "000002.SZ"
    monkeypatch.setattr(market_update, "_sessions", lambda *_: [first, target])
    monkeypatch.setattr(
        market_universe,
        "_tushare_universe",
        lambda *_: ({code: {"asset_type": "a_share"} for code in (due, regular)}, 0),
    )
    monkeypatch.setattr(
        market_update,
        "_stored_dates",
        lambda _: {mode: set() for mode in ("raw", "qfq", "bfq")},
    )
    monkeypatch.setattr(
        market_update,
        "_reconciliation_plan",
        lambda *_: ({due}, {}),
    )
    seen = []
    monkeypatch.setattr(
        market_update,
        "_collect_one",
        lambda _, code, *args, **kwargs: seen.append(code) or ("updated", None),
    )
    market_update._update_market_history(
        market_update.MarketUpdateRequest(target, first, (due, regular), False),
        "tushare",
        report_dir=tmp_path,
    )
    assert set(seen) == {regular, due}
    assert len(seen) == 2


def test_scheduled_reconciliation_runs_after_daily_increment_for_all_codes(
    tmp_path, monkeypatch
):
    import json
    from pathlib import Path
    from datetime import datetime
    from data_ingestion import (
        market_corporate_actions,
        market_universe,
        market_update,
        price_projection_store,
    )

    first, target = date(2026, 9, 17), date(2026, 9, 18)
    due, regular = "000001.SZ", "000002.SZ"
    state = [
        [(first, None, "ts_stk_factor_pro_v1", datetime(2026, 9, 17))] for _ in range(3)
    ]
    monkeypatch.setattr(market_update, "_sessions", lambda *_: [first, target])
    monkeypatch.setattr(
        market_universe,
        "_tushare_universe",
        lambda *_: ({code: {"asset_type": "a_share"} for code in (due, regular)}, 0),
    )
    monkeypatch.setattr(
        market_update,
        "_stored_codes",
        lambda codes, *_: tuple(
            (code, {mode: {first} for mode in ("raw", "qfq", "bfq")}) for code in codes
        ),
    )
    monkeypatch.setattr(
        market_update,
        "_reconciliation_plan",
        lambda *_: ({due}, {regular: (target, first)}),
    )
    monkeypatch.setattr(
        market_corporate_actions,
        "_daily_action_check",
        lambda *_: ("unchanged", ()),
    )
    monkeypatch.setattr(
        price_projection_store, "_read_incremental_state", lambda *_: state
    )
    calls = []

    def collect(_provider, code, start, end, *args, **kwargs):
        calls.append((code, kwargs.get("audit", {}).get("refresh_reason"), start, end))
        return "updated", None

    monkeypatch.setattr(market_update, "_collect_one", collect)
    result = market_update._update_market_history(
        market_update.MarketUpdateRequest(target, first, (due, regular), False),
        "tushare",
        report_dir=tmp_path,
    )

    daily_calls = calls[:-1]
    assert {code for code, *_ in daily_calls} == {due, regular}
    assert calls[-1] == (due, "scheduled_reconciliation", first, target)
    assert sum(code == due for code, *_ in calls) == 2
    assert result.status == "complete"
    report = json.loads(Path(result.report_path).read_text())
    maintenance = report["universe"]["history_maintenance"]
    assert maintenance["scheduled_due"] == 1
    assert maintenance["attempted"] == maintenance["completed"] == 1
    assert maintenance["backlog"] == 0
    assert maintenance["downstream_scan_status"] == "not_evaluated"


def test_scheduled_reconciliation_soft_budget_keeps_due_in_backlog(
    tmp_path, monkeypatch
):
    import json
    from pathlib import Path
    from data_ingestion import market_universe, market_update

    target = date(2026, 9, 18)
    code = "600519.SH"
    monkeypatch.setattr(market_update, "_sessions", lambda *_: [target])
    monkeypatch.setattr(
        market_universe,
        "_tushare_universe",
        lambda *_: ({code: {"asset_type": "a_share"}}, 0),
    )
    monkeypatch.setattr(
        market_update,
        "_stored_dates",
        lambda _: {mode: {target} for mode in ("raw", "qfq", "bfq")},
    )
    monkeypatch.setattr(market_update, "_reconciliation_plan", lambda *_: ({code}, {}))
    monkeypatch.setattr(market_update.time, "monotonic", iter((0, 0, 61, 61)).__next__)
    monkeypatch.setattr(
        market_update,
        "_collect_one",
        lambda *args, **kwargs: pytest.fail("soft budget must defer history work"),
    )

    result = market_update._update_market_history(
        market_update.MarketUpdateRequest(target, target, (code,), False),
        "tushare",
        report_dir=tmp_path,
    )

    report = json.loads(Path(result.report_path).read_text())
    maintenance = report["universe"]["history_maintenance"]
    assert maintenance["attempted"] == 0
    assert maintenance["completed"] == 0
    assert maintenance["backlog"] == maintenance["scheduled_due"] == 1


def test_failed_history_stage_preserves_daily_commit_and_reports_backlog(
    tmp_path, monkeypatch
):
    import json
    from datetime import datetime
    from pathlib import Path
    from data_ingestion import (
        market_corporate_actions,
        market_universe,
        market_update,
        price_projection_store,
    )

    first, target = date(2026, 9, 17), date(2026, 9, 18)
    code = "600519.SH"
    state = [
        [(first, None, "ts_stk_factor_pro_v1", datetime(2026, 9, 17))] for _ in range(3)
    ]
    monkeypatch.setattr(market_update, "_sessions", lambda *_: [first, target])
    monkeypatch.setattr(
        market_universe,
        "_tushare_universe",
        lambda *_: ({code: {"asset_type": "a_share"}}, 0),
    )
    monkeypatch.setattr(
        market_update,
        "_stored_codes",
        lambda codes, *_: ((code, {mode: {first} for mode in ("raw", "qfq", "bfq")}),),
    )
    monkeypatch.setattr(market_update, "_reconciliation_plan", lambda *_: ({code}, {}))
    monkeypatch.setattr(
        market_corporate_actions,
        "_daily_action_check",
        lambda *_: ("unchanged", ()),
    )
    monkeypatch.setattr(
        price_projection_store, "_read_incremental_state", lambda *_: state
    )

    def collect(_provider, _code, _start, _end, *args, **kwargs):
        if kwargs["audit"]["refresh_reason"] == "scheduled_reconciliation":
            return "pending", "provider_batch_incomplete"
        return "updated", None

    monkeypatch.setattr(market_update, "_collect_one", collect)
    result = market_update._update_market_history(
        market_update.MarketUpdateRequest(target, first, (code,), False),
        "tushare",
        report_dir=tmp_path,
    )

    report = json.loads(Path(result.report_path).read_text())
    security = report["securities"][0]
    maintenance = report["universe"]["history_maintenance"]
    assert security["status"] == "pending"
    assert security["reason"] == "provider_batch_incomplete"
    assert security["audit"]["daily_update_status"] == "updated"
    assert security["audit"]["reconciliation_completed"] is False
    assert maintenance["attempted"] == 1
    assert maintenance["completed"] == 0
    assert maintenance["backlog"] == 1


@pytest.mark.parametrize("gap_verified", [True, False])
def test_daily_increment_uses_completed_full_report_for_old_suspension_gap(
    tmp_path, monkeypatch, gap_verified
):
    from data_ingestion import (
        market_corporate_actions,
        market_universe,
        market_update,
        price_projection_store,
    )

    first, old_gap, previous, target = (date(2026, 11, day) for day in (16, 17, 18, 19))
    code = "000007.SZ"
    monkeypatch.setattr(
        market_update, "_sessions", lambda *_: [first, old_gap, previous, target]
    )
    monkeypatch.setattr(
        market_universe,
        "_tushare_universe",
        lambda *_: ({code: {"asset_type": "a_share", "list_date": first}}, 0),
    )
    monkeypatch.setattr(
        market_universe, "_save_universe_snapshot", lambda *_: tmp_path / "snapshot"
    )
    monkeypatch.setattr(
        market_universe,
        "_read_universe_snapshot",
        lambda *_: {"securities": {code: {}}, "quality": {"status": "passed"}},
    )
    monkeypatch.setattr(market_universe, "_cleanup_universe_snapshots", lambda *_: 0)
    monkeypatch.setattr(
        market_update,
        "_stored_dates_batch",
        lambda _: {code: {mode: {first, previous} for mode in ("raw", "qfq", "bfq")}},
    )
    monkeypatch.setattr(
        market_update,
        "_reconciliation_plan",
        lambda *_: (set(), {code: (previous if gap_verified else first, first)}),
    )
    monkeypatch.setattr(
        market_universe,
        "_suspended_codes",
        lambda *_: (
            pytest.fail("old verified suspension must not be fetched again")
            if gap_verified
            else set()
        ),
    )
    monkeypatch.setattr(
        price_projection_store, "_read_incremental_state", lambda *_: "state"
    )
    monkeypatch.setattr(
        market_corporate_actions, "_daily_action_check", lambda *_: ("unchanged", ())
    )
    collected = []
    monkeypatch.setattr(
        market_update,
        "_collect_one",
        lambda *args, **kwargs: collected.append((args, kwargs)) or ("updated", None),
    )
    result = market_update._update_market_history(
        market_update.MarketUpdateRequest(target, first, None, False),
        "tushare",
        report_dir=tmp_path,
    )
    if gap_verified:
        assert result.status == "complete"
        assert collected[0][0][2:4] == (target, target)
        assert collected[0][1]["incremental_state"][0] == previous
    else:
        assert result.status == "partial"
        assert result.securities[0].reason == "history_backfill_requires_explicit_scope"
        assert collected == []


def test_daily_rerun_skips_complete_target_with_verified_old_suspensions(
    tmp_path, monkeypatch
):
    from data_ingestion import market_universe, market_update, price_projection_store

    first, old_gap, previous, target = (date(2026, 11, day) for day in (16, 17, 18, 19))
    code = "000007.SZ"
    monkeypatch.setattr(
        market_update, "_sessions", lambda *_: [first, old_gap, previous, target]
    )
    monkeypatch.setattr(
        market_universe,
        "_tushare_universe",
        lambda *_: ({code: {"asset_type": "a_share", "list_date": first}}, 0),
    )
    monkeypatch.setattr(
        market_update,
        "_stored_dates",
        lambda *_: {mode: {first, previous, target} for mode in ("raw", "qfq", "bfq")},
    )
    monkeypatch.setattr(
        market_update,
        "_reconciliation_plan",
        lambda *_: (set(), {code: (target, first)}),
    )
    monkeypatch.setattr(
        price_projection_store,
        "_read_incremental_state",
        lambda *_: pytest.fail("verified same-day history must not be read again"),
    )
    monkeypatch.setattr(
        market_update,
        "_collect_one",
        lambda *args, **kwargs: pytest.fail(
            "verified same-day history must not download"
        ),
    )
    result = market_update._update_market_history(
        market_update.MarketUpdateRequest(target, first, (code,), False),
        "tushare",
        report_dir=tmp_path,
    )
    assert result.status == "partial"
    assert result.securities[0].status == "pending"
    assert result.securities[0].reason == "stock_ratio_same_day_unverified"


def test_explicit_source_revision_forces_full_refresh_of_same_day(
    tmp_path, monkeypatch
):
    from data_ingestion import market_universe, market_update, price_projection_store

    first, target = date(2026, 11, 17), date(2026, 11, 19)
    code = "000582.SZ"
    monkeypatch.setattr(market_update, "_sessions", lambda *_: [first, target])
    monkeypatch.setattr(
        market_universe,
        "_tushare_universe",
        lambda *_: ({code: {"asset_type": "a_share", "list_date": first}}, 0),
    )
    monkeypatch.setattr(
        market_update,
        "_stored_dates",
        lambda *_: {mode: {first, target} for mode in ("raw", "qfq", "bfq")},
    )
    monkeypatch.setattr(
        market_update,
        "_reconciliation_plan",
        lambda *_: (set(), {code: (target, first)}),
    )
    monkeypatch.setattr(
        price_projection_store, "_read_incremental_state", lambda *_: "current_state"
    )
    calls = []
    monkeypatch.setattr(
        market_update,
        "_collect_one",
        lambda *args, **kwargs: calls.append((args, kwargs)) or ("updated", None),
    )
    result = market_update._update_market_history(
        market_update.MarketUpdateRequest(target, first, (code,), False, True),
        "tushare",
        report_dir=tmp_path,
    )
    assert result.status == "complete"
    assert calls[0][0][2:4] == (first, target)
    assert calls[0][1]["observed_full_state"] == "current_state"


def test_forced_full_refresh_rejects_automatic_or_preview_scope():
    from data_ingestion.market_update import MarketUpdateRequest, _update_market_history

    target = date(2026, 11, 19)
    for codes, dry_run in ((None, False), (("000582.SZ",), True)):
        with pytest.raises(ValueError, match="scope_rejected"):
            _update_market_history(
                MarketUpdateRequest(target, target, codes, dry_run, True), "tushare"
            )


def test_auto_update_reports_basic_universe_quality_and_can_complete(
    monkeypatch, tmp_path
):
    import json
    from data_ingestion import market_universe, market_update

    target = date(2026, 9, 18)
    assets = {"600519.SH": {"asset_type": "a_share", "list_date": date(2001, 8, 27)}}
    monkeypatch.setattr(market_universe, "_tushare_universe", lambda *_: (assets, 0))
    monkeypatch.setattr(
        market_universe,
        "_save_universe_snapshot",
        lambda *_: tmp_path / "snapshot.json",
    )
    monkeypatch.setattr(
        market_universe,
        "_read_universe_snapshot",
        lambda *_: {
            "quality": {"status": "passed", "counts": {"stock_sh": 1}},
            "securities": assets,
        },
    )
    monkeypatch.setattr(market_universe, "_cleanup_universe_snapshots", lambda *_: None)
    monkeypatch.setattr(market_update, "_sessions", lambda *_: [target])
    monkeypatch.setattr(
        market_update, "_stored_codes", lambda *_: [("600519.SH", None)]
    )
    monkeypatch.setattr(
        market_update,
        "_stored_dates",
        lambda *_: {"raw": set(), "qfq": set(), "bfq": set()},
    )
    monkeypatch.setattr(
        market_update, "_collect_one", lambda *args, **kwargs: ("updated", None)
    )
    result = market_update._update_market_history(
        market_update.MarketUpdateRequest(target, target, None, False),
        "tushare",
        report_dir=tmp_path,
    )
    assert result.status == "complete"
    report = json.loads(open(result.report_path).read())
    assert report["universe"]["quality"]["status"] == "passed"
    assert report["universe"]["historical_membership_complete"] is False


def test_stock_overlap_precision_exception_requires_exact_source_and_values():
    from decimal import Decimal
    from data_ingestion.market_update import _stock_raw_overlap_amount

    stored = {
        "rebuild_source": "ts_stk_factor_pro_v1",
        "open_price": Decimal("10"),
        "high_price": Decimal("11"),
        "low_price": Decimal("9"),
        "close_price": Decimal("10"),
        "volume": Decimal("100"),
        "amount": Decimal("99808960"),
    }
    incoming = {**stored, "amount": Decimal("99808956")}
    assert _stock_raw_overlap_amount(stored, incoming) == Decimal("-4")
    with pytest.raises(ValueError):
        _stock_raw_overlap_amount(
            {**stored, "rebuild_source": "ts_stock_ratio_v1"}, incoming
        )
    with pytest.raises(ValueError):
        _stock_raw_overlap_amount(stored, {**incoming, "volume": Decimal("101")})
    with pytest.raises(ValueError):
        _stock_raw_overlap_amount(stored, {**incoming, "amount": Decimal("99808954")})


def test_stock_overlap_daily_source_requires_exact_amount_and_audits_zero():
    from decimal import Decimal
    from data_ingestion.market_update import _stock_raw_overlap_amount

    stored = {
        "rebuild_source": "ts_stock_daily_v1",
        "open_price": Decimal("10"),
        "high_price": Decimal("11"),
        "low_price": Decimal("9"),
        "close_price": Decimal("10"),
        "volume": Decimal("100"),
        "amount": Decimal("99808956"),
    }
    assert _stock_raw_overlap_amount(stored, dict(stored)) == Decimal("0")
    with pytest.raises(ValueError):
        _stock_raw_overlap_amount(stored, {**stored, "amount": Decimal("99808960")})
    with pytest.raises(ValueError):
        _stock_raw_overlap_amount(
            stored, {**stored, "open_price": Decimal("10.000001")}
        )


def test_prepare_stock_ratio_history_keeps_old_raw_and_audits_overlap():
    from decimal import Decimal
    from data_ingestion.market_update import _prepare_stock_ratio_history
    from data_ingestion.tushare_market_provider import _project_stock_from_raw

    old, target = date(2026, 11, 20), date(2026, 11, 26)

    def row(day, source, amount):
        return {
            "stock_code": "600475.SH",
            "trade_date": day.isoformat(),
            "open_price": Decimal("10"),
            "high_price": Decimal("11"),
            "low_price": Decimal("9"),
            "close_price": Decimal("10"),
            "volume": Decimal("100"),
            "amount": Decimal(amount),
            "data_source": "tushare",
            "rebuild_source": source,
            "pre_close": None,
            "suspend_flag": None,
            "turnover_rate": None,
        }

    incoming = [
        row(old, "ts_stock_daily_v1", "99808956"),
        row(target, "ts_stock_daily_v1", "1000"),
    ]
    factors = {old: Decimal("5.3347"), target: Decimal("5.384")}
    batch = _project_stock_from_raw(tuple(incoming), factors, target)
    observed = {
        "none": [
            (
                old,
                Decimal("10"),
                Decimal("11"),
                Decimal("9"),
                Decimal("10"),
                Decimal("100"),
                Decimal("99808960"),
                None,
                None,
                "tushare",
                "ts_stk_factor_pro_v1",
                "batch",
                None,
                "hash",
                "valid",
            )
        ],
        "front": [],
        "back": [],
    }
    result, delta = _prepare_stock_ratio_history(
        "600475.SH", batch, observed, factors, target
    )
    assert result.rows_by_mode["none"][0]["amount"] == Decimal("99808960")
    assert result.rows_by_mode["none"][0]["rebuild_source"] == "ts_stk_factor_pro_v1"
    assert delta == {"2026-11-20": Decimal("-4")}
    with pytest.raises(ValueError):
        _prepare_stock_ratio_history(
            "600475.SH", batch, observed, {target: Decimal("5.384")}, target
        )
    bad = {
        **observed,
        "none": [
            tuple(
                list(observed["none"][0][:6])
                + [Decimal("99808940")]
                + list(observed["none"][0][7:])
            )
        ],
    }
    with pytest.raises(ValueError):
        _prepare_stock_ratio_history("600475.SH", batch, bad, factors, target)


def test_stock_ratio_collection_connects_snapshot_factors_and_atomic_writer(
    monkeypatch,
):
    from decimal import Decimal
    from data_ingestion import market_update as update
    from data_ingestion import price_projection_store as store
    from data_ingestion import tushare_market_provider as provider
    from data_ingestion.tushare_market_provider import _project_stock_from_raw

    day = date(2026, 11, 26)
    raw = {
        "stock_code": "600475.SH",
        "trade_date": day.isoformat(),
        "open_price": Decimal("10"),
        "high_price": Decimal("11"),
        "low_price": Decimal("9"),
        "close_price": Decimal("10"),
        "volume": Decimal("100"),
        "amount": Decimal("1000"),
        "data_source": "tushare",
        "rebuild_source": "ts_stock_daily_v1",
        "pre_close": None,
        "suspend_flag": None,
        "turnover_rate": None,
    }
    factors = {day: Decimal("2")}
    batch = _project_stock_from_raw((raw,), factors, day)
    batch.provenance["stock_factor_values"] = {day.isoformat(): "2"}
    snapshot = {"none": [], "front": [], "back": []}
    calls = []
    monkeypatch.setattr(store, "_read_stock_ratio_state", lambda code: snapshot)
    monkeypatch.setattr(
        provider,
        "_fetch_stock_history_factors",
        lambda transport, code, start, target: factors,
    )
    monkeypatch.setattr(
        store,
        "_write_stock_ratio_transaction",
        lambda rows, q, h, f, s: calls.append((rows, q, h, f, s)) or 3,
    )
    audit = {}
    assert update._collect_stock_ratio_candidate(
        "600475.SH", batch, day, object(), audit
    ) == ("updated", None)
    assert len(calls) == 1 and calls[0][1:3] == (day, day)
    assert audit["ratio_rows_affected"] == 3
    monkeypatch.setattr(
        provider,
        "_fetch_stock_history_factors",
        lambda *a: (_ for _ in ()).throw(ValueError("factor_coverage_invalid")),
    )
    assert update._collect_stock_ratio_candidate(
        "600475.SH", batch, day, object(), {}
    ) == ("pending", "stock_ratio_evidence_incomplete")
    assert len(calls) == 1
    batch.provenance["stock_factor_values"] = {day.isoformat(): "3"}
    monkeypatch.setattr(provider, "_fetch_stock_history_factors", lambda *a: factors)
    assert update._collect_stock_ratio_candidate(
        "600475.SH", batch, day, object(), {}
    ) == ("pending", "stock_ratio_evidence_incomplete")
    assert len(calls) == 1


def test_collect_one_dispatches_daily_factor_batch_only_after_validation(monkeypatch):
    from decimal import Decimal
    from data_ingestion import market_update as update, db_config
    from data_ingestion.tushare_market_provider import _project_stock_from_raw

    day = date(2026, 11, 26)
    row = {
        "stock_code": "600475.SH",
        "trade_date": day.isoformat(),
        "open_price": Decimal("10"),
        "high_price": Decimal("11"),
        "low_price": Decimal("9"),
        "close_price": Decimal("10"),
        "volume": Decimal("100"),
        "amount": Decimal("1000"),
        "data_source": "tushare",
        "rebuild_source": "ts_stock_daily_v1",
        "pre_close": None,
        "suspend_flag": None,
        "turnover_rate": None,
    }
    batch = _project_stock_from_raw((row,), {day: Decimal("2")}, day)
    batch.provenance["source_interface"] = "daily+adj_factor"
    monkeypatch.setattr(
        db_config, "_connection_options", lambda: {"database": "ai_quant_sys_tushare"}
    )
    calls = []
    monkeypatch.setattr(
        update,
        "_collect_stock_ratio_candidate",
        lambda code, b, t, transport, audit: (
            calls.append((code, b, t)) or ("updated", None)
        ),
    )
    assert update._collect_one(
        "tushare",
        "600475.SH",
        day,
        day,
        "a_share",
        expected_days=(day,),
        audit={},
        prefetched_batch=batch,
    ) == ("updated", None)
    assert len(calls) == 1


def test_ratio_daily_candidate_queues_existing_and_missing_targets():
    from data_ingestion.market_update import _ratio_daily_candidate

    previous, target = date(2026, 11, 20), date(2026, 11, 26)

    class Cache:
        sessions = (previous, target)

        def __init__(self):
            self.calls = []

        def batch_for(self, code, asset_type, start, end, *, confirmed_suspensions):
            self.calls.append((start, end))
            return "candidate"

    cache = Cache()
    assert (
        _ratio_daily_candidate(cache, "600475.SH", previous, target, ()) == "candidate"
    )
    assert _ratio_daily_candidate(cache, "600475.SH", target, target, ()) == "candidate"
    assert cache.calls == [(previous, target), (target, target)]
    assert (
        _ratio_daily_candidate(cache, "600475.SH", date(2026, 11, 19), target, ())
        is None
    )


@pytest.mark.parametrize("outcome", ["updated", "unchanged"])
@pytest.mark.parametrize("budget_exceeded", [False, True])
@pytest.mark.parametrize("with_report", [False, True])
def test_ratio_market_daily_routes_bounded_repairs_through_maintenance(
    tmp_path, monkeypatch, outcome, budget_exceeded, with_report
):
    from data_ingestion import (
        market_update,
        market_universe,
        market_daily_batch,
        market_suspension_store,
    )
    from data_ingestion.market_provider import MarketBatch

    previous, target = date(2026, 11, 20), date(2026, 11, 26)
    codes = tuple(f"{n:06d}.SZ" for n in range(1, 101))
    assets = {code: {"asset_type": "a_share", "list_date": previous} for code in codes}
    monkeypatch.setattr(market_update, "_sessions", lambda *_: [previous, target])
    monkeypatch.setattr(market_universe, "_tushare_universe", lambda *_: (assets, 0))
    monkeypatch.setattr(
        market_universe, "_save_universe_snapshot", lambda *_: tmp_path / "snapshot"
    )
    monkeypatch.setattr(
        market_universe,
        "_read_universe_snapshot",
        lambda *_: {"securities": assets, "quality": {"status": "passed"}},
    )
    monkeypatch.setattr(market_universe, "_cleanup_universe_snapshots", lambda *_: 0)
    monkeypatch.setattr(market_universe, "_suspended_codes", lambda *_: set())
    monkeypatch.setattr(
        market_suspension_store,
        "read_confirmed_suspension_dates",
        lambda codes, *_: {code: frozenset() for code in codes},
    )
    monkeypatch.setattr(market_update, "_reconciliation_plan", lambda *_: (set(), {}))
    monkeypatch.setattr(
        market_update,
        "_stored_codes",
        lambda selected, _: iter(
            (code, {mode: {previous} for mode in ("raw", "qfq", "bfq")})
            for code in selected
        ),
    )

    class Cache:
        sessions = (previous, target)
        stock_rows = {previous: {c: {} for c in codes}, target: {c: {} for c in codes}}
        stock_factors = {}
        fund_rows = {}

        def batch_for(self, code, asset, start, end, **kwargs):
            return MarketBatch(
                code,
                start,
                end,
                {
                    mode: [
                        {"stock_code": code, "trade_date": str(d)}
                        for d in (previous, target)
                    ]
                    for mode in ("none", "front", "back")
                },
                provenance={"source_interface": "daily+adj_factor"},
            )

    monkeypatch.setattr(
        market_daily_batch, "prefetch_daily_market", lambda *a, **k: Cache()
    )
    monkeypatch.setattr(
        market_update, "_daily_batch_prior_changes", lambda candidates: {}
    )
    collected = []
    from types import SimpleNamespace

    clock = {"now": 0.0}
    monkeypatch.setattr(
        market_update, "time", SimpleNamespace(monotonic=lambda: clock["now"])
    )

    def collect(*args, **kwargs):
        collected.append(kwargs)
        if budget_exceeded:
            clock["now"] += 61
        return outcome, None

    monkeypatch.setattr(market_update, "_collect_one", collect)
    result = market_update._update_market_history(
        market_update.MarketUpdateRequest(target, previous, None, False),
        "tushare",
        report_dir=tmp_path if with_report else None,
    )
    expected = 1 if budget_exceeded else 5
    assert len(collected) == expected
    assert all(
        x["prefetched_batch"].provenance["source_interface"] == "daily+adj_factor"
        for x in collected
    )
    assert sum(x.status == outcome for x in result.securities) == expected
    assert sum(x.status == "pending" for x in result.securities) == 100 - expected
    assert all(
        item.missing_dates == (target,)
        for item in result.securities
        if item.status == "pending"
    )
    if with_report:
        import json
        from pathlib import Path

        report = json.loads(Path(result.report_path).read_text())
        assert (
            report["universe"]["history_maintenance"]["required_repair_unfinished"]
            == 100 - expected
        )


def test_prepare_ratio_history_preserves_existing_track_turnover_values():
    from decimal import Decimal
    from data_ingestion.market_update import _prepare_stock_ratio_history
    from data_ingestion.tushare_market_provider import _project_stock_from_raw

    day = date(2026, 11, 26)
    row = {
        "stock_code": "600475.SH",
        "trade_date": day.isoformat(),
        "open_price": Decimal("10"),
        "high_price": Decimal("11"),
        "low_price": Decimal("9"),
        "close_price": Decimal("10"),
        "volume": Decimal("100"),
        "amount": Decimal("1000"),
        "data_source": "tushare",
        "rebuild_source": "ts_stock_daily_v1",
        "pre_close": None,
        "suspend_flag": None,
        "turnover_rate": None,
    }
    factors = {day: Decimal("2")}
    batch = _project_stock_from_raw((row,), factors, day)
    observed = {
        "none": [
            (
                day,
                Decimal("10"),
                Decimal("11"),
                Decimal("9"),
                Decimal("10"),
                Decimal("100"),
                Decimal("1000"),
                None,
                None,
                "tushare",
                "ts_stock_daily_v1",
                "batch",
                None,
                "hash",
                "valid",
            )
        ]
    }
    for mode, value in [("front", Decimal("0.12")), ("back", Decimal("0.13"))]:
        r = batch.rows_by_mode[mode][0]
        observed[mode] = [
            (
                day,
                r["open_price"],
                r["high_price"],
                r["low_price"],
                r["close_price"],
                r["volume"],
                r["amount"],
                value,
                None,
                "ts_stk_factor_pro_v1",
                "batch",
                None,
                "hash",
                "valid",
            )
        ]
    result, _ = _prepare_stock_ratio_history("600475.SH", batch, observed, factors, day)
    assert result.rows_by_mode["front"][0]["turnover_rate"] == Decimal("0.12")
    assert result.rows_by_mode["back"][0]["turnover_rate"] == Decimal("0.13")


def test_collect_one_ratio_required_uses_bounded_daily_source(monkeypatch):
    from decimal import Decimal
    from data_ingestion import market_update as update, market_daily_batch, db_config
    from data_ingestion.tushare_market_provider import _project_stock_from_raw

    day = date(2026, 11, 26)
    row = {
        "stock_code": "600475.SH",
        "trade_date": day.isoformat(),
        "open_price": Decimal("10"),
        "high_price": Decimal("11"),
        "low_price": Decimal("9"),
        "close_price": Decimal("10"),
        "volume": Decimal("100"),
        "amount": Decimal("1000"),
        "data_source": "tushare",
        "rebuild_source": "ts_stock_daily_v1",
        "pre_close": None,
        "suspend_flag": None,
        "turnover_rate": None,
    }
    batch = _project_stock_from_raw((row,), {day: Decimal("2")}, day)
    batch.provenance["source_interface"] = "daily+adj_factor"
    monkeypatch.setattr(
        db_config, "_connection_options", lambda: {"database": "ai_quant_sys_tushare"}
    )
    requested = []
    monkeypatch.setattr(
        market_daily_batch,
        "_fetch_single_stock_ratio",
        lambda transport, code, days, **kw: requested.append((code, days)) or batch,
    )
    monkeypatch.setattr(
        update, "_collect_stock_ratio_candidate", lambda *a: ("updated", None)
    )
    assert update._collect_one(
        "tushare",
        "600475.SH",
        day,
        day,
        "a_share",
        expected_days=(day,),
        audit={},
        stock_ratio_required=True,
    ) == ("updated", None)
    assert requested == [("600475.SH", (day,))]


def test_ratio_reuses_proven_old_qfq_anchor_only_for_homogeneous_window():
    from decimal import Decimal
    from data_ingestion.market_update import _select_stock_ratio_anchor

    old, target = date(2026, 11, 20), date(2026, 11, 26)
    factors = {old: Decimal("5.384"), target: Decimal("5.384")}
    qfq = [
        (
            old,
            1,
            1,
            1,
            1,
            1,
            1,
            None,
            old,
            "ts_stock_ratio_v1",
            "batch",
            None,
            "hash",
            "valid",
        )
    ]
    assert _select_stock_ratio_anchor(qfq, factors, target) == old
    assert (
        _select_stock_ratio_anchor(
            qfq, {old: Decimal("5.3347"), target: Decimal("5.384")}, target
        )
        == target
    )
    assert (
        _select_stock_ratio_anchor(
            [(*qfq[0][:9], "ts_stk_factor_pro_v1", *qfq[0][10:])], factors, target
        )
        == target
    )
    assert _select_stock_ratio_anchor([], factors, target) == target


def test_stock_ratio_collection_reuses_inventory_and_commits_atomically_offline(
    monkeypatch,
):
    from decimal import Decimal
    from data_ingestion import (
        market_update as update,
        price_projection_store as store,
        tushare_market_provider as provider,
    )

    old, target = date(2026, 11, 20), date(2026, 11, 26)

    def row(day, source, amount):
        return {
            "stock_code": "600475.SH",
            "trade_date": day.isoformat(),
            "open_price": Decimal("10"),
            "high_price": Decimal("11"),
            "low_price": Decimal("9"),
            "close_price": Decimal("10"),
            "volume": Decimal("100"),
            "amount": Decimal(amount),
            "data_source": "tushare",
            "rebuild_source": source,
            "pre_close": None,
            "suspend_flag": None,
            "turnover_rate": None,
        }

    batch = provider._project_stock_from_raw(
        (
            row(old, "ts_stock_daily_v1", "99808956"),
            row(target, "ts_stock_daily_v1", "1000"),
        ),
        {old: Decimal("2"), target: Decimal("2")},
        target,
    )
    batch.provenance["stock_factor_values"] = {
        old.isoformat(): "2",
        target.isoformat(): "2",
    }
    snapshot = {
        "none": [
            (
                old,
                Decimal("10"),
                Decimal("11"),
                Decimal("9"),
                Decimal("10"),
                Decimal("100"),
                Decimal("99808960"),
                None,
                None,
                "tushare",
                "ts_stk_factor_pro_v1",
                "batch",
                None,
                "hash",
                "valid",
            )
        ],
        "front": [],
        "back": [],
    }
    events = []

    class Cursor:
        def __init__(self):
            self.i = 0

        def execute(self, query, params):
            self.mode = ("none", "front", "back")[self.i]
            self.i += 1
            events.append(("read", query))

        def fetchall(self):
            return snapshot[self.mode]

        def executemany(self, query, values):
            events.append(("write", query, values))

        def close(self):
            pass

    class Connection:
        def cursor(self):
            return Cursor()

        def commit(self):
            events.append(("commit",))

        def rollback(self):
            events.append(("rollback",))

        def close(self):
            pass

    monkeypatch.setattr(store, "get_connection", lambda: Connection())
    monkeypatch.setattr(
        provider,
        "_fetch_stock_history_factors",
        lambda *a: {old: Decimal("2"), target: Decimal("2")},
    )
    audit = {}
    assert update._collect_stock_ratio_candidate(
        "600475.SH", batch, target, object(), audit
    ) == ("updated", None)
    assert audit["ratio_raw_amount_differences"] == {old.isoformat(): "-4"}
    raw_write = next(
        e for e in events if e[0] == "write" and "trade_stock_daily_raw" in e[1]
    )
    assert [r[1] for r in raw_write[2]] == [target.isoformat()]
    assert len([e for e in events if e[0] == "read" and "FOR UPDATE" in e[1]]) == 3
    assert ("commit",) in events and ("rollback",) not in events


def test_required_ratio_reconciliation_prioritizes_oldest_completed():
    from data_ingestion.market_update import _order_required_reconciliation

    target = date(2026, 11, 26)
    older = date(2026, 11, 19)
    required = {"000001.SZ": {}, "000002.SZ": {}, "000003.SZ": {}}
    known = {"000001.SZ": (target, older), "000002.SZ": (older, older)}
    assert _order_required_reconciliation(required, known) == (
        "000003.SZ",
        "000002.SZ",
        "000001.SZ",
    )


def test_unchanged_completed_reconciliation_is_recorded_for_fair_rotation(tmp_path):
    import json
    from data_ingestion.market_update import _reconciliation_plan

    day = date(2026, 11, 26)
    report = {
        "provider": "tushare",
        "target_date": day.isoformat(),
        "securities": [
            {
                "security_code": "000001.SZ",
                "status": "unchanged",
                "audit": {
                    "reconciliation_attempted": True,
                    "reconciliation_completed": True,
                    "reconciliation_start": "2021-11-26",
                },
            }
        ],
    }
    (tmp_path / "market_update_test.json").write_text(json.dumps(report))
    _, known = _reconciliation_plan(("000001.SZ",), (day,), tmp_path)
    assert known["000001.SZ"] == (day, date(2021, 11, 26))


def test_ratio_diff_audits_new_rows_values_and_metadata_separately():
    from decimal import Decimal
    from data_ingestion.market_update import _stock_ratio_diff_summary
    from data_ingestion.tushare_market_provider import _project_stock_from_raw

    old, target = date(2026, 11, 20), date(2026, 11, 26)

    def row(day, source):
        return {
            "stock_code": "600475.SH",
            "trade_date": day.isoformat(),
            "open_price": Decimal("10"),
            "high_price": Decimal("11"),
            "low_price": Decimal("9"),
            "close_price": Decimal("10"),
            "volume": Decimal("100"),
            "amount": Decimal("1000"),
            "data_source": "tushare",
            "rebuild_source": source,
            "turnover_rate": None,
        }

    batch = _project_stock_from_raw(
        (row(old, "ts_stk_factor_pro_v1"), row(target, "ts_stock_daily_v1")),
        {old: Decimal("2"), target: Decimal("2")},
        target,
    )
    observed = {"none": [(old,)], "front": [], "back": []}
    for mode in ("front", "back"):
        a = batch.rows_by_mode[mode][0]
        observed[mode] = [
            (
                old,
                a["open_price"],
                a["high_price"],
                a["low_price"],
                a["close_price"],
                a["volume"],
                a["amount"],
                None,
                None,
                "ts_stk_factor_pro_v1",
            )
        ]
    result = _stock_ratio_diff_summary(batch.rows_by_mode, observed, target, target)
    assert result["raw"] == {"inserted": 1, "value_changed": 0, "metadata_changed": 0}
    assert result["qfq"] == {"inserted": 1, "value_changed": 0, "metadata_changed": 1}
    assert result["hfq"] == {"inserted": 1, "value_changed": 0, "metadata_changed": 1}


def test_proven_ratio_same_day_rerun_is_unchanged_without_writes(monkeypatch):
    from decimal import Decimal
    from data_ingestion import (
        market_update as update,
        price_projection_store as store,
        tushare_market_provider as provider,
    )

    day = date(2026, 11, 26)
    raw = {
        "stock_code": "600475.SH",
        "trade_date": day.isoformat(),
        "open_price": Decimal("10"),
        "high_price": Decimal("11"),
        "low_price": Decimal("9"),
        "close_price": Decimal("10"),
        "volume": Decimal("100"),
        "amount": Decimal("1000"),
        "data_source": "tushare",
        "rebuild_source": "ts_stock_daily_v1",
        "pre_close": None,
        "suspend_flag": None,
        "turnover_rate": None,
    }
    factors = {day: Decimal("2")}
    batch = provider._project_stock_from_raw((raw,), factors, day)
    batch.provenance["stock_factor_values"] = {day.isoformat(): "2"}
    snapshot = {
        "none": [
            (
                day,
                Decimal("10"),
                Decimal("11"),
                Decimal("9"),
                Decimal("10"),
                Decimal("100"),
                Decimal("1000"),
                None,
                None,
                "tushare",
                "ts_stock_daily_v1",
                "batch",
                None,
                "hash",
                "valid",
            )
        ]
    }
    for mode in ("front", "back"):
        r = batch.rows_by_mode[mode][0]
        snapshot[mode] = [
            (
                day,
                r["open_price"],
                r["high_price"],
                r["low_price"],
                r["close_price"],
                r["volume"],
                r["amount"],
                None,
                day,
                "ts_stock_ratio_v1",
                "batch",
                None,
                "hash",
                "valid",
            )
        ]
    events = []

    class Cursor:
        def __init__(self):
            self.i = 0

        def execute(self, q, p):
            self.mode = ("none", "front", "back")[self.i]
            self.i += 1

        def fetchall(self):
            return snapshot[self.mode]

        def executemany(self, q, v):
            pytest.fail("unchanged history must not be rewritten")

        def close(self):
            pass

    class Connection:
        def cursor(self):
            return Cursor()

        def commit(self):
            events.append("commit")

        def rollback(self):
            events.append("rollback")

        def close(self):
            pass

    monkeypatch.setattr(store, "get_connection", lambda: Connection())
    monkeypatch.setattr(provider, "_fetch_stock_history_factors", lambda *args: factors)
    audit = {}
    assert update._collect_stock_ratio_candidate(
        "600475.SH", batch, day, object(), audit
    ) == ("unchanged", None)
    assert audit["ratio_rows_affected"] == 0
    assert events == ["commit"]


def test_historical_suspension_checks_respect_shared_soft_budget(tmp_path, monkeypatch):
    from types import SimpleNamespace
    from data_ingestion import market_universe, market_update, market_suspension_store

    days = tuple(date(2026, 11, d) for d in (16, 17, 18, 19, 20))
    first, gap1, gap2, previous, target = days
    code = "000007.SZ"
    assets = {code: {"asset_type": "a_share", "list_date": first}}
    monkeypatch.setattr(market_update, "_sessions", lambda *_: days)
    monkeypatch.setattr(market_universe, "_tushare_universe", lambda *_: (assets, 0))
    monkeypatch.setattr(
        market_universe, "_save_universe_snapshot", lambda *_: tmp_path / "snapshot"
    )
    monkeypatch.setattr(
        market_universe,
        "_read_universe_snapshot",
        lambda *_: {"securities": assets, "quality": {"status": "passed"}},
    )
    monkeypatch.setattr(market_universe, "_cleanup_universe_snapshots", lambda *_: 0)
    monkeypatch.setattr(
        market_update,
        "_stored_dates_batch",
        lambda _: {code: {mode: {first, previous} for mode in ("raw", "qfq", "bfq")}},
    )
    monkeypatch.setattr(market_update, "_reconciliation_plan", lambda *_: (set(), {}))
    monkeypatch.setattr(
        market_suspension_store,
        "read_confirmed_suspension_dates",
        lambda codes, *_: {c: frozenset() for c in codes},
    )
    clock = {"now": 0}
    calls = []
    monkeypatch.setattr(
        market_update, "time", SimpleNamespace(monotonic=lambda: clock["now"])
    )

    def suspended(transport, day):
        calls.append(day)
        clock["now"] = 61
        return {code}

    monkeypatch.setattr(market_universe, "_suspended_codes", suspended)
    monkeypatch.setattr(
        market_update,
        "_collect_one",
        lambda *a, **k: pytest.fail("incomplete evidence must not collect"),
    )
    result = market_update._update_market_history(
        market_update.MarketUpdateRequest(target, first, None, False),
        "tushare",
        report_dir=tmp_path,
    )
    assert calls == [gap1]
    assert result.securities[0].status == "pending"
    assert result.securities[0].reason == "history_maintenance_budget_exhausted"
    assert (
        gap1 in result.securities[0].missing_dates
        and gap2 in result.securities[0].missing_dates
    )


def test_stock_increment_route_requires_unchanged_complete_factors():
    from data_ingestion.market_update import _stock_increment_eligible
    from types import SimpleNamespace

    prior, target = date(2026, 11, 26), date(2026, 11, 30)
    batch = SimpleNamespace(
        provenance={"stock_factor_values": {"2026-11-26": "2.5", "2026-11-30": "2.5"}}
    )
    assert _stock_increment_eligible(batch, prior, target, False)
    assert not _stock_increment_eligible(batch, prior, target, True)
    batch.provenance["stock_factor_values"]["2026-11-30"] = "2.6"
    assert not _stock_increment_eligible(batch, prior, target, False)


def test_stock_increment_overlap_keeps_old_raw_amount_and_rejects_changed_price():
    from types import SimpleNamespace
    from data_ingestion.market_update import _stock_increment_overlap

    prior = date(2026, 11, 26)
    old = (
        prior,
        None,
        "ts_stk_factor_pro_v1",
        datetime(2026, 11, 26),
        10,
        11,
        9,
        10,
        100,
        10000,
    )
    adjusted = (
        prior,
        prior,
        "ts_stock_ratio_v1",
        datetime(2026, 11, 26),
        10,
        11,
        9,
        10,
        100,
        10000,
    )
    row = {
        "trade_date": prior.isoformat(),
        "open_price": 10,
        "high_price": 11,
        "low_price": 9,
        "close_price": 10,
        "volume": 100,
        "amount": 10004,
    }
    batch = SimpleNamespace(
        rows_by_mode={mode: [dict(row)] for mode in ("none", "front", "back")}
    )
    assert _stock_increment_overlap(batch, prior, [[old], [adjusted], [adjusted]]) == 4
    batch.rows_by_mode["front"][0]["close_price"] = 10.01
    with pytest.raises(ValueError, match="raw_overlap_changed"):
        _stock_increment_overlap(batch, prior, [[old], [adjusted], [adjusted]])

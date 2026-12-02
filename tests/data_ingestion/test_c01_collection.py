"""Catch implicit universe expansion, unsafe output and false pending success."""

from datetime import date
import importlib.util
from pathlib import Path
import runpy
import sys

import pytest

from data_ingestion.market_provider import MarketBatch

SCRIPT = Path(__file__).parents[2] / "src/data_ingestion/8-原始行情与复权数据采集.py"


def _module():
    spec = importlib.util.spec_from_file_location("c01_collector", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _invoke(module, args):
    try:
        return getattr(module, "_c01_main", module.main)(args)
    except SystemExit as error:
        return error.code


def test_suspension_lookup_without_target_does_not_query_store(monkeypatch):
    from data_ingestion import market_suspension_store

    module = _module()
    monkeypatch.setattr(
        market_suspension_store,
        "read_confirmed_suspension_dates",
        lambda *args: pytest.fail("a date is required before querying"),
    )
    assert module.get_latest_suspended_codes(["600519.SH"]) == set()


BASE = [
    "--provider",
    "akshare",
    "--stock-code",
    "600519.SH",
    "--start-date",
    "2026-09-17",
    "--end-date",
    "2026-09-18",
    "--dry-run",
]


@pytest.mark.parametrize(
    "arguments",
    [
        [],
        ["--provider", "akshare"],
        [
            "--provider",
            "akshare",
            "--missing-only",
            "--start-date",
            "2026-09-17",
            "--end-date",
            "2026-09-18",
        ],
        BASE + ["--workers", "0"],
        BASE + ["--workers", "3"],
        BASE + ["--stock-code", "510300.OF"],
        BASE + ["--stock-code", "600519.SH"],
        BASE + ["--etf-code", "600519.SH"],
        [
            "--provider",
            "akshare",
            "--stock-code",
            "600519.SH",
            "--start-date",
            "2026-09-18",
            "--end-date",
            "2026-09-17",
        ],
        [
            "--provider",
            "akshare",
            "--stock-code",
            "600519.SH",
            "--start-date",
            "2024-01-01",
            "--end-date",
            "2024-12-31",
        ],
        [
            "--provider",
            "akshare",
            "--stock-code",
            "600519.SH",
            "--start-date",
            "2099-01-01",
            "--end-date",
            "2099-01-02",
        ],
        BASE + sum((["--stock-code", f"{i:06}.SZ"] for i in range(10)), []),
    ],
)
def test_invalid_scope_is_rejected_before_fetch_or_database(monkeypatch, arguments):
    module = _module()

    def denied(*a, **kw):
        pytest.fail("scope_validation_must_precede_io")

    monkeypatch.setattr(module, "AKShareMarketProvider", denied)
    monkeypatch.setattr(module, "execute_query", denied)
    assert _invoke(module, arguments) == 2


def test_live_source_requires_explicit_switch():
    assert _invoke(_module(), BASE) == 2


def _install_provider(monkeypatch, module, *, target=True, error=False):
    calls = []

    class Provider:
        def __init__(self, **kwargs):
            pass

        def fetch_batch(self, code, start, end):
            calls.append((code, start, end))
            if error:
                raise RuntimeError("synthetic_password=do_not_print internal_host")
            rows = [
                dict(
                    stock_code=code,
                    trade_date="2026-09-18" if target else "2026-09-17",
                    open_price=10,
                    high_price=11,
                    low_price=9,
                    close_price=10,
                    volume=100,
                    amount=1000,
                )
            ]
            return MarketBatch(
                code,
                start,
                end,
                rows_by_mode={
                    m: [dict(r) for r in rows] for m in ("none", "front", "back")
                },
            )

    monkeypatch.setenv("C01_RUN_AKSHARE", "1")
    monkeypatch.setattr(module, "AKShareMarketProvider", Provider)
    monkeypatch.setattr(
        module,
        "get_latest_suspended_codes",
        lambda *a: pytest.fail("historical_suspension_query"),
    )
    monkeypatch.setattr(
        module, "get_code_universe", lambda: pytest.fail("implicit_universe")
    )
    return calls


def test_dry_run_fetches_explicit_code_and_never_writes(monkeypatch):
    module = _module()
    calls = _install_provider(monkeypatch, module)
    monkeypatch.setattr(
        module, "write_projection_batch", lambda *a: pytest.fail("dry_run_write")
    )
    assert _invoke(module, BASE) == 0
    assert calls == [("600519.SH", date(2026, 9, 17), date(2026, 9, 18))]


def test_pending_is_nonzero_and_not_accepted_as_suspension(monkeypatch, capsys):
    module = _module()
    _install_provider(monkeypatch, module, target=False)
    assert _invoke(module, BASE) == 2
    assert "pending" in capsys.readouterr().out


def test_internal_exception_is_mapped_without_disclosure(monkeypatch, capsys):
    module = _module()
    _install_provider(monkeypatch, module, error=True)
    assert _invoke(module, BASE) == 1
    output = capsys.readouterr().out
    assert "provider_failed" in output
    assert "do_not_print" not in output
    assert "internal_host" not in output


def test_help_runs_with_no_network_or_database(monkeypatch):
    monkeypatch.setattr(sys, "argv", [str(SCRIPT), "--help"])
    with pytest.raises(SystemExit) as error:
        runpy.run_path(str(SCRIPT), run_name="__main__")
    assert error.value.code == 0


def test_write_requires_mysql_switch_before_fetch(monkeypatch):
    module = _module()
    _install_provider(monkeypatch, module)
    assert _invoke(module, [arg for arg in BASE if arg != "--dry-run"]) == 2


@pytest.mark.parametrize(
    "codes", [["600519.SH"], [f"{i:06}.SZ" for i in range(10)], ["920001.BJ"]]
)
@pytest.mark.parametrize("start", ["2026-09-18", "2025-09-19"])
def test_exact_security_and_date_limits_are_accepted(monkeypatch, codes, start):
    module = _module()
    calls = _install_provider(monkeypatch, module)
    args = [
        "--provider",
        "akshare",
        "--start-date",
        start,
        "--end-date",
        "2026-09-18",
        "--dry-run",
    ]
    for code in codes:
        args += ["--stock-code", code]
    assert _invoke(module, args) == 0
    assert [call[0] for call in calls] == codes
    assert all(
        call[1] == date.fromisoformat(start) and call[2] == date(2026, 9, 18)
        for call in calls
    )


@pytest.mark.parametrize(
    "schema, expected",
    [
        ("ai_quant_sys_tushare_akshare_baseline", 0),
        ("ai_quant_sys_tushare", 2),
        ("ai_quant_sys_tushare_test", 2),
    ],
)
def test_akshare_writes_only_to_temporary_baseline_database(
    monkeypatch, schema, expected
):
    module = _module()
    calls = _install_provider(monkeypatch, module)
    writes = []
    monkeypatch.setenv("C01_RUN_MYSQL", "1")
    monkeypatch.setenv("DATABASE_URL", f"mysql://fixture:fixture@localhost/{schema}")
    monkeypatch.setattr(
        module, "write_projection_batch", lambda *args: (writes.append(args), 3)[1]
    )
    assert _invoke(module, [arg for arg in BASE if arg != "--dry-run"]) == expected
    assert len(calls) == (1 if expected == 0 else 0)
    assert len(writes) == (1 if expected == 0 else 0)


@pytest.mark.parametrize(
    "code,basis", [("600519.SH", None), ("510300.SH", date(2026, 9, 18))]
)
def test_collection_preserves_tushare_source_adjustment_basis(monkeypatch, code, basis):
    module = _module()
    writes = []

    class Provider:
        def fetch_batch(self, code, start, end):
            row = dict(
                stock_code=code,
                trade_date="2026-09-18",
                open_price=10,
                high_price=11,
                low_price=9,
                close_price=10,
                volume=100,
                amount=1000,
            )
            return MarketBatch(
                code,
                start,
                end,
                rows_by_mode={m: [dict(row)] for m in ("none", "front", "back")},
                provenance={
                    "provider": "tushare",
                    "source_adjustment_reference_date": basis,
                },
            )

    monkeypatch.setattr(
        module, "write_projection_batch", lambda rows, asof: (writes.append(asof), 3)[1]
    )
    result = module.run_collection(
        Provider(), [code], date(2026, 9, 17), date(2026, 9, 18), dry_run=False
    )
    assert result.succeeded == 1
    assert writes == [basis]


def test_tushare_cli_explicit_categories_and_per_security_audit(monkeypatch, capsys):
    from data_ingestion import tushare_market_provider as provider_module

    module = _module()
    seen = []

    class Provider:
        def __init__(self, transport, asset_types):
            seen.append(asset_types)
            self._audit = {}

        def fetch_batch(self, code, start, end):
            row = dict(
                stock_code=code,
                trade_date="2026-09-18",
                open_price=10,
                high_price=11,
                low_price=9,
                close_price=10,
                volume=100,
                amount=1000,
            )
            p = {
                "provider": "tushare",
                "source_interface": "stk_factor_pro"
                if code == "600519.SH"
                else "fund_daily+fund_adj",
                "source_reference": None,
                "snapshot_observed_at": "2026-11-17T00:00:00+00:00",
            }
            self._audit[code] = p
            return MarketBatch(
                code,
                start,
                end,
                rows_by_mode={m: [dict(row)] for m in ("none", "front", "back")},
                provenance=p,
            )

    monkeypatch.setattr(provider_module, "TushareMarketProvider", Provider)
    monkeypatch.setenv("C01_RUN_TUSHARE", "1")
    args = [
        "--provider",
        "tushare",
        "--stock-code",
        "600519.SH",
        "--etf-code",
        "510300.SH",
        "--start-date",
        "2026-09-17",
        "--end-date",
        "2026-09-18",
        "--dry-run",
    ]
    assert _invoke(module, args) == 0
    assert seen == [{"600519.SH": "a_share", "510300.SH": "exchange_etf"}]
    output = capsys.readouterr().out
    assert "stk_factor_pro" in output and "fund_daily+fund_adj" in output


def test_partial_write_failure_is_safe_and_never_reported_as_success(
    monkeypatch, capsys
):
    import json

    module = _module()
    _install_provider(monkeypatch, module)
    monkeypatch.setenv("C01_RUN_MYSQL", "1")
    monkeypatch.setenv(
        "DATABASE_URL",
        "mysql://fixture:fixture@localhost/ai_quant_sys_tushare_akshare_baseline",
    )
    completed = []

    def write(rows, basis):
        code = rows["none"][0]["stock_code"]
        if code == "600519.SH":
            raise RuntimeError("synthetic_credential_do_not_print")
        completed.append(code)
        return 3

    monkeypatch.setattr(module, "write_projection_batch", write)
    args = [arg for arg in BASE if arg != "--dry-run"] + ["--stock-code", "510300.SH"]
    assert _invoke(module, args) == 1
    output = capsys.readouterr().out
    result = json.loads(output.splitlines()[-1])
    assert result["status"] == "partial" and (
        result["succeeded"],
        result["failed"],
    ) == (1, 1)
    assert completed == ["510300.SH"]
    assert result["failures"] == [
        {"stock_code": "600519.SH", "safe_error_code": "persistence_failed"}
    ]
    assert "synthetic_credential_do_not_print" not in output

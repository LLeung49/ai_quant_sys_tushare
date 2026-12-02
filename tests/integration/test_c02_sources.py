"""Finite C02 source checks; require explicit MySQL and source switches."""

from datetime import date

import pytest
from test_c01_mysql import database  # noqa: F401

from data_ingestion import db_config
from data_ingestion.market_update import MarketUpdateRequest, _update_market_history


@pytest.mark.mysql
@pytest.mark.akshare
@pytest.mark.parametrize("code", ["600519.SH", "510300.SH"])
def test_akshare_update_and_three_table_readback(code):
    if (
        db_config._connection_options()["database"]
        != "ai_quant_sys_tushare_akshare_baseline"
    ):
        pytest.fail("explicit_akshare_schema_required", pytrace=False)
    request = MarketUpdateRequest(date(2026, 9, 18), date(2026, 9, 17), (code,), False)
    result = _update_market_history(request, "akshare")
    assert result.status == "complete"
    assert result.securities[0].status == "updated"
    queries = (
        "SELECT trade_date FROM trade_stock_daily_raw WHERE stock_code=%s AND trade_date BETWEEN %s AND %s ORDER BY trade_date",
        "SELECT trade_date FROM trade_stock_daily_qfq WHERE stock_code=%s AND trade_date BETWEEN %s AND %s ORDER BY trade_date",
        "SELECT trade_date FROM trade_stock_daily_bfq WHERE stock_code=%s AND trade_date BETWEEN %s AND %s ORDER BY trade_date",
    )
    for query in queries:
        rows = db_config.execute_query(
            query, (code, date(2026, 9, 17), date(2026, 9, 18))
        )
        assert [row["trade_date"] for row in rows] == [
            date(2026, 9, 17),
            date(2026, 9, 18),
        ]


@pytest.mark.mysql
@pytest.mark.tushare
@pytest.mark.parametrize("code", ["600519.SH", "510300.SH"])
def test_tushare_update_and_three_table_readback(code):
    if db_config._connection_options()["database"] != "ai_quant_sys_tushare":
        pytest.fail("explicit_tushare_schema_required", pytrace=False)
    request = MarketUpdateRequest(date(2026, 9, 18), date(2026, 9, 17), (code,), False)
    result = _update_market_history(request, "tushare")
    assert result.status == "complete"
    assert result.securities[0].status == "updated"
    for table in (
        "trade_stock_daily_raw",
        "trade_stock_daily_qfq",
        "trade_stock_daily_bfq",
    ):
        rows = db_config.execute_query(
            f"SELECT trade_date,rebuild_source FROM {table} WHERE stock_code=%s AND trade_date BETWEEN %s AND %s ORDER BY trade_date",
            (code, date(2026, 9, 17), date(2026, 9, 18)),
        )
        assert [row["trade_date"] for row in rows] == [
            date(2026, 9, 17),
            date(2026, 9, 18),
        ]
        assert {row["rebuild_source"] for row in rows} == {
            "ts_stk_factor_pro_v1" if code == "600519.SH" else "ts_fund_ratio_v1"
        }


def _assert_five_year_sql_matches_calendar(provider, code):
    from data_ingestion.market_update import _sessions

    target = date(2026, 9, 18)
    expected = _sessions(provider, target, None)
    assert len(expected) == 1211
    for table in (
        "trade_stock_daily_raw",
        "trade_stock_daily_qfq",
        "trade_stock_daily_bfq",
    ):
        rows = db_config.execute_query(
            f"SELECT trade_date,rebuild_source FROM {table} WHERE stock_code=%s AND trade_date BETWEEN %s AND %s ORDER BY trade_date",
            (code, date(2021, 9, 18), target),
        )
        assert [row["trade_date"] for row in rows] == expected
        if provider == "tushare":
            assert {row["rebuild_source"] for row in rows} == {
                "ts_stk_factor_pro_v1" if code == "600519.SH" else "ts_fund_ratio_v1"
            }


@pytest.mark.mysql
@pytest.mark.akshare
@pytest.mark.parametrize("code", ["600519.SH", "510300.SH"])
def test_akshare_five_year_readback_matches_calendar(code):
    if (
        db_config._connection_options()["database"]
        != "ai_quant_sys_tushare_akshare_baseline"
    ):
        pytest.fail("explicit_akshare_schema_required", pytrace=False)
    _assert_five_year_sql_matches_calendar("akshare", code)


@pytest.mark.mysql
@pytest.mark.tushare
@pytest.mark.parametrize("code", ["600519.SH", "510300.SH"])
def test_tushare_five_year_readback_matches_calendar(code):
    if db_config._connection_options()["database"] != "ai_quant_sys_tushare":
        pytest.fail("explicit_tushare_schema_required", pytrace=False)
    _assert_five_year_sql_matches_calendar("tushare", code)


@pytest.mark.mysql
@pytest.mark.tushare
def test_c01_short_window_rejected_when_five_year_history_exists(capsys):
    import importlib.util
    from pathlib import Path

    if db_config._connection_options()["database"] != "ai_quant_sys_tushare":
        pytest.fail("explicit_tushare_schema_required", pytrace=False)
    sql = "SELECT trade_date,open_price,high_price,low_price,close_price,volume,amount FROM trade_stock_daily_qfq WHERE stock_code=%s ORDER BY trade_date"
    before = db_config.execute_query(sql, ("600519.SH",))
    assert len(before) == 1211
    script = (
        Path(__file__).parents[2] / "src/data_ingestion/8-原始行情与复权数据采集.py"
    )
    spec = importlib.util.spec_from_file_location("c01_guard_after_five_years", script)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    code = module._c01_main(
        [
            "--provider",
            "tushare",
            "--stock-code",
            "600519.SH",
            "--start-date",
            "2026-09-17",
            "--end-date",
            "2026-09-18",
        ]
    )
    output = capsys.readouterr().out
    assert code == 1
    assert "requires_full_reprojection" in output
    after = db_config.execute_query(sql, ("600519.SH",))
    assert after == before


@pytest.mark.mysql
@pytest.mark.tushare
@pytest.mark.parametrize(
    "code,asset", [("600519.SH", "a_share"), ("510300.SH", "exchange_etf")]
)
def test_live_incremental_in_isolated_schema(
    code,
    asset,
    database,  # noqa: F811
    monkeypatch,
    tmp_path,
):
    import json
    import pymysql
    from data_ingestion import market_universe, price_projection_store
    from data_ingestion.tushare_market_provider import TushareMarketProvider
    from data_ingestion.tushare_transport import TushareTransport

    connection, _ = database
    first, previous, target = date(2026, 9, 16), date(2026, 9, 17), date(2026, 9, 18)
    batch = TushareMarketProvider(TushareTransport(), {code: asset}).fetch_batch(
        code, first, previous
    )
    assert batch.is_complete
    price_projection_store.write_projection_batch(
        batch.rows_by_mode, batch.provenance["source_adjustment_reference_date"]
    )
    (tmp_path / "market_update_previous.json").write_text(
        json.dumps(
            {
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
        )
    )
    original_options = db_config._connection_options
    monkeypatch.setattr(
        db_config, "get_connection", lambda: pymysql.connect(**original_options())
    )
    monkeypatch.setattr(
        price_projection_store, "get_connection", db_config.get_connection
    )
    monkeypatch.setattr(
        db_config, "_connection_options", lambda: {"database": "ai_quant_sys_tushare"}
    )
    monkeypatch.setattr(
        market_universe,
        "_tushare_universe",
        lambda *_: ({code: {"asset_type": asset}}, 0),
    )
    result = _update_market_history(
        MarketUpdateRequest(target, first, (code,), False),
        "tushare",
        report_dir=tmp_path,
    )
    assert result.status == "complete"
    report = json.loads(__import__("pathlib").Path(result.report_path).read_text())
    assert report["securities"][0]["audit"]["refresh_reason"] == "daily_incremental"
    assert report["securities"][0]["audit"]["requested_start"] == target.isoformat()
    connection.commit()
    with connection.cursor() as cursor:
        for table in (
            "trade_stock_daily_raw",
            "trade_stock_daily_qfq",
            "trade_stock_daily_bfq",
        ):
            cursor.execute(
                f"SELECT COUNT(*), MAX(trade_date) FROM {table} WHERE stock_code=%s",
                (code,),
            )
            assert cursor.fetchone() == (3, target)
    connection.commit()
    # Losing the durable report must cause a complete reconciliation on retry.
    for path in tmp_path.glob("market_update_*.json"):
        path.unlink()
    reconciled = _update_market_history(
        MarketUpdateRequest(target, first, (code,), False),
        "tushare",
        report_dir=tmp_path,
    )
    assert reconciled.status == "complete"
    report = json.loads(__import__("pathlib").Path(reconciled.report_path).read_text())
    audit = report["securities"][0]["audit"]
    assert audit["reconciliation_completed"] is True
    assert audit["requested_start"] == first.isoformat()
    assert set(audit["reconciliation_difference_counts"]) == {"raw", "qfq", "bfq"}

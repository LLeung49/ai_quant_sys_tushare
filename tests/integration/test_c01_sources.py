"""Fixed two-day live source checks; each requires an explicit source switch."""

from datetime import date
import importlib.util
import json
from pathlib import Path
import re

import akshare as ak
import pytest

from data_ingestion.akshare_market_provider import AKShareMarketProvider


@pytest.mark.akshare
@pytest.mark.parametrize("code", ["600519.SH", "510300.SH"])
def test_akshare_primary_fixed_two_day_three_modes_without_database(code):
    # Explicit fetchers disable the original full-history ETF fallback here.
    # This is primary-source evidence, never a substitute for the DB checkpoint.
    provider = AKShareMarketProvider(
        stock_fetcher=ak.stock_zh_a_hist,
        etf_fetcher=ak.fund_etf_hist_em,
        max_attempts=1,
        request_timeout=10,
    )
    batch = provider.fetch_batch(code, date(2026, 9, 17), date(2026, 9, 18))
    assert batch.is_complete, "primary_source_batch_incomplete"
    expected_interface = (
        "fund_etf_hist_em" if code == "510300.SH" else "stock_zh_a_hist"
    )
    assert batch.provenance["interfaces"] == {
        mode: expected_interface for mode in ("none", "front", "back")
    }
    assert batch.provenance["volume_unit"] == "lot"
    assert batch.provenance["amount_unit"] == "yuan"
    for rows in batch.rows_by_mode.values():
        assert [row["trade_date"] for row in rows] == ["2026-09-17", "2026-09-18"]
        assert {row["stock_code"] for row in rows} == {code}


@pytest.mark.mysql
@pytest.mark.akshare
@pytest.mark.parametrize("code", ["600519.SH", "510300.SH"])
def test_akshare_collection_and_old_sql_in_dedicated_baseline_schema(code):
    from data_ingestion import db_config

    if (
        db_config._connection_options()["database"]
        != "ai_quant_sys_tushare_akshare_baseline"
    ):
        pytest.fail("explicit_akshare_schema_required", pytrace=False)
    connection = db_config.get_connection()
    try:
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT table_name,table_type FROM information_schema.tables WHERE table_schema=DATABASE()"
            )
            existing = dict(cursor.fetchall())
            expected = {
                f"trade_stock_daily_{suffix}": "BASE TABLE"
                for suffix in ("raw", "qfq", "bfq")
            }
            if not existing:
                ddl = (
                    Path(__file__).parents[2] / "sql/001_market_daily_tables.mysql.sql"
                ).read_text()
                ddl = "\n".join(
                    line
                    for line in ddl.splitlines()
                    if not line.lstrip().startswith("--")
                )
                for statement in ddl.split(";"):
                    if statement.strip():
                        cursor.execute(statement)
                connection.commit()
            elif existing != expected:
                pytest.fail("baseline_schema_conflict", pytrace=False)
            # Compare existing physical columns before any market write, not just table names.
            ddl = (
                Path(__file__).parents[2] / "sql/001_market_daily_tables.mysql.sql"
            ).read_text()
            for table, body in re.findall(
                r"CREATE TABLE (\w+) \((.*?)\) ENGINE", ddl, re.S
            ):
                expected_columns = {
                    name: (typ.lower(), "NO" if nullability == "NOT NULL" else "YES")
                    for name, typ, nullability in re.findall(
                        r"^  (\w+) (VARCHAR\(\d+\)|DECIMAL\(\d+,\d+\)|DATETIME\(6\)|DATETIME|DATE|TINYINT|CHAR\(\d+\)) (NOT NULL|NULL)",
                        body,
                        re.M,
                    )
                }
                cursor.execute(
                    "SELECT column_name,column_type,is_nullable FROM information_schema.columns WHERE table_schema=DATABASE() AND table_name=%s",
                    (table,),
                )
                assert {
                    name: (typ.lower(), nullable)
                    for name, typ, nullable in cursor.fetchall()
                } == expected_columns, "baseline_physical_columns_conflict"
        connection.commit()
        script = (
            Path(__file__).parents[2] / "src/data_ingestion/8-原始行情与复权数据采集.py"
        )
        spec = importlib.util.spec_from_file_location("c01_live_baseline", script)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        result = module._c01_main(
            [
                "--provider",
                "akshare",
                "--stock-code",
                code,
                "--start-date",
                "2026-09-17",
                "--end-date",
                "2026-09-18",
                "--workers",
                "1",
            ]
        )
        assert result == 0, "real_baseline_collection_not_complete"
        connection.commit()
        dates = {}
        with connection.cursor() as cursor:
            for suffix in ("raw", "qfq", "bfq"):
                cursor.execute(
                    f"SELECT stock_code,trade_date,open_price,high_price,low_price,close_price,volume FROM trade_stock_daily_{suffix} WHERE stock_code=%s AND trade_date>=%s AND trade_date<=%s ORDER BY trade_date ASC",
                    (code, date(2026, 9, 17), date(2026, 9, 18)),
                )
                rows = cursor.fetchall()
                assert len(rows) == 2
                dates[suffix] = [row[1].isoformat() for row in rows]
                assert all(row[0] == code for row in rows)
        assert dates == {
            suffix: ["2026-09-17", "2026-09-18"] for suffix in ("raw", "qfq", "bfq")
        }
        print(json.dumps({"code": code, "database_readback": "passed", "dates": dates}))
    finally:
        connection.close()


def _prepare_tushare_tables(connection):
    """Only create missing target tables; preserve unrelated existing business tables."""
    ddl = (
        Path(__file__).parents[2] / "sql/001_market_daily_tables.mysql.sql"
    ).read_text()
    ddl = "\n".join(
        line for line in ddl.splitlines() if not line.lstrip().startswith("--")
    )
    definitions = {
        name: (body, statement.strip())
        for statement in ddl.split(";")
        if statement.strip()
        for name, body in re.findall(
            r"CREATE TABLE (\w+) \((.*?)\) ENGINE", statement, re.S
        )
    }
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT table_name,table_type FROM information_schema.tables WHERE table_schema=DATABASE() AND table_name IN ('trade_stock_daily_raw','trade_stock_daily_qfq','trade_stock_daily_bfq')"
        )
        existing = dict(cursor.fetchall())
        for table, (body, statement) in definitions.items():
            if table not in existing:
                continue
            assert existing[table] == "BASE TABLE", "business_table_type_conflict"
            expected = {
                name: (typ.lower(), "NO" if nullable == "NOT NULL" else "YES")
                for name, typ, nullable in re.findall(
                    r"^  (\w+) (VARCHAR\(\d+\)|DECIMAL\(\d+,\d+\)|DATETIME\(6\)|DATETIME|DATE|TINYINT|CHAR\(\d+\)) (NOT NULL|NULL)",
                    body,
                    re.M,
                )
            }
            cursor.execute(
                "SELECT column_name,column_type,is_nullable FROM information_schema.columns WHERE table_schema=DATABASE() AND table_name=%s",
                (table,),
            )
            assert {
                name: (typ.lower(), nullable)
                for name, typ, nullable in cursor.fetchall()
            } == expected, "business_table_columns_conflict"
        for table, (_, statement) in definitions.items():
            if table not in existing:
                cursor.execute(statement)
    connection.commit()


@pytest.mark.mysql
@pytest.mark.tushare
@pytest.mark.parametrize(
    "code,argument", [("600519.SH", "--stock-code"), ("510300.SH", "--etf-code")]
)
def test_tushare_collection_and_old_sql_in_business_schema(code, argument):
    from data_ingestion import db_config

    assert db_config._connection_options()["database"] == "ai_quant_sys_tushare", (
        "explicit_business_schema_required"
    )
    connection = db_config.get_connection()
    try:
        _prepare_tushare_tables(connection)
        script = (
            Path(__file__).parents[2] / "src/data_ingestion/8-原始行情与复权数据采集.py"
        )
        spec = importlib.util.spec_from_file_location("c01_live_tushare", script)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        assert (
            module._c01_main(
                [
                    "--provider",
                    "tushare",
                    argument,
                    code,
                    "--start-date",
                    "2026-09-17",
                    "--end-date",
                    "2026-09-18",
                    "--workers",
                    "1",
                ]
            )
            == 0
        ), "real_tushare_collection_not_complete"
        connection.commit()
        with connection.cursor() as cursor:
            dates = {}
            for suffix in ("raw", "qfq", "bfq"):
                cursor.execute(
                    f"SELECT stock_code,trade_date,open_price,high_price,low_price,close_price,volume FROM trade_stock_daily_{suffix} WHERE stock_code=%s AND trade_date>=%s AND trade_date<=%s ORDER BY trade_date ASC",
                    (code, date(2026, 9, 17), date(2026, 9, 18)),
                )
                rows = cursor.fetchall()
                assert len(rows) == 2
                dates[suffix] = [row[1].isoformat() for row in rows]
                assert all(row[0] == code for row in rows)
            assert dates == {
                suffix: ["2026-09-17", "2026-09-18"] for suffix in ("raw", "qfq", "bfq")
            }
            cursor.execute(
                "SELECT DISTINCT adjustment_asof,rebuild_source FROM trade_stock_daily_qfq WHERE stock_code=%s",
                (code,),
            )
            expected = (
                (None, "ts_stk_factor_pro_v1")
                if argument == "--stock-code"
                else (date(2026, 9, 18), "ts_fund_ratio_v1")
            )
            assert cursor.fetchall() == (expected,)
        print(
            json.dumps(
                {
                    "code": code,
                    "database_readback": "passed",
                    "source_reference": None
                    if argument == "--stock-code"
                    else "2026-09-18",
                    "dates": dates,
                }
            )
        )
    finally:
        connection.close()

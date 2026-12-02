"""C05 isolated physical MySQL compatibility checks."""

from datetime import date
from pathlib import Path

import pytest
import pymysql

from data_ingestion import db_config

pytestmark = pytest.mark.mysql


@pytest.fixture
def industry_database(monkeypatch):
    options = db_config._connection_options().copy()
    if options["database"] not in {"ai_quant_sys_tushare", "ai_quant_sys_tushare_test"}:
        pytest.fail("approved_source_schema_required", pytrace=False)
    schema = "ai_quant_sys_tushare_test"
    options["database"] = schema
    monkeypatch.setattr(db_config, "_connection_options", lambda: options)
    connection = db_config.get_connection()
    with connection.cursor() as cursor:
        cursor.execute("SELECT DATABASE()")
        if cursor.fetchone()[0] != schema:
            connection.close()
            pytest.fail("explicit_test_schema_required", pytrace=False)
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT COUNT(*) FROM information_schema.tables WHERE table_schema=%s",
            (schema,),
        )
        if cursor.fetchone()[0] != 0:
            connection.close()
            pytest.fail("empty_dedicated_test_schema_required", pytrace=False)
        ddl = (
            Path(__file__).parents[2] / "sql/002_sw_industry_members.mysql.sql"
        ).read_text()
        ddl = "\n".join(
            line for line in ddl.splitlines() if not line.lstrip().startswith("--")
        )
        for statement in ddl.split(";"):
            if statement.strip():
                cursor.execute(statement)
    connection.commit()
    yield connection
    with connection.cursor() as cursor:
        for table in (
            "trade_sw_member_history",
            "trade_sw_industry",
            "trade_stock_status",
        ):
            cursor.execute(f"DROP TABLE {table}")
    connection.commit()
    connection.close()


def test_c05_physical_tables_support_old_sql_and_history(industry_database):
    from morning_conference.sector_rotation import industry_meta

    with industry_database.cursor() as cursor:
        cursor.execute(
            "INSERT INTO trade_stock_status(stock_code,stock_name,sector_1,sector_2) VALUES (%s,%s,%s,%s)",
            ("000998.SZ", "隆平高科", "农林牧渔", "种植业"),
        )
        cursor.execute(
            "INSERT INTO trade_sw_industry(classification_version,industry_code,industry_name,industry_level,parent_code,is_published,source_observed_at) VALUES ('SW2021','801016.SI','种植业',2,'801010.SI',1,UTC_TIMESTAMP())"
        )
        cursor.execute(
            "INSERT INTO trade_sw_member_history(classification_version,stock_code,l1_code,l2_code,in_date,out_date,source_observed_at) VALUES ('SW2021','000998.SZ','801010.SI','801016.SI','2024-01-01',NULL,UTC_TIMESTAMP())"
        )
        cursor.execute(
            "INSERT INTO trade_sw_member_history(classification_version,stock_code,l1_code,l2_code,in_date,out_date,source_observed_at) VALUES ('SW2021','600598.SH','801010.SI','801016.SI','2020-01-01','2023-12-31',UTC_TIMESTAMP())"
        )
        cursor.execute(
            "INSERT INTO trade_sw_member_history(classification_version,stock_code,l1_code,l2_code,in_date,out_date,source_observed_at) VALUES ('SW2021','600000.SH','801010.SI','801016.SI','2020-01-01',NULL,'2000-01-01 00:00:00')"
        )
    industry_database.commit()
    assert industry_meta.list_sectors_from_db(2) == ["种植业"]
    assert industry_meta.get_sector_member_codes("种植业", 2) == ["000998.SZ"]
    assert industry_meta.get_industry_map(2) == {"000998.SZ": "种植业"}
    assert industry_meta.list_all_stocks_with_sector(2)[0]["stock_name"] == "隆平高科"
    assert industry_meta.list_sw_members_as_of("801016.SI", date(2026, 11, 19)) == (
        "000998.SZ",
    )
    assert industry_meta.list_sw_members_as_of("801016.SI", date(2023, 12, 30)) == (
        "600598.SH",
    )
    assert industry_meta.list_sw_members_as_of("801016.SI", date(2023, 12, 31)) == ()
    assert industry_meta.list_sw_members_as_of("801016.SI", date(2024, 1, 1)) == (
        "000998.SZ",
    )
    with pytest.raises(RuntimeError, match="history_coverage_unverified"):
        industry_meta.list_sw_members_as_of("801783.SI", date(2024, 1, 1))
    with pytest.raises(RuntimeError, match="history_future_unavailable"):
        industry_meta.list_sw_members_as_of("801016.SI", date(2099, 1, 1))


def test_c05_transaction_rollback_preserves_current_projection(industry_database):
    with industry_database.cursor() as cursor:
        cursor.execute(
            "INSERT INTO trade_stock_status(stock_code,stock_name,sector_1,sector_2) VALUES ('000998.SZ','隆平高科','农林牧渔','种植业')"
        )
    industry_database.commit()
    try:
        with industry_database.cursor() as cursor:
            cursor.execute(
                "UPDATE trade_stock_status SET sector_2='错误行业' WHERE stock_code='000998.SZ'"
            )
            cursor.execute(
                "INSERT INTO trade_stock_status(stock_code) VALUES ('000998.SZ')"
            )
        industry_database.commit()
    except pymysql.MySQLError:
        industry_database.rollback()
    with industry_database.cursor() as cursor:
        cursor.execute(
            "SELECT sector_2 FROM trade_stock_status WHERE stock_code='000998.SZ'"
        )
        assert cursor.fetchone()[0] == "种植业"

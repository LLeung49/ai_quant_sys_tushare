"""C06 physical compatibility in an explicitly empty dedicated test schema."""

from pathlib import Path

import pytest

from data_ingestion import db_config

pytestmark = pytest.mark.mysql

LEGACY_COLUMNS = (
    "sector_name,sector_level,trade_date,change_pct,stock_count,"
    "rise_count,fall_count,flat_count,limit_up,limit_down,top_stock,"
    "top_stock_name,top_stock_pct,open_idx,high_idx,low_idx,close_idx,"
    "total_volume,total_amount,avg_turnover,kline_stock_count"
)


@pytest.fixture
def sector_database(monkeypatch):
    options = db_config._connection_options().copy()
    if options["database"] not in {"ai_quant_sys_tushare", "ai_quant_sys_tushare_test"}:
        pytest.fail("approved_source_schema_required", pytrace=False)
    options["database"] = "ai_quant_sys_tushare_test"
    monkeypatch.setattr(db_config, "_connection_options", lambda: options)
    connection = db_config.get_connection()
    created = False
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT DATABASE()")
            assert cursor.fetchone()[0] == "ai_quant_sys_tushare_test"
            cursor.execute("SHOW TABLES")
            if cursor.fetchall():
                pytest.fail("empty_dedicated_test_schema_required", pytrace=False)
            cursor.execute(
                (
                    Path(__file__).parents[2] / "sql/003_sector_daily.mysql.sql"
                ).read_text()
            )
            created = True
        yield connection
    finally:
        connection.rollback()
        if created:
            with connection.cursor() as cursor:
                cursor.execute("DROP TABLE trade_sector_daily")
            connection.commit()
        connection.close()


def test_sector_physical_columns_nulls_idempotence_and_rollback(sector_database):
    connection = sector_database
    sql = (
        "INSERT INTO trade_sector_daily "
        "(sector_name,sector_level,trade_date,sector_code,classification_version,"
        "data_source,open_idx,high_idx,low_idx,close_idx,coverage_status,source_observed_at) "
        "VALUES ('种植业',2,'2026-11-19','801016.SI','SW2021',"
        "'tushare_sw_daily_v1',1220,1250,1210,1234,'partial','2026-11-25') "
        "ON DUPLICATE KEY UPDATE close_idx=VALUES(close_idx)"
    )
    with connection.cursor() as cursor:
        cursor.execute(sql)
        cursor.execute(sql)
        cursor.execute("SELECT COUNT(*) FROM trade_sector_daily")
        assert cursor.fetchone()[0] == 1
        cursor.execute("SELECT " + LEGACY_COLUMNS + " FROM trade_sector_daily")
        row = cursor.fetchone()
        assert len(row) == 21
        assert row[8] is None and row[9] is None and row[19] is None
        assert row[16] == 1234
        cursor.execute(
            "SELECT trade_date, open_idx, high_idx, low_idx, close_idx, "
            "total_volume, total_amount FROM trade_sector_daily "
            "WHERE sector_name=%s AND sector_level=%s AND trade_date<=%s "
            "ORDER BY trade_date DESC LIMIT 350",
            ("种植业", 2, "2026-11-19"),
        )
        assert cursor.fetchone()[4] == 1234
    connection.commit()
    with connection.cursor() as cursor:
        cursor.execute("UPDATE trade_sector_daily SET close_idx=999")
    connection.rollback()
    with connection.cursor() as cursor:
        cursor.execute("SELECT close_idx FROM trade_sector_daily")
        assert cursor.fetchone()[0] == 1234

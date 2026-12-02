"""C06-M01 transaction behavior in the fixed independent test schema."""

from datetime import date, datetime, timezone
from decimal import Decimal
from pathlib import Path

import pytest

from data_ingestion import db_config
from data_ingestion.sw_daily_source import SectorDailyBar
from morning_conference.sector_rotation import sector_market_data as service

pytestmark = pytest.mark.mysql


@pytest.fixture
def sector_window_database(monkeypatch):
    options = db_config._connection_options().copy()
    if options["database"] not in {"ai_quant_sys_tushare", "ai_quant_sys_tushare_test"}:
        pytest.fail("approved_source_schema_required", pytrace=False)
    options["database"] = "ai_quant_sys_tushare_test"
    monkeypatch.setattr(db_config, "_connection_options", lambda: options)
    connection = db_config.get_connection()
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT DATABASE()")
            assert cursor.fetchone()[0] == "ai_quant_sys_tushare_test"
            cursor.execute("DROP TABLE IF EXISTS trade_sector_daily")
            cursor.execute(
                (
                    Path(__file__).parents[2] / "sql/003_sector_daily.mysql.sql"
                ).read_text()
            )
        connection.commit()
        yield connection
    finally:
        connection.rollback()
        with connection.cursor() as cursor:
            cursor.execute("DROP TABLE IF EXISTS trade_sector_daily")
        connection.commit()
        connection.close()


def _bar(day, close):
    return SectorDailyBar(
        "801016.SI",
        "种植业",
        day,
        close,
        close,
        close,
        close,
        Decimal("0"),
        Decimal("100"),
        Decimal("1000"),
        source_observed_at=datetime(2026, 11, 25, tzinfo=timezone.utc),
    )


def _partial_stats():
    return service.SectorDailyStats(
        1,
        0,
        0,
        0,
        0,
        0,
        None,
        None,
        None,
        None,
        "partial",
        ("missing_target_close",),
    )


def test_window_upsert_nulls_range_preservation_and_rollback(sector_window_database):
    connection = sector_window_database
    outside = _bar(date(2026, 8, 18), Decimal("900"))
    target = _bar(date(2026, 11, 19), Decimal("1234"))
    service._persist_rows(
        connection, (outside, target), (_partial_stats(), _partial_stats()), (2, 2)
    )
    service._persist_rows(connection, (target,), (_partial_stats(),), (2,))
    service._readback(connection, (outside, target))
    connection.commit()
    with connection.cursor() as cursor:
        cursor.execute("SELECT COUNT(*) FROM trade_sector_daily")
        assert cursor.fetchone()[0] == 2
        cursor.execute(
            "SELECT total_volume,total_amount,top_stock,kline_stock_count,coverage_status "
            "FROM trade_sector_daily WHERE trade_date='2026-11-19'"
        )
        assert cursor.fetchone() == (
            Decimal("100.000000"),
            Decimal("1000.0000"),
            None,
            0,
            "partial",
        )
        cursor.execute(
            "UPDATE trade_sector_daily SET close_idx=999 WHERE trade_date='2026-11-19'"
        )
    connection.rollback()
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT close_idx FROM trade_sector_daily WHERE trade_date='2026-11-19'"
        )
        assert cursor.fetchone()[0] == Decimal("1234.000000")

"""Physical SQL preservation and locking in the fixed isolated test schema."""

from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

import pymysql
import pytest

from data_ingestion import db_config
from morning_conference.sector_rotation import sector_market_data as service

pytestmark = pytest.mark.mysql
_TABLES = (
    "trade_sector_daily",
    "trade_sw_industry",
    "trade_sw_member_history",
    "trade_stock_daily_qfq",
)


@pytest.fixture
def database():
    options = db_config._connection_options().copy()
    assert options["database"] in {"ai_quant_sys_tushare", "ai_quant_sys_tushare_test"}
    options["database"] = "ai_quant_sys_tushare_test"
    connection = pymysql.connect(**options)
    root = Path(__file__).parents[2]
    created = []
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT DATABASE()")
            assert cursor.fetchone()[0] == "ai_quant_sys_tushare_test"
            cursor.execute("SHOW TABLES")
            existing = {r[0] for r in cursor.fetchall()}
            # Existing test data are never dropped. Work is rolled back; only
            # objects created by this fixture are removed during cleanup.
            for file in (
                "sql/001_market_daily_tables.mysql.sql",
                "sql/002_sw_industry_members.mysql.sql",
                "sql/003_sector_daily.mysql.sql",
            ):
                for ddl in (root / file).read_text().split(";"):
                    if "CREATE TABLE" not in ddl:
                        continue
                    import re

                    name = re.search(
                        r"CREATE TABLE (?:IF NOT EXISTS )?(\w+)", ddl
                    ).group(1)
                    if name in _TABLES and name not in existing:
                        cursor.execute(ddl)
                        created.append(name)
            cursor.execute("SHOW COLUMNS FROM trade_sector_daily")
            assert tuple(r[0] for r in cursor.fetchall()) == service._COLUMNS
        connection.commit()
        yield connection, options
    finally:
        connection.rollback()
        with connection.cursor() as cursor:
            for name in reversed(created):
                cursor.execute("DROP TABLE " + name)
        connection.commit()
        connection.close()


def insert_row(connection):
    row = dict.fromkeys(service._COLUMNS)
    row.update(
        sector_name="C06-M02专用验收行业",
        sector_level=2,
        trade_date=date(2026, 11, 19),
        sector_code="899998.SI",
        classification_version="SW2021",
        data_source="tushare_sw_daily_v1",
        stock_count=3,
        kline_stock_count=1,
        rise_count=1,
        fall_count=0,
        flat_count=0,
        top_stock="000002.SZ",
        top_stock_name="必须保留",
        top_stock_pct=Decimal("1"),
        limit_up=7,
        limit_down=2,
        avg_turnover=Decimal("1.25"),
        coverage_status="partial",
        source_observed_at=datetime(2026, 11, 25),
        open_idx=Decimal("1000"),
        high_idx=Decimal("1001"),
        low_idx=Decimal("999"),
        close_idx=Decimal("1000"),
        change_pct=Decimal("1.2"),
    )
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT COUNT(*) FROM trade_sector_daily WHERE sector_code=%s OR sector_name=%s",
            (row["sector_code"], row["sector_name"]),
        )
        assert cursor.fetchone()[0] == 0, "test_fixture_identity_collision"
        cursor.execute(
            "INSERT INTO trade_sector_daily ("
            + ",".join(service._COLUMNS)
            + ") VALUES ("
            + ",".join(["%s"] * 26)
            + ")",
            tuple(row[c] for c in service._COLUMNS),
        )
    return row


def test_narrow_update_keeps_all_other_columns_nulls_and_rows(database):
    connection, _ = database
    old = insert_row(connection)
    with connection.cursor() as cursor:
        cursor.execute("SELECT COUNT(*) FROM trade_sector_daily")
        count = cursor.fetchone()[0]
    original = service._query(
        connection,
        "SELECT "
        + ",".join(service._COLUMNS)
        + " FROM trade_sector_daily WHERE trade_date=%s ORDER BY sector_code,trade_date",
        (old["trade_date"],),
    )
    # Readback scope includes all same-day rows. This also proves preservation of
    # any pre-existing rows in the independent test schema.
    updates = []
    for row in original:
        new = {c: row[c] for c in service._RECALC_COLUMNS}
        if row["sector_code"] == old["sector_code"]:
            new.update(stock_count=2, kline_stock_count=2, rise_count=2)
        updates.append(
            dict(
                sector_code=row["sector_code"],
                trade_date=row["trade_date"].isoformat(),
                new=new,
            )
        )
    snapshot = dict(rows=original, trade_dates=(old["trade_date"],))
    report = dict(member_statistics=updates, protected_columns_before="same")
    assert service._update_member_statistics(connection, snapshot, report) == "same"
    after = service._query(
        connection,
        "SELECT "
        + ",".join(service._COLUMNS)
        + " FROM trade_sector_daily WHERE sector_code=%s",
        (old["sector_code"],),
    )[0]
    for c in service._COLUMNS:
        if c not in service._RECALC_COLUMNS:
            assert after[c] == old[c]
    assert after["stock_count"] == after["kline_stock_count"] == 2
    assert (
        after["top_stock_name"] == "必须保留"
        and after["limit_up"] == 7
        and after["total_volume"] is None
    )
    snapshot["rows"] = service._query(
        connection,
        "SELECT "
        + ",".join(service._COLUMNS)
        + " FROM trade_sector_daily WHERE trade_date=%s ORDER BY sector_code,trade_date",
        (old["trade_date"],),
    )
    service._update_member_statistics(connection, snapshot, report)
    with connection.cursor() as cursor:
        cursor.execute("SELECT COUNT(*) FROM trade_sector_daily")
        assert cursor.fetchone()[0] == count
    connection.rollback()
    assert not service._query(
        connection,
        "SELECT sector_code FROM trade_sector_daily WHERE sector_code=%s",
        (old["sector_code"],),
    )


def test_transaction_failure_rolls_back_and_source_ranges_block_concurrent_changes(
    database, monkeypatch
):
    connection, options = database
    old = insert_row(connection)
    connection.commit()
    other = pymysql.connect(**options)
    try:
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT * FROM trade_sector_daily WHERE sector_code=%s FOR UPDATE",
                (old["sector_code"],),
            )
        with other.cursor() as cursor:
            cursor.execute("SET innodb_lock_wait_timeout=1")
            with pytest.raises(pymysql.err.OperationalError) as exc:
                cursor.execute(
                    "UPDATE trade_sector_daily SET stock_count=999 WHERE sector_code=%s",
                    (old["sector_code"],),
                )
            assert exc.value.args[0] == 1205
        other.rollback()
        new = {c: old[c] for c in service._RECALC_COLUMNS}
        new["stock_count"] = 2
        actual_query = service._query
        monkeypatch.setattr(service, "_query", lambda *_: [])
        with pytest.raises(RuntimeError, match="recalculation_readback_mismatch"):
            service._update_member_statistics(
                connection,
                dict(rows=[old], trade_dates=(old["trade_date"],)),
                dict(
                    member_statistics=[
                        dict(
                            sector_code=old["sector_code"],
                            trade_date=old["trade_date"].isoformat(),
                            new=new,
                        )
                    ],
                    protected_columns_before="same",
                ),
            )
        connection.rollback()
        monkeypatch.setattr(service, "_query", actual_query)
        assert (
            service._query(
                connection,
                "SELECT stock_count FROM trade_sector_daily WHERE sector_code=%s",
                (old["sector_code"],),
            )[0]["stock_count"]
            == 3
        )
        # An indexed source range share lock must also reject a newly arriving
        # bar; otherwise a matching preview could become stale during execute.
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT * FROM trade_sw_industry WHERE classification_version='C06_M02_TEST' LOCK IN SHARE MODE"
            )
        with other.cursor() as cursor:
            with pytest.raises(pymysql.err.OperationalError) as exc:
                cursor.execute(
                    "INSERT INTO trade_sw_industry (classification_version,industry_code,industry_name,industry_level,source_observed_at) VALUES ('C06_M02_TEST','899998.SI','临时验收',2,NOW())"
                )
            assert exc.value.args[0] == 1205
        other.rollback()
    finally:
        other.close()
        connection.rollback()
        with connection.cursor() as cursor:
            cursor.execute(
                "DELETE FROM trade_sector_daily WHERE sector_code=%s",
                (old["sector_code"],),
            )
        connection.commit()


def test_member_and_price_source_range_locks_reject_concurrent_insertions(database):
    connection, options = database
    other = pymysql.connect(**options)
    try:
        for table, read_sql, insert_sql in (
            (
                "member",
                "SELECT * FROM trade_sw_member_history WHERE classification_version='C06_M02_TEST' LOCK IN SHARE MODE",
                "INSERT INTO trade_sw_member_history (classification_version,stock_code,l1_code,l2_code,in_date,source_observed_at) VALUES ('C06_M02_TEST','899998.SZ','899998.SI','899999.SI','2026-08-19',NOW())",
            ),
            (
                "qfq",
                "SELECT * FROM trade_stock_daily_qfq WHERE stock_code='C06M02.TEST' AND trade_date BETWEEN '2026-08-18' AND '2026-11-19' LOCK IN SHARE MODE",
                "INSERT INTO trade_stock_daily_qfq (stock_code,trade_date,open_price,high_price,low_price,close_price,volume,amount,rebuild_batch_id,rebuild_source,rebuild_fingerprint,rebuild_validation_status) VALUES ('C06M02.TEST','2026-11-19',1,1,1,1,1,1,'C06-M02','fixture','x','valid')",
            ),
        ):
            with connection.cursor() as cursor:
                cursor.execute(read_sql)
            with other.cursor() as cursor:
                cursor.execute("SET innodb_lock_wait_timeout=1")
                with pytest.raises(pymysql.err.OperationalError) as exc:
                    cursor.execute(insert_sql)
                assert exc.value.args[0] == 1205, table
            other.rollback()
            connection.rollback()
    finally:
        other.rollback()
        other.close()
        connection.rollback()

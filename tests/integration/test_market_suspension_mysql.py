"""Opt-in checks isolated to the fixed test schema; never touch existing tables."""

from datetime import date, datetime, timezone
from pathlib import Path

import pytest

pytestmark = pytest.mark.mysql


@pytest.fixture
def database(monkeypatch):
    import pymysql
    from data_ingestion import db_config

    options = db_config._connection_options()
    options["database"] = "ai_quant_sys_tushare_test"
    monkeypatch.setattr(db_config, "_connection_options", lambda: dict(options))
    connection = pymysql.connect(**options)
    owned = []
    tables = (
        "trade_stock_daily_raw",
        "trade_stock_daily_qfq",
        "trade_stock_daily_bfq",
        "trade_security_daily_suspension",
    )
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT DATABASE()")
            assert cursor.fetchone()[0] == "ai_quant_sys_tushare_test"
            cursor.execute(
                "SELECT table_name FROM information_schema.tables WHERE table_schema=DATABASE() AND table_name IN (%s,%s,%s,%s)",
                tables,
            )
            if cursor.fetchall():
                pytest.fail("test_object_already_exists", pytrace=False)
            root = Path(__file__).parents[2]
            statements = []
            for path in (
                "sql/001_market_daily_tables.mysql.sql",
                "sql/005_security_daily_suspension.mysql.sql",
            ):
                text = (root / path).read_text(encoding="utf-8")
                text = "\n".join(
                    line
                    for line in text.splitlines()
                    if not line.lstrip().startswith("--")
                )
                statements.extend(
                    part.strip() for part in text.split(";") if part.strip()
                )
            assert len(statements) == len(tables)
            for table, statement in zip(tables, statements):
                assert statement.startswith(f"CREATE TABLE {table} (")
                cursor.execute(statement)
                owned.append(table)
        connection.commit()
        yield connection
    finally:
        with connection.cursor() as cursor:
            for table in reversed(owned):
                cursor.execute(f"DROP TABLE {table}")
        connection.commit()
        connection.close()


def test_sparse_schema_and_late_price_conflict(database):
    from test_c01_mysql import _tushare_batch
    from data_ingestion import market_suspension_store as store, price_projection_store

    with database.cursor() as cursor:
        cursor.execute(
            "SELECT COLUMN_NAME,COLUMN_TYPE,IS_NULLABLE FROM information_schema.columns WHERE table_schema=DATABASE() AND table_name=%s ORDER BY ORDINAL_POSITION",
            ("trade_security_daily_suspension",),
        )
        assert cursor.fetchall() == (
            ("stock_code", "varchar(16)", "NO"),
            ("trade_date", "date", "NO"),
            ("evidence_status", "enum('confirmed','revoked','conflict')", "NO"),
            ("evidence_source", "varchar(32)", "NO"),
            ("first_confirmed_at", "datetime(6)", "NO"),
            ("last_observed_at", "datetime(6)", "NO"),
            ("resolution_reason", "varchar(64)", "YES"),
        )
        cursor.execute("SHOW INDEX FROM trade_security_daily_suspension")
        indexes = cursor.fetchall()
        assert {(row[2], row[4]) for row in indexes} >= {
            ("PRIMARY", "stock_code"),
            ("PRIMARY", "trade_date"),
            ("idx_suspension_date_status", "trade_date"),
        }
    price_projection_store.write_projection_batch(_tushare_batch(), None)
    # The fixture connection previously read metadata; release its snapshot so
    # it observes the batch committed by the separate writer connection.
    database.commit()
    with database.cursor() as cursor:
        cursor.execute(
            "SELECT * FROM trade_stock_daily_raw ORDER BY stock_code,trade_date"
        )
        raw_before = cursor.fetchall()
        cursor.execute(
            "SELECT * FROM trade_stock_daily_bfq ORDER BY stock_code,trade_date"
        )
        hfq_before = cursor.fetchall()
        cursor.execute(
            "SELECT * FROM trade_stock_daily_qfq ORDER BY stock_code,trade_date"
        )
        qfq_before = cursor.fetchall()
    database.commit()
    target = date(2026, 9, 21)
    observed = datetime(2026, 9, 23, tzinfo=timezone.utc)
    fact = store.ConfirmedSuspension("600519.SH", target, "ts_suspend_d_v1", observed)
    second = store.ConfirmedSuspension(
        "600519.SH", date(2026, 9, 22), "ts_suspend_d_v1", observed
    )
    first = store.persist_confirmed_suspensions(
        (fact, second), target_date=second.trade_date
    )
    assert first.inserted_count == 2
    assert (
        store.persist_confirmed_suspensions(
            (fact, second), target_date=second.trade_date
        ).unchanged_count
        == 2
    )
    with database.cursor() as cursor:
        cursor.execute(
            "SELECT first_confirmed_at,last_observed_at FROM trade_security_daily_suspension WHERE stock_code=%s AND trade_date=%s",
            (fact.stock_code, target),
        )
        assert cursor.fetchone() == (
            observed.replace(tzinfo=None),
            observed.replace(tzinfo=None),
        )
        cursor.execute(
            "SELECT * FROM trade_stock_daily_raw ORDER BY stock_code,trade_date"
        )
        assert cursor.fetchall() == raw_before
        cursor.execute(
            "SELECT * FROM trade_stock_daily_bfq ORDER BY stock_code,trade_date"
        )
        assert cursor.fetchall() == hfq_before
        cursor.execute(
            "SELECT * FROM trade_stock_daily_qfq ORDER BY stock_code,trade_date"
        )
        assert cursor.fetchall() == qfq_before
    database.commit()
    assert store.read_confirmed_suspension_dates((fact.stock_code,), target, target)[
        fact.stock_code
    ] == frozenset({target})
    extended = _tushare_batch()
    for rows in extended.values():
        rows.append(dict(rows[-1], trade_date=target))
    price_projection_store.write_projection_batch(extended, None)
    assert (
        store.read_confirmed_suspension_dates((fact.stock_code,), target, target)[
            fact.stock_code
        ]
        == frozenset()
    )
    assert store.persist_confirmed_suspensions(
        (fact,), target_date=target
    ).conflict_days == (target,)
    database.commit()
    with database.cursor() as cursor:
        cursor.execute(
            "SELECT evidence_status FROM trade_security_daily_suspension WHERE stock_code=%s AND trade_date=%s",
            (fact.stock_code, target),
        )
        assert cursor.fetchone()[0] == "conflict"


def test_same_security_insert_failure_rolls_back_both_days(database, monkeypatch):
    import pymysql
    from test_c01_mysql import _tushare_batch
    from data_ingestion import market_suspension_store as store, price_projection_store

    price_projection_store.write_projection_batch(_tushare_batch(), None)
    observed = datetime(2026, 9, 23, tzinfo=timezone.utc)
    facts = tuple(
        store.ConfirmedSuspension(
            "600519.SH", date(2026, 9, day), "ts_suspend_d_v1", observed
        )
        for day in (21, 22)
    )
    original = pymysql.cursors.Cursor.execute
    calls = []

    def inject(cursor, sql, args=None):
        if sql.startswith("INSERT INTO trade_security_daily_suspension"):
            calls.append(sql)
            if len(calls) == 2:
                return original(
                    cursor,
                    "SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='injected_failure'",
                )
        return original(cursor, sql, args)

    with monkeypatch.context() as injected:
        injected.setattr(pymysql.cursors.Cursor, "execute", inject)
        result = store.persist_confirmed_suspensions(
            facts, target_date=date(2026, 9, 22)
        )
    assert result.reason == "suspension_store_failed"
    assert result.inserted_count == 0
    with database.cursor() as cursor:
        cursor.execute("SELECT COUNT(*) FROM trade_security_daily_suspension")
        assert cursor.fetchone()[0] == 0

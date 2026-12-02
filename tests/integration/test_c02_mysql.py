"""C02 orchestrator failures against the explicitly isolated MySQL schema."""

from datetime import date
from decimal import Decimal
import hashlib
import json

import pytest
from test_c01_mysql import _batch, _contents, _inject_sql_failure

from data_ingestion import market_update, price_projection_store

pytestmark = pytest.mark.mysql

MARKET_TABLES = (
    "trade_stock_daily_raw",
    "trade_stock_daily_qfq",
    "trade_stock_daily_bfq",
)


def _assert_market_tables_absent(cursor, schema):
    cursor.execute(
        "SELECT COUNT(*) FROM information_schema.tables WHERE table_schema=%s AND table_name IN (%s,%s,%s)",
        (schema, *MARKET_TABLES),
    )
    if cursor.fetchone()[0]:
        raise RuntimeError("market_test_tables_already_exist")


@pytest.fixture
def database():
    from pathlib import Path
    from data_ingestion import db_config

    schema = db_config._connection_options()["database"]
    if schema != "ai_quant_sys_tushare_test":
        pytest.fail("explicit_test_schema_required", pytrace=False)
    connection = db_config.get_connection()
    created = []
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT DATABASE()")
            if cursor.fetchone()[0] != schema:
                pytest.fail("physical_test_schema_required", pytrace=False)
            _assert_market_tables_absent(cursor, schema)
            ddl = (
                Path(__file__).parents[2] / "sql/001_market_daily_tables.mysql.sql"
            ).read_text()
            ddl = "\n".join(
                line for line in ddl.splitlines() if not line.lstrip().startswith("--")
            )
            statements = [s for s in ddl.split(";") if s.strip()]
            if len(statements) != len(MARKET_TABLES):
                raise RuntimeError("unexpected_market_test_ddl")
            for table, statement in zip(MARKET_TABLES, statements):
                if not statement.strip().startswith(f"CREATE TABLE {table} ("):
                    raise RuntimeError("unexpected_market_test_ddl")
                cursor.execute(statement)
                created.append(table)
        connection.commit()
        yield connection, schema
    finally:
        with connection.cursor() as cursor:
            for table in reversed(created):
                cursor.execute(f"DROP TABLE {table}")
        connection.commit()
        connection.close()


def _qfq_refresh_args(connection, code="600519.SH"):
    from test_c01_mysql import _tushare_batch

    batch = _tushare_batch(code)
    with connection.cursor() as cursor:
        observed = []
        for query in (
            "SELECT trade_date,NULL,rebuild_source,rebuild_fetched_at FROM trade_stock_daily_raw WHERE stock_code=%s ORDER BY trade_date",
            "SELECT trade_date,adjustment_asof,rebuild_source,rebuild_fetched_at FROM trade_stock_daily_qfq WHERE stock_code=%s ORDER BY trade_date",
            "SELECT trade_date,adjustment_asof,rebuild_source,rebuild_fetched_at FROM trade_stock_daily_bfq WHERE stock_code=%s ORDER BY trade_date",
        ):
            cursor.execute(query, (code,))
            observed.append(list(cursor.fetchall()))
        cursor.execute(
            "SELECT open_price,high_price,low_price,close_price,volume,amount,turnover_rate FROM trade_stock_daily_qfq WHERE stock_code=%s AND trade_date=%s",
            (code, date(2026, 9, 18)),
        )
        overlap = cursor.fetchall()
    connection.commit()
    digest = hashlib.sha256(
        json.dumps(overlap, sort_keys=True, default=str, separators=(",", ":")).encode()
    ).hexdigest()
    qfq = [dict(row) for row in batch["front"]]
    qfq[0]["close_price"] = Decimal("9.999999")
    qfq.append(dict(qfq[-1], trade_date=date(2026, 9, 19)))
    raw = [dict(batch["none"][-1], trade_date=date(2026, 9, 19))]
    hfq = [dict(batch["back"][-1], trade_date=date(2026, 9, 19))]
    return qfq, raw, hfq, observed, {"qfq:2026-09-18": digest}


def _all_rows(connection, table, code="600519.SH"):
    with connection.cursor() as cursor:
        cursor.execute(
            f"SELECT * FROM {table} WHERE stock_code=%s ORDER BY trade_date", (code,)
        )
        rows = cursor.fetchall()
    connection.commit()
    return rows


@pytest.mark.parametrize("failed_mode", ["front", "back"])
def test_update_failure_preserves_existing_three_tracks(
    database,  # noqa: F811
    monkeypatch,
    failed_mode,
):
    connection, _ = database
    price_projection_store.write_projection_batch(_batch(), date(2026, 9, 18))
    before = _contents(connection)
    changed = _batch()
    for rows in changed.values():
        for row in rows:
            row["amount"] = Decimal("10000.0000")
    _inject_sql_failure(monkeypatch, price_projection_store, failed_mode)
    monkeypatch.setattr(
        market_update, "_sessions", lambda *args: [date(2026, 9, 17), date(2026, 9, 18)]
    )

    def collect(*args, **kwargs):
        price_projection_store.write_projection_batch(changed, date(2026, 9, 18))
        return "updated", None

    monkeypatch.setattr(market_update, "_collect_one", collect)
    request = market_update.MarketUpdateRequest(
        date(2026, 9, 18), date(2026, 9, 17), ("600519.SH",), False
    )
    result = market_update._update_market_history(request, "akshare")
    assert result.status == "partial"
    assert result.securities[0].status == "failed"
    assert result.securities[0].reason == "update_failed"
    assert _contents(connection) == before


def test_concurrent_tushare_updates_cannot_overwrite_newer_snapshot(database):  # noqa: F811
    from concurrent.futures import ThreadPoolExecutor
    from test_c01_mysql import _tushare_batch

    connection, _ = database
    old = _tushare_batch()
    new = _tushare_batch()
    for rows in new.values():
        rows.append(dict(rows[-1], trade_date=date(2026, 9, 19)))
    price_projection_store.write_projection_batch(old, None)

    def write(batch):
        try:
            price_projection_store.write_projection_batch(batch, None)
            return "updated"
        except ValueError as exc:
            assert str(exc) == "requires_full_reprojection"
            return "rejected"

    with ThreadPoolExecutor(max_workers=2) as executor:
        older = executor.submit(write, old)
        newer = executor.submit(write, new)
        assert newer.result() == "updated"
        assert older.result() in ("updated", "rejected")
    connection.commit()
    with connection.cursor() as cursor:
        for table in (
            "trade_stock_daily_raw",
            "trade_stock_daily_qfq",
            "trade_stock_daily_bfq",
        ):
            cursor.execute(
                f"SELECT MAX(trade_date), COUNT(*) FROM {table} WHERE stock_code=%s",
                ("600519.SH",),
            )
            assert cursor.fetchone() == (date(2026, 9, 19), 3)
    connection.commit()


def test_concurrent_first_full_writes_never_mix_three_tracks(database):  # noqa: F811
    from concurrent.futures import ThreadPoolExecutor
    import pymysql
    from test_c01_mysql import _tushare_batch

    connection, _ = database
    older = _tushare_batch()
    newer = _tushare_batch()
    for rows in newer.values():
        rows.append(dict(rows[-1], trade_date=date(2026, 9, 19)))

    def attempt(batch):
        try:
            price_projection_store.write_projection_batch(batch, None)
            return "updated"
        except (ValueError, pymysql.err.OperationalError):
            return "rejected"

    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(executor.map(attempt, (older, newer)))
    assert "updated" in results
    connection.commit()
    with connection.cursor() as cursor:
        sets = []
        for table in (
            "trade_stock_daily_raw",
            "trade_stock_daily_qfq",
            "trade_stock_daily_bfq",
        ):
            cursor.execute(
                f"SELECT trade_date FROM {table} WHERE stock_code=%s ORDER BY trade_date",
                ("600519.SH",),
            )
            sets.append(cursor.fetchall())
    connection.commit()
    assert sets[0] == sets[1] == sets[2]
    assert sets[0] in [
        ((date(2026, 9, 17),), (date(2026, 9, 18),)),
        ((date(2026, 9, 17),), (date(2026, 9, 18),), (date(2026, 9, 19),)),
    ]


def test_incremental_append_uses_locked_observed_history(database):  # noqa: F811
    from test_c01_mysql import _tushare_batch

    connection, _ = database
    initial = _tushare_batch()
    price_projection_store.write_projection_batch(initial, None)
    observed = price_projection_store._read_incremental_state("600519.SH")
    incoming = {
        mode: [dict(rows[-1], trade_date=date(2026, 9, 19))]
        for mode, rows in initial.items()
    }
    price_projection_store._write_projection_batch(
        incoming, None, incremental_state=(date(2026, 9, 18), observed)
    )
    with connection.cursor() as cursor:
        for table in (
            "trade_stock_daily_raw",
            "trade_stock_daily_qfq",
            "trade_stock_daily_bfq",
        ):
            cursor.execute(
                f"SELECT COUNT(*), MAX(trade_date) FROM {table} WHERE stock_code=%s",
                ("600519.SH",),
            )
            assert cursor.fetchone() == (3, date(2026, 9, 19))
    connection.commit()
    with pytest.raises(ValueError, match="requires_full_reprojection"):
        price_projection_store._write_projection_batch(
            incoming, None, incremental_state=(date(2026, 9, 18), observed)
        )


@pytest.mark.parametrize("failed_mode", ["front", "back"])
def test_incremental_failure_rolls_back_all_tracks(database, monkeypatch, failed_mode):  # noqa: F811
    from test_c01_mysql import _tushare_batch

    connection, _ = database
    initial = _tushare_batch()
    price_projection_store.write_projection_batch(initial, None)
    before = _contents(connection)
    observed = price_projection_store._read_incremental_state("600519.SH")
    incoming = {
        mode: [dict(rows[-1], trade_date=date(2026, 9, 19))]
        for mode, rows in initial.items()
    }
    _inject_sql_failure(monkeypatch, price_projection_store, failed_mode)
    with pytest.raises(Exception):
        price_projection_store._write_projection_batch(
            incoming, None, incremental_state=(date(2026, 9, 18), observed)
        )
    assert _contents(connection) == before


def test_full_refresh_rejects_changed_history_snapshot(database):  # noqa: F811
    from test_c01_mysql import _tushare_batch

    connection, _ = database
    initial = _tushare_batch()
    price_projection_store.write_projection_batch(initial, None)
    old = price_projection_store._read_incremental_state("600519.SH")
    changed = _tushare_batch()
    for rows in changed.values():
        for row in rows:
            row["amount"] = Decimal("999.0000")
    price_projection_store.write_projection_batch(changed, None)
    before = _contents(connection)
    with pytest.raises(ValueError, match="requires_full_reprojection"):
        price_projection_store._write_projection_batch(
            initial, None, observed_full_state=old
        )
    assert _contents(connection) == before


def test_qfq_refresh_commits_new_tracks_and_preserves_raw_hfq_history(database):  # noqa: F811
    from test_c01_mysql import _tushare_batch

    connection, _ = database
    price_projection_store.write_projection_batch(_tushare_batch(), None)
    raw_before = _all_rows(connection, "trade_stock_daily_raw")
    qfq_before = _all_rows(connection, "trade_stock_daily_qfq")
    hfq_before = _all_rows(connection, "trade_stock_daily_bfq")
    qfq, raw, hfq, observed, digests = _qfq_refresh_args(connection)

    assert (
        price_projection_store._write_qfq_refresh_with_increment(
            qfq, raw, hfq, None, observed, digests
        )
        == 5
    )
    qfq_after = _all_rows(connection, "trade_stock_daily_qfq")
    assert qfq_after[0][5] == Decimal("9.999999")
    assert qfq_after[0][5] != qfq_before[0][5]
    assert _all_rows(connection, "trade_stock_daily_raw")[:-1] == raw_before
    assert _all_rows(connection, "trade_stock_daily_bfq")[:-1] == hfq_before
    for table in (
        "trade_stock_daily_raw",
        "trade_stock_daily_qfq",
        "trade_stock_daily_bfq",
    ):
        rows = _all_rows(connection, table)
        assert [row[1] for row in rows] == [
            date(2026, 9, 17),
            date(2026, 9, 18),
            date(2026, 9, 19),
        ]


def test_qfq_refresh_preserves_history_independently_of_return_count(database):  # noqa: F811
    from test_c01_mysql import _tushare_batch

    connection, _ = database
    price_projection_store.write_projection_batch(_tushare_batch(), None)
    raw_before = _all_rows(connection, "trade_stock_daily_raw")
    qfq_before = _all_rows(connection, "trade_stock_daily_qfq")
    hfq_before = _all_rows(connection, "trade_stock_daily_bfq")
    qfq, raw, hfq, observed, digests = _qfq_refresh_args(connection)
    price_projection_store._write_qfq_refresh_with_increment(
        qfq, raw, hfq, None, observed, digests
    )
    qfq_after = _all_rows(connection, "trade_stock_daily_qfq")
    assert qfq_after[0][5] == Decimal("9.999999")
    assert qfq_after[0][5] != qfq_before[0][5]
    assert _all_rows(connection, "trade_stock_daily_raw")[:-1] == raw_before
    assert _all_rows(connection, "trade_stock_daily_bfq")[:-1] == hfq_before
    for table in MARKET_TABLES:
        assert [row[1] for row in _all_rows(connection, table)] == [
            date(2026, 9, 17),
            date(2026, 9, 18),
            date(2026, 9, 19),
        ]


def test_qfq_refresh_rejects_state_changed_by_second_connection(database):  # noqa: F811
    import pymysql
    from test_c01_mysql import _tushare_batch

    connection, _ = database
    price_projection_store.write_projection_batch(_tushare_batch(), None)
    qfq, raw, hfq, observed, digests = _qfq_refresh_args(connection)
    from data_ingestion.db_config import _connection_options

    second = pymysql.connect(**_connection_options())
    try:
        with second.cursor() as cursor:
            cursor.execute(
                "UPDATE trade_stock_daily_raw SET rebuild_fetched_at=%s WHERE stock_code=%s AND trade_date=%s",
                ("2026-09-18 12:00:00", "600519.SH", date(2026, 9, 17)),
            )
        second.commit()
    finally:
        second.close()
    before = [
        _all_rows(connection, table)
        for table in (
            "trade_stock_daily_raw",
            "trade_stock_daily_qfq",
            "trade_stock_daily_bfq",
        )
    ]

    with pytest.raises(ValueError, match="refresh_state_drift"):
        price_projection_store._write_qfq_refresh_with_increment(
            qfq, raw, hfq, None, observed, digests
        )

    assert before == [
        _all_rows(connection, table)
        for table in (
            "trade_stock_daily_raw",
            "trade_stock_daily_qfq",
            "trade_stock_daily_bfq",
        )
    ]


@pytest.fixture
def suspension_database(database):
    from pathlib import Path

    connection, schema = database
    created = False
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT DATABASE()")
            if cursor.fetchone()[0] != "ai_quant_sys_tushare_test":
                raise RuntimeError("physical_test_schema_required")
            cursor.execute(
                "SELECT COUNT(*) FROM information_schema.tables WHERE table_schema=%s AND table_name=%s",
                (schema, "trade_security_daily_suspension"),
            )
            if cursor.fetchone()[0]:
                raise RuntimeError("suspension_test_table_already_exists")
            ddl = (
                Path(__file__).parents[2]
                / "sql/005_security_daily_suspension.mysql.sql"
            ).read_text()
            cursor.execute(ddl)
            created = True
        connection.commit()
        yield database
    finally:
        if created:
            with connection.cursor() as cursor:
                cursor.execute("DROP TABLE trade_security_daily_suspension")
            connection.commit()


def test_orchestrator_incremental_path_writes_three_tracks(
    suspension_database,
    monkeypatch,
    tmp_path,
):
    import json
    import pymysql
    from types import SimpleNamespace
    from test_c01_mysql import _tushare_batch
    from data_ingestion import (
        db_config,
        market_universe,
        market_corporate_actions,
        market_suspension_store,
        tushare_market_provider,
    )

    connection, _ = suspension_database
    initial = _tushare_batch()
    price_projection_store.write_projection_batch(initial, None)
    previous, target = date(2026, 9, 18), date(2026, 9, 19)
    (tmp_path / "market_update_previous.json").write_text(
        json.dumps(
            {
                "provider": "tushare",
                "target_date": previous.isoformat(),
                "securities": [
                    {
                        "security_code": "600519.SH",
                        "status": "updated",
                        "audit": {
                            "reconciliation_completed": True,
                            "reconciliation_start": "2026-09-17",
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

    def assert_test_schema(cursor):
        cursor.execute("SELECT DATABASE()")
        if cursor.fetchone() != ("ai_quant_sys_tushare_test",):
            raise RuntimeError("physical_test_schema_required")

    monkeypatch.setattr(market_suspension_store, "_assert_schema", assert_test_schema)
    monkeypatch.setattr(
        market_update, "_sessions", lambda *_: [date(2026, 9, 17), previous, target]
    )
    monkeypatch.setattr(
        market_universe,
        "_tushare_universe",
        lambda *_: ({"600519.SH": {"asset_type": "a_share"}}, 0),
    )
    monkeypatch.setattr(
        market_corporate_actions, "_daily_action_check", lambda *_: ("unchanged", ())
    )
    requested = []

    class Provider:
        def __init__(self, *_):
            pass

        def fetch_batch(self, code, start, end):
            requested.append((start, end))
            rows = {
                mode: [dict(items[-1], trade_date=target)]
                for mode, items in initial.items()
            }
            return SimpleNamespace(
                is_complete=True,
                rows_by_mode=rows,
                provenance={"source_adjustment_reference_date": None},
            )

    monkeypatch.setattr(tushare_market_provider, "TushareMarketProvider", Provider)
    result = market_update._update_market_history(
        market_update.MarketUpdateRequest(
            target, date(2026, 9, 17), ("600519.SH",), False
        ),
        "tushare",
        report_dir=tmp_path,
    )
    assert result.status == "complete"
    assert requested == [(target, target)]
    connection.commit()
    with connection.cursor() as cursor:
        for table in (
            "trade_stock_daily_raw",
            "trade_stock_daily_qfq",
            "trade_stock_daily_bfq",
        ):
            cursor.execute(
                f"SELECT COUNT(*), MAX(trade_date) FROM {table} WHERE stock_code=%s",
                ("600519.SH",),
            )
            assert cursor.fetchone() == (3, target)
    connection.commit()


def test_incremental_retry_after_failure_succeeds(database, monkeypatch):  # noqa: F811
    from test_c01_mysql import _tushare_batch

    connection, _ = database
    initial = _tushare_batch()
    price_projection_store.write_projection_batch(initial, None)
    before = _contents(connection)
    observed = price_projection_store._read_incremental_state("600519.SH")
    incoming = {
        mode: [dict(rows[-1], trade_date=date(2026, 9, 19))]
        for mode, rows in initial.items()
    }
    with monkeypatch.context() as injected:
        _inject_sql_failure(injected, price_projection_store, "front")
        with pytest.raises(Exception):
            price_projection_store._write_projection_batch(
                incoming, None, incremental_state=(date(2026, 9, 18), observed)
            )
    assert _contents(connection) == before
    price_projection_store._write_projection_batch(
        incoming, None, incremental_state=(date(2026, 9, 18), observed)
    )
    assert _contents(connection) != before


def _stock_ratio_integration_batch():
    from data_ingestion.tushare_market_provider import _project_stock_from_raw

    first, target = date(2026, 11, 20), date(2026, 11, 26)
    rows = tuple(
        {
            "stock_code": "600475.SH",
            "trade_date": day.isoformat(),
            "open_price": Decimal("10"),
            "high_price": Decimal("11"),
            "low_price": Decimal("9"),
            "close_price": Decimal("10"),
            "volume": Decimal("100"),
            "amount": Decimal("1000"),
            "pre_close": None,
            "suspend_flag": None,
            "turnover_rate": None,
            "data_source": "tushare",
            "rebuild_source": source,
        }
        for day, source in (
            (first, "ts_stk_factor_pro_v1"),
            (target, "ts_stock_daily_v1"),
        )
    )
    factors = {first: Decimal("2"), target: Decimal("2")}
    return _project_stock_from_raw(rows, factors, target), first, target, factors


def test_m04_stock_ratio_mixed_sources_and_distinct_asof_mysql(database):
    connection, _ = database
    batch, first, target, factors = _stock_ratio_integration_batch()
    empty = price_projection_store._read_stock_ratio_state("600475.SH")
    assert all(not rows for rows in empty.values())
    assert (
        price_projection_store._write_stock_ratio_transaction(
            batch.rows_by_mode, first, target, factors, empty
        )
        == 6
    )
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT trade_date,rebuild_source FROM trade_stock_daily_raw WHERE stock_code=%s ORDER BY trade_date",
            ("600475.SH",),
        )
        assert cursor.fetchall() == (
            (first, "ts_stk_factor_pro_v1"),
            (target, "ts_stock_daily_v1"),
        )
        cursor.execute(
            "SELECT DISTINCT adjustment_asof FROM trade_stock_daily_qfq WHERE stock_code=%s",
            ("600475.SH",),
        )
        assert cursor.fetchall() == ((first,),)
        cursor.execute(
            "SELECT DISTINCT adjustment_asof FROM trade_stock_daily_bfq WHERE stock_code=%s",
            ("600475.SH",),
        )
        assert cursor.fetchall() == ((target,),)
    connection.commit()
    before = {
        table: _all_rows(connection, table, "600475.SH") for table in MARKET_TABLES
    }
    observed = price_projection_store._read_stock_ratio_state("600475.SH")
    assert (
        price_projection_store._write_stock_ratio_transaction(
            batch.rows_by_mode, first, target, factors, observed
        )
        == 0
    )
    assert {
        table: _all_rows(connection, table, "600475.SH") for table in MARKET_TABLES
    } == before


def test_m04_stock_ratio_concurrent_metadata_drift_mysql(database):
    connection, _ = database
    batch, first, target, factors = _stock_ratio_integration_batch()
    empty = price_projection_store._read_stock_ratio_state("600475.SH")
    price_projection_store._write_stock_ratio_transaction(
        batch.rows_by_mode, first, target, factors, empty
    )
    stale = price_projection_store._read_stock_ratio_state("600475.SH")
    with connection.cursor() as cursor:
        cursor.execute(
            "UPDATE trade_stock_daily_qfq SET rebuild_fingerprint=%s WHERE stock_code=%s AND trade_date=%s",
            ("b" * 64, "600475.SH", first),
        )
    connection.commit()
    before = {
        table: _all_rows(connection, table, "600475.SH") for table in MARKET_TABLES
    }
    with pytest.raises(ValueError, match="stock_ratio_state_drift"):
        price_projection_store._write_stock_ratio_transaction(
            batch.rows_by_mode, first, target, factors, stale
        )
    assert {
        table: _all_rows(connection, table, "600475.SH") for table in MARKET_TABLES
    } == before


def test_m04_stock_ratio_failed_hfq_rolls_back_all_mysql(database, monkeypatch):
    connection, _ = database
    batch, first, target, factors = _stock_ratio_integration_batch()
    empty = price_projection_store._read_stock_ratio_state("600475.SH")
    _inject_sql_failure(monkeypatch, price_projection_store, "back")
    with pytest.raises(Exception):
        price_projection_store._write_stock_ratio_transaction(
            batch.rows_by_mode, first, target, factors, empty
        )
    assert all(not _all_rows(connection, table, "600475.SH") for table in MARKET_TABLES)

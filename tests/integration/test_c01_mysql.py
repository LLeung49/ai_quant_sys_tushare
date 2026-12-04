"""Opt-in real MySQL checks. Never use SQLite to stand in for physical types."""

from datetime import date
from decimal import Decimal
import hashlib
import json
from pathlib import Path

import pytest
import pymysql

pytestmark = pytest.mark.mysql


@pytest.fixture
def database(monkeypatch):
    from data_ingestion import db_config

    # Check the explicit test schema before any connection/DDL.
    schema = db_config._connection_options()["database"]
    if schema != "ai_quant_sys_tushare_test":
        pytest.fail("explicit_test_schema_required", pytrace=False)
    connection = db_config.get_connection()
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT COUNT(*) FROM information_schema.tables WHERE table_schema=%s "
            "AND table_name IN ('trade_stock_daily_raw','trade_stock_daily_qfq','trade_stock_daily_bfq')",
            (schema,),
        )
        if cursor.fetchone()[0] != 0:
            connection.close()
            pytest.fail("test_market_tables_must_not_exist", pytrace=False)
        ddl = (
            Path(__file__).parents[2] / "sql/001_market_daily_tables.mysql.sql"
        ).read_text()
        # Header comments may contain semicolons; they are not SQL delimiters.
        ddl = "\n".join(
            line for line in ddl.splitlines() if not line.lstrip().startswith("--")
        )
        for statement in ddl.split(";"):
            if statement.strip():
                cursor.execute(statement)
    connection.commit()
    yield connection, schema
    # Only the three tables created above in this explicitly empty test schema.
    with connection.cursor() as cursor:
        for table in (
            "trade_stock_daily_raw",
            "trade_stock_daily_qfq",
            "trade_stock_daily_bfq",
        ):
            cursor.execute(f"DROP TABLE {table}")
    connection.commit()
    connection.close()


def _batch(code="600519.SH"):
    return {
        mode: [
            {
                "stock_code": code,
                "trade_date": date(2026, 9, day),
                "open_price": Decimal("10.123456"),
                "high_price": Decimal("11.123456"),
                "low_price": Decimal("9.123456"),
                "close_price": Decimal("10.123456"),
                "volume": Decimal("123.456789"),
                "amount": Decimal("6789.1234"),
                "data_source": "akshare",
            }
            for day in (17, 18)
        ]
        for mode in ("none", "front", "back")
    }


def _contents(connection):
    result = []
    with connection.cursor() as cursor:
        for suffix in ("raw", "qfq", "bfq"):
            cursor.execute(
                f"SELECT stock_code,trade_date,open_price,high_price,low_price,close_price,volume,amount FROM trade_stock_daily_{suffix} ORDER BY stock_code,trade_date"
            )
            result.append(cursor.fetchall())
    # Release read transaction so subsequent connections see current contents.
    connection.commit()
    return hashlib.sha256(
        json.dumps(result, default=str, sort_keys=True).encode()
    ).hexdigest()


def test_physical_tables_old_select_decimal_and_idempotence(database):
    from data_ingestion.price_projection_store import write_projection_batch

    connection, schema = database
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT table_name,table_type FROM information_schema.tables WHERE table_schema=%s",
            (schema,),
        )
        assert dict(cursor.fetchall()) == {
            "trade_stock_daily_raw": "BASE TABLE",
            "trade_stock_daily_qfq": "BASE TABLE",
            "trade_stock_daily_bfq": "BASE TABLE",
        }
        for suffix, expected in (("raw", 18), ("qfq", 16), ("bfq", 16)):
            table = f"trade_stock_daily_{suffix}"
            cursor.execute(
                "SELECT column_name,column_type,is_nullable FROM information_schema.columns WHERE table_schema=%s AND table_name=%s",
                (schema, table),
            )
            columns = {
                name: (typ.lower(), nullable)
                for name, typ, nullable in cursor.fetchall()
            }
            assert len(columns) == expected
            expected_columns = {
                "stock_code": ("varchar(16)", "NO"),
                "trade_date": ("date", "NO"),
                **{
                    field: ("decimal(20,6)", "NO")
                    for field in (
                        "open_price",
                        "high_price",
                        "low_price",
                        "close_price",
                    )
                },
                "volume": ("decimal(24,6)", "NO"),
                "amount": ("decimal(24,4)", "NO"),
                "rebuild_batch_id": ("varchar(64)", "NO"),
                "rebuild_source": ("varchar(32)", "NO"),
                "rebuild_fetched_at": ("datetime(6)", "YES"),
                "rebuild_fingerprint": ("char(64)", "NO"),
                "rebuild_validation_status": ("varchar(16)", "NO"),
            }
            if suffix == "raw":
                expected_columns.update(
                    {
                        "pre_close": ("decimal(20,6)", "YES"),
                        "suspend_flag": ("tinyint", "YES"),
                        "data_source": ("varchar(32)", "NO"),
                        "ingested_at": ("datetime", "NO"),
                        "updated_at": ("datetime", "NO"),
                    }
                )
            else:
                expected_columns.update(
                    {
                        "turnover_rate": ("decimal(12,4)", "YES"),
                        "adjustment_asof": ("date", "YES"),
                        "refreshed_at": ("datetime", "NO"),
                    }
                )
            assert columns == expected_columns
            cursor.execute(
                "SELECT index_name,column_name FROM information_schema.statistics WHERE table_schema=%s AND table_name=%s ORDER BY index_name,seq_in_index",
                (schema, table),
            )
            indexes = cursor.fetchall()
            assert [column for idx, column in indexes if idx == "PRIMARY"] == [
                "stock_code",
                "trade_date",
            ]
            assert (f"idx_{suffix}_trade_date", "trade_date") in indexes
    connection.commit()
    for code in ("600519.SH", "510300.SH"):
        write_projection_batch(_batch(code), date(2026, 9, 18))
    before = _contents(connection)
    for code in ("600519.SH", "510300.SH"):
        write_projection_batch(_batch(code), date(2026, 9, 18))
    assert _contents(connection) == before
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT stock_code,trade_date,open_price,high_price,low_price,close_price,volume FROM trade_stock_daily_qfq WHERE stock_code=%s AND trade_date>=%s AND trade_date<=%s ORDER BY trade_date ASC",
            ("600519.SH", date(2026, 9, 17), date(2026, 9, 18)),
        )
        rows = cursor.fetchall()
        assert len(rows) == 2
        assert rows[0][5:] == (Decimal("10.123456"), Decimal("123.456789"))
        for suffix in ("raw", "qfq", "bfq"):
            cursor.execute(
                f"SELECT COUNT(*),MIN(amount) FROM trade_stock_daily_{suffix}"
            )
            assert cursor.fetchone() == (4, Decimal("6789.1234"))


@pytest.mark.parametrize("failed_mode", ["front", "back"])
def test_second_or_third_write_failure_rolls_back_all_three(
    database, monkeypatch, failed_mode
):
    from data_ingestion import price_projection_store as store

    connection, _ = database
    store.write_projection_batch(_batch(), date(2026, 9, 18))
    before = _contents(connection)
    _inject_sql_failure(monkeypatch, store, failed_mode)
    changed = _batch()
    for rows in changed.values():
        for row in rows:
            row["amount"] = Decimal("10000.0000")
    with pytest.raises(pymysql.MySQLError) as failure:
        store.write_projection_batch(changed, date(2026, 9, 18))
    assert failure.value.args[0] == 1644
    assert _contents(connection) == before


def _tushare_batch(code="600519.SH"):
    batch = _batch(code)
    for rows in batch.values():
        for row in rows:
            row["data_source"] = "tushare"
            row["rebuild_source"] = (
                "ts_stk_factor_pro_v1" if code == "600519.SH" else "ts_fund_ratio_v1"
            )
    return batch


def test_tushare_source_metadata_unknown_stock_basis_and_exact_values(database):
    from data_ingestion.price_projection_store import write_projection_batch

    connection, _ = database
    write_projection_batch(_tushare_batch(), None)
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT adjustment_asof,rebuild_source,volume,amount FROM trade_stock_daily_qfq ORDER BY trade_date"
        )
        assert (
            cursor.fetchall()
            == (
                (
                    None,
                    "ts_stk_factor_pro_v1",
                    Decimal("123.456789"),
                    Decimal("6789.1234"),
                ),
            )
            * 2
        )


def test_stock_partial_snapshot_cannot_mix_with_previous_window(database):
    from data_ingestion.price_projection_store import write_projection_batch

    connection, _ = database
    write_projection_batch(_tushare_batch(), None)
    before = _contents(connection)
    partial = {mode: [rows[-1]] for mode, rows in _tushare_batch().items()}
    with pytest.raises(ValueError, match="requires_full_reprojection"):
        write_projection_batch(partial, None)
    assert _contents(connection) == before


def test_etf_changed_basis_requires_full_window_and_history_cannot_overwrite_latest(
    database,
):
    from data_ingestion.price_projection_store import write_projection_batch

    connection, _ = database
    write_projection_batch(_tushare_batch("510300.SH"), date(2026, 9, 18))
    before = _contents(connection)
    partial = {mode: [rows[-1]] for mode, rows in _tushare_batch("510300.SH").items()}
    with pytest.raises(ValueError, match="requires_full_reprojection"):
        write_projection_batch(partial, date(2026, 9, 19))
    assert _contents(connection) == before
    historical = {mode: [rows[0]] for mode, rows in _tushare_batch("510300.SH").items()}
    with pytest.raises(ValueError, match="requires_full_reprojection"):
        write_projection_batch(historical, date(2026, 9, 17))
    assert _contents(connection) == before
    # A complete replacement is allowed, and every adjusted row gets the new basis.
    full = _tushare_batch("510300.SH")
    for rows in full.values():
        rows.append(dict(rows[-1], trade_date=date(2026, 9, 19)))
    write_projection_batch(full, date(2026, 9, 19))
    with connection.cursor() as cursor:
        cursor.execute("SELECT DISTINCT adjustment_asof FROM trade_stock_daily_qfq")
        assert cursor.fetchall() == ((date(2026, 9, 19),),)


def test_etf_unchanged_factor_increment_preserves_qfq_anchor_and_rejects_change(
    database,
):
    from data_ingestion import price_projection_store as store

    connection, _ = database
    code = "510300.SH"
    prior, target = date(2026, 9, 18), date(2026, 9, 19)
    store.write_projection_batch(_tushare_batch(code), prior)
    state = store._read_incremental_state(code)
    before = _contents(connection)
    incoming = {
        mode: [dict(rows[-1], trade_date=target)]
        for mode, rows in _tushare_batch(code).items()
    }
    with pytest.raises(ValueError, match="requires_full_reprojection"):
        store._write_projection_batch(
            incoming,
            target,
            incremental_state=(prior, state),
            fund_factors={prior: "1", target: "2"},
        )
    assert _contents(connection) == before
    store._write_projection_batch(
        incoming,
        target,
        incremental_state=(prior, state),
        fund_factors={prior: "1", target: "1"},
    )
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT adjustment_asof FROM trade_stock_daily_qfq WHERE stock_code=%s AND trade_date=%s",
            (code, target),
        )
        assert cursor.fetchone() == (prior,)


def test_etf_alignment_rechecks_snapshot_and_rolls_back_failure(database):
    from data_ingestion import price_projection_store as store
    from data_ingestion.etf_anchor_alignment import (
        ROW_FIELDS,
        ROW_JOIN,
        align_locked,
        snapshot_digest,
    )

    connection, _ = database
    code = "510300.SH"
    prior, target = date(2026, 9, 18), date(2026, 9, 19)
    store.write_projection_batch(_tushare_batch(code), prior)
    state = store._read_incremental_state(code)
    incoming = {
        mode: [dict(rows[-1], trade_date=target)]
        for mode, rows in _tushare_batch(code).items()
    }
    store._write_projection_batch(incoming, target, incremental_state=(prior, state))
    connection.commit()
    prices_before = _contents(connection)
    with connection.cursor(pymysql.cursors.DictCursor) as cursor:
        cursor.execute(
            "SELECT "
            + ROW_FIELDS
            + ROW_JOIN
            + "WHERE q.stock_code=%s ORDER BY q.trade_date",
            (code,),
        )
        digest = snapshot_digest(list(cursor.fetchall()))
    connection.commit()
    with connection.cursor(pymysql.cursors.DictCursor) as cursor:

        class FailSecondUpdate:
            updates = 0

            def execute(self, query, args):
                if query.startswith("UPDATE"):
                    self.updates += 1
                    if self.updates == 2:
                        raise RuntimeError("injected_failure")
                return cursor.execute(query, args)

            def __getattr__(self, name):
                return getattr(cursor, name)

        with pytest.raises(RuntimeError, match="injected_failure"):
            align_locked(
                FailSecondUpdate(),
                code,
                digest,
                {prior: "1", target: "1"},
                target,
                chunk_size=1,
            )
        connection.rollback()
        cursor.execute(
            "SELECT COUNT(DISTINCT adjustment_asof) n FROM trade_stock_daily_qfq WHERE stock_code=%s",
            (code,),
        )
        assert cursor.fetchone()["n"] == 2
    connection.commit()
    assert _contents(connection) == prices_before
    with connection.cursor(pymysql.cursors.DictCursor) as cursor:
        assert (
            align_locked(cursor, code, digest, {prior: "1", target: "1"}, target) == 2
        )
    connection.commit()
    assert _contents(connection) == prices_before
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT DISTINCT adjustment_asof FROM trade_stock_daily_qfq WHERE stock_code=%s",
            (code,),
        )
        assert cursor.fetchall() == ((target,),)


def test_etf_review_execution_end_to_end_in_test_database(
    database, monkeypatch, tmp_path
):
    import importlib.util
    from data_ingestion import price_projection_store as store
    from data_ingestion.etf_anchor_alignment import (
        ROW_FIELDS,
        ROW_JOIN,
        snapshot_digest,
    )

    connection, _ = database
    code = "510300.SH"
    prior, target = date(2026, 9, 18), date(2026, 9, 19)
    store.write_projection_batch(_tushare_batch(code), prior)
    state = store._read_incremental_state(code)
    incoming = {
        mode: [dict(rows[-1], trade_date=target)]
        for mode, rows in _tushare_batch(code).items()
    }
    store._write_projection_batch(incoming, target, incremental_state=(prior, state))
    connection.commit()
    with connection.cursor(pymysql.cursors.DictCursor) as cursor:
        cursor.execute(
            "SELECT "
            + ROW_FIELDS
            + ROW_JOIN
            + "WHERE q.stock_code=%s ORDER BY q.trade_date",
            (code,),
        )
        digest = snapshot_digest(list(cursor.fetchall()))
    connection.commit()
    source = Path(__file__).parents[2] / "scripts/etf_anchor_alignment.py"
    spec = importlib.util.spec_from_file_location("etf_alignment_script", source)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    monkeypatch.setattr(
        module,
        "fetch_anchor_factors",
        lambda transport, days: {prior: {code: "1"}, target: {code: "1"}},
    )
    review = {
        "assessed": 1,
        "anchor_dates": [prior.isoformat(), target.isoformat()],
        "securities": [
            {
                "code": code,
                "eligible": True,
                "snapshot_digest": digest,
                "anchor": target.isoformat(),
                "anchor_factors": {prior.isoformat(): "1", target.isoformat(): "1"},
            }
        ],
    }
    review_path = tmp_path / "review.json"
    review_path.write_text(json.dumps(review))
    output = tmp_path / "result.jsonl"
    sha = hashlib.sha256(review_path.read_bytes()).hexdigest()
    with pytest.raises(ValueError, match="review_digest_mismatch"):
        module.execute_review(
            review_path, "0" * 64, output, expected_database="ai_quant_sys_tushare_test"
        )
    module.execute_review(
        review_path, sha, output, expected_database="ai_quant_sys_tushare_test"
    )
    assert json.loads(output.read_text().splitlines()[-1])["status"] == "aligned"
    connection.commit()
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT DISTINCT adjustment_asof FROM trade_stock_daily_qfq WHERE stock_code=%s",
            (code,),
        )
        assert cursor.fetchall() == ((target,),)


def _inject_sql_failure(monkeypatch, store, mode):
    original = pymysql.cursors.Cursor.executemany

    def fail(cursor, sql, values):
        if sql == store.INSERT_SQL_BY_DIVIDEND_TYPE[mode]:
            cursor.execute(
                "SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='injected_failure'"
            )
        return original(cursor, sql, values)

    monkeypatch.setattr(pymysql.cursors.Cursor, "executemany", fail)


@pytest.mark.parametrize("failed_mode", ["front", "back"])
def test_mixed_security_failure_preserves_failed_rows_commits_success_and_recovers(
    database, monkeypatch, failed_mode
):
    import importlib.util
    from data_ingestion import price_projection_store as store
    from data_ingestion.market_provider import MarketBatch

    connection, _ = database
    store.write_projection_batch(_tushare_batch(), None)
    script = (
        Path(__file__).parents[2] / "src/data_ingestion/8-原始行情与复权数据采集.py"
    )
    spec = importlib.util.spec_from_file_location("mixed_collection", script)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    original_write = store.write_projection_batch

    class Provider:
        def fetch_batch(self, code, start, end):
            rows = _tushare_batch(code)
            for group in rows.values():
                for row in group:
                    row["amount"] = Decimal("10000.0000")
            return MarketBatch(
                code,
                start,
                end,
                rows_by_mode=rows,
                provenance={
                    "provider": "tushare",
                    "source_adjustment_reference_date": None
                    if code == "600519.SH"
                    else end,
                },
            )

    def write(rows, basis):
        if rows["none"][0]["stock_code"] == "600519.SH":
            with monkeypatch.context() as context:
                _inject_sql_failure(context, store, failed_mode)
                return original_write(rows, basis)
        return original_write(rows, basis)

    monkeypatch.setattr(module, "write_projection_batch", write)
    result = module.run_collection(
        Provider(),
        ["600519.SH", "510300.SH"],
        date(2026, 9, 17),
        date(2026, 9, 18),
        dry_run=False,
    )
    assert (result.succeeded, result.failed) == (1, 1)
    assert result.failures[0]["reason"] == "persistence_failed"
    with connection.cursor() as cursor:
        for suffix in ("raw", "qfq", "bfq"):
            cursor.execute(
                f"SELECT stock_code,MIN(amount),COUNT(*) FROM trade_stock_daily_{suffix} GROUP BY stock_code ORDER BY stock_code"
            )
            assert cursor.fetchall() == (
                ("510300.SH", Decimal("10000.0000"), 2),
                ("600519.SH", Decimal("6789.1234"), 2),
            )
    connection.commit()
    monkeypatch.setattr(module, "write_projection_batch", original_write)
    recovered = module.run_collection(
        Provider(), ["600519.SH"], date(2026, 9, 17), date(2026, 9, 18), dry_run=False
    )
    assert (recovered.succeeded, recovered.failed) == (1, 0)

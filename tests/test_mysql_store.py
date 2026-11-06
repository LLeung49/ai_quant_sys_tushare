"""Dialect contract test; the local MySQL socket is unavailable to this sandbox."""

import json
import sqlite3
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from quant_sys.market import CanonicalBar
from quant_sys.projection import AdjustmentFactor
from quant_sys.pipeline import publish_projected
from quant_sys.storage import SQLiteReleaseStore, StorageError
from quant_sys.storage_mysql import MySQLReleaseStore


DAY = date(2026, 10, 28)
PROVENANCE = {
    "provider": "fixture",
    "interface": "fixture",
    "fetched_at": "2026-10-29T00:00:00+00:00",
    "available_at": None,
    "availability_basis": "unknown",
}


class FakeCursor:
    def __init__(self, connection):
        self.db, self.schema = connection.db, connection.schema
        self.connection = connection
        self.description = None
        self.rows = []

    def execute(self, sql, params=()):
        self.connection.statements.append(sql)
        if sql == "SELECT DATABASE()":
            self.description = (("DATABASE()",),)
            self.rows = [{"DATABASE()": self.schema}]
            return
        translated = sql.replace("%s", "?").replace(" FOR UPDATE", "")
        if translated == "START TRANSACTION":
            translated = "BEGIN IMMEDIATE"
        cursor = self.db.execute(translated, params)
        self.description = cursor.description
        self.rows = [dict(row) for row in cursor.fetchall()] if self.description else []
        for row in self.rows:
            for field in ("spec", "quality", "cursor", "payload"):
                if field in row and row[field] is not None:
                    row[field] = json.dumps(json.loads(row[field]), sort_keys=True)

    def fetchone(self):
        return self.rows.pop(0) if self.rows else None

    def fetchall(self):
        rows, self.rows = self.rows, []
        return rows

    def close(self):
        pass


class FakeConnection:
    def __init__(self, db, schema="ai_quant_sys_tushare"):
        self.db, self.schema = db, schema
        self.statements = []

    def cursor(self):
        return FakeCursor(self)

    def commit(self):
        self.db.commit()

    def rollback(self):
        self.db.rollback()

    def close(self):
        self.db.close()


def test_mysql_adapter_publishes_reads_and_rolls_back(tmp_path):
    path = tmp_path / "dialect.sqlite"
    bootstrap = SQLiteReleaseStore(path)
    bootstrap.close()
    db = sqlite3.connect(path, isolation_level=None)
    db.row_factory = sqlite3.Row
    connection = FakeConnection(db)
    store = MySQLReleaseStore(connection, schema="ai_quant_sys_tushare")
    bar = CanonicalBar(
        "000001.SZ",
        DAY,
        Decimal("10"),
        Decimal("11"),
        Decimal("9"),
        Decimal("10"),
        Decimal("1.25"),
        Decimal("1250"),
        "raw",
        "lot",
        "CNY",
        "fixture",
        "raw-v1",
        DAY,
    )
    factor = AdjustmentFactor("000001.SZ", DAY, Decimal("1"), "fixture")
    options = dict(
        scope="stock",
        expected_keys=(("000001.SZ", DAY),),
        raw_bars=(bar,),
        factors=(factor,),
        qfq_anchor=DAY,
        hfq_base=DAY,
        raw_version="raw-v1",
        factor_version="factor-v1",
        provenance=PROVENANCE,
    )
    first = publish_projected(store, request_key="first", expected_current=None, **options)
    assert publish_projected(store, request_key="first", expected_current=None, **options) == first
    assert store.current("stock") == first.release_id
    assert store.load_window(("000001.SZ",), DAY, 1, "qfq", first.release_id).rows["000001.SZ"][
        0
    ].close_price == Decimal("10")
    second = publish_projected(
        store, request_key="second", expected_current=first.release_id, **options
    )
    assert any(
        "FROM qs_batches WHERE batch_id=%s FOR UPDATE" in sql for sql in connection.statements
    )
    assert store.rollback(first.release_id, second.release_id) == first
    assert store.current("stock") == first.release_id
    store.close()


def test_mysql_adapter_refuses_unrelated_schema(tmp_path):
    bootstrap = SQLiteReleaseStore(tmp_path / "guard.sqlite")
    with pytest.raises(StorageError, match="unsafe_database"):
        MySQLReleaseStore(
            FakeConnection(bootstrap.db, schema="legacy_quant"), schema="ai_quant_sys_tushare"
        )
    bootstrap.close()


def test_mysql_checkpoint_cursor_is_escaped_in_ddl_and_runtime_sql(tmp_path):
    ddl = Path("sql/001_data_releases.mysql.sql").read_text()
    assert "`cursor` JSON NOT NULL" in ddl

    bootstrap = SQLiteReleaseStore(tmp_path / "checkpoint.sqlite")
    connection = FakeConnection(bootstrap.db)
    store = MySQLReleaseStore(connection, schema="ai_quant_sys_tushare")
    batch = store.create_batch(
        "checkpoint",
        "stock",
        (("000001.SZ", DAY),),
        PROVENANCE,
    )
    store.save_shard(batch, "fixture", {"done": True})
    assert any("`cursor`" in sql for sql in connection.statements)
    store.close()

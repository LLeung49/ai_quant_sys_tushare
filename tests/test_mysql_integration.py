"""Opt-in local MySQL contract verification; never runs in the default offline suite."""

import os
from datetime import date
from decimal import Decimal
from urllib.parse import parse_qs, unquote, urlsplit
from uuid import uuid4

import pytest

from quant_sys.market import CanonicalBar
from quant_sys.projection import AdjustmentFactor
from quant_sys.pipeline import publish_projected
from quant_sys.storage_mysql import MySQLReleaseStore


pytestmark = pytest.mark.mysql_integration


def _connection():
    if os.environ.get("QUANT_SYS_RUN_MYSQL_INTEGRATION") != "1":
        pytest.skip("set QUANT_SYS_RUN_MYSQL_INTEGRATION=1 to run against local MySQL")
    pymysql = pytest.importorskip("pymysql")
    parsed = urlsplit(os.environ["DATABASE_URL"])
    if parsed.scheme not in {"mysql", "mysql+pymysql"} or not parsed.path.strip("/"):
        pytest.fail("DATABASE_URL must select a MySQL schema")
    kwargs = {
        "user": unquote(parsed.username or ""),
        "database": unquote(parsed.path.lstrip("/")),
        "cursorclass": pymysql.cursors.DictCursor,
        "autocommit": False,
        "connect_timeout": 10,
    }
    if parsed.password is not None:
        kwargs["password"] = unquote(parsed.password)
    socket = parse_qs(parsed.query).get("unix_socket", [None])[0]
    if socket:
        kwargs["unix_socket"] = socket
    else:
        kwargs["host"] = parsed.hostname
        if parsed.port:
            kwargs["port"] = parsed.port
    return pymysql.connect(**kwargs), kwargs["database"]


def test_mysql_store_publishes_reads_rolls_back_and_cleans_up_opt_in():
    connection, schema = _connection()
    scope = f"mysql_integration_{uuid4().hex}"
    try:
        store = MySQLReleaseStore(connection, schema=schema)
        day = date(2025, 10, 30)
        bar = CanonicalBar(
            "000001.SZ",
            day,
            Decimal("10"),
            Decimal("11"),
            Decimal("9"),
            Decimal("10"),
            Decimal("1"),
            Decimal("1000"),
            "raw",
            "lot",
            "CNY",
            "mysql-integration",
            "raw-v1",
            day,
        )
        factor = AdjustmentFactor("000001.SZ", day, Decimal("1"), "mysql-integration")
        batch_id = store.create_batch(
            uuid4().hex,
            scope,
            ((bar.stock_code, day),),
            {
                "provider": "mysql-integration",
                "interface": "fixture",
                "fetched_at": "2026-10-30T00:00:00+00:00",
                "available_at": None,
                "availability_basis": "unknown",
            },
        )
        store.save_shard(batch_id, "checkpoint", {"done": True})
        assert store.load_shard(batch_id, "checkpoint") == {"done": True}
        options = {
            "scope": scope,
            "expected_keys": ((bar.stock_code, day),),
            "raw_bars": (bar,),
            "factors": (factor,),
            "qfq_anchor": day,
            "hfq_base": day,
            "raw_version": "raw-v1",
            "factor_version": "factor-v1",
            "provenance": {
                "provider": "mysql-integration",
                "interface": "fixture",
                "fetched_at": "2026-10-30T00:00:00+00:00",
                "available_at": None,
                "availability_basis": "unknown",
            },
        }
        first = publish_projected(store, request_key=uuid4().hex, expected_current=None, **options)
        assert store.current(scope) == first.release_id
        assert store.load_window((bar.stock_code,), day, 1, "qfq", first.release_id).rows[
            bar.stock_code
        ][0].close_price == Decimal("10")
        second = publish_projected(
            store,
            request_key=uuid4().hex,
            expected_current=first.release_id,
            **options,
        )
        assert store.rollback(first.release_id, second.release_id) == first
        assert store.current(scope) == first.release_id
    finally:
        if connection is not None:
            cursor = connection.cursor()
            try:
                cursor.execute("DELETE FROM qs_events WHERE scope=%s", (scope,))
                cursor.execute("DELETE FROM qs_current WHERE scope=%s", (scope,))
                cursor.execute("SELECT batch_id FROM qs_batches WHERE scope=%s", (scope,))
                for row in cursor.fetchall():
                    batch_id = row["batch_id"]
                    cursor.execute("DELETE FROM qs_bars WHERE batch_id=%s", (batch_id,))
                    cursor.execute("DELETE FROM qs_exclusions WHERE batch_id=%s", (batch_id,))
                    cursor.execute("DELETE FROM qs_checkpoints WHERE batch_id=%s", (batch_id,))
                    cursor.execute("DELETE FROM qs_releases WHERE batch_id=%s", (batch_id,))
                    cursor.execute("DELETE FROM qs_batches WHERE batch_id=%s", (batch_id,))
                connection.commit()
            finally:
                cursor.close()
                connection.close()

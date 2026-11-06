"""MySQL DB-API bridge for the release contract; caller owns credentials.

The connection must return mapping rows (for example, a DictCursor), have an
independently created project schema selected, and use transactional InnoDB.
"""

import re
import json
from contextlib import contextmanager
from datetime import date, datetime

from quant_sys.storage import SQLiteReleaseStore, StorageError, _json


class _Rows:
    def __init__(self, rows):
        self.rows = rows

    def fetchone(self):
        return self.rows[0] if self.rows else None

    def fetchall(self):
        return self.rows

    def __iter__(self):
        return iter(self.rows)


def _normalize(row):
    if not isinstance(row, dict):
        raise StorageError("mysql_requires_mapping_rows")
    normalized = {
        key: value.isoformat() if isinstance(value, (date, datetime)) else value
        for key, value in row.items()
    }
    for field in ("spec", "quality", "cursor", "payload"):
        if field in normalized and normalized[field] is not None:
            value = normalized[field]
            normalized[field] = _json(json.loads(value) if isinstance(value, str) else value)
    return normalized


class _ConnectionBridge:
    def __init__(self, connection):
        self.connection = connection

    def execute(self, sql, params=()):
        cursor = self.connection.cursor()
        try:
            mysql_sql = re.sub(r"\bcursor\b", "`cursor`", sql.replace("?", "%s"))
            cursor.execute(mysql_sql, params)
            rows = [_normalize(row) for row in cursor.fetchall()] if cursor.description else []
            return _Rows(rows)
        finally:
            cursor.close()

    def commit(self):
        self.connection.commit()

    def rollback(self):
        self.connection.rollback()

    def close(self):
        self.connection.close()


class MySQLReleaseStore(SQLiteReleaseStore):
    """Same public contract as SQLiteReleaseStore with row locking for publication."""

    def __init__(self, connection, *, schema):
        if not isinstance(schema, str) or not re.fullmatch(
            r"ai_quant_sys_tushare(?:_[a-z0-9_]+)?", schema
        ):
            raise StorageError("unsafe_database")
        bridge = _ConnectionBridge(connection)
        selected = bridge.execute("SELECT DATABASE()").fetchone()
        if not selected or selected.get("DATABASE()") != schema:
            raise StorageError("unsafe_database")
        self.db = bridge
        self._in_transaction = False

    @contextmanager
    def _transaction(self):
        self.db.execute("START TRANSACTION")
        self._in_transaction = True
        try:
            yield
            self.db.commit()
        except Exception:
            self.db.rollback()
            raise
        finally:
            self._in_transaction = False

    def _batch(self, batch_id):
        suffix = " FOR UPDATE" if self._in_transaction else ""
        row = self.db.execute(
            "SELECT * FROM qs_batches WHERE batch_id=?" + suffix, (batch_id,)
        ).fetchone()
        if row is None:
            raise StorageError("unknown_batch")
        return row

    def _lock_scope(self, scope):
        row = self.db.execute(
            "SELECT release_id FROM qs_current WHERE scope=? FOR UPDATE", (scope,)
        ).fetchone()
        return row["release_id"] if row else None

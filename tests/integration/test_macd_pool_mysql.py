"""C10 storage preconditions and transactional behavior (mocked connection)."""
from unittest.mock import MagicMock

import pandas as pd
import pytest

from morning_conference.sector_rotation2 import macd_pool_store


def frame(triggered=0):
    return pd.DataFrame([dict(entity_type='etf', stock_code='510300.SH', close=4.0, is_triggered=triggered)])


def test_empty_metrics_are_rejected_before_connection(monkeypatch):
    connect = MagicMock()
    monkeypatch.setattr(macd_pool_store, 'get_connection', connect)
    with pytest.raises(ValueError):
        macd_pool_store.replace_macd_daily(pd.DataFrame(), '2026-12-03', 2, 'tushare')
    connect.assert_not_called()


def test_failed_write_rolls_back(monkeypatch):
    conn = MagicMock()
    cursor = conn.cursor.return_value
    cursor.fetchone.return_value = None
    cursor.executemany.side_effect = RuntimeError('injected failure')
    monkeypatch.setattr(macd_pool_store, 'get_connection', lambda: conn)
    with pytest.raises(RuntimeError):
        macd_pool_store.replace_macd_daily(frame(), '2026-12-03', 2, 'tushare')
    conn.rollback.assert_called_once()
    conn.commit.assert_not_called()


def test_successful_empty_pool_commits(monkeypatch):
    conn = MagicMock()
    conn.cursor.return_value.fetchone.return_value = None
    monkeypatch.setattr(macd_pool_store, 'get_connection', lambda: conn)
    assert macd_pool_store.replace_macd_daily(frame(), '2026-12-03', 2, 'tushare') == (1, 0)
    conn.commit.assert_called_once()


@pytest.mark.mysql
def test_fixed_mysql_transaction(monkeypatch):
    import os
    if os.environ.get('C01_RUN_MYSQL') != '1':
        pytest.skip('fixed MySQL integration is opt-in')
    import pymysql
    from pathlib import Path
    from data_ingestion.db_config import _connection_options
    options = _connection_options()
    options['database'] = 'ai_quant_sys_tushare_test'
    def connect():
        return pymysql.connect(**options)
    test_date = '1900-01-02'
    conn = connect()
    initialized = False
    try:
        with conn.cursor() as cur:
            for stmt in Path('sql/007_macd_pool.mysql.sql').read_text().split(';'):
                stmt = stmt.strip()
                if 'CREATE TABLE ' in stmt:
                    cur.execute(stmt.replace('CREATE TABLE ', 'CREATE TABLE IF NOT EXISTS ', 1))
            cur.execute('SELECT COUNT(*) FROM sector_rotation_macd_entity_daily WHERE as_of_date=%s', (test_date,))
            assert cur.fetchone()[0] == 0
            cur.execute('SELECT COUNT(*) FROM sector_rotation_run_log WHERE as_of_date=%s AND model_version=%s', (test_date, macd_pool_store.MODEL))
            assert cur.fetchone()[0] == 0
        conn.commit()
        initialized = True
        monkeypatch.setattr(macd_pool_store, 'get_connection', connect)
        assert macd_pool_store.replace_macd_daily(frame(), test_date, 2, 'tushare') == (1, 0)
        assert macd_pool_store.replace_macd_daily(frame(1), test_date, 2, 'tushare') == (1, 1)
        class FailingCursor:
            def __init__(self, cursor): self.cursor = cursor
            def execute(self, *args): return self.cursor.execute(*args)
            def fetchone(self): return self.cursor.fetchone()
            def executemany(self, *args): raise RuntimeError('injected')
            def close(self): self.cursor.close()
        class FailingConnection:
            def __init__(self): self.conn = connect()
            def cursor(self): return FailingCursor(self.conn.cursor())
            def rollback(self): self.conn.rollback()
            def commit(self): self.conn.commit()
            def close(self): self.conn.close()
        monkeypatch.setattr(macd_pool_store, 'get_connection', FailingConnection)
        with pytest.raises(RuntimeError, match='injected'):
            macd_pool_store.replace_macd_daily(frame(), test_date, 2, 'tushare')
        with conn.cursor() as cur:
            cur.execute('SELECT COUNT(*) FROM sector_rotation_macd_pool WHERE as_of_date=%s', (test_date,))
            assert cur.fetchone()[0] == 1
    finally:
        if initialized:
          with conn.cursor() as cur:
            for table in ('sector_rotation_macd_pool', 'sector_rotation_macd_entity_daily', 'sector_rotation_run_log'):
                cur.execute(f'DELETE FROM {table} WHERE as_of_date=%s AND model_version=%s', (test_date, macd_pool_store.MODEL))
        conn.commit()
        conn.close()


def test_existing_other_source_is_never_overwritten(monkeypatch):
    conn = MagicMock()
    conn.cursor.return_value.fetchone.return_value = ('akshare',)
    monkeypatch.setattr(macd_pool_store, 'get_connection', lambda: conn)
    with pytest.raises(ValueError, match='source_conflict'):
        macd_pool_store.replace_macd_daily(frame(), '2026-12-03', 2, 'tushare')
    conn.rollback.assert_called_once()
    conn.cursor.return_value.executemany.assert_not_called()

"""Explicit C01 database boundary; no inherited database or credential defaults."""

import os
from pathlib import Path
from urllib.parse import unquote, urlsplit

import pymysql
from dotenv import dotenv_values


def resolve_env_path():
    return Path(__file__).resolve().parents[2] / ".env"


def _connection_options():
    value = os.environ.get("DATABASE_URL")
    if value is None:
        value = dotenv_values(resolve_env_path()).get("DATABASE_URL")
    try:
        url = urlsplit(value or "")
        schema = unquote(url.path.removeprefix("/"))
        if (
            url.scheme not in {"mysql", "mysql+pymysql"}
            or not url.hostname
            or not url.username
            or url.query
            or url.fragment
            or schema
            not in {
                "ai_quant_sys_tushare",
                "ai_quant_sys_tushare_test",
                "ai_quant_sys_tushare_akshare_baseline",
            }
        ):
            raise ValueError
        return dict(
            host=url.hostname,
            port=url.port or 3306,
            user=unquote(url.username),
            password=unquote(url.password or ""),
            database=schema,
            charset="utf8mb4",
            autocommit=False,
            connect_timeout=5,
            read_timeout=15,
            write_timeout=15,
            init_command="SET time_zone = '+00:00'",
        )
    except (TypeError, ValueError):
        raise ValueError("database_configuration_rejected") from None


def get_connection():
    options = _connection_options()
    try:
        return pymysql.connect(**options)
    except Exception:
        raise RuntimeError("database_connection_failed") from None


def execute_query(sql, params=None):
    conn = get_connection()
    try:
        with conn.cursor(pymysql.cursors.DictCursor) as cursor:
            cursor.execute(sql, params or ())
            return cursor.fetchall()
    finally:
        conn.close()


def execute_update(sql, params=None):
    conn = get_connection()
    try:
        with conn.cursor() as cursor:
            cursor.execute(sql, params or ())
            affected = cursor.rowcount
        conn.commit()
        return affected
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def execute_many(sql, data_list):
    conn = get_connection()
    try:
        with conn.cursor() as cursor:
            cursor.executemany(sql, data_list)
            affected = cursor.rowcount
        conn.commit()
        return affected
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()

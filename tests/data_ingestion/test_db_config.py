"""Catch accidental default/old-schema connections and configuration disclosure."""

import importlib
import importlib.util
from pathlib import Path

import pytest


@pytest.mark.parametrize("driver", ["mysql", "mysql+pymysql"])
@pytest.mark.parametrize(
    "url",
    [
        "",
        "mysql://user:secret@localhost/old_database",
        "mysql://user:secret@localhost/ai_quant_sys",
        "mysql://user:secret@localhost/ai_quant_sys_tushare_test_",
        "mysql://user:secret@localhost/ai_quant_sys_tushare_test_bad-name",
        "mysql://user:secret@localhost/ai_quant_sys_tushare_test_extra",
        "mysql://user:secret@localhost/ai_quant_sys_tushare_akshare_baseline_extra",
        "postgresql://user:secret@localhost/ai_quant_sys_tushare_akshare_baseline",
        "mysql://user:secret@localhost:invalid/ai_quant_sys_tushare_akshare_baseline",
    ],
)
def test_disallowed_configuration_fails_before_connect(monkeypatch, url, driver):
    from data_ingestion import db_config

    url = url.replace("mysql://", driver + "://")
    monkeypatch.setenv("DATABASE_URL", url)
    monkeypatch.setattr(db_config, "dotenv_values", lambda *a, **kw: {})
    with pytest.raises(ValueError) as error:
        db_config.get_connection()
    assert "secret" not in str(error.value)
    assert url not in str(error.value) if url else True


@pytest.mark.parametrize("driver", ["mysql", "mysql+pymysql"])
@pytest.mark.parametrize(
    "schema",
    [
        "ai_quant_sys_tushare_akshare_baseline",
        "ai_quant_sys_tushare",
        "ai_quant_sys_tushare_test",
    ],
)
def test_allowed_schema_keeps_credentials_private_and_connects_explicitly(
    monkeypatch, schema, driver
):
    from data_ingestion import db_config

    received = []
    connection = object()

    def connect(**kwargs):
        received.append(kwargs)
        return connection

    monkeypatch.setenv(
        "DATABASE_URL", f"{driver}://user:p%40ss@localhost:3307/{schema}"
    )
    monkeypatch.setattr(db_config.pymysql, "connect", connect)
    assert db_config.get_connection() is connection
    assert received[0]["database"] == schema
    assert received[0]["password"] == "p@ss"
    assert received[0]["port"] == 3307
    assert received[0]["autocommit"] is False


def test_import_does_not_read_config_or_connect(monkeypatch):
    import dotenv
    from data_ingestion import db_config

    def denied(*a, **kw):
        raise AssertionError("import_configuration_io")

    monkeypatch.setattr(dotenv, "dotenv_values", denied)
    importlib.reload(db_config)
    assert db_config.resolve_env_path() == Path(__file__).resolve().parents[2] / ".env"


def test_connection_exception_does_not_disclose_driver_details(monkeypatch):
    from data_ingestion import db_config

    monkeypatch.setenv(
        "DATABASE_URL",
        "mysql://user:secret@localhost/ai_quant_sys_tushare_akshare_baseline",
    )

    def connect(**kwargs):
        raise RuntimeError("password=secret internal_host")

    monkeypatch.setattr(db_config.pymysql, "connect", connect)
    with pytest.raises(RuntimeError, match="database_connection_failed") as error:
        db_config.get_connection()
    assert "secret" not in str(error.value)
    assert "internal_host" not in str(error.value)


@pytest.mark.parametrize(
    "schema, message",
    [
        ("ai_quant_sys_tushare", "explicit_test_schema_required"),
        ("ai_quant_sys_tushare_akshare_baseline", "explicit_test_schema_required"),
        ("ai_quant_sys_tushare_test", "test_connection_reached"),
    ],
)
def test_destructive_mysql_fixture_only_connects_to_test_database(
    monkeypatch, schema, message
):
    from data_ingestion import db_config

    path = Path(__file__).parents[1] / "integration/test_c01_mysql.py"
    spec = importlib.util.spec_from_file_location("c01_mysql_guard", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    monkeypatch.setenv("DATABASE_URL", f"mysql://fixture:fixture@localhost/{schema}")

    def reached():
        raise RuntimeError("test_connection_reached")

    monkeypatch.setattr(db_config, "get_connection", reached)
    error_type = (
        RuntimeError if schema == "ai_quant_sys_tushare_test" else pytest.fail.Exception
    )
    with pytest.raises(error_type, match=message):
        next(module.database.__wrapped__(monkeypatch))

import pytest
from fastapi.testclient import TestClient
from morning_conference.sector_rotation2.api import repository
from morning_conference.sector_rotation2.api.router import app


class MissingMap:
    def read_etf_inputs(self, target, level, source, sector_name):
        return {
            "mapping_status": "mapping_table_missing",
            "medium_run_id": "m",
            "short_run_id": "s",
            "opportunities": [
                {
                    "sector_name": "种植业",
                    "candidate_status": "trend_continue",
                    "availability": "partial",
                }
            ],
            "mappings": [],
            "prices": {},
            "macd": {},
        }


def test_missing_mapping_is_unavailable(monkeypatch):
    monkeypatch.setattr(repository, "etf_candidate_factory", MissingMap)
    r = TestClient(app).get(
        "/api/v1/sector-rotation/research/etf-candidates",
        params={"as_of_date": "2026-12-03"},
    )
    assert r.status_code == 200
    d = r.json()
    assert d["availability"] == "not_available" and d["candidates"] == []
    assert "mapping_table_missing" in d["quality_reasons"]
    assert "id" not in d and "snapshot_mode" not in d


def test_old_mode_and_writes_rejected(monkeypatch):
    monkeypatch.setattr(repository, "etf_candidate_factory", MissingMap)
    client = TestClient(app)
    url = "/api/v1/sector-rotation/research/etf-candidates"
    assert (
        client.get(
            url, params={"as_of_date": "2026-12-03", "snapshot_mode": ""}
        ).status_code
        == 422
    )
    assert client.get(url, params={"as_of_date": "oops"}).status_code == 422
    assert client.post(url, json={}).status_code == 405


def test_repository_single_read_only_transaction_missing_table(monkeypatch):
    from data_ingestion import db_config
    from morning_conference.sector_rotation2 import data_loader

    class Cursor:
        def __init__(self):
            self.commands = []

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def execute(self, sql, params=None):
            self.commands.append((sql, params))
            if sql == "SELECT 1 FROM trade_sector_etf_map LIMIT 0":
                import pymysql

                raise pymysql.err.ProgrammingError(1146, "table missing")
            assert sql.startswith(("SET TRANSACTION", "START TRANSACTION", "SELECT "))

        def fetchall(self):
            sql = self.commands[-1][0]
            if "information_schema.columns" in sql:
                return []
            if "sector_rotation_sector_daily_snapshot" in sql:
                return [
                    {
                        "sector_name": "A",
                        "run_id": "m",
                        "score_eligible": 1,
                        "coverage_status": "complete",
                    }
                ]
            if "sector_rotation_short_term_daily_snapshot" in sql:
                return [
                    {
                        "sector_name": "A",
                        "run_id": "s",
                        "score_eligible": 1,
                        "coverage_status": "complete",
                    }
                ]
            raise AssertionError(sql)

    class Connection:
        def __init__(self):
            self.cur = Cursor()
            self.closed = False

        def cursor(self, *args):
            return self.cur

        def close(self):
            self.closed = True

    conn = Connection()
    monkeypatch.setattr(
        data_loader, "_connection_options", lambda: {"database": "ai_quant_sys_tushare"}
    )
    monkeypatch.setattr(db_config, "get_connection", lambda: conn)
    result = repository.EtfCandidateRepository().read_etf_inputs(
        "2026-12-03", 2, "tushare", None
    )
    assert result["mapping_status"] == "mapping_table_missing"
    assert conn.closed
    assert conn.cur.commands[0][0] == "SET TRANSACTION ISOLATION LEVEL REPEATABLE READ"
    assert conn.cur.commands[1][0] == "SET TRANSACTION READ ONLY"
    assert conn.cur.commands[2][0] == "START TRANSACTION WITH CONSISTENT SNAPSHOT"
    assert len(conn.cur.commands) == 7


def test_repository_error_is_not_converted_to_missing(monkeypatch):
    from data_ingestion import db_config
    from morning_conference.sector_rotation2 import data_loader

    monkeypatch.setattr(
        data_loader, "_connection_options", lambda: {"database": "ai_quant_sys_tushare"}
    )

    def failed():
        raise RuntimeError("database_connection_failed")

    monkeypatch.setattr(db_config, "get_connection", failed)
    import pytest

    with pytest.raises(RuntimeError, match="database_connection_failed"):
        repository.EtfCandidateRepository().read_etf_inputs(
            "2026-12-03", 2, "tushare", None
        )


def test_incompatible_schema_is_unavailable_and_no_queries_after(monkeypatch):
    from data_ingestion import db_config
    from morning_conference.sector_rotation2 import data_loader

    class Cursor:
        def __init__(self):
            self.commands = []

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def execute(self, sql, params=None):
            self.commands.append(sql)
            assert sql.startswith(("SET TRANSACTION", "START TRANSACTION", "SELECT "))

        def fetchall(self):
            sql = self.commands[-1]
            if "information_schema.columns" in sql:
                return [{"COLUMN_NAME": "etf_code"}]
            if "sector_rotation_sector_daily_snapshot" in sql:
                return [
                    {
                        "sector_name": "A",
                        "run_id": "m",
                        "score_eligible": 1,
                        "coverage_status": "complete",
                    }
                ]
            if "sector_rotation_short_term_daily_snapshot" in sql:
                return [
                    {
                        "sector_name": "A",
                        "run_id": "s",
                        "score_eligible": 1,
                        "coverage_status": "complete",
                    }
                ]
            raise AssertionError(sql)

    class Connection:
        def __init__(self):
            self.cur = Cursor()

        def cursor(self, *args):
            return self.cur

        def close(self):
            pass

    conn = Connection()
    monkeypatch.setattr(
        data_loader, "_connection_options", lambda: {"database": "ai_quant_sys_tushare"}
    )
    monkeypatch.setattr(db_config, "get_connection", lambda: conn)
    result = repository.EtfCandidateRepository().read_etf_inputs(
        "2026-12-03", 2, "tushare", None
    )
    assert result["mapping_status"] == "mapping_schema_incompatible"
    assert len(conn.cur.commands) == 6


def test_hidden_table_permission_error_not_misreported(monkeypatch):
    import pymysql
    import pytest
    from data_ingestion import db_config
    from morning_conference.sector_rotation2 import data_loader

    class Cursor:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def execute(self, sql, params=None):
            self.sql = sql
            if sql == "SELECT 1 FROM trade_sector_etf_map LIMIT 0":
                raise pymysql.err.OperationalError(1142, "SELECT denied")

        def fetchall(self):
            if "information_schema.columns" in self.sql:
                return []
            if "sector_rotation_sector_daily_snapshot" in self.sql:
                return [
                    {
                        "sector_name": "A",
                        "run_id": "m",
                        "score_eligible": 1,
                        "coverage_status": "complete",
                    }
                ]
            if "sector_rotation_short_term_daily_snapshot" in self.sql:
                return [
                    {
                        "sector_name": "A",
                        "run_id": "s",
                        "score_eligible": 1,
                        "coverage_status": "complete",
                    }
                ]
            raise AssertionError(self.sql)

    class Connection:
        def cursor(self, *args):
            return Cursor()

        def close(self):
            pass

    monkeypatch.setattr(
        data_loader, "_connection_options", lambda: {"database": "ai_quant_sys_tushare"}
    )
    monkeypatch.setattr(db_config, "get_connection", Connection)
    with pytest.raises(pymysql.err.OperationalError, match="SELECT denied"):
        repository.EtfCandidateRepository().read_etf_inputs(
            "2026-12-03", 2, "tushare", None
        )


@pytest.mark.parametrize(
    "macd_name,fallback_name,expected_name,macd_present",
    [
        ("C10名称", "备用名称", "C10名称", True),
        (None, "备用名称", "备用名称", True),
        (None, "备用名称", "备用名称", False),
        (None, None, None, True),
        ("   ", "备用名称", "备用名称", True),
        ("510300.SH", "510300.SH", None, True),
    ],
)
def test_existing_mapping_path_and_newer_failure(
    monkeypatch, macd_name, fallback_name, expected_name, macd_present
):
    from datetime import date, timedelta
    from data_ingestion import db_config
    from morning_conference.sector_rotation2 import data_loader

    fields = "sector_level sector_name etf_code mapping_type mapping_method effective_from effective_to source_as_of_date source_provider mapping_version config_hash rank_no quality_status failure_reason window_start_date window_end_date price_as_of_date price_source universe_source confidence_status lookback_trading_days sample_count corr beta r_squared residual_vol sector_fit_score exposure_weight coverage_ratio membership_as_of_date constituent_as_of_date constituent_reported_date holdings_age_days freshness_status freshness_confidence basket_source_priority source_reference weight_unit membership_asof_mode".split()
    target = date(2026, 12, 3)
    mapping = {
        "sector_level": 2,
        "sector_name": "A",
        "etf_code": "510300.SH",
        "mapping_type": "return_exposure_derived",
        "mapping_method": "sw2_return_regression_v1",
        "effective_from": target,
        "effective_to": None,
        "source_as_of_date": target,
        "source_provider": "tushare",
        "price_source": "tushare",
        "mapping_version": "v1",
        "config_hash": "abc",
        "quality_status": "qualified",
        "failure_reason": None,
        "window_start_date": date(2026, 8, 1),
        "window_end_date": target,
        "price_as_of_date": target,
        "universe_source": "local",
        "confidence_status": "qualified",
        "lookback_trading_days": 60,
        "sample_count": 50,
        "corr": 0.8,
        "beta": 1,
        "r_squared": 0.64,
        "residual_vol": 0.1,
        "sector_fit_score": 0.4,
        "rank_no": 1,
    }

    class Cursor:
        def __init__(self, fail_event):
            self.commands = []
            self.fail_event = fail_event

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def execute(self, sql, params=None):
            assert sql.startswith(("SET TRANSACTION", "START TRANSACTION", "SELECT "))
            self.commands.append((sql, params))

        def fetchall(self):
            sql = self.commands[-1][0]
            if "information_schema.columns" in sql:
                return [{"COLUMN_NAME": field} for field in fields]
            if "sector_rotation_sector_daily_snapshot" in sql:
                return [
                    {
                        "sector_name": "A",
                        "run_id": "m",
                        "score_eligible": 1,
                        "coverage_status": "complete",
                        "lifecycle_state": "trending",
                    }
                ]
            if "sector_rotation_short_term_daily_snapshot" in sql:
                return [
                    {
                        "sector_name": "A",
                        "run_id": "s",
                        "score_eligible": 1,
                        "coverage_status": "complete",
                        "short_term_labels": "pulse_up",
                    }
                ]
            if "FROM trade_sector_etf_map" in sql:
                failure = {
                    "sector_name": "A",
                    "mapping_type": "return_mapping_quality_failure",
                    "effective_from": target,
                }
                return [mapping, failure] if self.fail_event else [mapping]
            if "FROM trade_stock_daily_qfq" in sql:
                return [
                    {
                        "trade_date": target - timedelta(days=i),
                        "close_price": 10,
                        "amount": 10000000,
                        "rebuild_source": "ts_fund_ratio_v1",
                        "rebuild_validation_status": "valid",
                        "adjustment_asof": target,
                    }
                    for i in range(20)
                ]
            if "FROM sector_rotation_macd_entity_daily" in sql:
                return (
                    [{"is_triggered": 1, "run_id": "c10", "stock_name": macd_name}]
                    if macd_present
                    else []
                )
            if "FROM trade_stock_status" in sql:
                return [{"stock_name": fallback_name}] if fallback_name else []
            raise AssertionError(sql)

    class Connection:
        def __init__(self, fail_event):
            self.cur = Cursor(fail_event)

        def cursor(self, *args):
            return self.cur

        def close(self):
            pass

    monkeypatch.setattr(
        data_loader, "_connection_options", lambda: {"database": "ai_quant_sys_tushare"}
    )
    conn = Connection(False)
    monkeypatch.setattr(db_config, "get_connection", lambda: conn)
    inputs = repository.EtfCandidateRepository().read_etf_inputs(
        "2026-12-03", 2, "tushare", None
    )
    from morning_conference.sector_rotation2.etf_candidates import (
        combine_etf_candidates,
    )

    response = combine_etf_candidates(inputs, "2026-12-03", 2)
    assert response["candidates"][0]["candidate_status"] == (
        "ready" if macd_present else None
    )
    assert response["candidates"][0]["etf_name"] == expected_name
    assert response["candidates"][0]["feature_json"]["macd_run_id"] == (
        "c10" if macd_present else None
    )
    assert len(conn.cur.commands) == (
        9
        if macd_name and macd_name.strip() and macd_name.strip() != "510300.SH"
        else 10
    )
    conn2 = Connection(True)
    monkeypatch.setattr(db_config, "get_connection", lambda: conn2)
    blocked = repository.EtfCandidateRepository().read_etf_inputs(
        "2026-12-03", 2, "tushare", None
    )
    assert (
        blocked["mapping_status"] == "mapping_unavailable" and not blocked["mappings"]
    )

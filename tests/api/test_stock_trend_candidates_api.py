from fastapi.testclient import TestClient
from morning_conference.sector_rotation2.api import repository
from morning_conference.sector_rotation2.api.router import app


class MissingInputs:
    def read_stock_inputs(self, target, level, source, sector_name):
        return {
            "medium_run_id": None,
            "short_run_id": None,
            "opportunities": [],
            "sectors": {},
            "quality_reasons": ["medium_or_short_snapshot_unavailable"],
        }


def test_missing_upstream_and_rejected_modes(monkeypatch):
    monkeypatch.setattr(repository, "stock_trend_factory", MissingInputs, raising=False)
    c = TestClient(app)
    path = "/api/v1/sector-rotation/research/stock-candidates"
    r = c.get(path, params={"as_of_date": "2026-12-03"})
    assert r.status_code == 200 and r.json()["availability"] == "not_available"
    assert (
        c.get(
            path, params={"as_of_date": "2026-12-03", "snapshot_mode": ""}
        ).status_code
        == 422
    )
    assert (
        c.get(
            path, params={"as_of_date": "2026-12-03", "strategy_type": "stock_repair"}
        ).status_code
        == 422
    )
    assert c.post(path, json={}).status_code == 405


def test_repository_uses_single_read_only_transaction(monkeypatch):
    import socket
    from data_ingestion import db_config

    def reject_network(*args, **kwargs):
        raise AssertionError("network access forbidden")

    monkeypatch.setattr(socket.socket, "connect", reject_network)
    from morning_conference.sector_rotation2 import data_loader

    class Cursor:
        def __init__(self):
            self.commands = []

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def execute(self, sql, params=None):
            assert sql.startswith(("SET TRANSACTION", "START TRANSACTION", "SELECT "))
            self.commands.append((sql, params))

        def fetchall(self):
            sql = self.commands[-1][0]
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
            if "trade_sw_industry" in sql:
                return [{"industry_code": "801000.SI"}]
            if "trade_sw_member_history" in sql:
                return [{"stock_code": "000001.SZ"}]
            if any(
                x in sql
                for x in (
                    "trade_sector_daily",
                    "trade_stock_daily_qfq",
                    "trade_security_daily_suspension",
                )
            ):
                return []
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
    result = repository.StockTrendRepository().read_stock_inputs(
        "2026-12-03", 2, "tushare", None
    )
    assert result["sectors"]["A"]["industry_code"] == "801000.SI" and conn.closed
    assert any("trade_stock_daily_qfq" in sql for sql, _ in conn.cur.commands)
    assert [x[0] for x in conn.cur.commands[:3]] == [
        "SET TRANSACTION ISOLATION LEVEL REPEATABLE READ",
        "SET TRANSACTION READ ONLY",
        "START TRANSACTION WITH CONSISTENT SNAPSHOT",
    ]


def test_valid_empty_and_invalid_parameters(monkeypatch):
    class EmptyInputs:
        def read_stock_inputs(self, target, level, source, sector_name):
            return {
                "medium_run_id": "m",
                "short_run_id": "s",
                "opportunities": [],
                "sectors": {},
            }

    monkeypatch.setattr(repository, "stock_trend_factory", EmptyInputs)
    c = TestClient(app)
    path = "/api/v1/sector-rotation/research/stock-candidates"
    result = c.get(
        path, params={"as_of_date": "2026-12-03", "level": 2, "sector_name": "A"}
    )
    assert result.status_code == 200
    assert (
        result.json()["availability"] == "available"
        and result.json()["candidates"] == []
    )
    for params in (
        {"as_of_date": "bad"},
        {"as_of_date": "2026-12-03", "level": 3},
        {"as_of_date": "2026-12-03", "source_stage": "other"},
    ):
        assert c.get(path, params=params).status_code == 422


def test_trend_filter_and_partial_result(monkeypatch):
    from morning_conference.sector_rotation2 import stock_trend_candidates

    class Inputs:
        def read_stock_inputs(self, target, level, source, sector_name):
            return {
                "medium_run_id": "m",
                "short_run_id": "s",
                "opportunities": [
                    {
                        "sector_name": "A",
                        "availability": "partial",
                        "feature_json": {"playbook": "trend_follow"},
                    },
                    {
                        "sector_name": "B",
                        "availability": "available",
                        "feature_json": {"playbook": "other"},
                    },
                ],
                "sectors": {"A": {}},
            }

    monkeypatch.setattr(repository, "stock_trend_factory", Inputs)
    monkeypatch.setattr(
        stock_trend_candidates, "load_security_evidence", lambda target: None
    )
    monkeypatch.setattr(
        stock_trend_candidates,
        "calculate_sector_candidates",
        lambda *args: {
            "sector_name": "A",
            "availability": "partial",
            "candidates": [{"availability": "partial"}],
        },
    )
    response = TestClient(app).get(
        "/api/v1/sector-rotation/research/stock-candidates",
        params={"as_of_date": "2026-12-03"},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["availability"] == "partial" and data["counts"]["partial"] == 1
    assert [s["sector_name"] for s in data["sectors"]] == ["A"]

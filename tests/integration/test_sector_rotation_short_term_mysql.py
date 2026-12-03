"""Explicit MySQL checks; preserve existing tables and unrelated rows."""

import os
from datetime import date
from pathlib import Path

import pandas as pd
import pymysql
import pytest

from data_ingestion.db_config import _connection_options
from morning_conference.sector_rotation2 import short_term_store as store
from morning_conference.sector_rotation2.short_term_rotation import (
    ShortTermRotationCommand,
)

pytestmark = pytest.mark.mysql


def test_short_term_schema_and_transaction(monkeypatch):
    if os.environ.get("C01_RUN_MYSQL") != "1":
        pytest.skip("explicit MySQL only")
    options = _connection_options()
    options["database"] = "ai_quant_sys_tushare_test"

    def connect():
        return pymysql.connect(**options)

    connection = connect()
    created = []
    scope_clear = False
    test_day = date(2099, 12, 29)
    try:
        cursor = connection.cursor()
        for name, path in (
            (
                "sector_rotation_run_log",
                "sql/004_sector_rotation_medium_term.mysql.sql",
            ),
            (
                "sector_rotation_short_term_daily_snapshot",
                "sql/006_sector_rotation_short_term.mysql.sql",
            ),
        ):
            cursor.execute("SHOW TABLES LIKE %s", (name,))
            if not cursor.fetchone():
                cursor.execute(Path(path).read_text().split(";", 1)[0])
                created.append(name)
        cursor.execute("SHOW COLUMNS FROM sector_rotation_short_term_daily_snapshot")
        columns = {row[0]: row for row in cursor.fetchall()}
        assert columns["rs_5"][2] == "YES"
        expected = set(store.FIELDS) | {
            "as_of_date",
            "sector_level",
            "sector_name",
            "model_version",
            "run_id",
            "source_stage",
            "data_source",
            "source_observed_at",
            "coverage_status",
            "membership_asof_mode",
            "coverage_notes",
            "created_at",
            "updated_at",
        }
        assert set(columns) == expected
        assert columns["rs_5"][1] == "decimal(18,8)"
        cursor.execute(
            "SHOW INDEX FROM sector_rotation_short_term_daily_snapshot WHERE Key_name='PRIMARY'"
        )
        assert [row[4] for row in cursor.fetchall()] == [
            "as_of_date",
            "sector_level",
            "sector_name",
            "model_version",
            "source_stage",
        ]
        for table in (
            "sector_rotation_run_log",
            "sector_rotation_short_term_daily_snapshot",
        ):
            cursor.execute(
                f"SELECT COUNT(*) FROM {table} WHERE as_of_date=%s", (test_day,)
            )
            assert cursor.fetchone()[0] == 0, "test day already in use; preserving data"
        scope_clear = True
        cursor.execute(
            "SELECT * FROM sector_rotation_run_log WHERE as_of_date<>%s ORDER BY run_id",
            (test_day,),
        )
        existing_logs = cursor.fetchall()
        cursor.execute("SHOW TABLES LIKE 'sector_rotation_sector_daily_snapshot'")
        medium_exists = bool(cursor.fetchone())
        if medium_exists:
            cursor.execute(
                "SELECT * FROM sector_rotation_sector_daily_snapshot ORDER BY as_of_date,sector_level,sector_name,model_version,source_stage"
            )
            existing_medium = cursor.fetchall()
        connection.commit()
        monkeypatch.setattr(store, "get_connection", connect)
        monkeypatch.setattr(store, "_require_source_database", lambda source: None)
        command = ShortTermRotationCommand(test_day, 2, "tushare")
        frame = pd.DataFrame(
            [
                {
                    "sector_name": "test-c08",
                    "data_source": "test",
                    "coverage_status": "partial",
                    "score_eligible": True,
                    "short_term_intensity": "mild",
                    "rs_5": 0.1,
                    "source_observed_at": None,
                    "coverage_notes": ["missing_limits"],
                }
            ]
        )
        run_id = store.persist_snapshot(command, frame, "a" * 64, lambda: "a" * 64)
        connection.commit()
        cursor.execute(
            "SELECT rs_5,run_id,coverage_notes FROM sector_rotation_short_term_daily_snapshot WHERE as_of_date=%s",
            (test_day,),
        )
        value, saved_id, notes = cursor.fetchone()
        assert float(value) == 0.1 and saved_id == run_id
        assert "missing_limits" in notes
        with pytest.raises(ValueError, match="short_term_input_changed"):
            store.persist_snapshot(command, frame, "a" * 64, lambda: "b" * 64)
        connection.commit()
        cursor.execute(
            "SELECT run_id FROM sector_rotation_short_term_daily_snapshot WHERE as_of_date=%s",
            (test_day,),
        )
        assert cursor.fetchone()[0] == run_id
        with monkeypatch.context() as broken:
            broken.setattr(store, "FIELDS", (*store.FIELDS, "missing_column_for_test"))
            with pytest.raises(pymysql.err.OperationalError):
                store.persist_snapshot(command, frame, "a" * 64, lambda: "a" * 64)
        connection.commit()
        cursor.execute(
            "SELECT run_id FROM sector_rotation_short_term_daily_snapshot WHERE as_of_date=%s",
            (test_day,),
        )
        assert cursor.fetchone()[0] == run_id
        baseline = ShortTermRotationCommand(test_day, 2, "akshare_baseline")
        store.persist_snapshot(baseline, frame, "a" * 64, lambda: "a" * 64)
        store.persist_snapshot(command, frame, "a" * 64, lambda: "a" * 64)
        connection.commit()
        cursor.execute(
            "SELECT COUNT(*) FROM sector_rotation_short_term_daily_snapshot WHERE as_of_date=%s",
            (test_day,),
        )
        assert cursor.fetchone()[0] == 2
        from fastapi.testclient import TestClient
        from morning_conference.sector_rotation2.api import repository, router

        def query_test_database(sql, params=None):
            with connect() as db:
                with db.cursor(pymysql.cursors.DictCursor) as db_cursor:
                    db_cursor.execute(sql, params or ())
                    return list(db_cursor.fetchall())

        monkeypatch.setattr(repository, "execute_query", query_test_database)
        monkeypatch.setattr(repository, "_require_source_database", lambda source: None)
        # A failed audit with a row must never be exposed by the read API.
        from uuid import uuid4

        failed_id = str(uuid4())
        cursor.execute(
            "INSERT INTO sector_rotation_run_log (run_id,as_of_date,sector_level,model_version,source_stage,config_hash,input_fingerprint,status,started_at) VALUES (%s,%s,2,%s,%s,%s,%s,'failed',NOW())",
            (
                failed_id,
                test_day,
                command.model_version,
                command.source_stage,
                "a" * 64,
                "b" * 64,
            ),
        )
        cursor.execute(
            "INSERT INTO sector_rotation_short_term_daily_snapshot (as_of_date,sector_level,sector_name,model_version,source_stage,run_id,data_source,coverage_status,membership_asof_mode,score_eligible,short_term_intensity) VALUES (%s,2,%s,%s,%s,%s,%s,%s,%s,1,'mild')",
            (
                test_day,
                "failed-row",
                command.model_version,
                command.source_stage,
                failed_id,
                "test",
                "partial",
                "pit_listed_intersection",
            ),
        )
        connection.commit()
        client = TestClient(router.app)
        base = "/api/v1/sector-rotation/short-term"
        target = test_day.isoformat()
        assert target in client.get(base + "/available-dates").json()["dates"]
        response = client.get(base + "/snapshot", params={"as_of_date": target})
        assert response.status_code == 200
        assert [row["sector_name"] for row in response.json()["sectors"]] == [
            "test-c08"
        ]
        assert (
            client.get(
                base + "/history",
                params={
                    "sector_names": "test-c08",
                    "start_date": target,
                    "end_date": target,
                },
            ).status_code
            == 200
        )
        assert (
            client.get(base + "/leaders", params={"as_of_date": target}).status_code
            == 200
        )
        connection.commit()
        cursor.execute(
            "SELECT * FROM sector_rotation_run_log WHERE as_of_date<>%s ORDER BY run_id",
            (test_day,),
        )
        assert cursor.fetchall() == existing_logs
        if medium_exists:
            cursor.execute(
                "SELECT * FROM sector_rotation_sector_daily_snapshot ORDER BY as_of_date,sector_level,sector_name,model_version,source_stage"
            )
            assert cursor.fetchall() == existing_medium
    finally:
        connection.rollback()
        with connection.cursor() as cursor:
            # Only delete the unique day after verifying it was initially empty.
            if scope_clear:
                cursor.execute(
                    "DELETE FROM sector_rotation_short_term_daily_snapshot WHERE as_of_date=%s",
                    (test_day,),
                )
                cursor.execute(
                    "DELETE FROM sector_rotation_run_log WHERE as_of_date=%s",
                    (test_day,),
                )
                connection.commit()
            for name in reversed(created):
                cursor.execute(f"DROP TABLE {name}")
        connection.close()

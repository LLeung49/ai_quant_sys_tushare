import os
from pathlib import Path

import pymysql
import pytest

from data_ingestion.db_config import _connection_options


pytestmark = pytest.mark.mysql


def test_medium_term_physical_tables_and_source_isolation():
    if os.environ.get("C01_RUN_MYSQL") != "1":
        pytest.skip("explicit MySQL only")
    options = _connection_options()
    options["database"] = "ai_quant_sys_tushare_test"
    connection = pymysql.connect(**options)
    try:
        cursor = connection.cursor()
        cursor.execute("DROP TABLE IF EXISTS sector_rotation_sector_daily_snapshot")
        cursor.execute("DROP TABLE IF EXISTS sector_rotation_run_log")
        for statement in (
            Path("sql/004_sector_rotation_medium_term.mysql.sql").read_text().split(";")
        ):
            if statement.strip():
                cursor.execute(statement)
        cursor.execute("SHOW COLUMNS FROM sector_rotation_sector_daily_snapshot")
        columns = {row[0] for row in cursor.fetchall()}
        assert {
            "source_stage",
            "coverage_status",
            "rs_60",
            "lifecycle_state",
        } <= columns
        cursor.execute(
            "SHOW INDEX FROM sector_rotation_sector_daily_snapshot WHERE Key_name='uq_snapshot'"
        )
        assert [row[4] for row in cursor.fetchall()] == [
            "as_of_date",
            "sector_level",
            "sector_name",
            "model_version",
            "source_stage",
        ]
        cursor.execute(
            "INSERT INTO sector_rotation_run_log (run_id,as_of_date,sector_level,model_version,source_stage,config_hash,input_fingerprint,status,started_at) VALUES ('run-a','2026-11-19',2,'v1','tushare',REPEAT('a',64),REPEAT('b',64),'succeeded',NOW()),('run-b','2026-11-19',2,'v1','akshare_baseline',REPEAT('a',64),REPEAT('c',64),'failed',NOW())"
        )
        cursor.execute(
            "INSERT INTO sector_rotation_sector_daily_snapshot (as_of_date,sector_level,sector_name,model_version,source_stage,run_id,data_source,coverage_status,membership_asof_mode) VALUES ('2026-11-19',2,'种植业','v1','tushare','run-a','tushare_sw_daily_v1','partial','pit_history'),('2026-11-19',2,'种植业','v1','akshare_baseline','run-b','akshare_legacy_equal_weight_v1','partial','pit_history')"
        )
        cursor.execute(
            "SELECT source_stage,run_id FROM sector_rotation_sector_daily_snapshot ORDER BY source_stage"
        )
        assert cursor.fetchall() == (
            ("akshare_baseline", "run-b"),
            ("tushare", "run-a"),
        )
        connection.rollback()
    finally:
        connection.close()

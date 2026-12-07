"""Fixed test-database integration; never use the production database."""

import os
from pathlib import Path

import pytest

from morning_conference.sector_rotation2.sector_etf_mapping import persist_sector
from morning_conference.sector_rotation2.etf_candidates import valid_mapping
from datetime import date


@pytest.mark.mysql
def test_fixed_mysql_transaction(monkeypatch):
    if os.environ.get("C01_RUN_MYSQL") != "1":
        pytest.skip("fixed MySQL integration is opt-in")
    import pymysql
    from data_ingestion.db_config import _connection_options

    options = _connection_options()
    options["database"] = "ai_quant_sys_tushare_test"
    assert options["database"] == "ai_quant_sys_tushare_test"
    connection = pymysql.connect(**options)
    sector = "__C12_M01_TEST__"
    try:
        with connection.cursor() as cur:
            cur.execute("SELECT DATABASE()")
            assert cur.fetchone()[0] == "ai_quant_sys_tushare_test"
            cur.execute(Path("sql/008_sector_etf_map.mysql.sql").read_text())
            cur.execute(
                "SHOW INDEX FROM trade_sector_etf_map WHERE Key_name='uk_sector_etf_map'"
            )
            index_rows = cur.fetchall()
            assert [row[4] for row in sorted(index_rows, key=lambda row: row[3])] == [
                "sector_level",
                "sector_name",
                "etf_code",
                "mapping_type",
                "effective_from",
            ]
            assert all(row[1] == 0 for row in index_rows)
            for path, table in (
                ("sql/001_market_daily_tables.mysql.sql", "trade_stock_daily_qfq"),
                (
                    "sql/004_sector_rotation_medium_term.mysql.sql",
                    "sector_rotation_run_log",
                ),
                ("sql/007_macd_pool.mysql.sql", "sector_rotation_macd_entity_daily"),
            ):
                for part in Path(path).read_text().split(";"):
                    start = part.find("CREATE TABLE " + table + " (")
                    if start >= 0:
                        statement = part[start:].replace(
                            "CREATE TABLE ", "CREATE TABLE IF NOT EXISTS ", 1
                        )
                        cur.execute(statement)
                        break
                else:
                    raise AssertionError("missing test DDL: " + table)
            cur.execute(
                "SELECT COUNT(*) FROM trade_sector_etf_map WHERE sector_name=%s",
                (sector,),
            )
            assert cur.fetchone()[0] == 0
        connection.commit()
        mapping = {
            "etf_code": "510300.SH",
            "window_start_date": "2026-09-01",
            "window_end_date": "2026-12-04",
            "sample_count": 60,
            "corr": 0.8,
            "beta": 1.0,
            "r_squared": 0.64,
            "residual_vol": 0.1,
            "sector_fit_score": 0.46,
            "confidence_status": "qualified",
        }
        event = {"sector_name": sector, "mappings": [mapping]}
        persist_sector(connection, "2026-12-04", event)
        persist_sector(connection, "2026-12-04", event)
        with connection.cursor() as cur:
            cur.execute(
                "SELECT COUNT(*),MAX(source_provider),MAX(price_source) FROM trade_sector_etf_map WHERE sector_name=%s",
                (sector,),
            )
            assert cur.fetchone() == (
                1,
                "tushare_local_sw2_etf_v1",
                "tushare_local_sw2_etf_v1",
            )
        with connection.cursor(pymysql.cursors.DictCursor) as cur:
            cur.execute(
                "SELECT * FROM trade_sector_etf_map WHERE sector_name=%s", (sector,)
            )
            assert valid_mapping(cur.fetchone(), date(2026, 12, 4), 2)
        from data_ingestion import db_config
        from morning_conference.sector_rotation2.api import repository
        from morning_conference.sector_rotation2 import sector_opportunities

        monkeypatch.setattr(
            db_config, "get_connection", lambda: pymysql.connect(**options)
        )
        monkeypatch.setattr(repository, "_require_source_database", lambda source: None)
        monkeypatch.setattr(
            repository,
            "_read_opportunity_inputs",
            lambda *a: {
                "medium_run_id": "m",
                "short_run_id": "s",
                "medium": [],
                "short": [],
            },
        )
        monkeypatch.setattr(
            sector_opportunities,
            "combine_opportunities",
            lambda *a, **kw: {"opportunities": []},
        )
        inputs = repository.EtfCandidateRepository().read_etf_inputs(
            date(2026, 12, 4), 2, "tushare", sector
        )
        assert inputs["mapping_status"] == "available"
        assert inputs["mappings"][0]["etf_code"] == "510300.SH"
        early = {
            **mapping,
            "window_start_date": "2026-08-01",
            "window_end_date": "2026-12-02",
        }
        persist_sector(
            connection, "2026-12-02", {"sector_name": sector, "mappings": [early]}
        )
        with connection.cursor() as cur:
            cur.execute(
                "SELECT effective_from,effective_to FROM trade_sector_etf_map WHERE sector_name=%s ORDER BY effective_from",
                (sector,),
            )
            assert cur.fetchall() == (
                (date(2026, 12, 2), date(2026, 12, 3)),
                (date(2026, 12, 4), None),
            )
        broken = {**mapping, "sample_count": None, "corr": None, "etf_code": None}
        with pytest.raises(Exception):
            persist_sector(
                connection, "2026-12-04", {"sector_name": sector, "mappings": [broken]}
            )
        with connection.cursor() as cur:
            cur.execute(
                "SELECT COUNT(*) FROM trade_sector_etf_map WHERE sector_name=%s AND effective_from=%s",
                (sector, "2026-12-04"),
            )
            assert cur.fetchone()[0] == 1
        persist_sector(
            connection, "2026-12-03", {"sector_name": sector, "mappings": []}
        )
        with connection.cursor() as cur:
            cur.execute(
                "SELECT effective_from,effective_to,mapping_type FROM trade_sector_etf_map WHERE sector_name=%s ORDER BY effective_from",
                (sector,),
            )
            rows = cur.fetchall()
            assert rows[0][1] == date(2026, 12, 2)
            assert rows[1][1] == date(2026, 12, 3)
            assert rows[1][2] == "return_mapping_quality_failure"
    finally:
        with connection.cursor() as cur:
            cur.execute("SELECT DATABASE()")
            assert cur.fetchone()[0] == "ai_quant_sys_tushare_test"
            cur.execute(
                "DELETE FROM trade_sector_etf_map WHERE sector_name=%s", (sector,)
            )
        connection.commit()
        connection.close()

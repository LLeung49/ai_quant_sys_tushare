"""Parameterized reads for succeeded medium-term snapshots."""

from data_ingestion.db_config import execute_query
from ..data_loader import _require_source_database


class SectorRotationRepository:
    def wave_inputs(self, code, level, start, end):
        column = "l1_code" if level == 1 else "l2_code"
        members = list(
            execute_query(
                f"SELECT stock_code,in_date,out_date,source_observed_at FROM trade_sw_member_history WHERE classification_version=%s AND {column}=%s AND in_date<=%s AND (out_date IS NULL OR out_date>%s)",
                ("SW2021", code, end, start),
            )
        )
        prices = list(
            execute_query(
                f"SELECT p.stock_code,p.trade_date,p.close_price AS close,p.adjustment_asof,p.rebuild_source,p.rebuild_validation_status FROM trade_stock_daily_qfq p WHERE p.trade_date IN (%s,%s) AND p.stock_code IN (SELECT m.stock_code FROM trade_sw_member_history m WHERE m.classification_version=%s AND m.{column}=%s AND m.in_date<=%s AND (m.out_date IS NULL OR m.out_date>%s))",
                (start, end, "SW2021", code, end, start),
            )
        )
        return members, prices

    def market_bars(self, entity, code, end, level, source):
        _require_source_database(source)
        if entity == "sector":
            source_name = (
                "tushare_sw_daily_v1"
                if source == "tushare"
                else "akshare_legacy_equal_weight_v1"
            )
            return list(
                execute_query(
                    "SELECT trade_date,open_idx AS open,high_idx AS high,low_idx AS low,close_idx AS close,total_volume AS volume,total_amount AS amount,data_source,coverage_status FROM trade_sector_daily WHERE sector_code=%s AND sector_level=%s AND data_source=%s AND trade_date<=%s ORDER BY trade_date DESC LIMIT 350",
                    (code, level, source_name, end),
                )
            )
        return list(
            execute_query(
                "SELECT trade_date,open_price AS open,high_price AS high,low_price AS low,close_price AS close,volume,amount,rebuild_source,adjustment_asof,rebuild_validation_status FROM trade_stock_daily_qfq WHERE stock_code=%s AND trade_date<=%s ORDER BY trade_date DESC LIMIT 350",
                (code, end),
            )
        )

    def available_dates(self, level, version, source):
        rows = execute_query(
            "SELECT DISTINCT r.as_of_date FROM sector_rotation_run_log r JOIN sector_rotation_sector_daily_snapshot s ON s.run_id=r.run_id WHERE r.status=%s AND r.sector_level=%s AND r.model_version=%s AND r.source_stage=%s ORDER BY r.as_of_date DESC",
            ("succeeded", level, version, source),
        )
        return [str(row["as_of_date"]) for row in rows]

    def calendar(self, level, version, source, start, end):
        trade = execute_query(
            "SELECT DISTINCT trade_date FROM trade_sector_daily WHERE sector_level=%s AND trade_date BETWEEN %s AND %s ORDER BY trade_date",
            (level, start, end),
        )
        snapshots = execute_query(
            "SELECT DISTINCT r.as_of_date FROM sector_rotation_run_log r JOIN sector_rotation_sector_daily_snapshot s ON s.run_id=r.run_id WHERE r.status=%s AND r.sector_level=%s AND r.model_version=%s AND r.source_stage=%s AND r.as_of_date BETWEEN %s AND %s ORDER BY r.as_of_date",
            ("succeeded", level, version, source, start, end),
        )
        return [str(r["trade_date"]) for r in trade], [
            str(r["as_of_date"]) for r in snapshots
        ]

    def snapshot(self, target, level, version, source):
        return list(
            execute_query(
                "SELECT s.*, (SELECT d.sector_code FROM trade_sector_daily d WHERE d.sector_name=s.sector_name AND d.sector_level=s.sector_level AND d.trade_date=s.as_of_date AND d.data_source=CASE WHEN s.source_stage='tushare' THEN 'tushare_sw_daily_v1' ELSE 'akshare_legacy_equal_weight_v1' END LIMIT 1) AS sector_code FROM sector_rotation_sector_daily_snapshot s JOIN sector_rotation_run_log r ON r.run_id=s.run_id WHERE r.status=%s AND s.as_of_date=%s AND s.sector_level=%s AND s.model_version=%s AND s.source_stage=%s ORDER BY s.composite_rank IS NULL,s.composite_rank,s.sector_name",
                ("succeeded", target, level, version, source),
            )
        )

    def history(self, names, start, end, level, version, source):
        if not 1 <= len(names) <= 5:
            raise ValueError("history_sector_count_invalid")
        marks = ",".join(["%s"] * len(names))
        return list(
            execute_query(
                f"SELECT s.* FROM sector_rotation_sector_daily_snapshot s JOIN sector_rotation_run_log r ON r.run_id=s.run_id WHERE r.status=%s AND s.as_of_date BETWEEN %s AND %s AND s.sector_level=%s AND s.model_version=%s AND s.source_stage=%s AND s.sector_name IN ({marks}) ORDER BY s.as_of_date,s.sector_name",
                ("succeeded", start, end, level, version, source, *names),
            )
        )

    def replay(self, start, end, level, version, source):
        return list(
            execute_query(
                "SELECT s.*, (SELECT d.sector_code FROM trade_sector_daily d WHERE d.sector_name=s.sector_name AND d.sector_level=s.sector_level AND d.trade_date=s.as_of_date AND d.data_source=CASE WHEN s.source_stage='tushare' THEN 'tushare_sw_daily_v1' ELSE 'akshare_legacy_equal_weight_v1' END LIMIT 1) AS sector_code FROM sector_rotation_sector_daily_snapshot s JOIN sector_rotation_run_log r ON r.run_id=s.run_id WHERE r.status=%s AND s.as_of_date BETWEEN %s AND %s AND s.sector_level=%s AND s.model_version=%s AND s.source_stage=%s ORDER BY s.as_of_date,s.composite_rank IS NULL,s.composite_rank",
                ("succeeded", start, end, level, version, source),
            )
        )


factory = SectorRotationRepository


class ShortTermRepository:
    """Only published rows attached to successful short-term runs."""

    def available_dates(self, level, version, source):
        _require_source_database(source)
        rows = execute_query(
            "SELECT DISTINCT s.as_of_date FROM sector_rotation_short_term_daily_snapshot s JOIN sector_rotation_run_log r ON r.run_id=s.run_id AND r.as_of_date=s.as_of_date AND r.sector_level=s.sector_level AND r.model_version=s.model_version AND r.source_stage=s.source_stage WHERE r.status=%s AND s.sector_level=%s AND s.model_version=%s AND s.source_stage=%s ORDER BY s.as_of_date DESC",
            ("succeeded", level, version, source),
        )
        return [str(row["as_of_date"]) for row in rows]

    def snapshot(self, target, level, version, source):
        _require_source_database(source)
        return list(
            execute_query(
                "SELECT s.*,r.source_max_trade_date,r.skipped_sector_count AS run_skipped_sector_count, (SELECT d.sector_code FROM trade_sector_daily d WHERE d.sector_name=s.sector_name AND d.sector_level=s.sector_level AND d.trade_date=s.as_of_date AND d.data_source=CASE WHEN s.source_stage='tushare' THEN 'tushare_sw_daily_v1' ELSE 'akshare_legacy_equal_weight_v1' END LIMIT 1) AS sector_code FROM sector_rotation_short_term_daily_snapshot s JOIN sector_rotation_run_log r ON r.run_id=s.run_id AND r.as_of_date=s.as_of_date AND r.sector_level=s.sector_level AND r.model_version=s.model_version AND r.source_stage=s.source_stage WHERE r.status=%s AND s.as_of_date=%s AND s.sector_level=%s AND s.model_version=%s AND s.source_stage=%s ORDER BY s.short_term_composite_rank IS NULL,s.short_term_composite_rank,s.sector_name",
                ("succeeded", target, level, version, source),
            )
        )

    def history(self, names, start, end, level, version, source):
        _require_source_database(source)
        marks = ",".join(["%s"] * len(names))
        return list(
            execute_query(
                f"SELECT s.*,r.source_max_trade_date,r.skipped_sector_count AS run_skipped_sector_count FROM sector_rotation_short_term_daily_snapshot s JOIN sector_rotation_run_log r ON r.run_id=s.run_id AND r.as_of_date=s.as_of_date AND r.sector_level=s.sector_level AND r.model_version=s.model_version AND r.source_stage=s.source_stage WHERE r.status=%s AND s.as_of_date BETWEEN %s AND %s AND s.sector_level=%s AND s.model_version=%s AND s.source_stage=%s AND s.sector_name IN ({marks}) ORDER BY s.as_of_date,s.sector_name",
                ("succeeded", start, end, level, version, source, *names),
            )
        )


short_term_factory = ShortTermRepository


class OpportunityRepository:
    """Read the two published snapshots in one read-only consistent transaction."""

    def read_opportunity_inputs(self, target, level, source):
        import pymysql
        from data_ingestion.db_config import get_connection

        _require_source_database(source)
        short_version = 'v2_short_term_pit_v1' if source == 'tushare' else 'v2_short_term'
        connection = get_connection()
        try:
            with connection.cursor(pymysql.cursors.DictCursor) as cursor:
                cursor.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ')
                cursor.execute('SET TRANSACTION READ ONLY')
                cursor.execute('START TRANSACTION WITH CONSISTENT SNAPSHOT')
                rows = []
                for table, version in (('sector_rotation_sector_daily_snapshot', 'v1'), ('sector_rotation_short_term_daily_snapshot', short_version)):
                    cursor.execute(
                        f"SELECT s.* FROM {table} s JOIN sector_rotation_run_log r ON r.run_id=s.run_id AND r.as_of_date=s.as_of_date AND r.sector_level=s.sector_level AND r.model_version=s.model_version AND r.source_stage=s.source_stage WHERE r.status=%s AND s.as_of_date=%s AND s.sector_level=%s AND s.model_version=%s AND s.source_stage=%s ORDER BY s.sector_name",
                        ('succeeded', target, level, version, source),
                    )
                    rows.append(list(cursor.fetchall()))
            def unique_run(items):
                ids = {str(row['run_id']) for row in items}
                if len(ids) > 1:
                    raise ValueError('inconsistent_snapshot_runs')
                return next(iter(ids), None)
            return {'medium': rows[0], 'short': rows[1],
                    'medium_run_id': unique_run(rows[0]), 'short_run_id': unique_run(rows[1])}
        finally:
            connection.close()


opportunity_factory = OpportunityRepository

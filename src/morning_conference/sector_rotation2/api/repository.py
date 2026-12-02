"""Parameterized reads for succeeded medium-term snapshots."""

from data_ingestion.db_config import execute_query


class SectorRotationRepository:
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
                "SELECT s.* FROM sector_rotation_sector_daily_snapshot s JOIN sector_rotation_run_log r ON r.run_id=s.run_id WHERE r.status=%s AND s.as_of_date=%s AND s.sector_level=%s AND s.model_version=%s AND s.source_stage=%s ORDER BY s.composite_rank IS NULL,s.composite_rank,s.sector_name",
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
                "SELECT s.* FROM sector_rotation_sector_daily_snapshot s JOIN sector_rotation_run_log r ON r.run_id=s.run_id WHERE r.status=%s AND s.as_of_date BETWEEN %s AND %s AND s.sector_level=%s AND s.model_version=%s AND s.source_stage=%s ORDER BY s.as_of_date,s.composite_rank IS NULL,s.composite_rank",
                ("succeeded", start, end, level, version, source),
            )
        )


factory = SectorRotationRepository

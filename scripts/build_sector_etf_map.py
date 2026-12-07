#!/usr/bin/env python3
"""Preview local ETF/sector correlations; writing requires a later authorization."""

import argparse
from datetime import date
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from data_ingestion.db_config import get_connection
from morning_conference.sector_rotation2.sector_etf_mapping import (
    persist_sector,
    preview,
    validate_plan_digest,
)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--date", required=True, type=date.fromisoformat)
    parser.add_argument("--execute", action="store_true")
    parser.add_argument("--plan-digest")
    args = parser.parse_args()
    conn = get_connection()
    try:
        plan = preview(args.date, conn)
        if args.execute:
            validate_plan_digest(plan, args.plan_digest)
            if plan["mapping_table"] != "existing":
                raise ValueError(
                    "mapping_table_missing_create_separately_after_authorization"
                )
            committed = []
            try:
                for event in plan["sectors"]:
                    count = persist_sector(conn, args.date, event)
                    committed.append({"sector": event["sector_name"], "rows": count})
            except Exception:
                print(
                    json.dumps(
                        {"status": "failed", "committed": committed}, ensure_ascii=False
                    ),
                    file=sys.stderr,
                )
                raise
            plan["execution"] = {"status": "completed", "committed": committed}
        print(json.dumps(plan, ensure_ascii=False, indent=2))
    finally:
        conn.close()


if __name__ == "__main__":
    main()

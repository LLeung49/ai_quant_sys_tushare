#!/usr/bin/env python3
"""Read-only ETF anchor equivalence preview; never mutates the database."""

import argparse
from collections import Counter
from datetime import date
from decimal import Decimal
import hashlib
import json
from pathlib import Path
import sys

import pymysql

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from data_ingestion.db_config import get_connection
from data_ingestion.etf_anchor_alignment import (
    ROW_FIELDS,
    ROW_JOIN,
    align_locked,
    assess_rows,
    fetch_anchor_factors,
    snapshot_digest,
)
from data_ingestion.market_universe import _read_universe_snapshot
from data_ingestion.stock_listing_source import _count_attempts
from data_ingestion.tushare_transport import TushareTransport


def preview(target, output):
    assets = _read_universe_snapshot(target)["securities"]
    etfs = {
        code for code, value in assets.items() if value["asset_type"] == "exchange_etf"
    }
    connection = get_connection()
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT DATABASE()")
            if cursor.fetchone()[0] != "ai_quant_sys_tushare":
                raise ValueError("formal_schema_required")
            cursor.execute("SET TRANSACTION READ ONLY")
            cursor.execute("START TRANSACTION WITH CONSISTENT SNAPSHOT")
            cursor.execute(
                "SELECT stock_code,COUNT(DISTINCT adjustment_asof) FROM trade_stock_daily_qfq WHERE rebuild_source='ts_fund_ratio_v1' GROUP BY stock_code HAVING COUNT(DISTINCT adjustment_asof)>1"
            )
            codes = {r[0] for r in cursor.fetchall()} & etfs
            cursor.execute(
                "SELECT DISTINCT adjustment_asof FROM trade_stock_daily_qfq WHERE rebuild_source='ts_fund_ratio_v1' AND adjustment_asof IS NOT NULL ORDER BY adjustment_asof"
            )
            days = [r[0] for r in cursor.fetchall()]
        print(f"preview etfs={len(codes)} anchor_dates={len(days)}", flush=True)
        with _count_attempts() as attempts:
            factor_by_day = fetch_anchor_factors(TushareTransport(), days)
        count = attempts[0]
        print(f"factor_attempts={count}", flush=True)
        results = []
        with connection.cursor(pymysql.cursors.SSDictCursor) as cursor:
            cursor.execute(
                "SELECT "
                + ROW_FIELDS
                + ROW_JOIN
                + "WHERE q.stock_code IN (SELECT stock_code FROM trade_stock_daily_qfq WHERE rebuild_source='ts_fund_ratio_v1' GROUP BY stock_code HAVING COUNT(DISTINCT adjustment_asof)>1) ORDER BY q.stock_code,q.trade_date"
            )
            current = None
            group = []

            def finish():
                if current not in codes:
                    return
                factors = {
                    day: values[current]
                    for day, values in factor_by_day.items()
                    if current in values
                }
                ok, reason, anchor = assess_rows(group, factors)
                results.append(
                    {
                        "code": current,
                        "eligible": ok,
                        "reason": reason,
                        "anchor": anchor.isoformat() if anchor else None,
                        "rows": len(group),
                        "snapshot_digest": snapshot_digest(group),
                        "anchor_factors": {
                            day.isoformat(): str(factors[day])
                            for day in sorted(
                                {
                                    row["adjustment_asof"]
                                    for row in group
                                    if row["adjustment_asof"] is not None
                                }
                            )
                            if day in factors
                        },
                    }
                )
                if len(results) % 100 == 0:
                    print(f"assessed {len(results)}/{len(codes)}", flush=True)

            for row in cursor:
                if row["stock_code"] != current:
                    if current is not None:
                        finish()
                    current, group = row["stock_code"], []
                if current in codes:
                    group.append(row)
            if current is not None:
                finish()
        reasons = Counter(r["reason"] for r in results)
        summary = {
            "target": target.isoformat(),
            "universe_etfs": len(etfs),
            "multi_anchor_etfs": len(codes),
            "assessed": len(results),
            "anchor_dates": [d.isoformat() for d in days],
            "factor_attempts": count,
            "eligible": sum(r["eligible"] for r in results),
            "skipped": sum(not r["eligible"] for r in results),
            "reasons": dict(reasons),
            "limitations": [
                "anchor factors observed now; historical upstream revisions not independently checked",
                "local raw/qfq OHLC consistency is not proof of every historic factor",
            ],
            "securities": results,
        }
        if len(results) != len(codes):
            raise RuntimeError("inventory_changed_or_incomplete")
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n")
        print(
            json.dumps(
                {k: v for k, v in summary.items() if k != "securities"},
                ensure_ascii=False,
            ),
            flush=True,
        )
    finally:
        connection.rollback()
        connection.close()


def execute_review(
    review_path, expected_sha256, output, *, expected_database="ai_quant_sys_tushare"
):
    """Execute only the exact reviewed preview, rechecking source and locked rows."""
    if expected_database not in {"ai_quant_sys_tushare", "ai_quant_sys_tushare_test"}:
        raise ValueError("schema_rejected")
    raw = review_path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != expected_sha256:
        raise ValueError("review_digest_mismatch")
    review = json.loads(raw)
    items = review["securities"]
    if len(items) != review["assessed"] or len({item["code"] for item in items}) != len(
        items
    ):
        raise ValueError("review_invalid")
    days = [date.fromisoformat(day) for day in review["anchor_dates"]]
    with _count_attempts() as attempts:
        factors = fetch_anchor_factors(TushareTransport(), days)
    with output.open("x", encoding="utf-8") as report:
        report.write(
            json.dumps(
                {"review_sha256": expected_sha256, "factor_attempts": attempts[0]}
            )
            + "\n"
        )
        report.flush()
        connection = get_connection()
        try:
            with connection.cursor() as cursor:
                cursor.execute("SELECT DATABASE()")
                if cursor.fetchone()[0] != expected_database:
                    raise ValueError("formal_schema_required")
            for item in items:
                code = item["code"]
                if not item["eligible"]:
                    result = {
                        "code": code,
                        "status": "skipped",
                        "reason": item["reason"],
                    }
                else:
                    current = {
                        day: rows[code] for day, rows in factors.items() if code in rows
                    }
                    previous = {
                        date.fromisoformat(k): Decimal(v)
                        for k, v in item["anchor_factors"].items()
                    }
                    try:
                        if any(
                            day not in current or Decimal(str(current[day])) != value
                            for day, value in previous.items()
                        ):
                            raise ValueError("anchor_factor_drift")
                        with connection.cursor(pymysql.cursors.DictCursor) as cursor:
                            changed = align_locked(
                                cursor,
                                code,
                                item["snapshot_digest"],
                                current,
                                date.fromisoformat(item["anchor"]),
                            )
                        connection.commit()
                        result = {
                            "code": code,
                            "status": "aligned",
                            "rows_changed": changed,
                        }
                    except (ValueError, RuntimeError, pymysql.MySQLError) as error:
                        connection.rollback()
                        result = {
                            "code": code,
                            "status": "skipped",
                            "reason": str(error),
                        }
                report.write(json.dumps(result, ensure_ascii=False) + "\n")
                report.flush()
        finally:
            connection.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--date", type=date.fromisoformat)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--execute-review", type=Path)
    parser.add_argument("--review-sha256")
    args = parser.parse_args()
    if args.execute_review:
        if args.date or not args.review_sha256:
            parser.error("execution requires --review-sha256 and no --date")
        execute_review(args.execute_review, args.review_sha256, args.output)
    elif args.date and not args.review_sha256:
        preview(args.date, args.output)
    else:
        parser.error("preview requires --date")

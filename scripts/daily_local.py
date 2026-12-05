#!/usr/bin/env python3
"""Manual, sequential entry to existing C02–C08 services."""

import argparse
from datetime import date, timedelta
import importlib.util
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
STEPS = ("market", "pattern", "macd", "members", "industry", "macd_pool", "medium", "short")


def coverage(assets, tracks):
    groups = {"沪深股票": [], "ETF": []}
    for code, asset in assets.items():
        if asset["asset_type"] == "a_share" and code.endswith((".SH", ".SZ")):
            groups["沪深股票"].append(code)
        elif asset["asset_type"] == "exchange_etf":
            groups["ETF"].append(code)
    details = {}
    for name, codes in groups.items():
        counts = [sum(code in track for track in tracks) for code in codes]
        details[name] = {
            "total": len(codes),
            "complete": counts.count(3),
            "inconsistent": counts.count(1) + counts.count(2),
        }
    ready = all(
        v["total"] and v["complete"] / v["total"] >= 0.99 and not v["inconsistent"]
        for v in details.values()
    )
    return {"ready": ready, "groups": details}


def check_market(target):
    from data_ingestion.db_config import execute_query
    from data_ingestion.market_universe import _read_universe_snapshot

    assets = _read_universe_snapshot(target)["securities"]
    tracks = []
    for table in (
        "trade_stock_daily_raw",
        "trade_stock_daily_qfq",
        "trade_stock_daily_bfq",
    ):
        rows = execute_query(
            f"SELECT stock_code FROM {table} WHERE trade_date=%s", (target,)
        )
        tracks.append({row["stock_code"] for row in rows})
    result = coverage(assets, tracks)
    print("目标日三轨覆盖:", result["groups"], flush=True)
    if not result["ready"]:
        raise RuntimeError("目标日行情不足或三轨不一致，请查看日更报告")


def scanner(filename, name):
    spec = importlib.util.spec_from_file_location(
        name, ROOT / "src/pattern_detection" / filename
    )
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def run_step(step, target):
    from data_ingestion.db_config import _connection_options, execute_query

    if _connection_options()["database"] != "ai_quant_sys_tushare":
        raise RuntimeError("日常任务只支持正式业务库 ai_quant_sys_tushare")
    if step == "market":
        from data_ingestion.market_update import (
            MarketUpdateRequest,
            _create_market_update_progress,
            _update_market_history,
        )

        progress = _create_market_update_progress(sys.stderr)
        try:
            result = _update_market_history(
                MarketUpdateRequest(target_date=target, dry_run=False),
                "tushare",
                report_dir=ROOT / "outputs",
                progress=progress,
            )
        finally:
            progress.close()
        print("行情:", result.status, "报告:", result.report_path, flush=True)
        if result.status in ("failed", "closed") or any(
            s.status == "failed" for s in result.securities
        ):
            raise RuntimeError("行情日更失败或目标日非交易日")
        check_market(target)
        return
    check_market(target)
    if step == "pattern":
        mod = scanner("9-形态选股雷达.py", "daily_pattern_radar")
        result = mod.scan_pattern_radar(mod.PatternRadarRequest(target_date=target))
        report = mod._write_pattern_radar_report(result)
        print(
            "形态雷达:",
            result.status,
            "扫描",
            result.scanned_count,
            "跳过",
            result.skipped_count,
            "失败",
            result.failed_count,
            "报告",
            report,
            "CSV",
            result.stock_csv,
            result.etf_csv,
            flush=True,
        )
        if (
            not result.scanned_count
            or result.failed_count
            or result.status in ("failed", "closed")
        ):
            raise RuntimeError("形态雷达失败")
    elif step == "macd":
        mod = scanner("10-MACD全市场扫描选股.py", "daily_macd_scanner")
        result = mod.scan_macd_market(mod.MacdScannerRequest(target_date=target))
        print(
            "MACD:",
            result.status,
            "扫描",
            result.scanned_count,
            "跳过",
            result.skipped_count,
            "失败",
            result.failed_count,
            "报告",
            result.report_path,
            "CSV",
            result.stock_csv,
            result.etf_csv,
            flush=True,
        )
        if not result.scanned_count or result.failed_count or result.status == "failed":
            raise RuntimeError("MACD 扫描失败")
    elif step == "members":
        from morning_conference.sector_rotation.industry_meta import (
            IndustrySyncCommand,
            sync_sw_industry_members,
        )

        rows = execute_query(
            "SELECT industry_code FROM trade_sw_industry WHERE classification_version='SW2021' AND industry_level=2 AND is_published=1 ORDER BY industry_code"
        )
        codes = tuple(row["industry_code"] for row in rows)
        if not codes:
            raise RuntimeError("没有已发布的申万二级行业")
        result = sync_sw_industry_members(
            IndustrySyncCommand(target, codes, "tushare"),
            on_industry_collected=lambda *args: print("行业成员:", args, flush=True),
        )
        print(
            "行业成员:",
            result.coverage_status,
            "行业数",
            len(result.industries),
            flush=True,
        )
    elif step == "industry":
        from morning_conference.sector_rotation.sector_market_data import (
            SectorMarketCommand,
            prepare_sector_market_data,
        )

        rows = execute_query(
            "SELECT industry_code FROM trade_sw_industry WHERE classification_version='SW2021' AND industry_level IN (1,2) AND is_published=1 ORDER BY industry_code"
        )
        codes = tuple(row["industry_code"] for row in rows)
        if not codes:
            raise RuntimeError("没有已发布行业")
        dates = execute_query(
            "SELECT sector_code, MAX(trade_date) AS latest FROM trade_sector_daily WHERE trade_date < %s GROUP BY sector_code",
            (target,),
        )
        latest = {row["sector_code"]: row["latest"] for row in dates}
        for offset in range(0, len(codes), 5):
            batch = codes[offset : offset + 5]
            start = min(
                (latest[code] + timedelta(days=1) if latest.get(code) else target)
                for code in batch
            )
            if (target - start).days > 31:
                raise RuntimeError("行业库存落后超过 31 天，请先人工确认补数范围")
            result = prepare_sector_market_data(
                SectorMarketCommand(start, target, batch, "tushare")
            )
            print(
                "行业日线:",
                offset + len(batch),
                "/",
                len(codes),
                result.coverage_status,
                flush=True,
            )
            if result.coverage_status == "failed":
                raise RuntimeError("行业日线计算失败")
    elif step == "medium":
        from morning_conference.sector_rotation2.medium_term_rotation import (
            MediumTermRotationQuery,
            load_medium_term_rotation,
        )

        for level in (1, 2):
            result = load_medium_term_rotation(
                MediumTermRotationQuery(target, level, "tushare"), persist=True
            )
            print(
                "中期轮动:",
                level,
                result.availability,
                "行业数",
                len(result.rows),
                result.coverage_notes,
                flush=True,
            )
            if result.availability == "not_available":
                raise RuntimeError("中期轮动数据不足")
    elif step == "macd_pool":
        from morning_conference.sector_rotation2.run_macd_daily import run

        for level in (1, 2):
            print("MACD 标的池:", run(target.isoformat(), level), flush=True)
    elif step == "short":
        from morning_conference.sector_rotation2.short_term_rotation import (
            ShortTermRotationCommand,
            run_short_term_rotation,
        )

        for level in (1, 2):
            result = run_short_term_rotation(
                ShortTermRotationCommand(target, level, "tushare"), persist=True
            )
            notes = [
                note for note in result.coverage_notes if "_valid_count=" not in note
            ]
            print(
                "短期轮动:",
                level,
                result.availability,
                "可评分",
                result.eligible_sector_count,
                "跳过",
                result.skipped_sector_count,
                "总行业",
                result.total_sector_count,
                "运行",
                result.run_id,
                "说明",
                notes,
                flush=True,
            )
            if result.availability == "not_available" or not result.run_id:
                raise RuntimeError("短期轮动数据不足或快照未写入")


def main(argv=None):
    parser = argparse.ArgumentParser(description="本机手动执行 C02–C08；默认仅展示计划")
    parser.add_argument(
        "--date", required=True, help="已收盘且数据已发布的交易日，YYYY-MM-DD"
    )
    parser.add_argument("--step", choices=("all", *STEPS), default="all")
    parser.add_argument(
        "--execute", action="store_true", help="实际请求数据并写入正式业务库"
    )
    args = parser.parse_args(argv)
    try:
        target = date.fromisoformat(args.date)
        if target > date.today():
            raise ValueError("目标日不能在未来")
    except ValueError as exc:
        print(f"日期错误: {exc}", file=sys.stderr)
        return 2
    selected = STEPS if args.step == "all" else (args.step,)
    print(
        "计划:",
        target,
        " → ".join(selected),
        "（执行）" if args.execute else "（仅预览）",
        flush=True,
    )
    if not args.execute:
        return 0
    import os

    os.chdir(ROOT)
    try:
        for step in selected:
            print(f"\n开始 {step}", flush=True)
            run_step(step, target)
    except Exception as exc:
        print(f"停止于 {step}: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

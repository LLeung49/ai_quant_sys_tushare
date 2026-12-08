#!/usr/bin/env python3
"""Manual, sequential entry to existing C02–C08 services."""

import argparse
from datetime import date, timedelta
import importlib.util
from pathlib import Path
import sys
import json
import time
from collections import defaultdict

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
STEPS = (
    "market",
    "pattern",
    "macd",
    "members",
    "industry",
    "macd_pool",
    "medium",
    "short",
)


KNOWN_ISOLATED = {"801890.SI", "801078.SI"}
_last_coverage = None


def plan_industry_windows(target, catalog, latest):
    grouped = defaultdict(list)
    isolated, older_gaps, unknown = [], [], []
    floor = target - timedelta(days=61)
    for row in catalog:
        code, level = row["industry_code"], row["industry_level"]
        if code in KNOWN_ISOLATED:
            isolated.append(
                {
                    "code": code,
                    "level": level,
                    "reason": "301661.SZ 缺口，保留 partial/缺口",
                    "latest_same_source": latest.get((code, level)),
                    "target_row_exists": latest.get((code, level)) == target,
                }
            )
            continue
        last = latest.get((code, level))
        if last is None:
            unknown.append({"code": code, "level": level, "reason": "历史起点未知"})
            start = floor
        else:
            if isinstance(last, str):
                last = date.fromisoformat(last)
            start = last + timedelta(days=1)
            if start < floor:
                older_gaps.append(
                    {
                        "code": code,
                        "level": level,
                        "start": start,
                        "end": floor - timedelta(days=1),
                    }
                )
                start = floor
        while start <= target:
            end = min(start + timedelta(days=30), target)
            grouped[(start, end)].append(code)
            start = end + timedelta(days=1)
    batches = []
    for (start, end), codes in sorted(grouped.items()):
        for i in range(0, len(codes), 5):
            batches.append(
                {"start": start, "end": end, "codes": tuple(codes[i : i + 5])}
            )
    return {
        "batches": batches,
        "isolated": isolated,
        "older_gaps": older_gaps,
        "unknown_history": unknown,
    }


def inventory_preview(target):
    import pymysql
    from data_ingestion.db_config import _connection_options, get_connection

    if _connection_options()["database"] != "ai_quant_sys_tushare":
        raise RuntimeError("日常任务只支持正式业务库 ai_quant_sys_tushare")
    conn = get_connection()
    try:
        with conn.cursor(pymysql.cursors.DictCursor) as cur:
            cur.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ")
            cur.execute("SET TRANSACTION READ ONLY")
            cur.execute("START TRANSACTION WITH CONSISTENT SNAPSHOT")
            cur.execute(
                "SELECT industry_code,industry_level FROM trade_sw_industry WHERE classification_version=%s AND industry_level IN (1,2) AND is_published=1 ORDER BY industry_code",
                ("SW2021",),
            )
            catalog = list(cur.fetchall())
            cur.execute(
                "SELECT sector_code,sector_level,MAX(trade_date) AS latest FROM trade_sector_daily WHERE classification_version=%s AND data_source=%s AND trade_date<=%s GROUP BY sector_code,sector_level",
                ("SW2021", "tushare_sw_daily_v1", target),
            )
            latest = {
                (r["sector_code"], r["sector_level"]): r["latest"]
                for r in cur.fetchall()
            }
            cur.execute(
                "SELECT MIN(source_observed_at) AS earliest_observation, MAX(source_observed_at) AS latest_observation, COUNT(*) AS member_rows FROM trade_sw_member_history WHERE classification_version=%s AND in_date<=%s AND (out_date IS NULL OR out_date>%s)",
                ("SW2021", target, target),
            )
            members = cur.fetchone()
            cur.execute(
                "SELECT MAX(trade_date) AS latest FROM trade_stock_daily_raw WHERE trade_date<=%s",
                (target,),
            )
            stock = cur.fetchone()
            cur.execute(
                "SELECT COUNT(*) AS target_rows FROM trade_stock_daily_raw WHERE trade_date=%s",
                (target,),
            )
            stock_count = cur.fetchone()
            plan = plan_industry_windows(target, catalog, latest)
            plan.update(
                target=target,
                catalog_count=len(catalog),
                member_observation=members,
                latest_stock=stock,
                target_stock=stock_count,
                request_estimate={
                    "c06_sw_daily_logical_if_completed": sum(
                        len(b["codes"]) for b in plan["batches"]
                    ),
                    "c06_stock_basic_per_nonempty_member_batch": "6至9次；无成员时0次，失败可能提前停止",
                    "c06_stock_basic_planned_no_fallback_upper": 9
                    * len(plan["batches"]),
                    "full_workflow_and_retries": "未知：C02、名单、实际成员、个体隔离复试及重试尚未盘点",
                },
                inventory_mode="只读一致视图",
            )
            return plan
    finally:
        conn.close()


class _IndustryProgress:
    def __init__(self, total, *, stream, clock=time.monotonic):
        self.total, self.stream, self.clock = total, stream, clock
        self.completed = self.complete_count = self.partial = 0
        self.closed = False
        self.last = clock()
        self.bar = None
        if stream.isatty():
            from tqdm import tqdm

            self.bar = tqdm(total=total, desc="行业日线", unit="批", file=stream)
        else:
            self._emit("started")

    def _emit(self, phase):
        print(
            f"industry_progress completed={self.completed} total={self.total} complete={self.complete_count} partial={self.partial} phase={phase}",
            file=self.stream,
            flush=True,
        )
        self.last = self.clock()

    def advance(self, partial):
        self.completed += 1
        self.partial += bool(partial)
        self.complete_count += not partial
        if self.bar is not None:
            self.bar.update(1)
            self.bar.set_postfix(
                complete=self.complete_count, partial=self.partial, refresh=False
            )
        elif self.completed % 10 == 0 or self.clock() - self.last >= 60:
            self._emit("running")

    def finish(self):
        if self.closed:
            return
        if self.bar is not None:
            self.bar.close()
            self.bar = None
        else:
            self._emit("finished")
        self.closed = True

    def close(self):
        if self.closed:
            return
        if self.bar is not None:
            self.bar.close()
            self.bar = None
        else:
            self._emit("interrupted")
        self.closed = True


def execute_industry_batches(plan, run_batch, *, progress=None):
    missing = []
    current_partial = False

    def collect(batch, result):
        nonlocal current_partial
        current_partial |= result.coverage_status != "complete"
        if result.coverage_status == "failed":
            raise RuntimeError("行业日线计算失败，停止后续步骤")
        returned = {bar.sector_code for bar in result.bars}
        return [
            {
                "code": code,
                "start": batch["start"],
                "end": batch["end"],
                "reason": "source_no_bar_in_result",
            }
            for code in batch["codes"]
            if code not in returned
        ]

    for batch in plan["batches"]:
        current_partial = False
        try:
            result = run_batch(batch)
        except ValueError as exc:
            if str(exc) != "source_empty" or len(batch["codes"]) == 1:
                raise
            # sw_daily reports source_empty without identifying a symbol. Only
            # isolate after another symbol in the same window succeeds.
            succeeded = 0
            individual_missing = []
            for code in batch["codes"]:
                single = {**batch, "codes": (code,)}
                try:
                    individual = run_batch(single)
                except ValueError as inner:
                    if str(inner) != "source_empty":
                        raise
                    individual_missing.append(
                        {
                            "code": code,
                            "start": batch["start"],
                            "end": batch["end"],
                            "reason": "source_empty",
                        }
                    )
                    continue
                local_missing = collect(single, individual)
                individual_missing.extend(local_missing)
                if not local_missing:
                    succeeded += 1
            if not succeeded:
                raise ValueError("source_empty") from exc
            missing.extend(individual_missing)
            current_partial |= bool(individual_missing)
        else:
            local_missing = collect(batch, result)
            missing.extend(local_missing)
            current_partial |= bool(local_missing)
        if progress is not None:
            progress.advance(current_partial)
    return missing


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
    global _last_coverage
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
    current = (target, result["groups"])
    if current != _last_coverage or not result["ready"]:
        print("目标日三轨覆盖:", result["groups"], flush=True)
    _last_coverage = current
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
        progress = mod._new_pattern_radar_progress(sys.stderr)
        try:
            result = mod.scan_pattern_radar(
                mod.PatternRadarRequest(target_date=target),
                progress=progress,
                show_details=False,
            )
            if progress is not None:
                progress.finish()
        finally:
            if progress is not None:
                progress.close()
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

        plan = inventory_preview(target)
        windows = sorted(
            {(str(batch["start"]), str(batch["end"])) for batch in plan["batches"]}
        )
        print(
            "行业计划: 批次",
            len(plan["batches"]),
            "窗口",
            windows,
            "隔离",
            plan["isolated"],
            "更早缺口",
            plan["older_gaps"],
            "历史起点未知",
            plan["unknown_history"],
            flush=True,
        )
        if not plan["catalog_count"] or not plan["member_observation"]["member_rows"]:
            raise RuntimeError("缺少已发布行业或成员证据")
        progress = _IndustryProgress(len(plan["batches"]), stream=sys.stderr)
        try:
            missing = execute_industry_batches(
                plan,
                lambda batch: prepare_sector_market_data(
                    SectorMarketCommand(
                        batch["start"], batch["end"], batch["codes"], "tushare"
                    )
                ),
                progress=progress,
            )
            progress.finish()
        except BaseException:
            print(
                f"行业日线中断：已处理 {progress.completed}/{progress.total} 批；当前批次可能已有部分提交，请核对后继续。",
                file=sys.stderr,
                flush=True,
            )
            raise
        finally:
            progress.close()
        print(
            "行业批次: 已处理",
            progress.completed,
            "complete",
            progress.complete_count,
            "partial",
            progress.partial,
            flush=True,
        )
        if plan["isolated"] or plan["older_gaps"] or plan["unknown_history"] or missing:
            print(
                "行业总体: partial（存在隔离或历史缺口）",
                "未返回行业:",
                missing,
                flush=True,
            )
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
            print(f"短期轮动: 开始 {level} 级", flush=True)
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
            print(f"短期轮动: {level} 级已写入，运行 {result.run_id}", flush=True)


def main(argv=None):
    global _last_coverage
    _last_coverage = None
    parser = argparse.ArgumentParser(description="本机手动执行 C02–C08；默认仅展示计划")
    parser.add_argument(
        "--date", required=True, help="已收盘且数据已发布的交易日，YYYY-MM-DD"
    )
    parser.add_argument("--step", choices=("all", *STEPS), default="all")
    parser.add_argument(
        "--execute", action="store_true", help="实际请求数据并写入正式业务库"
    )
    parser.add_argument(
        "--refresh-members", action="store_true", help="all 时显式刷新成员"
    )
    parser.add_argument(
        "--inventory-preview", action="store_true", help="仅只读盘点本地行业库存"
    )
    args = parser.parse_args(argv)
    if args.refresh_members and args.step != "all":
        parser.error("--refresh-members 仅支持 --step all")
    if args.inventory_preview and (
        args.execute or args.step not in ("all", "industry")
    ):
        parser.error(
            "--inventory-preview 仅支持 all/industry 且不能与 --execute 同时使用"
        )
    try:
        target = date.fromisoformat(args.date)
        if target > date.today():
            raise ValueError("目标日不能在未来")
    except ValueError as exc:
        print(f"日期错误: {exc}", file=sys.stderr)
        return 2
    selected = (
        tuple(s for s in STEPS if s != "members" or args.refresh_members)
        if args.step == "all"
        else (args.step,)
    )
    print(
        "计划:",
        target,
        " → ".join(selected),
        "（执行）" if args.execute else "（仅预览）",
        flush=True,
    )
    if args.inventory_preview:
        try:
            print(
                "只读库存预演:",
                json.dumps(inventory_preview(target), ensure_ascii=False, default=str),
                flush=True,
            )
        except Exception as exc:
            print(f"只读预演失败: {type(exc).__name__}: {exc}", file=sys.stderr)
            return 1
        return 0
    if not args.execute:
        return 0
    import os

    os.chdir(ROOT)
    try:
        for step in selected:
            print(f"\n开始 {step}", flush=True)
            started = time.monotonic()
            run_step(step, target)
            print(f"完成 {step}: 耗时 {time.monotonic() - started:.2f} 秒", flush=True)
    except Exception as exc:
        print(f"停止于 {step}: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

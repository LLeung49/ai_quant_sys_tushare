"""Read the supervised C02 daily run and three projection counts."""

import argparse
from datetime import date, datetime
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from data_ingestion.db_config import execute_query  # noqa: E402


TABLES = (
    "trade_stock_daily_raw",
    "trade_stock_daily_qfq",
    "trade_stock_daily_bfq",
)


def _values(line: str) -> dict[str, str] | None:
    try:
        return dict(part.split("=", 1) for part in line.split()[1:])
    except (ValueError, AttributeError):
        return None


def parse_collection_progress(lines: list[str]) -> dict | None:
    snapshots = []
    last_started = -1
    for index, line in enumerate(lines):
        if not line.startswith("daily_progress "):
            continue
        values = _values(line)
        if values is None:
            continue
        required = {
            "completed",
            "total",
            "updated",
            "unchanged",
            "suspended",
            "pending",
            "failed",
            "current",
            "phase",
        }
        if not required <= values.keys():
            continue
        try:
            parsed = {
                key: int(values[key])
                for key in (
                    "completed",
                    "total",
                    "updated",
                    "unchanged",
                    "suspended",
                    "pending",
                    "failed",
                )
            }
        except ValueError:
            continue
        parsed.update(
            format="snapshot",
            current=values["current"],
            phase=values["phase"],
        )
        if parsed["phase"] == "started":
            last_started = index
            snapshots.clear()
        if index >= last_started:
            snapshots.append(parsed)
    if snapshots:
        result = snapshots[-1]
        prefetch = next(
            (
                line
                for line in reversed(lines[: last_started + 1])
                if line.startswith("daily_batch_prefetch ")
            ),
            None,
        )
        result["prefetch"] = prefetch
        return result

    prefetch_indices = [
        index
        for index, line in enumerate(lines)
        if line.startswith("daily_batch_prefetch ")
    ]
    if not prefetch_indices:
        return None
    current = lines[prefetch_indices[-1] :]
    started = {}
    completed = 0
    by_market = {"batch": 0, "per_security": 0}
    reconciliation_done = 0
    for line in current[1:]:
        if line.startswith("daily_security_start "):
            values = _values(line)
            if values and {"code", "reason", "market"} <= values.keys():
                started[values["code"]] = values
        elif line.startswith("daily_security_done "):
            values = _values(line)
            if not values or "code" not in values:
                continue
            source = started.pop(values["code"], None)
            completed += 1
            if source is not None and source["market"] in by_market:
                by_market[source["market"]] += 1
                if source["reason"] == "scheduled_reconciliation":
                    reconciliation_done += 1
    last = next(reversed(started.values()), None)
    return {
        "format": "legacy",
        "prefetch": current[0],
        "completed": completed,
        "by_market": by_market,
        "reconciliation_done": reconciliation_done,
        "current": last["code"] if last else None,
        "reason": last["reason"] if last else None,
        "market": last["market"] if last else None,
    }


def print_collection_progress(target_date: date) -> None:
    log = ROOT / "outputs" / f"c02_daily_{target_date.isoformat()}.log"
    try:
        lines = log.read_text(encoding="utf-8").splitlines()
    except OSError:
        return
    progress = parse_collection_progress(lines)
    if progress is None:
        return
    if progress.get("prefetch"):
        print(f"本次预取：{progress['prefetch']}")
    if progress["format"] == "snapshot":
        print(
            f"本次采集完成：{progress['completed']}/{progress['total']} 只；"
            f"更新 {progress['updated']}，未变 {progress['unchanged']}，"
            f"停牌 {progress['suspended']}，待处理 {progress['pending']}，"
            f"失败 {progress['failed']}；阶段 {progress['phase']}"
        )
        if progress["current"] != "none":
            print(f"当前证券：{progress['current']}")
        return
    print(
        f"本次采集完成：{progress['completed']} 只；"
        f"批量 {progress['by_market']['batch']}，"
        f"逐只 {progress['by_market']['per_security']}；"
        f"计划对账完成 {progress['reconciliation_done']} 只"
    )
    if progress["current"]:
        print(
            f"当前采集：{progress['current']}；原因 {progress['reason']}；"
            f"行情路径 {progress['market']}"
        )


def snapshot(target_date: date) -> None:
    label = target_date.isoformat()
    log = ROOT / "outputs" / f"c02_daily_{label}.jsonl"
    events = []
    if log.exists():
        try:
            with log.open(encoding="utf-8") as handle:
                for line in handle:
                    try:
                        event = json.loads(line)
                    except ValueError:
                        continue
                    if isinstance(event, dict) and event.get("target") in (
                        None,
                        label,
                    ):
                        events.append(event)
        except OSError:
            pass
    print(f"查询时间：{datetime.now().astimezone():%Y-%m-%d %H:%M:%S %Z}")
    print(f"目标交易日：{label}")
    if events:
        latest = events[-1]
        detail = latest.get("stage", "unknown")
        if "exit_code" in latest:
            detail += f" (exit_code={latest['exit_code']})"
        print(f"监督日志：{detail}；事件数：{len(events)}")
    else:
        print("监督日志：未找到可用事件")
    try:
        counts = {
            table: execute_query(
                f"SELECT COUNT(DISTINCT stock_code) AS n FROM {table} "
                "WHERE trade_date=%s",
                (label,),
            )[0]["n"]
            for table in TABLES
        }
    except Exception:
        print("三轨数量：读取失败；请检查本地数据库配置和连接。")
    else:
        for table, count in counts.items():
            print(f"  {table}：{count} 只")
    print_collection_progress(target_date)
    print("提示：数量相等或进程结束不能证明三轨集合、逐证券状态及全市场验收通过。")


def main() -> None:
    parser = argparse.ArgumentParser(description="只读查看 C02 自动日更进度")
    parser.add_argument("--target-date", type=date.fromisoformat, required=True)
    parser.add_argument("--watch", action="store_true", help="每 60 秒刷新一次")
    args = parser.parse_args()
    while True:
        snapshot(args.target_date)
        if not args.watch:
            return
        try:
            time.sleep(60)
        except KeyboardInterrupt:
            print("已退出查看，后台日更不受影响。")
            return


if __name__ == "__main__":
    main()

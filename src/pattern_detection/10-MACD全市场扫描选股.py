# -*- coding: utf-8 -*-
"""
MACD全市场扫描选股策略 - 第一步: 动能+趋势股票池生成

策略说明:
  根据《MACD全市场扫描选股策略》需求文档的第一阶段【门槛筛选】:
  1. 近两天MACD发生金叉 (DIF上穿DEA, T-0或T-1交易日)
  2. DIF与DEA均在0轴以上 (零轴上金叉，确认强势多头趋势)
  3. 成交量放量，成交量在MA20均量的1.5倍以上 (量价配合，动能充足)

模块结构:
  - 继承 `9-形态选股雷达.py` 的全市场高效批量数据加载架构 (SQL单次查询 + pandas分组)
  - 模块化设计 `step1_filter_macd_momentum_trend` 供后续阶段组合调用
  - 股票和场内基金分别展示并导出 CSV 候选池

运行方式: python src/pattern_detection/10-MACD全市场扫描选股.py
"""

import os
import sys
import time
import numpy as np
import pandas as pd
import talib
from dataclasses import dataclass
from datetime import date
import json
from pathlib import Path
import re
from tempfile import NamedTemporaryFile
from typing import Literal, Mapping, Protocol
from uuid import uuid4
from tqdm import tqdm

# 兼容包导入路径
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from data_ingestion.db_config import execute_query  # noqa: E402
from pattern_detection.instrument_names import get_scan_names  # noqa: E402
from data_ingestion import market_universe  # noqa: E402
from data_ingestion.tushare_transport import TushareTransport  # noqa: E402

# ============================================================
# 策略参数配置 (门槛筛选)
# ============================================================
LOAD_BACK = 120  # 数据加载回看K线数
FAST_PERIOD = 12  # MACD快线周期
SLOW_PERIOD = 26  # MACD慢线周期
SIGNAL_PERIOD = 9  # MACD信号线周期
VOL_MA_PERIOD = 20  # 成交量均线周期
VOL_RATIO_THRESHOLD = 1.5  # 成交量放量阈值 (1.5倍MA20)
GC_LOOKBACK_DAYS = 2  # MACD金叉允许的近几天范围 (2天内)
REQUIRE_ZERO_ABOVE = True  # 是否严格要求DIF和DEA都在0轴以上


# ============================================================
# 批量数据加载 (继承模板 SQL 优化逻辑)
# ============================================================


def batch_load_recent(days_back=120, end_date=None):
    """
    批量加载全市场近 N 个交易日的 K 线数据
    比逐只查询快数十倍
    """
    if end_date:
        ref_date = pd.Timestamp(end_date)
    else:
        rows = execute_query(
            "SELECT MAX(trade_date) AS latest FROM trade_stock_daily_qfq"
        )
        if not rows or not rows[0]["latest"]:
            return {}
        ref_date = pd.Timestamp(rows[0]["latest"])

    calendar_days = int(days_back * 1.8)
    start_date = (ref_date - pd.Timedelta(days=calendar_days)).strftime("%Y-%m-%d")
    end_str = ref_date.strftime("%Y-%m-%d")

    print(f"  SQL查询范围: {start_date} ~ {end_str}", flush=True)

    sql = """
        SELECT stock_code, trade_date, open_price, high_price, low_price, close_price, volume
        FROM trade_stock_daily_qfq
        WHERE trade_date >= %s AND trade_date <= %s
        ORDER BY stock_code, trade_date ASC
    """
    rows = execute_query(sql, [start_date, end_str])
    if not rows:
        return {}

    print(f"  SQL数据加载完成, 共 {len(rows)} 行记录, 正在按股票分组...", flush=True)

    df_all = pd.DataFrame(rows)
    df_all["trade_date"] = pd.to_datetime(df_all["trade_date"])
    for col in ["open_price", "high_price", "low_price", "close_price", "volume"]:
        df_all[col] = pd.to_numeric(df_all[col], errors="coerce")

    min_bars = SLOW_PERIOD + SIGNAL_PERIOD + VOL_MA_PERIOD  # 26 + 9 + 20 = 55
    result = {}
    for code, group in df_all.groupby("stock_code"):
        sub = group.set_index("trade_date").sort_index()
        sub = sub[["open_price", "high_price", "low_price", "close_price", "volume"]]
        sub.columns = ["open", "high", "low", "close", "volume"]
        if len(sub) >= min_bars and sub.index[-1] == ref_date:
            result[code] = sub.tail(days_back)

    return result


# ============================================================
# 第一步：识别动能+趋势股票池 (MACD零轴上金叉放量)
# ============================================================


def step1_filter_macd_momentum_trend(
    df,
    fastperiod=FAST_PERIOD,
    slowperiod=SLOW_PERIOD,
    signalperiod=SIGNAL_PERIOD,
    vol_ma_period=VOL_MA_PERIOD,
    vol_ratio_threshold=VOL_RATIO_THRESHOLD,
    gc_lookback=GC_LOOKBACK_DAYS,
    require_zero_above=REQUIRE_ZERO_ABOVE,
):
    """
    第一步门槛筛选：
      1. 近 gc_lookback 天内出现 MACD 金叉 (DIF 上穿 DEA)
      2. 金叉日及最新日的 DIF/DEA 均位于 0 轴上方
      3. 成交量达到 MA20 的 vol_ratio_threshold 倍以上

    参数:
        df: 包含 open/high/low/close/volume 的 DataFrame
    返回:
        (bool, dict) -> (是否满足门槛, 详细指标信息)
    """
    c = df["close"].values.astype(np.float64)
    v = df["volume"].values.astype(np.float64)
    n = len(c)

    if n < (slowperiod + signalperiod):
        return False, {}

    # 计算 MACD (DIF, DEA, MACD柱)
    dif, dea, macd_hist = talib.MACD(
        c, fastperiod=fastperiod, slowperiod=slowperiod, signalperiod=signalperiod
    )

    # 计算成交量均线 MA20
    vol_ma = talib.SMA(v, timeperiod=vol_ma_period)

    # 1. 检查近 gc_lookback 天内是否出现金叉
    #    金叉定义: prev_dif <= prev_dea 且 curr_dif > curr_dea
    gc_found = False
    gc_offset = None  # 0 表示最新一日(T-0)，1 表示前一日(T-1)

    for offset in range(gc_lookback):
        idx = n - 1 - offset
        prev_idx = idx - 1
        if prev_idx < 0:
            continue

        if (
            np.isnan(dif[idx])
            or np.isnan(dea[idx])
            or np.isnan(dif[prev_idx])
            or np.isnan(dea[prev_idx])
        ):
            continue

        # 判断金叉
        if dif[prev_idx] <= dea[prev_idx] and dif[idx] > dea[idx]:
            gc_found = True
            gc_offset = offset
            break

    if not gc_found:
        return False, {}

    # 2. 检查 DIF/DEA 是否均在 0 轴以上
    #    校验最新日(n-1)以及金叉发生日的 DIF 与 DEA
    gc_idx = n - 1 - gc_offset
    latest_zero_above = (dif[-1] > 0 and dea[-1] > 0) if require_zero_above else True
    gc_zero_above = (
        (dif[gc_idx] > 0 and dea[gc_idx] > 0) if require_zero_above else True
    )

    if not (latest_zero_above and gc_zero_above):
        return False, {}

    # 3. 检查成交量放量情况
    #    最新交易日或金叉日成交量 >= MA20 的 1.5 倍
    vol_ma_latest = vol_ma[-1]
    vol_latest = v[-1]
    vol_ratio_latest = (
        float(vol_latest / vol_ma_latest)
        if (not np.isnan(vol_ma_latest) and vol_ma_latest > 0)
        else 0.0
    )

    vol_ma_gc = vol_ma[gc_idx]
    vol_gc = v[gc_idx]
    vol_ratio_gc = (
        float(vol_gc / vol_ma_gc)
        if (not np.isnan(vol_ma_gc) and vol_ma_gc > 0)
        else 0.0
    )

    # 量比符合条件 (最新日放量或金叉当日放量)
    volume_pass = (vol_ratio_latest >= vol_ratio_threshold) or (
        vol_ratio_gc >= vol_ratio_threshold
    )

    if not volume_pass:
        return False, {}

    # 计算辅助收益指标
    close_latest = float(c[-1])
    close_prev = float(c[-2]) if n >= 2 else close_latest
    change_pct = round((close_latest / close_prev - 1.0) * 100, 2)

    gc_label = f"T-{gc_offset} ({'最新日' if gc_offset == 0 else '前一日'})"

    details = {
        "close": round(close_latest, 2),
        "change_pct": change_pct,
        "dif": round(float(dif[-1]), 4),
        "dea": round(float(dea[-1]), 4),
        "macd_hist": round(float(macd_hist[-1]), 4),
        "vol_ratio": round(vol_ratio_latest, 2),
        "vol_ratio_gc": round(vol_ratio_gc, 2),
        "gc_offset": gc_offset,
        "gc_label": gc_label,
        "gc_dif": round(float(dif[gc_idx]), 4),
        "gc_dea": round(float(dea[gc_idx]), 4),
    }

    return True, details


# ============================================================
# 过滤标的类型与交易状态 (ST/非股票)
# ============================================================


def _is_tradable(code, name, change_pct, vol_ratio):
    """过滤 ST 股票、停牌、异常流动性标的"""
    if "ST" in name or "st" in name:
        return False
    if abs(change_pct) >= 9.9:  # 排除涨跌停导致无法交易/延续风险
        return False
    if vol_ratio < 0.3:
        return False
    return True


def _is_stock(code):
    """判断是否为个股 (排除 ETF/LOF/REITs)"""
    if code.startswith(("51", "56", "58", "15", "16", "18")):
        return False
    return True


# ============================================================
# 全市场选股雷达主执行流程
# ============================================================


def run_macd_pool_scanner(end_date=None):
    """
    运行全市场 MACD 动能+趋势选股扫描 (第一步)
    """
    print("=" * 75)
    print("全市场 MACD 扫描选股策略 - 第一步：动能+趋势股票池生成")
    print(
        f"  筛选条件: 近{GC_LOOKBACK_DAYS}日MACD金叉 | DIF/DEA > 0 (零轴上) | 成交量 >= MA20 * {VOL_RATIO_THRESHOLD}倍"
    )
    print("=" * 75)

    # ---- 1. 批量数据加载 ----
    print("\n[1/3] 正在加载全市场K线数据...")
    t0 = time.time()
    all_data = batch_load_recent(days_back=LOAD_BACK, end_date=end_date)
    load_time = time.time() - t0
    print(f"  数据加载完成: 获得 {len(all_data)} 只标的, 耗时 {load_time:.2f}s")

    if not all_data:
        print("  没有可用数据, 请检查数据库或运行 8-原始行情与复权数据采集.py")
        return None

    sample_code = next(iter(all_data))
    scan_date = all_data[sample_code].index[-1].strftime("%Y-%m-%d")
    print(f"  扫描基准日期: {scan_date}")

    # ---- 2. 运行第一步门槛筛选 ----
    print(f"\n[2/3] 正在对 {len(all_data)} 只标的运行零轴上MACD金叉+放量门槛筛选...")
    t0 = time.time()

    passed_list = []
    for code, df in all_data.items():
        is_pass, details = step1_filter_macd_momentum_trend(df)
        if is_pass:
            details["code"] = code
            passed_list.append(details)

    scan_time = time.time() - t0
    print(f"  筛选完成: 耗时 {scan_time:.2f}s, 初步符合门槛标的数: {len(passed_list)}")

    # ---- 查询股票/ETF中文名称 ----
    hit_codes = [r["code"] for r in passed_list]
    names = get_scan_names(hit_codes)

    # ---- 3. 输出展示与统计 ----
    print(f"\n[3/3] MACD 动能+趋势股票池明细 ({scan_date})")
    print("=" * 85)

    # 排序：按最新量比降序
    passed_list.sort(key=lambda x: x["vol_ratio"], reverse=True)

    stocks = [r for r in passed_list if _is_stock(r["code"])]
    funds = [r for r in passed_list if not _is_stock(r["code"])]
    for label, records in (("股票明细", stocks), ("ETF/基金明细", funds)):
        print(f"\n--- {label} ({len(records)} 只) ---")
        if not records:
            print("  (无)")
            continue
        print(
            f"{'代码':<12} {'名称':<10} {'收盘价':>8} {'涨跌幅%':>8} {'DIF':>8} {'DEA':>8} {'最新量比':>8} {'金叉时点':<14}"
        )
        print("-" * 85)
        for r in records:
            code = r["code"]
            name = names.get(code, code)
            print(
                f"{code:<12} {name:<10} {r['close']:>8.2f} {r['change_pct']:>+8.2f}% "
                f"{r['dif']:>8.4f} {r['dea']:>8.4f} {r['vol_ratio']:>8.2f}x {r['gc_label']:<14}"
            )

    print(f"\n{'=' * 85}")
    print(f"筛选汇总摘要 ({scan_date})")
    print(f"{'=' * 85}")
    print(f"  全市场标的总数:   {len(all_data)} 只")
    print(
        f"  符合第一步门槛:   {len(passed_list)} 只 (占全市场 {len(passed_list) / len(all_data) * 100:.2f}%)"
    )
    print(f"    - A股个股:     {len(stocks)} 只")
    print(f"    - ETF/基金:    {len(funds)} 只")
    print(f"  扫描耗时:         {load_time + scan_time:.2f}s")

    # ---- 4. 导出 CSV 候选池 ----
    export_macd_pool_csv(scan_date, passed_list, names)

    return {
        "scan_date": scan_date,
        "total_scanned": len(all_data),
        "pool": passed_list,
        "names": names,
    }


def export_macd_pool_csv(scan_date, passed_list, names):
    """
    将筛选出来的 MACD 动能+趋势股票池导出为 CSV 文件
    """
    if not passed_list:
        print("\n  无符合门槛的标的，跳过 CSV 导出")
        return

    os.makedirs("outputs", exist_ok=True)

    rows = []
    for r in passed_list:
        code = r["code"]
        name = names.get(code, code)
        is_stk = _is_stock(code)
        tradable = _is_tradable(code, name, r["change_pct"], r["vol_ratio"])

        rows.append(
            {
                "代码": code,
                "名称": name,
                "标的类型": "个股" if is_stk else "ETF/基金",
                "交易过滤": "正常" if tradable else "ST/涨跌停/流动性不足",
                "收盘价": r["close"],
                "涨跌幅%": r["change_pct"],
                "DIF": r["dif"],
                "DEA": r["dea"],
                "MACD柱": r["macd_hist"],
                "最新量比(MA20)": r["vol_ratio"],
                "金叉日量比": r["vol_ratio_gc"],
                "金叉时点": r["gc_label"],
                "金叉日DIF": r["gc_dif"],
                "金叉日DEA": r["gc_dea"],
            }
        )

    df_out = pd.DataFrame(rows)
    for label, kind in (("股票", "个股"), ("ETF基金", "ETF/基金")):
        group = df_out[df_out["标的类型"] == kind]
        if group.empty:
            continue
        group = group.sort_values(by="最新量比(MA20)", ascending=False)
        csv_path = os.path.join(
            "outputs", f"MACD动能趋势股票池_{label}_{scan_date}.csv"
        )
        group.to_csv(csv_path, index=False, encoding="utf-8-sig")
        print(f"\n  {kind}候选池数据已保存至: {csv_path}")


# ============================================================
# 入口
# ============================================================


@dataclass(frozen=True)
class MacdScannerRequest:
    target_date: date | None = None
    security_codes: tuple[str, ...] | None = None


@dataclass(frozen=True)
class MacdScannerResult:
    target_date: date | None
    status: Literal["complete", "partial", "failed"]
    scope: Literal["observed_universe", "explicit"]
    selected_count: int
    scanned_count: int
    skipped_count: int
    failed_count: int
    skip_reasons: Mapping[str, str]
    failure_reasons: Mapping[str, str]
    stock_csv: Path | None
    etf_csv: Path | None
    universe_observed_at_utc: str | None
    data_sources: tuple[str, ...]
    report_path: Path | None


class MacdScannerProgressObserver(Protocol):
    def start(self, total: int) -> None: ...

    def complete_security(
        self,
        security_code: str,
        status: Literal["scanned", "skipped", "failed"],
        reason: str | None,
    ) -> None: ...

    def finish(self) -> None: ...

    def close(self) -> None: ...


class MacdScannerTextProgress:
    def __init__(self, stream=None, clock=time.monotonic):
        self.stream = stream or sys.stderr
        self.clock = clock
        self.total = 0
        self.completed = 0
        self.scanned = 0
        self.skipped = 0
        self.failed = 0
        self._last_emit = 0.0

    def _emit(self, phase):
        current = "none"
        print(
            "macd_progress "
            f"completed={self.completed} total={self.total} "
            f"scanned={self.scanned} skipped={self.skipped} failed={self.failed} "
            f"current={current} phase={phase}",
            file=self.stream,
            flush=True,
        )

    def start(self, total):
        self.total = total
        self._last_emit = self.clock()
        self._emit("started")

    def complete_security(self, security_code, status, reason):
        self.completed += 1
        if status == "scanned":
            self.scanned += 1
        elif status == "skipped":
            self.skipped += 1
        else:
            self.failed += 1
        now = self.clock()
        if self.completed % 100 == 0 or now - self._last_emit >= 60:
            self._last_emit = now
            self._emit("running")

    def finish(self):
        self._emit("finished")

    def close(self):
        return None


class MacdScannerTqdmProgress:
    def __init__(self, stream=None):
        self.stream = stream or sys.stderr
        self.bar = None
        self.completed_codes = set()

    def start(self, total):
        self.bar = tqdm(
            total=total,
            desc="C04 MACD扫描",
            file=self.stream,
            mininterval=0.5,
            unit="security",
        )

    def complete_security(self, security_code, status, reason):
        if self.bar is not None and security_code not in self.completed_codes:
            self.completed_codes.add(security_code)
            self.bar.update(1)

    def finish(self):
        if self.bar is not None:
            self.bar.close()
            self.bar = None

    def close(self):
        self.finish()


def _notify_progress(progress, codes, result, *, success):
    if progress is None:
        return
    try:
        for code in codes:
            if code in result.failure_reasons:
                progress.complete_security(code, "failed", result.failure_reasons[code])
            elif code in result.skip_reasons:
                progress.complete_security(code, "skipped", result.skip_reasons[code])
            else:
                progress.complete_security(code, "scanned", None)
        if success:
            progress.finish()
        else:
            progress.close()
    except Exception:
        progress.close()
        raise


def _checked_qfq_rows(rows, target):
    """Return the old 120-bar window only when its stored projection is usable."""
    if not rows:
        return None, "target_date_missing"
    frame = pd.DataFrame(rows)
    frame["trade_date"] = pd.to_datetime(frame["trade_date"], errors="coerce")
    frame = frame.sort_values("trade_date")
    if (
        frame["trade_date"].isna().any()
        or frame["trade_date"].duplicated().any()
        or (frame["trade_date"] > pd.Timestamp(target)).any()
    ):
        return None, "data_invalid"
    if frame["trade_date"].iloc[-1] != pd.Timestamp(target):
        return None, "target_date_missing"
    frame = frame.tail(LOAD_BACK)
    if len(frame) < SLOW_PERIOD + SIGNAL_PERIOD + VOL_MA_PERIOD:
        return None, "warmup_insufficient"
    if not frame["rebuild_validation_status"].eq("valid").all():
        return None, "data_invalid"
    if frame["rebuild_source"].isna().any() or frame["rebuild_source"].nunique() != 1:
        return None, "data_invalid"
    columns = ["open_price", "high_price", "low_price", "close_price", "volume"]
    frame[columns] = frame[columns].apply(pd.to_numeric, errors="coerce")
    if (
        not np.isfinite(frame[columns].to_numpy()).all()
        or (frame[["open_price", "high_price", "low_price", "close_price"]] <= 0)
        .any()
        .any()
        or (frame["volume"] < 0).any()
    ):
        return None, "data_invalid"
    return frame, None


def _stock_factor_rows(days, transport):
    """Fetch by day; saturation, duplicates or wrong identity fail closed."""
    fields = (
        "ts_code",
        "trade_date",
        "close_qfq",
        "macd_qfq",
        "macd_dif_qfq",
        "macd_dea_qfq",
    )
    result = {}
    for day in sorted(days):
        data = transport.request(
            "stk_factor_pro", {"trade_date": day.strftime("%Y%m%d")}, fields
        )
        names, items = data["fields"], data["items"]
        if (
            not isinstance(names, list)
            or not isinstance(items, list)
            or len(items) >= 10000
            or set(fields) - set(names)
            or len(set(names)) != len(names)
        ):
            raise ValueError("indicator_response_invalid")
        for item in items:
            if not isinstance(item, (list, tuple)) or len(item) != len(names):
                raise ValueError("indicator_response_invalid")
            row = dict(zip(names, item))
            code = row["ts_code"]
            if (
                not isinstance(code, str)
                or not re.fullmatch(r"\d{6}\.(SH|SZ|BJ)", code)
                or str(row["trade_date"]) != day.strftime("%Y%m%d")
                or (code, day) in result
            ):
                raise ValueError("indicator_response_invalid")
            result[code, day] = row
    return result


def _stock_signal(frame, factors):
    """Use vendor qfq DIF/DEA, and the existing volume and CSV semantics."""
    recent = frame.tail(3)
    values = []
    for _, bar in recent.iterrows():
        day = bar["trade_date"].date()
        row = factors.get(day)
        if row is None:
            return False, {}, "indicator_missing"
        try:
            close = float(row["close_qfq"])
            dif = float(row["macd_dif_qfq"])
            dea = float(row["macd_dea_qfq"])
            column = float(row["macd_qfq"])
        except (TypeError, ValueError, OverflowError):
            return False, {}, "indicator_invalid"
        if (
            not np.isfinite([close, dif, dea, column]).all()
            or abs(close - float(bar["close_price"])) > 0.000001
            or abs(column - 2 * (dif - dea)) > 0.005
        ):
            return False, {}, "indicator_price_or_semantics_mismatch"
        values.append((dif, dea, column))
    volume = frame["volume"].to_numpy(dtype=float)
    ma = talib.SMA(volume, timeperiod=VOL_MA_PERIOD)
    offset = next(
        (
            i
            for i in (0, 1)
            if values[-2 - i][0] <= values[-2 - i][1]
            and values[-1 - i][0] > values[-1 - i][1]
        ),
        None,
    )
    if offset is None:
        return False, {}, None
    gc = values[-1 - offset]
    latest = values[-1]
    if not all(x > 0 for x in (gc[0], gc[1], latest[0], latest[1])):
        return False, {}, None
    latest_ma, gc_ma = ma[-1], ma[-1 - offset]
    ratio = volume[-1] / latest_ma if np.isfinite(latest_ma) and latest_ma > 0 else 0.0
    gc_ratio = volume[-1 - offset] / gc_ma if np.isfinite(gc_ma) and gc_ma > 0 else 0.0
    if not (ratio >= VOL_RATIO_THRESHOLD or gc_ratio >= VOL_RATIO_THRESHOLD):
        return False, {}, None
    closes = frame["close_price"].to_numpy(dtype=float)
    return (
        True,
        {
            "close": round(float(closes[-1]), 2),
            "change_pct": round((closes[-1] / closes[-2] - 1) * 100, 2),
            "dif": round(latest[0], 4),
            "dea": round(latest[1], 4),
            "macd_hist": round(latest[2], 4),
            "vol_ratio": round(float(ratio), 2),
            "vol_ratio_gc": round(float(gc_ratio), 2),
            "gc_offset": offset,
            "gc_label": f"T-{offset} ({'最新日' if offset == 0 else '前一日'})",
            "gc_dif": round(gc[0], 4),
            "gc_dea": round(gc[1], 4),
        },
        None,
    )


def _write_macd_csv(target, selected, names, types, directory):
    paths = {"a_share": None, "exchange_etf": None}
    columns = [
        "代码",
        "名称",
        "标的类型",
        "交易过滤",
        "收盘价",
        "涨跌幅%",
        "DIF",
        "DEA",
        "MACD柱",
        "最新量比(MA20)",
        "金叉日量比",
        "金叉时点",
        "金叉日DIF",
        "金叉日DEA",
    ]
    for asset_type, label, text in (
        ("a_share", "股票", "个股"),
        ("exchange_etf", "ETF基金", "ETF/基金"),
    ):
        group = [r for r in selected if types[r["code"]] == asset_type]
        if not group:
            continue
        group.sort(key=lambda r: r["vol_ratio"], reverse=True)
        rows = []
        for record in group:
            code = record["code"]
            name = names[code]
            tradable = _is_tradable(
                code, name, record["change_pct"], record["vol_ratio"]
            )
            rows.append(
                [
                    code,
                    name,
                    text,
                    "正常" if tradable else "ST/涨跌停/流动性不足",
                    *[
                        record[key]
                        for key in (
                            "close",
                            "change_pct",
                            "dif",
                            "dea",
                            "macd_hist",
                            "vol_ratio",
                            "vol_ratio_gc",
                            "gc_label",
                            "gc_dif",
                            "gc_dea",
                        )
                    ],
                ]
            )
        path = directory / f"MACD动能趋势股票池_{label}_{target}.csv"
        pd.DataFrame(rows, columns=columns).to_csv(
            path, index=False, encoding="utf-8-sig"
        )
        paths[asset_type] = path
    return paths["a_share"], paths["exchange_etf"]


def scan_macd_market(
    request: MacdScannerRequest,
    *,
    progress: MacdScannerProgressObserver | None = None,
) -> MacdScannerResult:
    """Scan validated qfq rows; never substitute local stock MACD for missing vendor data."""
    if request.security_codes is not None and (
        not request.security_codes
        or any(not isinstance(code, str) for code in request.security_codes)
        or len(set(request.security_codes)) != len(request.security_codes)
    ):
        raise ValueError("invalid_security_codes")
    scope = "explicit" if request.security_codes is not None else "observed_universe"
    target = request.target_date
    if target is not None and type(target) is not date:
        raise ValueError("invalid_target_date")
    if target is None:
        try:
            latest = execute_query(
                "SELECT MAX(trade_date) AS latest FROM trade_stock_daily_qfq"
            )
            target = latest[0]["latest"] if latest else None
        except Exception:
            target = None
    snapshot = None
    if target is not None:
        try:
            snapshot = market_universe._read_universe_snapshot(target)
        except (OSError, ValueError):
            pass
    securities = snapshot["securities"] if snapshot else {}
    codes = (
        request.security_codes
        if request.security_codes is not None
        else tuple(securities)
    )
    if progress is not None:
        progress.start(len(codes))
    skipped, failed, eligible, security_sources = {}, {}, {}, {}
    selected, scanned, sources = [], 0, set()
    stock_csv = etf_csv = None
    status = "failed" if target is None else "partial"
    if target is None:
        failed = {code: "target_date_unavailable" for code in codes}
    if target is not None and codes:
        for code in codes:
            info = securities.get(code)
            if (
                not isinstance(code, str)
                or not re.fullmatch(r"\d{6}\.(SH|SZ|BJ)", code)
                or not isinstance(info, dict)
                or info.get("asset_type") not in ("a_share", "exchange_etf")
                or (info["asset_type"] == "exchange_etf" and code.endswith(".BJ"))
            ):
                skipped[code] = "category_unknown"
                continue
            listing = info.get("list_date")
            if listing is not None:
                try:
                    if date.fromisoformat(listing) > target:
                        skipped[code] = "not_yet_listed"
                        continue
                except (TypeError, ValueError):
                    skipped[code] = "data_invalid"
                    continue
            eligible[code] = info
        grouped = {}
        if eligible:
            start = (
                pd.Timestamp(target) - pd.Timedelta(days=int(LOAD_BACK * 1.8))
            ).date()
            placeholders = ",".join(["%s"] * len(eligible))
            sql = (
                "SELECT stock_code,trade_date,open_price,high_price,low_price,"
                "close_price,volume,rebuild_source,rebuild_validation_status "
                "FROM trade_stock_daily_qfq WHERE trade_date >= %s AND trade_date <= %s "
                f"AND stock_code IN ({placeholders}) ORDER BY stock_code,trade_date"
            )
            try:
                rows = execute_query(
                    sql, [start.isoformat(), target.isoformat(), *eligible]
                )
                for row in rows:
                    grouped.setdefault(row["stock_code"], []).append(row)
            except Exception:
                failed = {code: "database_read_failed" for code in eligible}
            else:
                frames = {}
                for code in eligible:
                    frame, reason = _checked_qfq_rows(grouped.get(code), target)
                    if frame is not None:
                        allowed_sources = (
                            {"ts_stk_factor_pro_v1", "ts_stock_ratio_v1"}
                            if eligible[code]["asset_type"] == "a_share"
                            else {"ts_fund_ratio_v1"}
                        )
                        if frame["rebuild_source"].iloc[-1] not in allowed_sources:
                            reason = "source_mismatch"
                    if reason:
                        skipped[code] = reason
                    else:
                        frames[code] = frame
                        market_source = str(frame["rebuild_source"].iloc[-1])
                        sources.add(market_source)
                        security_sources[code] = {
                            "market": market_source,
                            "indicator": None,
                        }
                stock_frames = {
                    code: frame
                    for code, frame in frames.items()
                    if eligible[code]["asset_type"] == "a_share"
                }
                factors = {}
                if stock_frames:
                    days = {
                        bar.date()
                        for frame in stock_frames.values()
                        for bar in frame["trade_date"].tail(3)
                    }
                    try:
                        factors = _stock_factor_rows(days, TushareTransport())
                    except Exception:
                        failed.update(
                            {code: "indicator_fetch_failed" for code in stock_frames}
                        )
                for code, frame in frames.items():
                    if code in failed:
                        continue
                    try:
                        if eligible[code]["asset_type"] == "a_share":
                            needed = {
                                bar.date(): factors.get((code, bar.date()))
                                for bar in frame["trade_date"].tail(3)
                            }
                            passed, details, reason = _stock_signal(frame, needed)
                            indicator_source = "ts_stk_factor_pro_macd_qfq"
                        else:
                            bars = frame.set_index("trade_date")[
                                [
                                    "open_price",
                                    "high_price",
                                    "low_price",
                                    "close_price",
                                    "volume",
                                ]
                            ]
                            bars.columns = ["open", "high", "low", "close", "volume"]
                            passed, details = step1_filter_macd_momentum_trend(bars)
                            reason = None
                            indicator_source = "qfq_talib_macd"
                        if reason:
                            skipped[code] = reason
                            continue
                        sources.add(indicator_source)
                        security_sources[code]["indicator"] = indicator_source
                        scanned += 1
                        if passed:
                            selected.append({**details, "code": code})
                    except Exception:
                        failed[code] = "scan_failed"
        try:
            directory = Path("outputs")
            directory.mkdir(parents=True, exist_ok=True)
            names = {
                code: (info.get("name") or code) for code, info in eligible.items()
            }
            types = {code: info["asset_type"] for code, info in eligible.items()}
            stock_csv, etf_csv = _write_macd_csv(
                target, selected, names, types, directory
            )
        except Exception:
            failed = {code: "output_failed" for code in eligible if code not in skipped}
            scanned = 0
            stock_csv = etf_csv = None
        quality = (snapshot or {}).get("quality") or {}
        safe_skips = all(value == "not_yet_listed" for value in skipped.values())
        if failed and len(failed) == len(codes):
            status = "failed"
        elif (
            not failed
            and safe_skips
            and (scope == "explicit" or quality.get("status") == "passed")
        ):
            status = "complete"
        else:
            status = "partial"
    result = MacdScannerResult(
        target,
        status,
        scope,
        len(codes),
        scanned,
        len(skipped),
        len(failed),
        skipped,
        failed,
        stock_csv,
        etf_csv,
        snapshot.get("observed_at_utc") if snapshot else None,
        tuple(sorted(sources)),
        None,
    )
    if target is not None:
        try:
            directory = Path("outputs")
            directory.mkdir(parents=True, exist_ok=True)
            payload = {
                "target_date": target.isoformat(),
                "status": result.status,
                "scope": scope,
                "selected_count": result.selected_count,
                "scanned_count": result.scanned_count,
                "skipped_count": result.skipped_count,
                "failed_count": result.failed_count,
                "skip_reasons": dict(skipped),
                "failure_reasons": dict(failed),
                "data_sources": result.data_sources,
                "security_sources": security_sources,
                "universe_observed_at_utc": result.universe_observed_at_utc,
                "historical_membership_complete": False,
                "stock_csv": str(stock_csv) if stock_csv else None,
                "etf_csv": str(etf_csv) if etf_csv else None,
            }
            path = directory / f"macd_scanner_{target}_{uuid4().hex}.json"
            temporary = None
            try:
                with NamedTemporaryFile(
                    mode="w", encoding="utf-8", dir=directory, delete=False
                ) as handle:
                    temporary = Path(handle.name)
                    json.dump(payload, handle, ensure_ascii=False, sort_keys=True)
                temporary.replace(path)
            finally:
                if temporary is not None:
                    temporary.unlink(missing_ok=True)
            result = MacdScannerResult(**{**result.__dict__, "report_path": path})
        except Exception:
            result = MacdScannerResult(
                **{**result.__dict__, "status": "failed", "report_path": None}
            )
    assert (
        result.selected_count
        == result.scanned_count + result.skipped_count + result.failed_count
    )
    _notify_progress(
        progress,
        codes,
        result,
        success=(
            result.report_path is not None
            and "output_failed" not in result.failure_reasons.values()
        ),
    )
    return result


if __name__ == "__main__":
    display = (
        MacdScannerTqdmProgress() if sys.stderr.isatty() else MacdScannerTextProgress()
    )
    result = scan_macd_market(MacdScannerRequest(), progress=display)
    print(
        f"MACD扫描: 日期={result.target_date} 状态={result.status} "
        f"范围={result.scope} 总数={result.selected_count} "
        f"扫描={result.scanned_count} 跳过={result.skipped_count} "
        f"失败={result.failed_count} 报告={result.report_path}"
    )
    if result.status != "complete":
        sys.exit(1)

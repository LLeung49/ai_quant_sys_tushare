"""Legacy MACD momentum filter for an OHLCV dataframe."""

import csv
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from quant_sys.scanner_windows import SkippedSecurity, load_scanner_window


@dataclass(frozen=True)
class MacdScannerRequest:
    target_date: date
    security_codes: tuple[str, ...]


@dataclass(frozen=True)
class MacdCandidate:
    security_code: str
    name: str
    asset_type: str
    tradable_label: str
    close: float
    change_pct: float
    dif: float
    dea: float
    macd_histogram: float
    latest_volume_ratio: float
    crossover_volume_ratio: float
    crossover_offset: int
    crossover_dif: float
    crossover_dea: float


@dataclass(frozen=True)
class MacdScannerResult:
    target_date: date
    input_scope: str
    scanned_count: int
    candidates: tuple[MacdCandidate, ...]
    skipped: tuple[SkippedSecurity, ...]
    csv_paths: tuple[str, ...]


def scan_macd_momentum(
    request, *, source, securities, output_dir="outputs", input_scope="explicit_subset"
):
    """Scan explicitly supplied securities using an injected local window reader."""
    if (
        type(request.target_date) is not date
        or not request.security_codes
        or input_scope not in ("explicit_subset", "local_universe")
    ):
        raise ValueError("invalid_request")
    candidates, skipped, scanned = [], [], 0
    for code in dict.fromkeys(request.security_codes):
        security = securities.get(code)
        if security is None:
            skipped.append(SkippedSecurity(code, "unknown_asset_type"))
            continue
        data, skip = load_scanner_window(source, security, request.target_date, 55)
        if skip:
            skipped.append(skip)
            continue
        scanned += 1
        matched, details = step1_filter_macd_momentum_trend(data)
        if not matched:
            continue
        name = security.name or code
        label = (
            "ST/涨跌停/流动性不足"
            if "st" in name.lower()
            or abs(details["change_pct"]) >= 9.9
            or details["vol_ratio"] < 0.3
            else "正常"
        )
        candidates.append(
            MacdCandidate(
                code,
                name,
                security.asset_type,
                label,
                details["close"],
                details["change_pct"],
                details["dif"],
                details["dea"],
                details["macd_hist"],
                details["vol_ratio"],
                details["vol_ratio_gc"],
                details["gc_offset"],
                details["gc_dif"],
                details["gc_dea"],
            )
        )
    candidates.sort(key=lambda item: item.latest_volume_ratio, reverse=True)
    paths = []
    for asset_type, label, display in (
        ("a_share", "股票", "个股"),
        ("exchange_etf", "ETF基金", "ETF/基金"),
    ):
        rows = [item for item in candidates if item.asset_type == asset_type]
        if not rows:
            continue
        directory = Path(output_dir)
        directory.mkdir(parents=True, exist_ok=True)
        path = directory / f"MACD动能趋势股票池_{label}_{request.target_date.isoformat()}.csv"
        with path.open("w", encoding="utf-8-sig", newline="") as stream:
            writer = csv.writer(stream)
            writer.writerow(
                [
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
            )
            for item in rows:
                gc_label = f"T-{item.crossover_offset} ({'最新日' if item.crossover_offset == 0 else '前一日'})"
                writer.writerow(
                    [
                        item.security_code,
                        item.name,
                        display,
                        item.tradable_label,
                        item.close,
                        item.change_pct,
                        item.dif,
                        item.dea,
                        item.macd_histogram,
                        item.latest_volume_ratio,
                        item.crossover_volume_ratio,
                        gc_label,
                        item.crossover_dif,
                        item.crossover_dea,
                    ]
                )
        paths.append(str(path))
    return MacdScannerResult(
        request.target_date,
        input_scope,
        scanned,
        tuple(candidates),
        tuple(skipped),
        tuple(paths),
    )


def step1_filter_macd_momentum_trend(
    df,
    fastperiod=12,
    slowperiod=26,
    signalperiod=9,
    vol_ma_period=20,
    vol_ratio_threshold=1.5,
    gc_lookback=2,
    require_zero_above=True,
):
    import numpy as np
    import talib

    close = df["close"].values.astype(np.float64)
    volume = df["volume"].values.astype(np.float64)
    count = len(close)
    if count < slowperiod + signalperiod:
        return False, {}
    dif, dea, histogram = talib.MACD(
        close, fastperiod=fastperiod, slowperiod=slowperiod, signalperiod=signalperiod
    )
    average = talib.SMA(volume, timeperiod=vol_ma_period)
    offset = None
    for candidate in range(gc_lookback):
        idx = count - 1 - candidate
        if idx < 1 or any(np.isnan(x) for x in (dif[idx], dea[idx], dif[idx - 1], dea[idx - 1])):
            continue
        if dif[idx - 1] <= dea[idx - 1] and dif[idx] > dea[idx]:
            offset = candidate
            break
    if offset is None:
        return False, {}
    idx = count - 1 - offset
    if require_zero_above and not (dif[-1] > 0 and dea[-1] > 0 and dif[idx] > 0 and dea[idx] > 0):
        return False, {}

    def ratio(i):
        return float(volume[i] / average[i]) if not np.isnan(average[i]) and average[i] > 0 else 0.0

    latest_ratio, crossover_ratio = ratio(-1), ratio(idx)
    if latest_ratio < vol_ratio_threshold and crossover_ratio < vol_ratio_threshold:
        return False, {}
    return True, {
        "close": round(float(close[-1]), 2),
        "change_pct": round((float(close[-1]) / float(close[-2]) - 1.0) * 100, 2),
        "dif": round(float(dif[-1]), 4),
        "dea": round(float(dea[-1]), 4),
        "macd_hist": round(float(histogram[-1]), 4),
        "vol_ratio": round(latest_ratio, 2),
        "vol_ratio_gc": round(crossover_ratio, 2),
        "gc_offset": offset,
        "gc_label": f"T-{offset} ({'最新日' if offset == 0 else '前一日'})",
        "gc_dif": round(float(dif[idx]), 4),
        "gc_dea": round(float(dea[idx]), 4),
    }

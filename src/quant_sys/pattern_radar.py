"""Pattern radar calculations, based on the fixed legacy scanner baseline."""

import math
import csv
import re
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Literal

from quant_sys.scanner_windows import SkippedSecurity, load_scanner_window

BULLISH_PATTERNS = {
    "CDLENGULFING": "看涨吞没",
    "CDLHAMMER": "锤子线",
    "CDLMORNINGSTAR": "早晨之星",
    "CDLPIERCING": "曙光初现",
    "CDL3WHITESOLDIERS": "三白兵",
    "CDLINVERTEDHAMMER": "倒锤子线",
    "CDL3INSIDE": "三内部上涨",
    "CDL3OUTSIDE": "三外部上涨",
    "CDLHARAMI": "看涨孕线",
    "CDLDRAGONFLYDOJI": "蜻蜓十字",
}


@dataclass(frozen=True)
class PatternRadarRequest:
    target_date: date
    security_codes: tuple[str, ...]


@dataclass(frozen=True)
class DivergenceDetail:
    previous_price: float
    recent_price: float
    previous_dif: float
    recent_dif: float
    days_apart: int


@dataclass(frozen=True)
class PatternCandidate:
    security_code: str
    name: str
    asset_type: Literal["a_share", "exchange_etf"]
    signal_level: Literal["A-双重共振", "B-底背离放量", "C-形态放量"]
    close: float
    change_pct: float
    volume_ratio: float
    bullish_patterns: tuple[str, ...]
    macd: float
    divergence: DivergenceDetail | None


@dataclass(frozen=True)
class PatternDetection:
    security_code: str
    name: str
    asset_type: Literal["a_share", "exchange_etf"]
    has_divergence: bool
    bullish_patterns: tuple[tuple[str, str, int], ...]
    combined: bool
    volume_ratio: float
    divergence: DivergenceDetail | None
    close: float
    change_pct: float
    macd: float


@dataclass(frozen=True)
class PatternRadarResult:
    target_date: date
    input_scope: Literal["explicit_subset", "local_universe"]
    scanned_count: int
    detections: tuple[PatternDetection, ...]
    candidates: tuple[PatternCandidate, ...]
    skipped: tuple[SkippedSecurity, ...]
    csv_paths: tuple[str, ...]


def scan_pattern_radar(
    request: PatternRadarRequest,
    *,
    source,
    securities,
    output_dir="outputs",
    input_scope="explicit_subset",
) -> PatternRadarResult:
    """Run the legacy pattern radar over injected local market windows."""
    if (
        type(request.target_date) is not date
        or not isinstance(request.security_codes, tuple)
        or not request.security_codes
        or any(
            not isinstance(code, str) or not re.fullmatch(r"\d{6}\.(SH|SZ|BJ)", code)
            for code in request.security_codes
        )
        or input_scope not in ("explicit_subset", "local_universe")
    ):
        raise ValueError("invalid_request")
    candidates, detections, skipped, scanned = [], [], [], 0
    for code in dict.fromkeys(request.security_codes):
        security = securities.get(code)
        if security is None:
            skipped.append(SkippedSecurity(code, "unknown_asset_type"))
            continue
        data, skip = load_scanner_window(source, security, request.target_date, 60)
        if skip:
            skipped.append(skip)
            continue
        scanned += 1
        result = scan_one(data)
        name = security.name or code
        details = result["divergence_info"]
        divergence = (
            DivergenceDetail(
                details["prev_price"],
                details["recent_price"],
                details["prev_macd"],
                details["recent_macd"],
                details["days_apart"],
            )
            if details
            else None
        )
        if result["has_divergence"] or result["bullish_patterns"]:
            detections.append(
                PatternDetection(
                    code,
                    name,
                    security.asset_type,
                    result["has_divergence"],
                    tuple(result["bullish_patterns"]),
                    result["combined"],
                    result["vol_ratio"],
                    divergence,
                    result["close"],
                    result["change_pct"],
                    result["macd"],
                )
            )
        if (
            "ST" in name
            or "st" in name
            or abs(result["change_pct"]) >= 9.9
            or result["vol_ratio"] < 0.3
        ):
            continue
        levels = []
        if result["combined"]:
            levels.append("A-双重共振")
        else:
            if result["has_divergence"] and result["vol_ratio"] >= 1.0:
                levels.append("B-底背离放量")
            if result["bullish_patterns"] and result["vol_ratio"] >= 1.5:
                levels.append("C-形态放量")
        for level in levels:
            candidates.append(
                PatternCandidate(
                    code,
                    name,
                    security.asset_type,
                    level,
                    result["close"],
                    result["change_pct"],
                    result["vol_ratio"],
                    tuple(p[0] for p in result["bullish_patterns"])
                    if level != "B-底背离放量"
                    else (),
                    result["macd"],
                    divergence if level != "C-形态放量" else None,
                )
            )
    candidates.sort(key=lambda item: (item.signal_level, -item.volume_ratio))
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
        path = directory / f"候选池_{label}_{request.target_date.isoformat()}.csv"
        with path.open("w", encoding="utf-8-sig", newline="") as stream:
            writer = csv.writer(stream)
            writer.writerow(
                [
                    "信号等级",
                    "代码",
                    "名称",
                    "类型",
                    "收盘价",
                    "涨跌幅%",
                    "量比",
                    "K线形态",
                    "MACD",
                    "背离前价",
                    "背离近价",
                    "背离前MACD",
                    "背离近MACD",
                    "背离间距日",
                ]
            )
            for item in rows:
                div = item.divergence
                writer.writerow(
                    [
                        item.signal_level,
                        item.security_code,
                        item.name,
                        display,
                        item.close,
                        item.change_pct,
                        item.volume_ratio,
                        ",".join(item.bullish_patterns),
                        item.macd,
                        div.previous_price if div else "",
                        div.recent_price if div else "",
                        div.previous_dif if div else "",
                        div.recent_dif if div else "",
                        div.days_apart if div else "",
                    ]
                )
        paths.append(str(path))
    return PatternRadarResult(
        request.target_date,
        input_scope,
        scanned,
        tuple(detections),
        tuple(candidates),
        tuple(skipped),
        tuple(paths),
    )


def detect_bottom_divergence(
    close,
    macd_line,
    lookback=60,
    recent_window=10,
    min_macd_diff=0.05,
    require_macd_below_zero=True,
    require_prev_downtrend=True,
    min_prev_decline_pct=0.05,
):
    """Compare the two price lows and the corresponding DIF values."""
    n = len(close)
    if n < lookback:
        return False, {}
    recent = close[n - recent_window : n]
    previous = close[n - lookback : n - recent_window]
    if len(previous) == 0 or len(recent) == 0:
        return False, {}
    previous_index = n - lookback + min(range(len(previous)), key=previous.__getitem__)
    recent_index = n - recent_window + min(range(len(recent)), key=recent.__getitem__)
    previous_dif = float(macd_line[previous_index])
    recent_dif = float(macd_line[recent_index])
    if not (math.isfinite(previous_dif) and math.isfinite(recent_dif)):
        return False, {}
    if abs(previous_dif) <= 1e-8:
        return False, {}
    previous_high = float(max(previous))
    if previous_high <= 0:
        return False, {}
    downtrend = (previous_high - float(min(previous))) / previous_high
    valid = (
        close[recent_index] <= close[previous_index]
        and recent_dif > previous_dif
        and (recent_dif - previous_dif) / abs(previous_dif) > min_macd_diff
        and (not require_macd_below_zero or recent_dif < 0)
        and (not require_prev_downtrend or downtrend >= min_prev_decline_pct)
    )
    if not valid:
        return False, {}
    return True, {
        "prev_price": round(float(close[previous_index]), 2),
        "recent_price": round(float(close[recent_index]), 2),
        "prev_macd": round(previous_dif, 4),
        "recent_macd": round(recent_dif, 4),
        "days_apart": recent_index - previous_index,
    }


def scan_one(df, lookback=60):
    """Calculate the legacy radar result for a single OHLCV dataframe."""
    import numpy as np
    import talib

    o, h, low, c, v = (
        df[k].values.astype(np.float64) for k in ("open", "high", "low", "close", "volume")
    )
    macd, _, _ = talib.MACD(c, fastperiod=12, slowperiod=26, signalperiod=9)
    has_divergence, divergence = detect_bottom_divergence(
        c, macd, lookback, require_prev_downtrend=False
    )
    patterns = scan_bullish_patterns(o, h, low, c)
    average = talib.SMA(v, timeperiod=20)[-1]
    ratio = float(v[-1] / average) if not np.isnan(average) and average > 0 else 0.0
    return {
        "has_divergence": has_divergence,
        "divergence_info": divergence,
        "bullish_patterns": patterns,
        "close": round(float(c[-1]), 2),
        "change_pct": round(float((c[-1] / c[-2] - 1) * 100), 2) if len(c) >= 2 else 0,
        "macd": round(float(macd[-1]), 4) if not np.isnan(macd[-1]) else 0,
        "vol_ratio": round(ratio, 2),
        "combined": has_divergence
        and bool(patterns)
        and (ratio >= 1.0 or any(pattern[2] >= 200 for pattern in patterns)),
    }


def scan_bullish_patterns(o, h, low, c, min_signal=100):
    """Preserve the legacy ten-pattern scan and last-bar signal threshold."""
    import talib

    found = []
    for function, name in BULLISH_PATTERNS.items():
        value = getattr(talib, function)(o, h, low, c)[-1]
        if value >= min_signal:
            found.append((name, function, int(value)))
    return found

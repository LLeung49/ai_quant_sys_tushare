"""申万合成指数上涨波段与成分股区间涨幅的只读计算。"""

from __future__ import annotations

from math import isfinite
from datetime import date, datetime, time
from typing import Any
from zoneinfo import ZoneInfo

RISE_THRESHOLD = 0.08
REVERSAL_THRESHOLD = 0.05


def clean_bars(rows, end_date):
    """Normalize candidate bars without inventing missing values."""
    result, seen, skipped = [], set(), 0
    for row in rows:
        try:
            day = date.fromisoformat(str(row["trade_date"]))
            values = {
                key: float(row[key])
                for key in ("open", "high", "low", "close", "volume", "amount")
            }
            if (
                day.isoformat() > end_date
                or day in seen
                or not all(isfinite(x) for x in values.values())
                or min(values[k] for k in ("open", "high", "low", "close")) <= 0
                or min(values["volume"], values["amount"]) < 0
                or values["low"] > min(values["open"], values["close"])
                or values["high"] < max(values["open"], values["close"])
            ):
                raise ValueError("invalid bar")
            seen.add(day)
            result.append(
                {
                    **row,
                    **values,
                    "trade_date": day.isoformat(),
                    "timestamp": int(
                        datetime.combine(
                            day, time.min, ZoneInfo("Asia/Shanghai")
                        ).timestamp()
                        * 1000
                    ),
                }
            )
        except (ValueError, TypeError, KeyError, OverflowError):
            skipped += 1
    result.sort(key=lambda bar: bar["trade_date"])
    return result, skipped


def eligible_wave_leaders(wave, members, prices):
    boundaries = (wave["base_date"], wave["end_date"])
    codes = {m["stock_code"] for m in members}
    eligible = []
    for code in codes:
        intervals = [m for m in members if m["stock_code"] == code]
        if not all(
            any(
                str(m["in_date"]) <= day
                and (m.get("out_date") is None or day < str(m["out_date"]))
                for m in intervals
            )
            for day in boundaries
        ):
            continue
        rows = [
            r
            for r in prices
            if r["stock_code"] == code
            and str(r["trade_date"]) in boundaries
            and r.get("rebuild_validation_status") == "valid"
        ]
        if len(rows) != 2 or {str(r["trade_date"]) for r in rows} != set(boundaries):
            continue
        if (
            not rows[0].get("rebuild_source")
            or not rows[0].get("adjustment_asof")
            or any(
                r.get("adjustment_asof") != rows[0]["adjustment_asof"]
                or r.get("rebuild_source") != rows[0].get("rebuild_source")
                for r in rows
            )
        ):
            continue
        try:
            if any(
                not isfinite(float(r["close"])) or float(r["close"]) <= 0 for r in rows
            ):
                continue
        except (TypeError, ValueError, KeyError):
            continue
        eligible.extend(rows)
    included = {r["stock_code"] for r in eligible}
    return rank_wave_leaders(wave, eligible), len(codes - included)


def detect_rising_waves(bars: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """按收盘价检测上涨 8% 且回撤 5% 确认的波段，保留末尾进行中波段。"""
    if len(bars) < 3:
        return []
    trough = 1  # 起点必须有前一根指数日线作为收益率基准。
    peak = trough
    rising = False
    waves: list[dict[str, Any]] = []

    def append_wave(confirmed: bool) -> None:
        base_close = bars[trough - 1]["close"]
        waves.append(
            {
                "base_date": bars[trough - 1]["trade_date"],
                "start_date": bars[trough]["trade_date"],
                "end_date": bars[peak]["trade_date"],
                "start_timestamp": bars[trough]["timestamp"],
                "end_timestamp": bars[peak]["timestamp"],
                "start_low": min(bar["low"] for bar in bars[trough : peak + 1]),
                "end_high": max(bar["high"] for bar in bars[trough : peak + 1]),
                "trading_days": peak - trough + 1,
                "sector_change_pct": round(
                    (bars[peak]["close"] / base_close - 1) * 100, 2
                ),
                "is_confirmed": confirmed,
                "leaders": [],
            }
        )

    for index in range(2, len(bars)):
        close = bars[index]["close"]
        if not rising:
            if close < bars[trough]["close"]:
                trough = index
                peak = index
            elif close / bars[trough]["close"] - 1 >= RISE_THRESHOLD:
                rising = True
                peak = index
        elif close > bars[peak]["close"]:
            peak = index
        elif close / bars[peak]["close"] - 1 <= -REVERSAL_THRESHOLD:
            append_wave(True)
            trough = index
            peak = index
            rising = False
    if rising:
        append_wave(False)
    return waves


def rank_wave_leaders(
    wave: dict[str, Any], rows: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    """按起点前日与终点前复权收盘价排序，缺任一端价格的个股不参与。"""
    prices: dict[str, dict[str, float]] = {}
    names: dict[str, str] = {}
    for row in rows:
        trade_date = str(row.get("trade_date"))
        if trade_date not in (wave["base_date"], wave["end_date"]):
            continue
        code = str(row.get("stock_code") or "")
        try:
            close = float(row.get("close"))
        except (TypeError, ValueError, OverflowError):
            continue
        if not code or not isfinite(close) or close <= 0:
            continue
        prices.setdefault(code, {})[trade_date] = close
        names[code] = str(row.get("stock_name") or code)

    ranked = []
    for code, pair in prices.items():
        base, end = pair.get(wave["base_date"]), pair.get(wave["end_date"])
        if base is None or end is None:
            continue
        ranked.append((round((end / base - 1) * 100, 2), code, names[code]))
    ranked.sort(key=lambda item: (-item[0], item[1]))
    return [
        {"rank": rank, "stock_code": code, "stock_name": name, "change_pct": change}
        for rank, (change, code, name) in enumerate(ranked[:3], 1)
    ]

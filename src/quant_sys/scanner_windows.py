"""Shared bounded scanner window handling, with no direct network access."""

from dataclasses import dataclass
from datetime import date
from types import SimpleNamespace
from typing import Literal

import numpy as np


@dataclass(frozen=True)
class ScanSecurity:
    code: str
    name: str
    asset_type: Literal["a_share", "exchange_etf"]


@dataclass(frozen=True)
class SkippedSecurity:
    security_code: str
    reason: Literal[
        "missing_history",
        "insufficient_history",
        "missing_target_day",
        "invalid_history",
        "unknown_asset_type",
        "unknown_security_name",
    ]


def load_scanner_window(source, security, target: date, minimum: int, maximum: int = 120):
    if security.asset_type not in ("a_share", "exchange_etf"):
        return None, SkippedSecurity(security.code, "unknown_asset_type")
    if not isinstance(security.name, str) or not security.name.strip():
        return None, SkippedSecurity(security.code, "unknown_security_name")
    bars = source.load_window(security.asset_type, security.code, target, maximum)
    if not bars:
        return None, SkippedSecurity(security.code, "missing_history")
    if bars[-1].trade_date != target:
        return None, SkippedSecurity(security.code, "missing_target_day")
    if len(bars) < minimum:
        return None, SkippedSecurity(security.code, "insufficient_history")
    if any(
        bar.stock_code != security.code
        or bar.price_mode != "qfq"
        or bar.adjustment_anchor != target
        or bar.trade_date > target
        for bar in bars
    ) or any(a.trade_date >= b.trade_date for a, b in zip(bars, bars[1:])):
        return None, SkippedSecurity(security.code, "invalid_history")
    fields = {
        "open": "open_price",
        "high": "high_price",
        "low": "low_price",
        "close": "close_price",
        "volume": "volume",
    }
    try:
        data = {
            key: SimpleNamespace(values=np.array([float(getattr(bar, attr)) for bar in bars]))
            for key, attr in fields.items()
        }
    except (ValueError, TypeError, OverflowError):
        return None, SkippedSecurity(security.code, "invalid_history")
    if any(not np.isfinite(column.values).all() for column in data.values()):
        return None, SkippedSecurity(security.code, "invalid_history")
    o, h, low, c, v = (data[key].values for key in fields)
    if np.any(v < 0) or np.any(h < np.maximum(o, c)) or np.any(low > np.minimum(o, c)):
        return None, SkippedSecurity(security.code, "invalid_history")
    return data, None

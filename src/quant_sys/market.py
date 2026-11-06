"""Strict synthetic canonical bars; no provider conversions implemented."""

import json
import re
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from pathlib import Path


@dataclass(frozen=True)
class CanonicalBar:
    stock_code: str
    trade_date: date
    open_price: Decimal
    high_price: Decimal
    low_price: Decimal
    close_price: Decimal
    volume: Decimal
    amount: Decimal
    price_mode: str
    volume_unit: str
    amount_unit: str
    provider: str
    projection_version: str
    adjustment_anchor: date
    turnover_rate: Decimal | None = None

    def __post_init__(self):
        if not re.fullmatch(r"\d{6}\.(SH|SZ|BJ)", self.stock_code):
            raise ValueError("invalid security code")
        if self.price_mode not in {"raw", "qfq", "hfq"}:
            raise ValueError("invalid price mode")
        if self.volume_unit != "lot" or self.amount_unit != "CNY":
            raise ValueError("unsupported unit")
        for field in (
            "open_price",
            "high_price",
            "low_price",
            "close_price",
            "volume",
            "amount",
            "turnover_rate",
        ):
            value = getattr(self, field)
            if value is not None and (not isinstance(value, Decimal) or not value.is_finite()):
                raise ValueError("invalid numeric value")
        if self.volume < 0 or self.amount < 0:
            raise ValueError("negative volume or amount")
        prices = [self.open_price, self.close_price]
        if self.low_price > min(prices) or self.high_price < max(prices):
            raise ValueError("invalid OHLC envelope")
        if self.price_mode == "raw" and self.low_price <= 0:
            raise ValueError("nonpositive raw price")
        if not self.provider or not self.projection_version:
            raise ValueError("missing provenance")
        if type(self.trade_date) is not date or type(self.adjustment_anchor) is not date:
            raise ValueError("invalid date")


def load_bars(path: Path) -> list[CanonicalBar]:
    rows = json.loads(path.read_text())
    bars, keys = [], set()
    for row in rows:
        row = dict(row)
        for field in ("trade_date", "adjustment_anchor"):
            row[field] = date.fromisoformat(row[field])
        for field in (
            "open_price",
            "high_price",
            "low_price",
            "close_price",
            "volume",
            "amount",
            "turnover_rate",
        ):
            if row.get(field) is not None:
                row[field] = Decimal(str(row[field]))
        bar = CanonicalBar(**row)
        key = (bar.stock_code, bar.trade_date, bar.price_mode, bar.projection_version)
        if key in keys:
            raise ValueError("duplicate canonical key")
        keys.add(key)
        bars.append(bar)
    return bars

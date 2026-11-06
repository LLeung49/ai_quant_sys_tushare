"""Versioned multiplicative projections; hfq uses an explicit normalized base."""

from dataclasses import dataclass, replace
from datetime import date
from decimal import Decimal, localcontext
import hashlib
import json
import re

from quant_sys.market import CanonicalBar


@dataclass(frozen=True)
class AdjustmentFactor:
    stock_code: str
    trade_date: date
    factor: Decimal
    provider: str

    def __post_init__(self):
        if (
            not isinstance(self.stock_code, str)
            or not re.fullmatch(r"\d{6}\.(SH|SZ|BJ)", self.stock_code)
            or type(self.trade_date) is not date
            or not self.provider
            or not isinstance(self.factor, Decimal)
            or not self.factor.is_finite()
            or self.factor <= 0
        ):
            raise ValueError("invalid_adjustment_factor")


@dataclass(frozen=True)
class ProjectionResult:
    raw: tuple[CanonicalBar, ...]
    qfq: tuple[CanonicalBar, ...]
    hfq: tuple[CanonicalBar, ...]
    version: str


def project_prices(
    raw_bars, factors, *, qfq_anchor: date, hfq_base: date, raw_version: str, factor_version: str
) -> ProjectionResult:
    """Reject incomplete factors; no fill-forward or current-anchor substitution.

    Precision is fixed at 50 significant digits; storage must not silently round.
    Input windows must lie inside [hfq_base, qfq_anchor]. Factors at the two
    anchors may exist outside the supplied raw window (e.g. suspension).
    """
    raw = tuple(sorted(raw_bars, key=lambda b: (b.stock_code, b.trade_date)))
    factors = tuple(factors)
    if (
        not raw
        or type(qfq_anchor) is not date
        or type(hfq_base) is not date
        or hfq_base > qfq_anchor
        or not raw_version
        or not factor_version
    ):
        raise ValueError("invalid_projection_request")
    keys = [(b.stock_code, b.trade_date) for b in raw]
    fkeys = [(f.stock_code, f.trade_date) for f in factors]
    if len(set(keys)) != len(keys) or len(set(fkeys)) != len(fkeys):
        raise ValueError("duplicate_projection_input")
    sources = {b.provider for b in raw} | {f.provider for f in factors}
    if len(sources) != 1:
        raise ValueError("mixed_projection_sources")
    if any(b.price_mode != "raw" or not hfq_base <= b.trade_date <= qfq_anchor for b in raw):
        raise ValueError("invalid_projection_window")
    fm = {(f.stock_code, f.trade_date): f.factor for f in factors}
    needed = set(keys) | {(b.stock_code, d) for b in raw for d in (hfq_base, qfq_anchor)}
    if not needed <= fm.keys():
        raise ValueError("missing_adjustment_factor")
    # Hash actual immutable values as well as caller revision identifiers.
    material = [
        raw_version,
        factor_version,
        str(hfq_base),
        str(qfq_anchor),
        [[str(getattr(b, k)) for k in b.__dataclass_fields__] for b in raw],
        [[code, str(day), str(fm[(code, day)])] for code, day in sorted(needed)],
    ]
    version = (
        "ratio-v1-p50-"
        + hashlib.sha256(json.dumps(material, separators=(",", ":")).encode()).hexdigest()
    )
    outputs = []
    for mode, anchor in (("qfq", qfq_anchor), ("hfq", hfq_base)):
        projected = []
        with localcontext() as ctx:
            ctx.prec = 50
            for b in raw:
                numerator = fm[(b.stock_code, b.trade_date)]
                denominator = fm[(b.stock_code, anchor)]
                prices = {
                    key: getattr(b, key) * numerator / denominator
                    for key in ("open_price", "high_price", "low_price", "close_price")
                }
                projected.append(
                    replace(
                        b,
                        **prices,
                        price_mode=mode,
                        adjustment_anchor=anchor,
                        projection_version=version,
                    )
                )
        outputs.append(tuple(projected))
    return ProjectionResult(raw, outputs[0], outputs[1], version)


def validate_adjusted_bar(bar: CanonicalBar) -> tuple[str, ...]:
    """Preserve legacy negative qfq only with an explicit quarantine reason."""
    prices = (bar.open_price, bar.high_price, bar.low_price, bar.close_price)
    if any(p == 0 for p in prices):
        raise ValueError("zero_adjusted_price")
    if min(prices) < 0:
        if bar.price_mode != "qfq":
            raise ValueError("negative_price")
        return ("negative_adjusted_price",)
    return ()

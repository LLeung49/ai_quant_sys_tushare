from dataclasses import replace
from datetime import date
from decimal import Decimal, localcontext

import pytest

from quant_sys.market import CanonicalBar
from quant_sys.projection import AdjustmentFactor, project_prices, validate_adjusted_bar

D1, D2 = date(2026, 10, 27), date(2026, 10, 28)


def bar(day=D1):
    return CanonicalBar(
        "510300.SH",
        day,
        *map(Decimal, ["10", "12", "8", "10", "1.25", "1250"]),
        "raw",
        "lot",
        "CNY",
        "fixture",
        "raw-v1",
        day,
    )


def factors():
    return (
        AdjustmentFactor("510300.SH", D1, Decimal("2"), "fixture"),
        AdjustmentFactor("510300.SH", D2, Decimal("4"), "fixture"),
    )


def project(raw=None, fs=None, **kwargs):
    return project_prices(
        raw or (bar(), bar(D2)),
        factors() if fs is None else fs,
        qfq_anchor=D2,
        hfq_base=D1,
        raw_version="raw-1",
        factor_version="factor-1",
        **kwargs,
    )


def test_corporate_action_projection_preserves_units_and_anchors():
    result = project()
    assert [b.close_price for b in result.qfq] == [Decimal("5"), Decimal("10")]
    assert [b.close_price for b in result.hfq] == [Decimal("10"), Decimal("20")]
    assert all(b.volume == Decimal("1.25") and b.amount == 1250 for b in result.qfq + result.hfq)
    assert (
        {b.trade_date for b in result.raw}
        == {b.trade_date for b in result.qfq}
        == {b.trade_date for b in result.hfq}
    )
    assert all(b.adjustment_anchor == D2 for b in result.qfq)
    assert (
        result.version
        != project(fs=(factors()[0], replace(factors()[1], factor=Decimal("5")))).version
    )
    with localcontext() as ctx:
        ctx.prec = 2
        assert project().qfq == result.qfq


@pytest.mark.parametrize(
    "fs",
    [
        (),
        factors()[:1],
        factors() + factors()[:1],
        (replace(factors()[0], provider="other"), factors()[1]),
    ],
)
def test_projection_rejects_missing_duplicate_or_mixed_factors(fs):
    with pytest.raises(ValueError):
        project(fs=fs)


@pytest.mark.parametrize("value", ["0", "-1", "NaN", "Infinity"])
def test_factor_must_be_positive_finite(value):
    with pytest.raises(ValueError):
        AdjustmentFactor("510300.SH", D1, Decimal(value), "fixture")


def test_future_bars_and_duplicate_raw_block_projection():
    with pytest.raises(ValueError):
        project(raw=(bar(), bar()))
    with pytest.raises(ValueError):
        project(raw=(bar(date(2026, 10, 29)),))


def test_legacy_negative_qfq_is_quarantined_not_rewritten():
    negative = replace(
        bar(),
        price_mode="qfq",
        open_price=Decimal("-2"),
        close_price=Decimal("-2"),
        low_price=Decimal("-3"),
        high_price=Decimal("-1"),
    )
    assert validate_adjusted_bar(negative) == ("negative_adjusted_price",)
    with pytest.raises(ValueError):
        validate_adjusted_bar(replace(negative, price_mode="hfq"))

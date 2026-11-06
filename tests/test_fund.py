from datetime import date
from decimal import Decimal

import pytest

from quant_sys.adapters.fund import normalize_fund_daily, normalize_factors


def test_fund_units_precision_and_provenance():
    data = {
        "fields": ["ts_code", "trade_date", "open", "high", "low", "close", "vol", "amount"],
        "items": [["510300.SH", "20261028", "4", "4.1", "3.9", "4", "440272.04", "176617.125"]],
    }
    result = normalize_fund_daily(data, date(2026, 10, 28), ["510300.SH"], source="fixture")
    assert result.complete
    assert result.bars[0].volume == Decimal("440272.04")
    assert result.bars[0].amount == Decimal("176617125")
    assert result.bars[0].projection_version == "fund-daily-raw-v1"
    assert not normalize_fund_daily(
        data, date(2026, 10, 28), ["510300.SH"], source="fixture", row_limit=1
    ).complete


def test_factor_normalization_strict_dates_and_duplicates():
    data = {
        "fields": ["ts_code", "trade_date", "adj_factor"],
        "items": [["510300.SH", "20261028", "1.2345"]],
    }
    assert normalize_factors(data, source="fixture")[0].factor == Decimal("1.2345")
    data["items"] *= 2
    with pytest.raises(ValueError):
        normalize_factors(data, source="fixture")
    data["items"] = [["510300.SH", "2026102", "1"]]
    with pytest.raises(ValueError):
        normalize_factors(data, source="fixture")

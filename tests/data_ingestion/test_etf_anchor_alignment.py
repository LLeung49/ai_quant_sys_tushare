from datetime import date
from decimal import Decimal

import pytest

from data_ingestion.etf_anchor_alignment import assess_rows, snapshot_digest


def _row(day, anchor, *, qfq="10.000000"):
    return {
        "trade_date": day,
        "adjustment_asof": anchor,
        "rebuild_source": "ts_fund_ratio_v1",
        "rebuild_validation_status": "valid",
        "raw_source": "ts_fund_ratio_v1",
        "raw_status": "valid",
        "raw_open": Decimal("10"),
        "raw_high": Decimal("10"),
        "raw_low": Decimal("10"),
        "raw_close": Decimal("10"),
        "q_open": Decimal(qfq),
        "q_high": Decimal("10"),
        "q_low": Decimal("10"),
        "q_close": Decimal("10"),
        "raw_volume": Decimal("100"),
        "q_volume": Decimal("100"),
        "raw_amount": Decimal("1000"),
        "q_amount": Decimal("1000"),
    }


def test_only_equivalent_positive_anchors_and_consistent_local_prices_are_eligible():
    a, b = date(2026, 11, 17), date(2026, 12, 1)
    rows = [_row(a, a), _row(b, b)]
    assert assess_rows(rows, {a: "1", b: "1"}) == (True, "eligible", b)
    assert assess_rows(rows, {a: "1", b: "2"})[1] == "anchor_factors_differ"
    assert assess_rows(rows, {a: "1"})[1] == "anchor_factor_missing"
    assert (
        assess_rows([_row(a, a, qfq="9"), _row(b, b)], {a: "1", b: "1"})[1]
        == "price_inconsistent"
    )


def test_snapshot_digest_detects_a_changed_anchor_or_price():
    a = date(2026, 11, 17)
    original = [_row(a, a)]
    changed = [_row(a, a, qfq="9")]
    assert snapshot_digest(original) != snapshot_digest(changed)


def test_alignment_rejects_inventory_drift_before_any_write():
    from data_ingestion.etf_anchor_alignment import align_locked

    a, b = date(2026, 11, 17), date(2026, 12, 1)
    rows = [_row(a, a), _row(b, b)]

    class Cursor:
        def execute(self, query, args):
            assert query.startswith("SELECT")

        def fetchall(self):
            return rows

    with pytest.raises(ValueError, match="inventory_drift"):
        align_locked(Cursor(), "510300.SH", "stale", {a: "1", b: "1"}, b)

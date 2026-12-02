from datetime import date
from decimal import Decimal

import pytest


FIELDS = (
    "ts_code",
    "trade_date",
    "name",
    "open",
    "high",
    "low",
    "close",
    "pct_change",
    "vol",
    "amount",
)


class Transport:
    def __init__(self, items, fields=FIELDS, error=None):
        self.items = items
        self.fields = fields
        self.error = error
        self.calls = []

    def request(self, api_name, parameters, fields):
        self.calls.append((api_name, dict(parameters), fields))
        if self.error:
            raise self.error
        return {"fields": list(self.fields), "items": self.items}


def test_sw_daily_converts_documented_units_to_old_table_units():
    from data_ingestion.sw_daily_source import fetch_sw_daily

    transport = Transport(
        [["801016.SI", "20261119", "种植业", 1220, 1250, 1210, 1234, 2.5, "30", "300"]]
    )
    bars = fetch_sw_daily(
        ("801016.SI",), date(2026, 11, 19), date(2026, 11, 19), transport
    )
    assert bars[0].total_volume == Decimal("3000")  # 30 万股 = 3000 手
    assert bars[0].total_amount == Decimal("3000000")
    assert bars[0].close_idx == Decimal("1234")
    assert transport.calls[0][0] == "sw_daily"


@pytest.mark.parametrize(
    "items,reason",
    [
        ([], "source_empty"),
        (
            [["801016.SI", "20261119", "种植业", 12, 11, 10, 11, 1, 1, 1]],
            "ohlc_invalid",
        ),
        (
            [["801017.SI", "20261119", "种植业", 10, 12, 9, 11, 1, 1, 1]],
            "source_scope_invalid",
        ),
    ],
)
def test_sw_daily_rejects_unpublishable_responses(items, reason):
    from data_ingestion.sw_daily_source import fetch_sw_daily

    with pytest.raises(ValueError, match=reason):
        fetch_sw_daily(
            ("801016.SI",), date(2026, 11, 19), date(2026, 11, 19), Transport(items)
        )


def test_sw_daily_rejects_duplicates_and_saturated_pages():
    from data_ingestion.sw_daily_source import fetch_sw_daily

    row = ["801016.SI", "20261119", "种植业", 10, 12, 9, 11, 1, 1, 1]
    with pytest.raises(ValueError, match="source_duplicate"):
        fetch_sw_daily(
            ("801016.SI",),
            date(2026, 11, 19),
            date(2026, 11, 19),
            Transport([row, row]),
        )
    with pytest.raises(ValueError, match="page_saturated"):
        fetch_sw_daily(
            ("801016.SI",),
            date(2026, 11, 19),
            date(2026, 11, 19),
            Transport([row] * 4000),
        )


@pytest.mark.parametrize(
    "transport,reason",
    [
        (Transport([["801016.SI"]], fields=("ts_code",)), "source_fields_missing"),
        (
            Transport([["801016.SI", "2026-11-19", "种植业", 10, 12, 9, 11, 1, 1, 1]]),
            "source_date_invalid",
        ),
        (
            Transport([["801016.SI", "20261118", "种植业", 10, 12, 9, 11, 1, 1, 1]]),
            "source_scope_invalid",
        ),
        (
            Transport([["801016.SI", "20261119", "种植业", 10, 12, 9, 11, 1, -1, 1]]),
            "source_number_invalid",
        ),
        (
            Transport(
                [["801016.SI", "20261119", "种植业", 10, 12, 9, 11, "nan", 1, 1]]
            ),
            "source_number_invalid",
        ),
        (Transport([], error=RuntimeError("provider_failed")), "provider_failed"),
    ],
)
def test_sw_daily_rejects_invalid_fields_dates_numbers_and_transport_errors(
    transport, reason
):
    from data_ingestion.sw_daily_source import fetch_sw_daily

    with pytest.raises((ValueError, RuntimeError), match=reason):
        fetch_sw_daily(
            ("801016.SI",),
            date(2026, 11, 19),
            date(2026, 11, 19),
            transport,
        )


def test_sw_daily_rejects_duplicate_scope_before_transport():
    from data_ingestion.sw_daily_source import fetch_sw_daily

    transport = Transport([])
    with pytest.raises(ValueError, match="source_scope_invalid"):
        fetch_sw_daily(
            ("801016.SI", "801016.SI"),
            date(2026, 11, 19),
            date(2026, 11, 19),
            transport,
        )
    assert transport.calls == []

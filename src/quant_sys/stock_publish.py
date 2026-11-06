"""Explicit, bounded stock-day publication orchestration."""

from datetime import datetime, timezone

from quant_sys.adapters.daily_basic import FIELDS as BASIC_FIELDS
from quant_sys.adapters.daily_basic import normalize_daily_basic
from quant_sys.adapters.fund import FACTOR_FIELDS, normalize_factors
from quant_sys.adapters.stock import FIELDS, merge_turnover_rates, normalize_daily
from quant_sys.pipeline import publish_projected
from quant_sys.storage import StorageError


def publish_stock_day(
    transport, store, trade_date, codes, *, request_key, source, expected_current=None
):
    codes = tuple(sorted(set(codes)))
    if not codes or not request_key or not source:
        raise ValueError("invalid_stock_publish_request")
    params = {"ts_code": ",".join(codes), "trade_date": trade_date.strftime("%Y%m%d")}
    raw = normalize_daily(
        transport.request("daily", params, FIELDS), trade_date, codes, source=source
    )
    if not raw.complete:
        raise StorageError("raw_quality_gate_failed")
    basics = normalize_daily_basic(
        transport.request("daily_basic", params, BASIC_FIELDS), trade_date, codes
    )
    merged = merge_turnover_rates(raw, basics)
    if not merged.complete:
        raise StorageError("daily_basic_quality_gate_failed")
    factors = normalize_factors(
        transport.request(
            "adj_factor",
            {
                "ts_code": ",".join(codes),
                "start_date": trade_date.strftime("%Y%m%d"),
                "end_date": trade_date.strftime("%Y%m%d"),
            },
            FACTOR_FIELDS,
        ),
        source=source,
    )
    return publish_projected(
        store,
        scope="stock",
        request_key=request_key,
        expected_keys=tuple((code, trade_date) for code in codes),
        raw_bars=merged.bars,
        factors=factors,
        qfq_anchor=trade_date,
        hfq_base=trade_date,
        raw_version="daily-raw-v1",
        factor_version="adj-factor-v1",
        provenance={
            "provider": source,
            "interface": "daily+daily_basic+adj_factor",
            "fetched_at": datetime.now(timezone.utc).isoformat(),
            "available_at": None,
            "availability_basis": "unknown",
        },
        expected_current=expected_current,
    )

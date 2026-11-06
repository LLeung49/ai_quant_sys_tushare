"""Offline-testable raw/factor to immutable release orchestration."""

from datetime import date

from quant_sys.adapters.fund import FACTOR_FIELDS, normalize_factors, normalize_fund_daily
from quant_sys.adapters.stock import FIELDS, normalize_daily
from quant_sys.ingestion import fetch_sharded
from quant_sys.projection import project_prices, validate_adjusted_bar
from quant_sys.storage import StorageError


def publish_projected(
    store,
    *,
    scope,
    request_key,
    expected_keys,
    raw_bars,
    factors,
    qfq_anchor: date,
    hfq_base: date,
    raw_version,
    factor_version,
    provenance,
    expected_current,
):
    """No pointer change occurs until all projections and quality checks succeed."""
    projection = project_prices(
        raw_bars,
        factors,
        qfq_anchor=qfq_anchor,
        hfq_base=hfq_base,
        raw_version=raw_version,
        factor_version=factor_version,
    )
    if any(validate_adjusted_bar(bar) for bar in projection.qfq + projection.hfq):
        raise StorageError("adjusted_price_quarantined")
    batch_id = store.create_batch(request_key, scope, expected_keys, provenance)
    existing = store.release_for_batch(batch_id)
    if existing is not None:
        store.assert_batch_payload(batch_id, projection.raw + projection.qfq + projection.hfq)
        return existing
    store.stage(batch_id, projection.raw + projection.qfq + projection.hfq)
    report = store.validate(batch_id)
    if not report.complete:
        raise StorageError("quality_gate_failed")
    return store.publish(batch_id, expected_current)


def ingest_price_window(
    transport,
    store,
    *,
    kind,
    scope,
    request_key,
    expected_keys,
    qfq_anchor,
    hfq_base,
    raw_version,
    factor_version,
    provenance,
    expected_current,
    row_limit,
):
    """Bounded stock/fund adapter path. Requires an explicit point-in-time denominator."""
    if kind not in ("stock", "fund"):
        raise ValueError("invalid_security_kind")
    expected_keys = tuple(expected_keys)
    if not expected_keys:
        raise ValueError("empty_expected_keys")
    codes = tuple(sorted({code for code, _ in expected_keys}))
    days = tuple(sorted({day for _, day in expected_keys}))
    batch_id = store.create_batch(request_key, scope, expected_keys, provenance)
    existing = store.release_for_batch(batch_id)
    if existing is not None:
        return existing
    raw_api, factor_api = ("daily", "adj_factor") if kind == "stock" else ("fund_daily", "fund_adj")
    raw_result = fetch_sharded(
        transport,
        store,
        batch_id,
        raw_api,
        days[0],
        days[-1],
        codes,
        FIELDS,
        row_limit=row_limit,
    )
    factor_result = fetch_sharded(
        transport,
        store,
        batch_id,
        factor_api,
        hfq_base,
        qfq_anchor,
        codes,
        FACTOR_FIELDS,
        row_limit=row_limit,
    )
    raw_data = {"fields": list(raw_result.fields), "items": [list(r) for r in raw_result.rows]}
    normalizer = normalize_daily if kind == "stock" else normalize_fund_daily
    bars = []
    for day in days:
        day_data = {
            "fields": raw_data["fields"],
            "items": [row for row in raw_data["items"] if row[1] == day.strftime("%Y%m%d")],
        }
        expected = (code for code, key_day in expected_keys if key_day == day)
        normalized = normalizer(
            day_data, day, expected, source=provenance["provider"], row_limit=row_limit
        )
        if not normalized.complete:
            raise StorageError("raw_quality_gate_failed")
        bars.extend(normalized.bars)
    factor_data = {
        "fields": list(factor_result.fields),
        "items": [list(r) for r in factor_result.rows],
    }
    factors = normalize_factors(factor_data, source=provenance["provider"])
    return publish_projected(
        store,
        scope=scope,
        request_key=request_key,
        expected_keys=expected_keys,
        raw_bars=bars,
        factors=factors,
        qfq_anchor=qfq_anchor,
        hfq_base=hfq_base,
        raw_version=raw_version,
        factor_version=factor_version,
        provenance=provenance,
        expected_current=expected_current,
    )

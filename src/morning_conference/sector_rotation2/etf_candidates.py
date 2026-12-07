"""Read-only ETF candidate rules and quality boundaries."""

from datetime import date
import math
import re


def select_candidate_status(
    *,
    sector_allowed,
    liquid,
    macd_triggered,
    extended,
    freshness_status=None,
    confidence_status=None,
):
    if confidence_status == "low_confidence" or freshness_status == "stale":
        return "blocked"
    if liquid is None or extended is None or not sector_allowed or not liquid:
        return "blocked"
    if not macd_triggered:
        return "wait_timing"
    if extended:
        return "extended"
    return "ready"


def _date(value):
    try:
        return date.fromisoformat(str(value))
    except (TypeError, ValueError):
        return None


def _number(value):
    try:
        n = float(value)
        return n if math.isfinite(n) else None
    except (TypeError, ValueError, OverflowError):
        return None


def execution_evidence(rows, target):
    if len(rows) != 20:
        return None
    target = _date(target)
    dates = [_date(row.get("trade_date")) for row in rows]
    if (
        None in dates
        or len(set(dates)) != 20
        or dates != sorted(dates, reverse=True)
        or dates[0] != target
    ):
        return None
    bases = {
        (row.get("rebuild_source"), str(row.get("adjustment_asof") or ""))
        for row in rows
    }
    if len(bases) != 1 or any(
        row.get("rebuild_source") != "ts_fund_ratio_v1"
        or row.get("rebuild_validation_status") != "valid"
        or not row.get("adjustment_asof")
        for row in rows
    ):
        return None
    closes = [_number(row.get("close_price")) for row in rows]
    amounts = [_number(row.get("amount")) for row in rows]
    if any(v is None or v <= 0 for v in closes) or any(
        v is None or v < 0 for v in amounts
    ):
        return None
    average = sum(amounts) / 20
    distance = closes[0] / (sum(closes) / 20) - 1
    return {
        "liquid": average >= 10000000.0,
        "extended": distance >= 0.10,
        "avg_amount_20": average,
        "min_avg_amount_20": 10000000.0,
        "distance_ma20": distance,
        "max_extension_from_ma20": 0.10,
        "execution_evidence_as_of_date": str(target),
        "execution_evidence_source": "trade_stock_daily_qfq",
    }


def valid_mapping(row, target, level):
    """Return False when actual mapping provenance cannot establish validity."""
    target = _date(target)
    start, end = _date(row.get("effective_from")), _date(row.get("effective_to"))
    code = str(row.get("etf_code") or "")
    if (
        not target
        or not re.fullmatch(r"\d{6}\.(SH|SZ)", code)
        or row.get("sector_level") != level
    ):
        return False
    if (
        not start
        or start > target
        or (
            row.get("effective_to") is not None
            and (not end or end < target or end < start)
        )
    ):
        return False
    if row.get("quality_status") != "qualified" or row.get("failure_reason"):
        return False
    if not all(
        str(row.get(k) or "").strip()
        for k in ("source_provider", "mapping_version", "config_hash")
    ):
        return False
    source_date = _date(row.get("source_as_of_date"))
    if not source_date or source_date > start:
        return False
    try:
        if int(row.get("rank_no") or 0) < 1:
            return False
    except (TypeError, ValueError):
        return False
    typ = row.get("mapping_type")
    if typ == "return_exposure_derived":
        if level != 2 or row.get("mapping_method") != "sw2_return_regression_v1":
            return False
        window_start, window_end, price_date = (
            _date(row.get(k))
            for k in ("window_start_date", "window_end_date", "price_as_of_date")
        )
        if (
            not window_start
            or not window_end
            or not price_date
            or not (window_start <= window_end == price_date == source_date)
        ):
            return False
        if row.get("source_provider") != row.get("price_source") or not row.get(
            "universe_source"
        ):
            return False
        if row.get("confidence_status") not in ("qualified", "low_confidence"):
            return False
        try:
            if (
                int(row.get("lookback_trading_days") or 0) <= 0
                or int(row.get("sample_count") or 0) < 50
            ):
                return False
        except (ValueError, TypeError):
            return False
        return all(
            _number(row.get(k)) is not None
            for k in ("corr", "beta", "r_squared", "residual_vol", "sector_fit_score")
        )
    if typ == "exposure_derived":
        if not all(
            _date(row.get(k)) == target
            for k in (
                "source_as_of_date",
                "membership_as_of_date",
                "constituent_as_of_date",
            )
        ):
            return False
        weight, coverage = (
            _number(row.get("exposure_weight")),
            _number(row.get("coverage_ratio")),
        )
        reported = _date(row.get("constituent_reported_date"))
        if (
            weight is None
            or coverage is None
            or not 0 < weight <= coverage <= 1
            or coverage < 0.8
            or not reported
            or reported > target
        ):
            return False
        age = (target - reported).days
        freshness = "fresh" if age <= 90 else "aging" if age <= 180 else "stale"
        confidence = _number(row.get("freshness_confidence"))
        return bool(
            row.get("source_reference")
            and row.get("basket_source_priority")
            and row.get("weight_unit") in ("decimal", "percent")
            and row.get("membership_asof_mode")
            and row.get("holdings_age_days") == age
            and row.get("freshness_status") == freshness
            and confidence is not None
            and math.isclose(confidence, 0.5 ** (age / 90), rel_tol=1e-6, abs_tol=1e-8)
        )
    return False


def combine_etf_candidates(inputs, target, level, sector_name=None):
    opportunities = inputs["opportunities"]
    mappings = inputs["mappings"]
    candidates = []
    sector_results = []
    for sector in opportunities:
        name = sector["sector_name"]
        if sector_name is not None and sector_name != name:
            continue
        matched = sorted(
            (r for r in mappings if r.get("sector_name") == name),
            key=lambda r: (int(r["rank_no"]), r["etf_code"]),
        )[:3]
        if sector.get("availability") == "not_available":
            sector_results.append(
                {
                    "sector_name": name,
                    "availability": "not_available",
                    "quality_reasons": ["sector_opportunity_unavailable"],
                }
            )
            continue
        if not matched:
            sector_results.append(
                {
                    "sector_name": name,
                    "availability": "not_available",
                    "quality_reasons": [
                        inputs.get("mapping_status")
                        if inputs.get("mapping_status") != "available"
                        else "mapping_unavailable"
                    ],
                }
            )
            continue
        sector_candidates = []
        for mapping in matched:
            code = mapping["etf_code"]
            evidence = execution_evidence(inputs["prices"].get(code, []), target)
            macd = inputs["macd"].get(code)
            reasons = []
            if evidence is None:
                reasons.append("price_evidence_unavailable")
            if not macd or macd.get("is_triggered") not in (0, 1):
                reasons.append("macd_evidence_unavailable")
            status = None
            if not reasons:
                status = select_candidate_status(
                    sector_allowed=sector["candidate_status"]
                    not in ("avoid", "risk_reduce"),
                    liquid=evidence["liquid"],
                    macd_triggered=bool(macd["is_triggered"]),
                    extended=evidence["extended"],
                    freshness_status=mapping.get("freshness_status"),
                    confidence_status=mapping.get("confidence_status"),
                )
            availability = (
                "not_available"
                if reasons
                else (
                    "partial"
                    if sector.get("availability") == "partial"
                    else "available"
                )
            )
            item = {
                "sector_name": name,
                "sector_level": level,
                "etf_code": code,
                "etf_name": inputs.get("etf_names", {}).get(code),
                "candidate_status": status,
                "candidate_score": None,
                "feature_json": {
                    "sector_allowed": sector.get("candidate_status")
                    not in ("avoid", "risk_reduce"),
                    "mapping": mapping,
                    "execution_evidence": evidence,
                    "price_adjustment_asof": str(
                        inputs["prices"][code][0]["adjustment_asof"]
                    )
                    if evidence
                    else None,
                    "macd_run_id": macd.get("run_id") if macd else None,
                    "macd_triggered": macd.get("is_triggered") if macd else None,
                    "mapping_note": "统计关联，非持仓或官方归属"
                    if mapping.get("mapping_type") == "return_exposure_derived"
                    else "持仓暴露映射",
                },
                "reasons_json": [f"candidate_status={status}"] if status else [],
                "risk_flags_json": (
                    ["stale_holdings"]
                    if mapping.get("freshness_status") == "stale"
                    else []
                )
                + (
                    ["low_return_exposure_confidence"]
                    if mapping.get("confidence_status") == "low_confidence"
                    else []
                )
                + reasons,
                "availability": availability,
                "quality_reasons": reasons
                or (
                    ["sector_opportunity_partial"] if availability == "partial" else []
                ),
            }
            sector_candidates.append(item)
            candidates.append(item)
        state = (
            "not_available"
            if all(x["availability"] == "not_available" for x in sector_candidates)
            else "partial"
            if sector.get("availability") == "partial"
            or any(x["availability"] != "available" for x in sector_candidates)
            else "available"
        )
        sector_results.append(
            {"sector_name": name, "availability": state, "quality_reasons": []}
        )
    available = sum(x["availability"] == "available" for x in sector_results)
    partial = sum(x["availability"] == "partial" for x in sector_results)
    unavailable = sum(x["availability"] == "not_available" for x in sector_results)
    overall = (
        "not_available"
        if not opportunities or (sector_results and unavailable == len(sector_results))
        else "partial"
        if partial or unavailable
        else "available"
    )
    return {
        "availability": overall,
        "candidates": candidates,
        "sectors": sector_results,
        "counts": {
            "available": available,
            "partial": partial,
            "not_available": unavailable,
        },
        "quality_reasons": [inputs["mapping_status"]]
        if inputs.get("mapping_status") not in (None, "available")
        else [],
    }

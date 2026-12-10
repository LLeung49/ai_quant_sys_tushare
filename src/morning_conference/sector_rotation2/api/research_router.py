"""C11 read-only in-memory sector opportunity API."""

from datetime import date

from fastapi import APIRouter, HTTPException, Query, Request

from . import repository
from ..sector_opportunities import combine_opportunities

router = APIRouter(prefix="/api/v1/sector-rotation/research")


@router.get("/opportunities")
def opportunities(
    request: Request,
    as_of_date: str,
    level: int = Query(2, ge=1, le=2),
    source_stage: str = "tushare",
    sector_name: str | None = None,
):
    if "snapshot_mode" in request.query_params:
        raise HTTPException(
            status_code=422, detail="此接口仅提供临时计算，不支持持久化快照模式"
        )
    try:
        target = date.fromisoformat(as_of_date).isoformat()
        if target != as_of_date or source_stage not in ("tushare", "akshare_baseline"):
            raise ValueError
        if sector_name is not None and (
            not sector_name.strip() or len(sector_name) > 128
        ):
            raise ValueError
    except ValueError:
        raise HTTPException(
            status_code=422, detail="日期、来源或行业名称不合法"
        ) from None
    inputs = repository.opportunity_factory().read_opportunity_inputs(
        target, level, source_stage
    )
    medium, short = inputs["medium"], inputs["short"]
    if not inputs["medium_run_id"] or not inputs["short_run_id"]:
        result = combine_opportunities(medium, [], level=level, sector_name=sector_name)
        result["availability"] = "not_available"
        result["quality_reasons"] = ["medium_or_short_snapshot_unavailable"]
    else:
        result = combine_opportunities(
            medium, short, level=level, sector_name=sector_name
        )
        result["quality_reasons"] = []
    return {
        "as_of_date": target,
        "sector_level": level,
        "source_stage": source_stage,
        "medium_model_version": "v1",
        "short_model_version": "v2_short_term_pit_v1"
        if source_stage == "tushare"
        else "v2_short_term",
        "medium_run_id": inputs["medium_run_id"],
        "short_run_id": inputs["short_run_id"],
        **result,
    }


@router.get("/etf-candidates")
def etf_candidates(
    request: Request,
    as_of_date: str,
    level: int = Query(2, ge=1, le=2),
    source_stage: str = "tushare",
    sector_name: str | None = None,
):
    from ..etf_candidates import combine_etf_candidates

    if "snapshot_mode" in request.query_params:
        raise HTTPException(
            status_code=422, detail="此接口仅提供临时计算，不支持持久化快照模式"
        )
    try:
        target = date.fromisoformat(as_of_date).isoformat()
        if target != as_of_date or source_stage not in ("tushare", "akshare_baseline"):
            raise ValueError
        if sector_name is not None and (
            not sector_name.strip() or len(sector_name) > 128
        ):
            raise ValueError
    except ValueError:
        raise HTTPException(
            status_code=422, detail="日期、来源或行业名称不合法"
        ) from None
    inputs = repository.etf_candidate_factory().read_etf_inputs(
        target, level, source_stage, sector_name
    )
    result = combine_etf_candidates(inputs, target, level, sector_name)
    return {
        "as_of_date": target,
        "sector_level": level,
        "source_stage": source_stage,
        "medium_run_id": inputs["medium_run_id"],
        "short_run_id": inputs["short_run_id"],
        **result,
    }


@router.get("/stock-candidates")
def stock_candidates(
    request: Request,
    as_of_date: str,
    level: int = Query(2, ge=1, le=2),
    source_stage: str = "tushare",
    sector_name: str | None = None,
    strategy_type: str = "stock_trend",
):
    from ..stock_trend_candidates import (
        calculate_sector_candidates,
        load_security_evidence,
    )

    if "snapshot_mode" in request.query_params:
        raise HTTPException(
            status_code=422, detail="此接口仅提供临时计算，不支持持久化快照模式"
        )
    try:
        target = date.fromisoformat(as_of_date).isoformat()
        if (
            target != as_of_date
            or source_stage not in ("tushare", "akshare_baseline")
            or strategy_type != "stock_trend"
        ):
            raise ValueError
        if sector_name is not None and (
            not sector_name.strip() or len(sector_name) > 128
        ):
            raise ValueError
    except ValueError:
        raise HTTPException(
            status_code=422, detail="日期、来源、行业或策略不合法"
        ) from None
    data = repository.stock_trend_factory().read_stock_inputs(
        target, level, source_stage, sector_name
    )
    if not data["medium_run_id"] or not data["short_run_id"]:
        return {
            "as_of_date": target,
            "sector_level": level,
            "source_stage": source_stage,
            "availability": "not_available",
            "candidates": [],
            "sectors": [],
            "quality_reasons": ["medium_or_short_snapshot_unavailable"],
            "medium_run_id": data["medium_run_id"],
            "short_run_id": data["short_run_id"],
        }
    evidence = load_security_evidence(target) if source_stage == "tushare" else None
    sectors = []
    for row in data["opportunities"]:
        if row["availability"] == "not_available":
            sectors.append(
                {
                    "sector_name": row["sector_name"],
                    "availability": "not_available",
                    "quality_reasons": ["sector_opportunity_unavailable"],
                    "candidates": [],
                }
            )
        elif row["feature_json"].get("playbook") == "trend_follow":
            sectors.append(
                calculate_sector_candidates(
                    row,
                    data["sectors"].get(
                        row["sector_name"], {"error": "sector_data_missing"}
                    ),
                    target,
                    level,
                    evidence,
                )
            )
    candidates = [candidate for sector in sectors for candidate in sector["candidates"]]
    if sectors:
        availability = (
            "not_available"
            if all(s["availability"] == "not_available" for s in sectors)
            else "partial"
            if any(s["availability"] != "available" for s in sectors)
            else "available"
        )
    else:
        availability = (
            "partial"
            if any(x["availability"] == "partial" for x in data["opportunities"])
            else "available"
        )
    return {
        "as_of_date": target,
        "sector_level": level,
        "source_stage": source_stage,
        "availability": availability,
        "candidates": candidates,
        "sectors": [{k: v for k, v in s.items() if k != "candidates"} for s in sectors],
        "counts": {
            "available": sum(x["availability"] == "available" for x in candidates),
            "partial": sum(x["availability"] == "partial" for x in candidates),
            "not_available": sum(
                x["availability"] == "not_available" for x in candidates
            ),
        },
        "market_quality_report": evidence["report"] if evidence else None,
        "market_quality_observed_at": evidence["observed_at"] if evidence else None,
        "medium_run_id": data["medium_run_id"],
        "short_run_id": data["short_run_id"],
        "quality_reasons": [],
    }


@router.get('/etf-references')
def etf_references(request: Request, level: int = Query(2, ge=1, le=2), sector_name: str | None = None):
    from ..etf_references import load_references

    if 'snapshot_mode' in request.query_params:
        raise HTTPException(status_code=422, detail='不支持持久化快照模式')
    if sector_name is not None and (not sector_name.strip() or len(sector_name) > 128):
        raise HTTPException(status_code=422, detail='行业名称不合法')
    return load_references(level=level, sector_name=sector_name)

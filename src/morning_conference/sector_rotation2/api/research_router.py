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

"""FastAPI surface for the five fixed medium-term read endpoints."""

from datetime import date
from uuid import uuid4

from fastapi import FastAPI, Query, Request
from fastapi.responses import JSONResponse

from . import repository

app = FastAPI(title="Sector Rotation Medium Term")
PREFIX = "/api/v1/sector-rotation"


@app.exception_handler(ValueError)
def value_error(_request: Request, error: ValueError):
    return JSONResponse(
        status_code=422,
        content={
            "error": {
                "code": str(error),
                "message": "请求参数不合法",
                "details": None,
                "request_id": str(uuid4()),
            }
        },
    )


def _range(start, end):
    try:
        left, right = date.fromisoformat(start), date.fromisoformat(end)
    except ValueError:
        raise ValueError("INVALID_DATE_RANGE") from None
    if left > right:
        raise ValueError("INVALID_DATE_RANGE")


def _base(level, version, source):
    if (
        level not in (1, 2)
        or source not in ("akshare_baseline", "tushare")
        or not version
    ):
        raise ValueError("INVALID_PARAMETER")


@app.get(PREFIX + "/available-dates")
def available_dates(
    level: int = 2, model_version: str = "v1", source_stage: str = "tushare"
):
    _base(level, model_version, source_stage)
    return {
        "sector_level": level,
        "model_version": model_version,
        "source_stage": source_stage,
        "dates": repository.factory().available_dates(
            level, model_version, source_stage
        ),
    }


@app.get(PREFIX + "/calendar-availability")
def calendar_availability(
    start_date: str,
    end_date: str,
    level: int = 2,
    model_version: str = "v1",
    source_stage: str = "tushare",
):
    _base(level, model_version, source_stage)
    _range(start_date, end_date)
    trade, snapshots = repository.factory().calendar(
        level, model_version, source_stage, start_date, end_date
    )
    return {
        "sector_level": level,
        "model_version": model_version,
        "source_stage": source_stage,
        "trade_dates": trade,
        "snapshot_dates": snapshots,
        "latest_snapshot_date": snapshots[-1] if snapshots else None,
    }


@app.get(PREFIX + "/snapshot")
def snapshot(
    as_of_date: str,
    level: int = 2,
    model_version: str = "v1",
    source_stage: str = "tushare",
):
    _base(level, model_version, source_stage)
    _range(as_of_date, as_of_date)
    rows = repository.factory().snapshot(as_of_date, level, model_version, source_stage)
    states = {row.get("coverage_status") for row in rows}
    availability = (
        "not_available"
        if not rows
        else ("available" if states == {"complete"} else "partial")
    )
    return {
        "as_of_date": as_of_date,
        "sector_level": level,
        "model_version": model_version,
        "source_stage": source_stage,
        "availability": availability,
        "sectors": rows,
    }


@app.get(PREFIX + "/sector-history")
def history(
    start_date: str,
    end_date: str,
    sector_name: list[str] = Query(),
    level: int = 2,
    model_version: str = "v1",
    source_stage: str = "tushare",
):
    _base(level, model_version, source_stage)
    _range(start_date, end_date)
    return {
        "sector_level": level,
        "model_version": model_version,
        "source_stage": source_stage,
        "points": repository.factory().history(
            sector_name, start_date, end_date, level, model_version, source_stage
        ),
    }


@app.get(PREFIX + "/replay")
def replay(
    start_date: str,
    end_date: str,
    level: int = 2,
    model_version: str = "v1",
    source_stage: str = "tushare",
):
    _base(level, model_version, source_stage)
    _range(start_date, end_date)
    return {
        "sector_level": level,
        "model_version": model_version,
        "source_stage": source_stage,
        "points": repository.factory().replay(
            start_date, end_date, level, model_version, source_stage
        ),
    }

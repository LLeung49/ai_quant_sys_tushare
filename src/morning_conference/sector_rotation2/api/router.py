"""FastAPI surface for the five fixed medium-term read endpoints."""

from datetime import date
from uuid import uuid4

from fastapi import FastAPI, Query, Request
from fastapi.responses import JSONResponse
from fastapi.exceptions import RequestValidationError

from . import repository
from .macd_router import router as macd_pool_router
from .research_router import router as research_opportunities_router
from .kline import clean_bars, detect_rising_waves, eligible_wave_leaders

app = FastAPI(title="Sector Rotation Medium Term")
PREFIX = "/api/v1/sector-rotation"


def _market_kline(entity, code, end_date, level, source_stage):
    import re

    _base(level, "v1", source_stage)
    _range(end_date, end_date)
    if not re.fullmatch(r"[0-9]{6}\.(SH|SZ|BJ|SI)", code):
        raise ValueError("INVALID_CODE")
    rows = repository.factory().market_bars(entity, code, end_date, level, source_stage)
    rejected = 0
    if entity != "sector":
        allowed = (
            {"ts_fund_ratio_v1"}
            if entity == "etf"
            else {"ts_stock_ratio_v1", "ts_stk_factor_pro_v1"}
        )
        valid = [
            r
            for r in rows
            if r.get("rebuild_validation_status") == "valid"
            and r.get("rebuild_source") in allowed
            and r.get("adjustment_asof")
        ]
        if valid:
            latest_row = max(valid, key=lambda r: str(r["trade_date"]))
            identity = (latest_row["rebuild_source"], latest_row["adjustment_asof"])
            valid = [
                r
                for r in valid
                if (r["rebuild_source"], r["adjustment_asof"]) == identity
            ]
        rejected = len(rows) - len(valid)
        rows = valid
    bars, skipped = clean_bars(rows, end_date)
    skipped += rejected
    if not bars:
        return JSONResponse(
            status_code=404,
            content={
                "error": {
                    "code": entity.upper() + "_KLINE_NOT_FOUND",
                    "message": "行情不可用",
                    "details": None,
                    "request_id": str(uuid4()),
                }
            },
        )
    latest = bars[-1]
    waves = detect_rising_waves(bars) if entity == "sector" else []
    for wave in waves:
        members, prices = repository.factory().wave_inputs(
            code, level, wave["base_date"], wave["end_date"]
        )
        wave["leaders"], wave["excluded_members"] = eligible_wave_leaders(
            wave, members, prices
        )
    return {
        "requested_end_date": end_date,
        "actual_end_date": latest["trade_date"],
        "bars": bars,
        "waves": waves,
        "meta": {
            "source": latest.get("data_source") or latest.get("rebuild_source"),
            "price_basis": "industry_index" if entity == "sector" else "qfq",
            "volume_unit": "手",
            "amount_unit": "元",
            "adjustment_asof": latest.get("adjustment_asof"),
            "stale": latest["trade_date"] < end_date,
            "skipped": skipped,
            "availability": "partial",
            "notes": (
                ["历史上市和成员时点证据不足，领涨仅使用本地边界数据"] if waves else []
            )
            + (
                ["前复权基准可能晚于请求日，不代表历史时点可得"]
                if entity != "sector"
                else []
            ),
        },
    }


@app.get(PREFIX + "/stock-kline")
def stock_kline(
    code: str, end_date: str, level: int = 2, source_stage: str = "tushare"
):
    return _market_kline("stock", code, end_date, level, source_stage)


@app.get(PREFIX + "/etf-kline")
def etf_kline(code: str, end_date: str, level: int = 2, source_stage: str = "tushare"):
    return _market_kline("etf", code, end_date, level, source_stage)


@app.get(PREFIX + "/sector-kline")
def sector_kline(
    code: str, end_date: str, level: int = 2, source_stage: str = "tushare"
):
    return _market_kline("sector", code, end_date, level, source_stage)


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


@app.exception_handler(RequestValidationError)
async def request_validation_error(request: Request, error: RequestValidationError):
    if not request.url.path.startswith(PREFIX + "/short-term"):
        from fastapi.exception_handlers import request_validation_exception_handler

        return await request_validation_exception_handler(request, error)
    return JSONResponse(
        status_code=422,
        content={
            "error": {
                "code": "INVALID_PARAMETER",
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


SHORT_PREFIX = PREFIX + "/short-term"
SHORT_MODEL = "v2_short_term_pit_v1"
SHORT_LABELS = {
    "pulse_up",
    "pulse_down",
    "extreme_up",
    "extreme_down",
    "limit_cluster",
    "limit_panic",
    "volume_spike",
    "short_rebound_candidate",
    "short_breakdown_candidate",
}


def _short_base(level, version, source):
    _base(level, version, source)
    expected = SHORT_MODEL if source == "tushare" else "v2_short_term"
    if version != expected:
        raise ValueError("INVALID_SOURCE_MODEL")


def _short_error(code):
    return JSONResponse(
        status_code=404,
        content={
            "error": {
                "code": code,
                "message": "短期数据不存在",
                "details": None,
                "request_id": str(uuid4()),
            }
        },
    )


def _coverage_notes(value):
    import json

    if isinstance(value, str):
        try:
            value = json.loads(value)
        except (TypeError, ValueError):
            return []
    return (
        [item for item in value if isinstance(item, str)]
        if isinstance(value, list)
        else []
    )


def _short_meta(rows, level, version, source):
    eligible = [row for row in rows if row.get("score_eligible")]
    requirements = {
        "pulse_up": ("rs_1", "breadth_up"),
        "volume_spike": ("rvol_1_20", "share_impulse_1d"),
        "limit_cluster": ("limit_up_ratio", "limit_down_ratio"),
        "limit_panic": ("limit_up_ratio", "limit_down_ratio"),
    }
    result = {
        "sector_level": level,
        "model_version": version,
        "source_stage": source,
        "field_version": "v2_short_term",
        "run_status": "succeeded",
        "source_max_trade_date": rows[0].get("source_max_trade_date"),
        "eligible_sector_count": len(eligible),
        "skipped_sector_count": rows[0].get("run_skipped_sector_count"),
        "availability": "available"
        if all(r.get("coverage_status") == "complete" for r in rows)
        else "partial",
        "coverage_notes": sorted(
            {
                note
                for r in rows
                for note in _coverage_notes(r.get("coverage_notes"))
                if isinstance(note, str)
            }
        ),
    }
    for label, fields in requirements.items():
        known = bool(eligible) and all(
            all(r.get(field) is not None for field in fields) for r in eligible
        )
        names = [
            r["sector_name"]
            for r in eligible
            if label in str(r.get("short_term_labels") or "").split(",")
        ]
        result[label + "_count"] = len(names) if known else None
        result[label + "_sectors"] = names if known else None
    return result


@app.get(SHORT_PREFIX + "/available-dates")
def short_available_dates(
    level: int = 2, model_version: str = SHORT_MODEL, source_stage: str = "tushare"
):
    _short_base(level, model_version, source_stage)
    return {
        "dates": repository.short_term_factory().available_dates(
            level, model_version, source_stage
        ),
        "sector_level": level,
        "model_version": model_version,
        "source_stage": source_stage,
    }


@app.get(SHORT_PREFIX + "/snapshot")
def short_snapshot(
    as_of_date: str,
    level: int = 2,
    model_version: str = SHORT_MODEL,
    source_stage: str = "tushare",
):
    _short_base(level, model_version, source_stage)
    _range(as_of_date, as_of_date)
    rows = repository.short_term_factory().snapshot(
        as_of_date, level, model_version, source_stage
    )
    if not rows:
        return _short_error("SHORT_TERM_SNAPSHOT_NOT_FOUND")
    availability = (
        "available"
        if all(r.get("coverage_status") == "complete" for r in rows)
        else "partial"
    )
    return {
        "as_of_date": as_of_date,
        "sectors": rows,
        "availability": availability,
        "coverage_notes": _short_meta(rows, level, model_version, source_stage)[
            "coverage_notes"
        ],
        "meta": _short_meta(rows, level, model_version, source_stage),
    }


@app.get(SHORT_PREFIX + "/history")
def short_history(
    start_date: str,
    end_date: str,
    sector_names: list[str] = Query(),
    level: int = 2,
    model_version: str = SHORT_MODEL,
    source_stage: str = "tushare",
):
    _short_base(level, model_version, source_stage)
    _range(start_date, end_date)
    if not 1 <= len(sector_names) <= 5:
        raise ValueError("INVALID_SECTOR_COUNT")
    rows = repository.short_term_factory().history(
        sector_names, start_date, end_date, level, model_version, source_stage
    )
    if not rows:
        return _short_error("SHORT_TERM_HISTORY_NOT_FOUND")
    return {
        "points": rows,
        "meta": {
            "sector_level": level,
            "model_version": model_version,
            "source_stage": source_stage,
        },
    }


@app.get(SHORT_PREFIX + "/leaders")
def short_leaders(
    as_of_date: str,
    labels: list[str] = Query(default=[]),
    min_intensity: str = "none",
    level: int = 2,
    model_version: str = SHORT_MODEL,
    source_stage: str = "tushare",
):
    _short_base(level, model_version, source_stage)
    _range(as_of_date, as_of_date)
    levels = {"none": 0, "mild": 1, "moderate": 2, "intense": 3}
    if min_intensity not in levels or any(
        label not in SHORT_LABELS for label in labels
    ):
        raise ValueError("INVALID_FILTER")
    rows = repository.short_term_factory().snapshot(
        as_of_date, level, model_version, source_stage
    )
    if not rows:
        return _short_error("SHORT_TERM_SNAPSHOT_NOT_FOUND")
    leaders = [
        r
        for r in rows
        if r.get("score_eligible")
        and (r.get("short_term_labels") or r.get("short_term_intensity") != "none")
        and levels.get(r.get("short_term_intensity"), 0) >= levels[min_intensity]
        and (
            not labels
            or set(labels) & set(str(r.get("short_term_labels") or "").split(","))
        )
    ]
    return {
        "leaders": leaders,
        "meta": _short_meta(rows, level, model_version, source_stage),
    }

# C10 MACD pool endpoints reuse the existing application and exception handling.
app.include_router(macd_pool_router)

app.include_router(research_opportunities_router)

"""Read-only C10 endpoints backed by successful local runs."""
from datetime import date
import ast
from fastapi import APIRouter, HTTPException
from data_ingestion.db_config import execute_query
from ..macd_pool_store import MODEL

router = APIRouter(prefix='/api/v1/sector-rotation')


def validate(level, model_version, source_stage):
    if level not in (1, 2) or model_version != 'v1' or source_stage != 'tushare':
        raise HTTPException(status_code=422, detail='invalid_parameters')


@router.get('/macd-pool-dates')
def dates(level: int = 2, model_version: str = 'v1', source_stage: str = 'tushare'):
    validate(level, model_version, source_stage)
    rows = execute_query("SELECT DISTINCT e.as_of_date FROM sector_rotation_macd_entity_daily e JOIN sector_rotation_run_log r ON r.run_id=e.run_id WHERE r.status='succeeded' AND e.sector_level=%s AND e.model_version=%s AND r.source_stage=%s ORDER BY e.as_of_date DESC", (level, MODEL, source_stage))
    return {'dates': [str(row['as_of_date']) for row in rows]}


@router.get('/macd-pool')
def pool(as_of_date: str, level: int = 2, model_version: str = 'v1', source_stage: str = 'tushare'):
    validate(level, model_version, source_stage)
    date.fromisoformat(as_of_date)
    runs = execute_query("SELECT DISTINCT r.run_id,r.error_summary FROM sector_rotation_run_log r JOIN sector_rotation_macd_entity_daily e ON e.run_id=r.run_id WHERE r.as_of_date=%s AND r.sector_level=%s AND r.model_version=%s AND r.source_stage=%s AND r.status='succeeded'", (as_of_date, level, MODEL, source_stage))
    if not runs:
        raise HTTPException(status_code=404, detail='not_generated')
    rows = execute_query('SELECT * FROM sector_rotation_macd_pool WHERE run_id=%s', (runs[0]['run_id'],))
    groups = {}
    for row in rows:
        groups.setdefault(row['entity_type'], []).append(row)
    summary = runs[0]['error_summary']
    try:
        quality = ast.literal_eval(summary) if summary else {}
        if not isinstance(quality, dict): quality = {}
    except (SyntaxError, ValueError):
        quality = {}
    return {'as_of_date': as_of_date, 'sector_level': level, 'source_stage': source_stage, 'groups': groups, 'stocks': rows, 'quality': quality}


@router.get('/macd-pool-trajectory')
def trajectory(as_of_date: str, entity_type: str, stock_code: str, level: int = 2, model_version: str = 'v1', source_stage: str = 'tushare', days: int = 5):
    validate(level, model_version, source_stage)
    date.fromisoformat(as_of_date)
    if entity_type not in ('etf', 'sector_l1', 'sector_l2') or not stock_code or not 2 <= days <= 5:
        raise HTTPException(status_code=422, detail='invalid_parameters')
    rows = execute_query("SELECT e.as_of_date,e.stock_name,e.kama_efficiency,e.adx_14 FROM sector_rotation_macd_entity_daily e JOIN sector_rotation_run_log r ON e.run_id=r.run_id WHERE e.as_of_date<=%s AND e.entity_type=%s AND e.stock_code=%s AND e.sector_level=%s AND e.model_version=%s AND r.source_stage=%s AND r.status='succeeded' ORDER BY e.as_of_date DESC LIMIT %s", (as_of_date,entity_type,stock_code,level,MODEL,source_stage,days))
    points = [{'as_of_date': str(row['as_of_date']), 'er': row['kama_efficiency'], 'adx': row['adx_14']} for row in reversed(rows)]
    return {'as_of_date': as_of_date, 'trajectory': {'entity_type': entity_type, 'stock_code': stock_code, 'points': points}}

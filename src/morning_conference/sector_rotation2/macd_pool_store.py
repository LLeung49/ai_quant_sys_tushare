"""Atomic persistence for C10 results and the shared run log."""
from datetime import datetime, timezone
import hashlib
import uuid

import numpy as np
import pandas as pd

from data_ingestion.db_config import get_connection

MODEL = 'macd_pool_v1'
BASE = ('entity_type', 'stock_code', 'stock_name', 'sector_1', 'sector_2', 'close',
        'change_pct', 'dif', 'dea', 'macd_hist', 'vol_ratio', 'vol_ratio_gc',
        'gc_offset', 'gc_label', 'gc_dif', 'gc_dea', 'adx_14', 'rsi_14',
        'hurst_60', 'kama_efficiency', 'above_ma60')
ENTITY = BASE + ('is_triggered',)
POOL = BASE + ('sector_2_5d_return', 'main_capital_net_inflow_20d', 'chan_first_buy')


def replace_macd_daily(frame, as_of_date, sector_level, source_stage, *, quality=None):
    """Replace one date/level and its successful log together, rolling back on errors."""
    if frame is None or frame.empty:
        raise ValueError('no_valid_entities')
    if sector_level not in (1, 2) or source_stage != 'tushare':
        raise ValueError('invalid_source_or_level')
    closes = pd.to_numeric(frame['close'], errors='coerce')
    if closes.isna().any() or (closes <= 0).any():
        raise ValueError('invalid_close')
    run_id = str(uuid.uuid4())
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    prefix = (as_of_date, sector_level, MODEL, run_id)

    def rows(selected, columns):
        def clean(value):
            if value is None or pd.isna(value) or (isinstance(value, (float, np.floating)) and not np.isfinite(value)):
                return None
            return value.item() if isinstance(value, np.generic) else value
        return [prefix + tuple(clean(item.get(col)) for col in columns) for item in selected.to_dict('records')]

    hits = frame[frame['is_triggered'] == 1]
    conn = get_connection()
    cur = conn.cursor()
    try:
        cur.execute('SELECT source_stage FROM sector_rotation_run_log WHERE as_of_date=%s AND sector_level=%s AND model_version=%s AND status=%s FOR UPDATE', (as_of_date, sector_level, MODEL, 'succeeded'))
        while (existing := cur.fetchone()) is not None:
            if existing[0] != source_stage:
                raise ValueError('source_conflict')
        for table in ('sector_rotation_macd_entity_daily', 'sector_rotation_macd_pool'):
            cur.execute(f'DELETE FROM {table} WHERE as_of_date=%s AND sector_level=%s AND model_version=%s', (as_of_date, sector_level, MODEL))
        for table, columns, selected in (('sector_rotation_macd_entity_daily', ENTITY, frame), ('sector_rotation_macd_pool', POOL, hits)):
            values = rows(selected, columns)
            if values:
                fields = ('as_of_date', 'sector_level', 'model_version', 'run_id') + columns
                cur.executemany(f"INSERT INTO {table} ({','.join(fields)}) VALUES ({','.join(['%s'] * len(fields))})", values)
        config_hash = hashlib.sha256(f'{MODEL}:220:120:7:1.5:0.8:{sector_level}:{source_stage}'.encode()).hexdigest()
        fingerprint = frame.attrs.get('input_fingerprint') or hashlib.sha256(frame.to_json(orient='records', date_format='iso').encode()).hexdigest()
        cur.execute('INSERT INTO sector_rotation_run_log (run_id,as_of_date,sector_level,model_version,source_stage,config_hash,input_fingerprint,source_max_trade_date,status,started_at,finished_at,eligible_sector_count,skipped_sector_count,error_summary) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)', (run_id, as_of_date, sector_level, MODEL, source_stage, config_hash, fingerprint, as_of_date, 'succeeded', now, now, len(frame), sum(count for reason, count in (quality or {}).items() if reason != 'partial_sector_included'), str(quality) if quality else None))
        conn.commit()
        return len(frame), len(hits)
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()
        conn.close()

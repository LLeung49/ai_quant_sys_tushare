"""C10 comparison against the fixed legacy pure functions on identical inputs."""
import importlib.util
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from morning_conference.sector_rotation2 import macd_pool


@pytest.fixture
def legacy():
    path = Path(__file__).resolve().parents[1] / 'fixtures/c10/legacy_macd_pool.py'
    if not path.exists():
        pytest.fail('fixed legacy reference is unavailable; restore the audited legacy source')
    import sys
    spec = importlib.util.spec_from_file_location('c10_fixed_legacy_macd', path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize('length', [2, 20, 34, 60, 120])
@pytest.mark.parametrize('entity,threshold,zero', [('etf', 1.5, True), ('sector_l2', 0.8, False)])
def test_same_input_matches_fixed_legacy(legacy, length, entity, threshold, zero):
    n = np.arange(length)
    frame = pd.DataFrame({'trade_date': pd.date_range('2026-01-01', periods=length),
                          'close': 10 + n * .015 + np.sin(n / 4),
                          'volume': 1000 + 20 * n + 500 * (n % 7 == 0)})
    args = dict(entity_type=entity, volume_threshold=threshold, gc_lookback=7, require_zero_above=zero)
    actual = macd_pool.evaluate_macd_entity(frame, **args)
    expected = legacy.evaluate_macd_entity(frame, **args)
    assert actual.keys() == expected.keys()
    for key, value in expected.items():
        if isinstance(value, float):
            assert actual[key] == pytest.approx(value, nan_ok=True)
        else:
            assert actual[key] == value


def test_bond_etf_filter():
    assert macd_pool.is_excluded_bond_etf('511010.SH', '国债ETF')
    assert macd_pool.is_excluded_bond_etf('510000.SH', '债券ETF')
    assert not macd_pool.is_excluded_bond_etf('510300.SH', '沪深300ETF')


def test_daily_inputs_use_same_day_names_and_skip_stale(monkeypatch):
    from datetime import date
    from data_ingestion import db_config, market_universe
    target = date(2026, 12, 3)
    etfs = [dict(stock_code='510300.SH', trade_date=date(2026,12,i), close=4+i/100, volume=100, adjustment_asof=target, rebuild_source='ts_fund_ratio_v1', rebuild_validation_status='valid') for i in (2,3)]
    stale = [dict(row, stock_code='510500.SH') for row in etfs[:1]]
    sectors = [dict(sector_code='801016.SI', sector_name='种植业', trade_date=date(2026,12,i), close=100+i, volume=1000, coverage_status='partial') for i in (2,3)]
    monkeypatch.setattr(db_config, 'execute_query', lambda sql, params: sectors if 'trade_sector_daily' in sql else etfs+stale)
    monkeypatch.setattr(market_universe, '_read_universe_snapshot', lambda d: {'securities': {'510300.SH': {'asset_type':'exchange_etf','name':'沪深300ETF'}, '510500.SH': {'asset_type':'exchange_etf','name':'中证500ETF'}}})
    rows, quality = macd_pool.load_daily_metrics('2026-12-03', 2)
    assert set(rows.stock_code) == {'510300.SH', '801016.SI'}
    assert quality['stale_etf'] == 1
    assert quality['partial_sector_included'] == 1


def test_missing_same_day_universe_rejected(monkeypatch):
    from data_ingestion import market_universe
    monkeypatch.setattr(market_universe, '_read_universe_snapshot', lambda d: None)
    with pytest.raises(ValueError, match='same_day_universe_unavailable'):
        macd_pool.load_daily_metrics('2026-12-03', 2)


def test_volume_threshold_and_zero_axis_are_independent(legacy):
    n=np.arange(120)
    for phase in np.linspace(0, 2*np.pi, 50):
        frame=pd.DataFrame({'trade_date':pd.date_range('2026-01-01',periods=120), 'close':10+n*.002+np.sin(n/5+phase), 'volume':1000+900*(n%11==0)})
        hit,details=legacy.step1_filter_macd_momentum_trend(frame,gc_lookback=7,vol_ratio_threshold=0,require_zero_above=False)
        if hit:
            break
    assert hit
    bound=max(details['vol_ratio'],details['vol_ratio_gc'])
    assert not macd_pool.step1_filter_macd_momentum_trend(frame,gc_lookback=7,vol_ratio_threshold=bound+1,require_zero_above=False)[0]
    for zero in (False,True):
        assert macd_pool.step1_filter_macd_momentum_trend(frame,gc_lookback=7,vol_ratio_threshold=.8,require_zero_above=zero) == legacy.step1_filter_macd_momentum_trend(frame,gc_lookback=7,vol_ratio_threshold=.8,require_zero_above=zero)


def test_missing_high_low_uses_close_fallback(legacy):
    n=np.arange(80)
    frame=pd.DataFrame({'close':10+n*.01+np.sin(n/4),'volume':1000+n})
    expected=legacy.step2_filter_trap_avoidance(frame)
    actual=macd_pool.step2_filter_trap_avoidance(frame)
    assert actual == pytest.approx(expected, nan_ok=True)

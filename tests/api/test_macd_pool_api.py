from fastapi.testclient import TestClient
from morning_conference.sector_rotation2.api.router import app
from morning_conference.sector_rotation2.api import macd_router


def test_empty_successful_pool(monkeypatch):
    def query(sql, params):
        if 'JOIN sector_rotation_macd_entity_daily' in sql:
            return [{'run_id': 'a', 'error_summary': None}]
        return []
    monkeypatch.setattr(macd_router, 'execute_query', query)
    response = TestClient(app).get('/api/v1/sector-rotation/macd-pool', params={'as_of_date':'2026-12-03'})
    assert response.status_code == 200
    assert response.json()['groups'] == {}


def test_unknown_source_and_days_rejected():
    client = TestClient(app)
    assert client.get('/api/v1/sector-rotation/macd-pool-dates', params={'source_stage':'other'}).status_code == 422
    assert client.get('/api/v1/sector-rotation/macd-pool-trajectory', params={'as_of_date':'2026-12-03','entity_type':'etf','stock_code':'510300.SH','days':6}).status_code == 422


def test_trajectory_filters_identity_source_and_real_dates(monkeypatch):
    from datetime import date
    observed = []
    def query(sql, params):
        observed.append((sql,params))
        return [{'as_of_date':date(2026,12,3),'stock_name':'ETF','kama_efficiency':.5,'adx_14':20}, {'as_of_date':date(2026,12,1),'stock_name':'ETF','kama_efficiency':.4,'adx_14':18}]
    monkeypatch.setattr(macd_router, 'execute_query', query)
    response = TestClient(app).get('/api/v1/sector-rotation/macd-pool-trajectory', params={'as_of_date':'2026-12-03','entity_type':'etf','stock_code':'510300.SH','level':2,'source_stage':'tushare','days':3})
    assert response.status_code == 200
    assert [p['as_of_date'] for p in response.json()['trajectory']['points']] == ['2026-12-01','2026-12-03']
    assert observed[0][1] == ('2026-12-03','etf','510300.SH',2,'macd_pool_v1','tushare',3)
    assert "r.status='succeeded'" in observed[0][0]


def test_unavailable_pool_is_not_empty_success(monkeypatch):
    monkeypatch.setattr(macd_router, 'execute_query', lambda sql,params: [])
    response = TestClient(app).get('/api/v1/sector-rotation/macd-pool',params={'as_of_date':'2026-12-03'})
    assert response.status_code == 404

from fastapi.testclient import TestClient
from morning_conference.sector_rotation2.api import repository
from morning_conference.sector_rotation2.api.router import app


class FakeRepository:
    def read_opportunity_inputs(self, target, level, source):
        if target == '2026-12-02':
            return {'medium': [], 'short': [], 'medium_run_id': None, 'short_run_id': None}
        return {'medium': [{'sector_name':'种植业','score_eligible':1,'coverage_status':'complete','lifecycle_state':'trending','composite_score':.6}],
                'short': [{'sector_name':'种植业','score_eligible':1,'coverage_status':'complete','short_term_labels':'pulse_up'}],
                'medium_run_id':'m', 'short_run_id':'s'}


def test_opportunities_available_without_persisted_identity(monkeypatch):
    monkeypatch.setattr(repository, 'opportunity_factory', FakeRepository)
    response=TestClient(app).get('/api/v1/sector-rotation/research/opportunities',params={'as_of_date':'2026-12-03'})
    assert response.status_code == 200
    result=response.json()
    assert result['availability'] == 'available'
    assert result['opportunities'][0]['candidate_status'] == 'trend_reinforced'
    assert result['medium_run_id']=='m' and result['short_run_id']=='s'
    assert 'id' not in result['opportunities'][0] and 'snapshot_mode' not in result


def test_unavailable_mode_and_writes(monkeypatch):
    monkeypatch.setattr(repository, 'opportunity_factory', FakeRepository)
    client=TestClient(app)
    url='/api/v1/sector-rotation/research/opportunities'
    assert client.get(url,params={'as_of_date':'2026-12-02'}).json()['availability']=='not_available'
    assert client.get(url,params={'as_of_date':'2026-12-03','snapshot_mode':'live_shadow'}).status_code==422
    assert client.get(url,params={'as_of_date':'bad'}).status_code==422
    assert client.post(url,json={}).status_code==405
    assert client.post('/api/v1/sector-rotation/research/watchlist',json={}).status_code==404


def test_repository_uses_one_read_only_transaction(monkeypatch):
    from data_ingestion import db_config
    from morning_conference.sector_rotation2 import data_loader
    class Cursor:
        def __init__(self): self.sql=[]
        def __enter__(self): return self
        def __exit__(self,*args): pass
        def execute(self,sql,params=None):
            self.sql.append((sql,params))
            assert sql.startswith(('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ','SET TRANSACTION READ ONLY','START TRANSACTION WITH CONSISTENT SNAPSHOT','SELECT '))
        def fetchall(self): return [{'run_id':'run-1'}]
    class Connection:
        def __init__(self):
            self.cur=Cursor()
            self.closed=False
        def cursor(self,*args): return self.cur
        def close(self): self.closed=True
    connection=Connection()
    monkeypatch.setattr(data_loader, '_connection_options', lambda: {'database':'ai_quant_sys_tushare'})
    monkeypatch.setattr(db_config, 'get_connection',lambda:connection)
    output=repository.OpportunityRepository().read_opportunity_inputs('2026-12-03',2,'tushare')
    assert output['medium_run_id']==output['short_run_id']=='run-1'
    assert connection.closed
    selects=[(sql,params) for sql,params in connection.cur.sql if sql.startswith('SELECT')]
    assert len(selects)==2
    assert all('r.as_of_date=s.as_of_date' in sql and 'r.sector_level=s.sector_level' in sql and 'r.source_stage=s.source_stage' in sql and 'r.model_version=s.model_version' in sql for sql,_ in selects)
    assert selects[0][1]==('succeeded','2026-12-03',2,'v1','tushare')
    assert selects[1][1]==('succeeded','2026-12-03',2,'v2_short_term_pit_v1','tushare')


def test_missing_short_run_does_not_hide_known_medium_sector(monkeypatch):
    class MissingShort(FakeRepository):
        def read_opportunity_inputs(self, target, level, source):
            data=super().read_opportunity_inputs(target,level,source)
            data.update(short=[],short_run_id=None)
            return data
    monkeypatch.setattr(repository, 'opportunity_factory', MissingShort)
    response=TestClient(app).get('/api/v1/sector-rotation/research/opportunities',params={'as_of_date':'2026-12-03'})
    data=response.json()
    assert data['availability']=='not_available'
    assert data['counts']['not_available']==1
    assert data['opportunities'][0]['candidate_status'] is None


def test_missing_sector_filter_and_invalid_parameters(monkeypatch):
    monkeypatch.setattr(repository, 'opportunity_factory', FakeRepository)
    client=TestClient(app)
    url='/api/v1/sector-rotation/research/opportunities'
    empty=client.get(url,params={'as_of_date':'2026-12-03','sector_name':'不存在'}).json()
    assert empty['availability']=='available' and empty['opportunities']==[]
    assert client.get(url,params={'as_of_date':'2026-12-03','level':3}).status_code==422
    assert client.get(url,params={'as_of_date':'2026-12-03','source_stage':'other'}).status_code==422
    assert client.get(url,params={'as_of_date':'2026-12-03','sector_name':' '}).status_code==422


def test_duplicate_name_refuses_ambiguous_join(monkeypatch):
    class Duplicate(FakeRepository):
        def read_opportunity_inputs(self,target,level,source):
            data=super().read_opportunity_inputs(target,level,source)
            data['short']*=2
            return data
    monkeypatch.setattr(repository, 'opportunity_factory', Duplicate)
    response=TestClient(app).get('/api/v1/sector-rotation/research/opportunities',params={'as_of_date':'2026-12-03'})
    assert response.status_code == 422
    assert 'duplicate_sector' in response.text

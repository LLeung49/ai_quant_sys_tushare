from fastapi.testclient import TestClient
from morning_conference.sector_rotation2.api.router import app


def test_etf_references_is_read_only_and_rejects_invalid_level():
    client = TestClient(app)
    result = client.get('/api/v1/sector-rotation/research/etf-references', params={'level': 2})
    assert result.status_code == 200
    assert result.json()['availability'] == 'available'
    assert len(result.json()['references']) == 65
    assert client.get('/api/v1/sector-rotation/research/etf-references', params={'level': 3}).status_code == 422
    assert client.get('/api/v1/sector-rotation/research/etf-references', params={'snapshot_mode': 'live'}).status_code == 422
    assert client.post('/api/v1/sector-rotation/research/etf-references').status_code == 405

import json

from morning_conference.sector_rotation2 import etf_references as refs


def test_local_references_filter_and_isolation(tmp_path):
    path = tmp_path / 'references.json'
    rows = [
        {'sector_name': '半导体', 'etf_code': '512480.SH', 'verification_status': 'unverified', 'isolated': False},
        {'sector_name': None, 'etf_code': '561860.SH', 'verification_status': 'conflict', 'isolated': True},
    ]
    path.write_text(json.dumps({'dataset_version': 'v1', 'source_file_sha256': 'a' * 64, 'references': rows}))
    selected = refs.load_references(path, level=2, sector_name='半导体')
    assert selected['availability'] == 'available'
    assert selected['references'] == rows[:1]
    assert refs.load_references(path, level=2)['references'] == rows
    assert refs.load_references(path, level=1)['availability'] == 'not_available'
    assert refs.load_references(path, level=2, sector_name='空')['references'] == []


def test_missing_and_invalid_are_unavailable(tmp_path):
    path = tmp_path / 'references.json'
    assert refs.load_references(path, level=2)['availability'] == 'not_available'
    path.write_text('{')
    assert refs.load_references(path, level=2)['availability'] == 'not_available'


def test_source_rows_are_preserved_and_conflicts_are_isolated():
    result = refs.load_references(level=2)
    rows = result['references']
    assert len(rows) == 65
    assert len({r['source_row'] for r in rows}) == 34
    assert len({r['etf_code'] for r in rows}) == 64
    assert all(r['isolated'] for r in rows if r['etf_code'] in ('561170.SH', '561860.SH', '159837.SZ'))
    assert all(r['isolated'] for r in rows if 29 <= r['source_row'] <= 32)
    assert any(not r['isolated'] and r['verification_status'] == 'unverified' for r in rows)


def test_unverified_claims_cannot_become_verified_without_evidence(tmp_path):
    path = tmp_path / 'references.json'
    path.write_text(json.dumps({'dataset_version': 'v1', 'source_file_sha256': 'a'*64, 'references': [{'sector_name': '半导体', 'etf_code': '512480.SH', 'verification_status': 'verified', 'isolated': False}]}))
    assert refs.load_references(path, level=2)['availability'] == 'not_available'


def test_valid_empty_and_invalid_structure_are_distinct(tmp_path):
    path = tmp_path / 'references.json'
    dataset = {'dataset_version': 'v1', 'source_file_sha256': 'a' * 64, 'references': []}
    path.write_text(json.dumps(dataset))
    assert refs.load_references(path, level=2)['availability'] == 'available'
    assert refs.load_references(path, level=2)['references'] == []
    dataset['references'] = [{'sector_name': '半导体', 'isolated': False, 'verification_status': 'conflict'}]
    path.write_text(json.dumps(dataset))
    assert refs.load_references(path, level=2)['availability'] == 'not_available'

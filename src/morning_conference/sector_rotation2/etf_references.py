"""Read-only, locally curated ETF reference material."""
import json
from pathlib import Path

REFERENCE_PATH = Path(__file__).resolve().parents[3] / 'data/research/etf_sector_references.json'


def load_references(path=REFERENCE_PATH, *, level, sector_name=None):
    unavailable = {'availability': 'not_available', 'references': [], 'dataset_version': None, 'source_file_sha256': None}
    if level != 2:
        return {**unavailable, 'quality_reasons': ['only_second_level']}
    try:
        data = json.loads(path.read_text(encoding='utf-8'))
        rows = data['references']
        if not isinstance(rows, list) or not isinstance(data['dataset_version'], str) or not isinstance(data['source_file_sha256'], str):
            raise ValueError('invalid dataset')
        if any(not isinstance(row, dict) or not isinstance(row['isolated'], bool) or row['verification_status'] not in ('unverified', 'verified', 'conflict') for row in rows):
            raise ValueError('invalid reference')
        for row in rows:
            if row['verification_status'] == 'conflict' and not row['isolated']:
                raise ValueError('conflict must be isolated')
            if not row['isolated'] and not (row.get('sector_name') and row.get('etf_code')):
                raise ValueError('reference identity missing')
            if row['verification_status'] == 'verified' and not all(row.get(key) for key in ('sector_name', 'etf_code', 'tracking_index', 'source_url', 'verified_at', 'verified_by')):
                raise ValueError('verification evidence missing')
    except (OSError, ValueError, KeyError, TypeError):
        return {**unavailable, 'quality_reasons': ['reference_file_unavailable']}
    if sector_name:
        rows = [row for row in rows if not row['isolated'] and row.get('sector_name') == sector_name]
    return {'availability': 'available', 'references': rows, 'dataset_version': data['dataset_version'], 'source_file_sha256': data['source_file_sha256'], 'quality_reasons': []}

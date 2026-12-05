"""C10 schema lives in the single reviewed SQL migration."""
from pathlib import Path

SCHEMA = Path(__file__).resolve().parents[3] / 'sql' / '007_macd_pool.mysql.sql'


def schema_sql():
    """Return the reviewed migration for explicit application by an operator."""
    return SCHEMA.read_text(encoding='utf-8')

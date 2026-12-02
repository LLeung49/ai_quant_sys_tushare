import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent / "integration"))
from test_c02_mysql import _assert_market_tables_absent  # noqa: E402


class Cursor:
    def __init__(self, tables):
        self.tables = tables

    def execute(self, query, params):
        self.matches = set(params[1:]) & self.tables

    def fetchone(self):
        return (len(self.matches),)


def test_unrelated_tables_are_allowed():
    _assert_market_tables_absent(
        Cursor({"sector_rotation_run_log"}), "ai_quant_sys_tushare_test"
    )


def test_existing_market_table_is_rejected():
    with pytest.raises(RuntimeError, match="market_test_tables_already_exist"):
        _assert_market_tables_absent(
            Cursor({"trade_stock_daily_raw"}), "ai_quant_sys_tushare_test"
        )

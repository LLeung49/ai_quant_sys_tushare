"""C05 old consumer contract and dated membership behavior."""

from datetime import date, datetime

import pandas as pd
import pytest


class OldAK:
    def sw_index_second_info(self):
        return pd.DataFrame(
            [
                {"行业代码": "801016.SI", "行业名称": "种植业", "上级行业": "农林牧渔"},
                {
                    "行业代码": "801783.SI",
                    "行业名称": "医疗服务",
                    "上级行业": "医药生物",
                },
            ]
        )

    def index_component_sw(self, symbol):
        rows = {
            "801016": [
                {"证券代码": "000998", "证券名称": "隆平高科"},
                {"证券代码": "600598", "证券名称": "北大荒"},
            ],
            "801783": [
                {"证券代码": "300015", "证券名称": "爱尔眼科"},
                {"证券代码": "830946", "证券名称": "森萱医药"},
            ],
        }
        return pd.DataFrame(rows[symbol])


def test_fixed_old_akshare_mapping_preserves_four_codes():
    from morning_conference.sector_rotation.industry_meta import (
        fetch_sw_classification_from_akshare,
    )

    result = fetch_sw_classification_from_akshare(OldAK())
    assert result["000998.SZ"]["sector_2"] == "种植业"
    assert result["600598.SH"]["sector_1"] == "农林牧渔"
    assert result["300015.SZ"]["sector_2"] == "医疗服务"
    assert result["830946.BJ"]["stock_name"] == "森萱医药"


def test_old_current_readers_keep_name_based_sql(monkeypatch):
    from morning_conference.sector_rotation import industry_meta

    queries = []

    def query(sql, params=None):
        queries.append((sql, params))
        if "DISTINCT" in sql:
            return [{"name": "种植业"}]
        if "AS sector_name" in sql:
            return [
                {
                    "stock_code": "000998.SZ",
                    "stock_name": "隆平高科",
                    "sector_name": "种植业",
                }
            ]
        if "AS name" in sql:
            return [{"stock_code": "000998.SZ", "name": "种植业"}]
        return [{"stock_code": "000998.SZ"}]

    monkeypatch.setattr(industry_meta, "execute_query", query)
    assert industry_meta.list_sectors_from_db(2) == ["种植业"]
    assert industry_meta.get_sector_member_codes("种植业", 2) == ["000998.SZ"]
    assert industry_meta.get_industry_map(2) == {"000998.SZ": "种植业"}
    assert industry_meta.list_all_stocks_with_sector(2)[0]["sector_name"] == "种植业"
    assert len(queries) == 4
    assert all("trade_stock_status" in sql for sql, _ in queries)


def test_dated_query_uses_half_open_interval(monkeypatch):
    from morning_conference.sector_rotation import industry_meta

    def query(sql, params=None):
        if "trade_sw_industry" in sql:
            return [
                {
                    "industry_code": "801016.SI",
                    "source_observed_at": datetime(2026, 11, 24),
                }
            ]
        if "LIMIT 1" in sql:
            return [{"stock_code": "600598.SH"}]
        assert params == (
            "801016.SI",
            date(2023, 12, 31),
            date(2023, 12, 31),
            datetime(2026, 11, 24),
        )
        assert "out_date>%s" in sql
        return [{"stock_code": "600598.SH"}]

    monkeypatch.setattr(industry_meta, "execute_query", query)
    assert industry_meta.list_sw_members_as_of("801016.SI", date(2023, 12, 31)) == (
        "600598.SH",
    )


def test_catalog_only_industry_cannot_claim_historical_coverage(monkeypatch):
    from morning_conference.sector_rotation import industry_meta
    import pytest

    def query(sql, params=None):
        if "trade_sw_industry" in sql:
            return [
                {
                    "industry_code": "801217.SI",
                    "source_observed_at": datetime(2026, 11, 24),
                }
            ]
        return []

    monkeypatch.setattr(industry_meta, "execute_query", query)
    with pytest.raises(RuntimeError, match="history_coverage_unverified"):
        industry_meta.list_sw_members_as_of("801217.SI", date(2023, 12, 31))


@pytest.mark.parametrize("commit_fails", [False, True])
def test_sync_observer_marks_collection_before_transaction_and_preserves_outcome(
    monkeypatch, commit_fails
):
    from morning_conference.sector_rotation import industry_meta as service

    class Cursor:
        sql = ""

        def __enter__(self):
            return self

        def __exit__(self, *_):
            return False

        def execute(self, sql, _params=None):
            self.sql = sql

        def fetchall(self):
            return []

        def fetchone(self):
            return (1,)

    class Connection:
        def __init__(self):
            self.events = []

        def cursor(self):
            return Cursor()

        def commit(self):
            self.events.append("commit")
            if commit_fails:
                raise OSError("write failure")

        def rollback(self):
            self.events.append("rollback")

        def close(self):
            self.events.append("close")

    catalog = {
        "801010.SI": {
            "index_code": "801010.SI",
            "industry_name": "农林牧渔",
            "level": "L1",
            "parent_code": None,
            "is_pub": 1,
        },
        "801016.SI": {
            "index_code": "801016.SI",
            "industry_name": "种植业",
            "level": "L2",
            "parent_code": "801010.SI",
            "is_pub": 1,
        },
    }
    members = [
        {
            "stock_code": "000001.SZ",
            "stock_name": "样本",
            "l1_code": "801010.SI",
            "l2_code": "801016.SI",
            "in_date": date(2020, 1, 1),
            "out_date": None,
            "is_current": True,
        }
    ]
    monkeypatch.setattr(
        service, "_connection_options", lambda: {"database": "ai_quant_sys_tushare"}
    )

    def fetch(codes, on_industry_complete=None):
        if on_industry_complete is not None:
            on_industry_complete(codes[0])
        return catalog, members

    monkeypatch.setattr(service, "_fetch_tushare_scope", fetch)
    connection = Connection()
    monkeypatch.setattr(service, "get_connection", lambda: connection)
    progress = []

    if commit_fails:
        with pytest.raises(RuntimeError, match="industry_sync_failed"):
            service.sync_sw_industry_members(
                service.IndustrySyncCommand(
                    date(2026, 11, 19), ("801016.SI",), "tushare"
                ),
                on_industry_collected=progress.append,
            )
        assert connection.events == ["commit", "rollback", "close"]
    else:
        result = service.sync_sw_industry_members(
            service.IndustrySyncCommand(date(2026, 11, 19), ("801016.SI",), "tushare"),
            on_industry_collected=progress.append,
        )
        assert result.coverage_status == "partial"
        assert connection.events == ["commit", "close"]
    assert progress == ["801016.SI"]

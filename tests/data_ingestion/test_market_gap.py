from datetime import date

import pytest

from data_ingestion import db_config, market_gap


def test_missing_codes_use_target_day_evidence_not_older_bar(monkeypatch):
    target = date(2026, 11, 27)

    def query(sql, params=None):
        if "latest.stock_code" in sql:
            return [{"stock_code": "600519.SH"}]
        if "MAX(trade_date)" in sql:
            return [{"prior_date": date(2026, 11, 26)}]
        if " UNION " in sql:
            return [{"stock_code": "600519.SH"}]
        return []

    monkeypatch.setattr(db_config, "execute_query", query)
    monkeypatch.setattr(market_gap, "execute_query", query)
    from data_ingestion import market_suspension_store

    monkeypatch.setattr(
        market_suspension_store,
        "read_confirmed_suspension_dates",
        lambda codes, start_date, end_date: {
            "600519.SH": frozenset({date(2026, 11, 26)})
        },
    )
    _, missing = market_gap.find_missing_market_codes(target)
    assert missing == ["600519.SH"]


def test_missing_codes_propagate_suspension_store_failure(monkeypatch):
    def query(sql, params=None):
        if "latest.stock_code" in sql:
            return [{"stock_code": "600519.SH"}]
        if "MAX(trade_date)" in sql:
            return [{"prior_date": date(2026, 11, 26)}]
        if " UNION " in sql:
            return [{"stock_code": "600519.SH"}]
        return []

    monkeypatch.setattr(market_gap, "execute_query", query)
    from data_ingestion import market_suspension_store

    def fail(*args):
        raise RuntimeError("suspension_store_failed")

    monkeypatch.setattr(
        market_suspension_store, "read_confirmed_suspension_dates", fail
    )
    with pytest.raises(RuntimeError, match="suspension_store_failed"):
        market_gap.find_missing_market_codes(date(2026, 11, 27))


def test_exact_target_suspension_excludes_only_confirmed_code(monkeypatch):
    target = date(2026, 11, 27)

    def query(sql, params=None):
        if "MAX(trade_date)" in sql:
            return [{"prior_date": date(2026, 11, 26)}]
        if " UNION " in sql:
            return [{"stock_code": "600519.SH"}, {"stock_code": "000001.SZ"}]
        return []

    monkeypatch.setattr(market_gap, "execute_query", query)
    from data_ingestion import market_suspension_store

    monkeypatch.setattr(
        market_suspension_store,
        "read_confirmed_suspension_dates",
        lambda codes, start, end: {
            "600519.SH": frozenset({target}),
            "000001.SZ": frozenset(),
        },
    )
    _, missing = market_gap.find_missing_market_codes(target)
    assert missing == ["000001.SZ"]

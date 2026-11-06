"""Opt-in MySQL test; writes and removes only uniquely named test scopes."""

import os
import re
from datetime import date
from urllib.parse import parse_qs, unquote, urlsplit
from uuid import uuid4

import pytest

from quant_sys.scanner_market_data import (
    MarketHistorySourceError,
    PrepareMarketHistory,
    prepare_market_history,
)
from quant_sys.scanner_market_source import TushareMarketHistorySource
from quant_sys.storage_mysql import MySQLReleaseStore
from quant_sys.transport import TransportError

pytestmark = pytest.mark.mysql_integration


def test_mysql_scanner_source_atomic_publication():
    if os.environ.get("QUANT_SYS_RUN_MYSQL_INTEGRATION") != "1":
        pytest.skip("opt-in MySQL test")
    pymysql = pytest.importorskip("pymysql")
    parsed = urlsplit(os.environ["DATABASE_URL"])
    schema = unquote(parsed.path.lstrip("/"))
    if not re.fullmatch(r"ai_quant_sys_tushare(?:_[a-z0-9_]+)?", schema):
        pytest.fail("unsafe test schema")
    options = {
        "user": unquote(parsed.username or ""),
        "password": unquote(parsed.password or ""),
        "database": schema,
        "cursorclass": pymysql.cursors.DictCursor,
        "autocommit": False,
        "connect_timeout": 10,
    }
    socket = parse_qs(parsed.query).get("unix_socket", [None])[0]
    if socket:
        options["unix_socket"] = socket
    else:
        options["host"] = parsed.hostname
        options["port"] = parsed.port or 3306
    connection = pymysql.connect(**options)
    store = MySQLReleaseStore(connection, schema=schema)
    target = date(2025, 10, 30)
    prefix = f"mysql_scanner_test_{uuid4().hex}"

    class FakeTransport:
        fail_second = False
        missing_second = False

        def request(self, api, params, fields):
            code = params["ts_code"]
            if api == "etf_basic":
                return {"fields": list(fields), "items": [[code, "SH", "20120528", "L"]]}
            if self.fail_second and code == "600001.SH":
                raise TransportError("provider_rejected")
            if self.missing_second and code == "600001.SH":
                return {"fields": list(fields), "items": []}
            day = params["end_date"]
            items = (
                [[code, day, 10, 11, 9, 10.5 if self.fail_second else 10, 100, 100]]
                if api in ("daily", "fund_daily")
                else [[code, day, 1]]
            )
            return {"fields": list(fields), "items": items}

    class IsolatedSource(TushareMarketHistorySource):
        def _scope(self, asset_type, code):
            return f"{prefix}:{code}"

        def _gap_asset(self, asset_type):
            return prefix[-16:]

        def _universe_asset(self, asset_type):
            return prefix[-16:]

    codes = ("600000.SH", "600001.SH")
    scopes = tuple(f"{prefix}:{code}" for code in codes)
    history_scope = f"{scopes[0]}:asof:2025-10-29"
    etf_scope = f"{prefix}:510300.SH"
    try:
        transport = FakeTransport()
        source = IsolatedSource(
            transport,
            store,
            trading_days=(target,),
            expected_days={code: (target,) for code in codes},
        )
        source.save_universe("a_share", codes, target)
        assert source.selected_codes("a_share", target) == codes
        with pytest.raises(MarketHistorySourceError, match="universe_unavailable"):
            source.selected_codes("a_share", date(2025, 10, 29))
        etf_result = prepare_market_history(
            PrepareMarketHistory("exchange_etf", target_date=target, security_codes=("510300.SH",)),
            source,
        )
        assert etf_result.prepared_codes == ("510300.SH",)
        assert source.load_window("exchange_etf", "510300.SH", target, 1)
        result = prepare_market_history(
            PrepareMarketHistory("a_share", target_date=target, security_codes=codes), source
        )
        assert result.status == "success"
        for code in codes:
            assert source.load_window("a_share", code, target, 1)[0].trade_date == target
        previous = tuple(store.current(scope) for scope in scopes)
        historical = prepare_market_history(
            PrepareMarketHistory(
                "a_share", "bounded_history", date(2025, 10, 29), (codes[0],), date(2025, 10, 29)
            ),
            IsolatedSource(transport, store, trading_days=(date(2025, 10, 29), target)),
        )
        assert historical.prepared_codes == (codes[0],)
        assert tuple(store.current(scope) for scope in scopes) == previous
        assert source.load_window("a_share", codes[0], date(2025, 10, 29), 1)
        transport.fail_second = True
        failed = prepare_market_history(
            PrepareMarketHistory("a_share", target_date=target, security_codes=codes), source
        )
        assert failed.status == "failed"
        assert tuple(store.current(scope) for scope in scopes) == previous
        transport.fail_second = False
        transport.missing_second = True
        partial = prepare_market_history(
            PrepareMarketHistory("a_share", target_date=target, security_codes=codes), source
        )
        assert partial.missing_target_codes == ("600001.SH",)
        restarted = IsolatedSource(transport, store, trading_days=(target,))
        assert restarted.missing_codes("a_share", target) == ("600001.SH",)
        transport.missing_second = False
        retry = prepare_market_history(
            PrepareMarketHistory("a_share", "retry_missing", target), restarted
        )
        assert retry.prepared_codes == ("600001.SH",)
        assert restarted.missing_codes("a_share", target) == ()
    finally:
        with connection.cursor() as cursor:
            cursor.execute("DELETE FROM qs_scanner_gaps WHERE asset_type=%s", (prefix[-16:],))
            cursor.execute("DELETE FROM qs_scanner_universe WHERE asset_type=%s", (prefix[-16:],))
            for scope in (*scopes, history_scope, etf_scope):
                cursor.execute("DELETE FROM qs_events WHERE scope=%s", (scope,))
                cursor.execute("DELETE FROM qs_current WHERE scope=%s", (scope,))
                cursor.execute("SELECT batch_id FROM qs_batches WHERE scope=%s", (scope,))
                for row in cursor.fetchall():
                    batch = row["batch_id"]
                    for table in ("qs_bars", "qs_exclusions", "qs_checkpoints", "qs_releases"):
                        cursor.execute(f"DELETE FROM {table} WHERE batch_id=%s", (batch,))
                    cursor.execute("DELETE FROM qs_batches WHERE batch_id=%s", (batch,))
            connection.commit()
        connection.close()

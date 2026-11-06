"""Explicitly bounded manual market preparation entry point."""

import os
import re
import time
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from quant_sys.reference import normalize_calendar, normalize_securities
from quant_sys.scanner_cli import open_scanner_store
from quant_sys.scanner_market_data import (
    MarketHistorySourceError,
    PrepareMarketHistory,
    prepare_market_history,
)
from quant_sys.scanner_market_source import TushareMarketHistorySource
from quant_sys.storage import StorageError
from quant_sys.transport import TransportError, TushareTransport


class _SegmentedTransport:
    """Renew short-lived transport sessions within an overall bounded run."""

    def __init__(
        self, token, endpoint, *, factory=None, segment_requests=200, clock=time.monotonic
    ):
        self.token, self.endpoint = token, endpoint
        self.factory = factory or TushareTransport
        self.segment_requests = segment_requests
        self.clock = clock
        self.started = clock()
        self.segment_started = self.started
        self.total = 0
        self.segment_count = 0
        self.client = None

    def __enter__(self):
        return self

    def __exit__(self, *args):
        if self.client is not None:
            self.client.__exit__(*args)

    def request(self, api, params, fields):
        now = self.clock()
        if self.total >= 20000 or now - self.started >= 7200:
            raise TransportError("request_budget_exhausted")
        if (
            self.client is None
            or self.segment_count >= self.segment_requests
            or now - self.segment_started >= 240
        ):
            if self.client is not None:
                self.client.__exit__(None, None, None)
            self.client = self.factory(
                self.token,
                self.endpoint,
                max_requests=min(1000, 20000 - self.total),
                total_timeout=min(300, 7200 - (now - self.started)),
            ).__enter__()
            self.segment_started = now
            self.segment_count = 0
        self.segment_count += 1
        before = getattr(self.client, "request_count", None)
        try:
            return self.client.request(api, params, fields)
        finally:
            after = getattr(self.client, "request_count", None)
            self.total += (
                after - before if isinstance(before, int) and isinstance(after, int) else 1
            )


def refresh_universe(args):
    """Refresh a current security snapshot without claiming historical completeness."""
    try:
        token = os.environ.get("TUSHARE_TOKEN", "")
        endpoint = os.environ.get("TUSHARE_API_URL", "https://t.xiaodefa.top/")
        observed = datetime.now(timezone.utc)
        observed_on = observed.astimezone(ZoneInfo("Asia/Shanghai")).date()
        with open_scanner_store(args.sqlite) as store:
            with TushareTransport(token, endpoint) as transport:
                if args.asset_type == "exchange_etf":
                    response = transport.request(
                        "etf_basic",
                        {"list_status": "L"},
                        ("ts_code", "extname", "list_date", "list_status", "exchange"),
                    )
                    if not isinstance(response, dict):
                        raise ValueError("reference_schema_mismatch")
                    fields, items = response.get("fields"), response.get("items")
                    required = {"ts_code", "extname", "list_date", "list_status", "exchange"}
                    if (
                        not isinstance(fields, list)
                        or set(fields) != required
                        or len(fields) != len(required)
                        or not isinstance(items, list)
                        or not items
                        or len(items) >= 5000
                    ):
                        raise ValueError("reference_schema_mismatch")
                    records = []
                    for row in items:
                        if not isinstance(row, list) or len(row) != len(fields):
                            raise ValueError("reference_schema_mismatch")
                        record = dict(zip(fields, row, strict=True))
                        if record["list_status"] != "L" or record["exchange"] not in {"SH", "SZ"}:
                            raise ValueError("invalid_etf_status")
                        if not isinstance(record["ts_code"], str) or not record["ts_code"].endswith(
                            "." + record["exchange"]
                        ):
                            raise ValueError("invalid_etf_exchange")
                        records.append(
                            [record["ts_code"], record["extname"], record["list_date"], None]
                        )
                    data = {
                        "fields": ["ts_code", "name", "list_date", "delist_date"],
                        "items": records,
                    }
                    securities = normalize_securities(data, kind="fund", observed_at=observed)
                    source = TushareMarketHistorySource(transport, store, trading_days=())
                    source.save_universe(
                        args.asset_type, tuple(s.code for s in securities), observed_on
                    )
                    print(f"ETF 名单已保存 {len(securities)} 只；历史范围及完整性尚未核验")
                    return 0
                fields = ("ts_code", "name", "list_date", "delist_date", "market", "curr_type")
                selected = []
                for exchange, suffix in (("SSE", ".SH"), ("SZSE", ".SZ"), ("BSE", ".BJ")):
                    response = transport.request(
                        "stock_basic", {"list_status": "L", "exchange": exchange}, fields
                    )
                    if not isinstance(response, dict):
                        raise ValueError("reference_schema_mismatch")
                    names, items = response.get("fields"), response.get("items")
                    if (
                        not isinstance(names, list)
                        or len(names) != len(fields)
                        or set(names) != set(fields)
                        or not isinstance(items, list)
                        or len(items) >= 6000
                    ):
                        raise ValueError("reference_schema_mismatch")
                    for row in items:
                        if not isinstance(row, list) or len(row) != len(names):
                            raise ValueError("reference_schema_mismatch")
                        record = dict(zip(names, row, strict=True))
                        if not isinstance(record["ts_code"], str) or not record["ts_code"].endswith(
                            suffix
                        ):
                            raise ValueError("invalid_stock_exchange")
                        market, currency = record["market"], record["curr_type"]
                        if market not in {"主板", "中小板", "创业板", "科创板", "北交所", "CDR"}:
                            raise ValueError("unknown_stock_market")
                        if currency not in {"CNY", "HKD", "USD"}:
                            raise ValueError("unknown_stock_currency")
                        if market != "CDR" and currency == "CNY":
                            selected.append([record[field] for field in fields])
                securities = normalize_securities(
                    {"fields": list(fields), "items": selected}, kind="stock", observed_at=observed
                )
                if not securities:
                    raise MarketHistorySourceError("universe_unavailable", global_failure=True)
                source = TushareMarketHistorySource(transport, store, trading_days=())
                source.save_universe("a_share", tuple(s.code for s in securities), observed_on)
    except (ValueError, TransportError, StorageError, ImportError, MarketHistorySourceError):
        print("证券名单更新失败：配置、数据库或数据源不可用；未输出敏感信息")
        return 1
    print(f"股票名单已保存 {len(securities)} 只；历史范围及完整性尚未核验")
    return 0


def prepare_bounded(args):
    try:
        target = (
            date.fromisoformat(args.date)
            if args.date
            else datetime.now(ZoneInfo("Asia/Shanghai")).date()
        )
        start = date.fromisoformat(args.start) if args.start else target - timedelta(days=10)
        if start > target or (target - start).days > 365:
            raise ValueError("invalid_request")
        if (args.start and not args.code) or (args.retry_missing and args.code):
            raise ValueError("invalid_request")
        if args.code and (
            len(args.code) > 10
            or any(not re.fullmatch(r"\d{6}\.(SH|SZ|BJ)", code) for code in args.code)
        ):
            raise ValueError("invalid_request")
        token = os.environ.get("TUSHARE_TOKEN", "")
        endpoint = os.environ.get("TUSHARE_API_URL", "https://t.xiaodefa.top/")
        with open_scanner_store(args.sqlite) as store:
            with _SegmentedTransport(token, endpoint) as transport:
                calendar = transport.request(
                    "trade_cal",
                    {
                        "exchange": "SSE",
                        "start_date": start.strftime("%Y%m%d"),
                        "end_date": target.strftime("%Y%m%d"),
                    },
                    ("exchange", "cal_date", "is_open", "pretrade_date"),
                )
                sessions = normalize_calendar(calendar)
                if not any(session.trade_date == target for session in sessions):
                    raise MarketHistorySourceError("schema_mismatch", global_failure=True)
                days = tuple(s.trade_date for s in sessions if s.is_open)
                source = TushareMarketHistorySource(transport, store, trading_days=days)
                requested_codes = (
                    tuple(args.code)
                    if args.code
                    else source.missing_codes(args.asset_type, target)
                    if args.retry_missing
                    else source.selected_codes_for_date(args.asset_type, target)
                )
                names = {}
                interface = "stock_basic" if args.asset_type == "a_share" else "fund_basic"
                for code in dict.fromkeys(requested_codes):
                    try:
                        data = transport.request(interface, {"ts_code": code}, ("ts_code", "name"))
                        fields, rows = data.get("fields"), data.get("items")
                        if (
                            isinstance(fields, list)
                            and len(fields) == 2
                            and set(fields) == {"ts_code", "name"}
                            and isinstance(rows, list)
                            and len(rows) == 1
                            and isinstance(rows[0], list)
                            and len(rows[0]) == 2
                        ):
                            record = dict(zip(fields, rows[0], strict=True))
                            if (
                                record["ts_code"] == code
                                and isinstance(record["name"], str)
                                and record["name"].strip()
                            ):
                                names[code] = record["name"].strip()
                    except TransportError:
                        # Name availability is independently visible at scan time.
                        pass
                source.security_names = names
                operation = (
                    "retry_missing"
                    if args.retry_missing
                    else ("bounded_history" if args.start else "daily_update")
                )
                request = PrepareMarketHistory(
                    args.asset_type,
                    operation,
                    target,
                    tuple(args.code) if args.code else None,
                    start if args.start else None,
                )
                result = prepare_market_history(request, source)
    except (ValueError, TransportError, StorageError, ImportError, MarketHistorySourceError):
        print("行情准备失败：配置、数据库或数据源不可用；未输出敏感信息")
        return 1
    print(
        f"目标日 {result.target_date}: {result.status}；成功 {len(result.prepared_codes)}，"
        f"待补 {len(result.missing_target_codes)}，错误 {len(result.errors)}"
    )
    for code in result.missing_target_codes:
        print(f"待补 {code}")
    for code, evidence in result.confirmed_suspensions:
        print(f"已证实全天停牌 {code}：{evidence}")
    for issue in result.errors:
        print(f"问题 {issue.security_code or '全局'}: {issue.code}")
    if not result.coverage_complete:
        print("证券状态及历史覆盖尚未核实，不能视为完整市场数据")
    return 0 if result.status in ("success", "nothing_to_retry") else 2

"""Local scanner entry points. No provider calls or implicit secret printing."""

import argparse
import os
import re
from contextlib import contextmanager
from datetime import date
from urllib.parse import parse_qs, unquote, urlsplit

from quant_sys.scanner_market_source import TushareMarketHistorySource
from quant_sys.scanner_windows import ScanSecurity
from quant_sys.storage import SQLiteReleaseStore, StorageError


@contextmanager
def open_scanner_store(sqlite_path=None):
    if sqlite_path:
        store = SQLiteReleaseStore(sqlite_path)
    else:
        from pymysql import connect
        from pymysql.cursors import DictCursor

        try:
            url = urlsplit(os.environ.get("DATABASE_URL", ""))
            schema = url.path.removeprefix("/")
            if (
                url.scheme not in ("mysql", "mysql+pymysql")
                or not url.hostname
                or not re.fullmatch(r"ai_quant_sys_tushare(?:_[a-z0-9_]+)?", schema)
            ):
                raise ValueError
            socket = parse_qs(url.query).get("unix_socket", [None])[0]
            connection_options = {
                "user": unquote(url.username or ""),
                "password": unquote(url.password or ""),
                "database": schema,
                "cursorclass": DictCursor,
                "autocommit": False,
                "connect_timeout": 10,
            }
            if socket:
                connection_options["unix_socket"] = socket
            else:
                connection_options.update(host=url.hostname, port=url.port or 3306)
            connection = connect(**connection_options)
            from quant_sys.storage_mysql import MySQLReleaseStore

            try:
                store = MySQLReleaseStore(connection, schema=schema)
            except Exception:
                connection.close()
                raise
        except Exception:
            raise StorageError("database_connection_failed") from None
    try:
        yield store
    finally:
        store.close()


def main(scanner, argv=None):
    parser = argparse.ArgumentParser(description="扫描已准备好的本地前复权行情")
    parser.add_argument("--date", type=date.fromisoformat, help="省略时使用本地最新行情日期")
    parser.add_argument("--stock", action="append", default=[])
    parser.add_argument("--etf", action="append", default=[])
    parser.add_argument(
        "--name",
        action="append",
        default=[],
        metavar="CODE=NAME",
        help="覆盖本地证券名称，用于 ST 过滤；缺少可用名称时必须提供",
    )
    parser.add_argument("--sqlite", help="离线测试数据库路径；省略时使用 DATABASE_URL")
    parser.add_argument("--output-dir", default="outputs")
    args = parser.parse_args(argv)
    if set(args.stock) & set(args.etf):
        parser.error("同一证券不能同时归类为股票和 ETF")
    if any(not re.fullmatch(r"\d{6}\.(SH|SZ|BJ)", code) for code in args.stock + args.etf):
        parser.error("证券代码必须包含交易所后缀，例如 600000.SH")
    names = {}
    for item in args.name:
        code, separator, name = item.partition("=")
        if not separator or not code or not name.strip() or code in names:
            parser.error("--name 格式必须为 CODE=NAME，且不能重复")
        names[code] = name.strip()
    try:
        with open_scanner_store(args.sqlite) as store:
            source = TushareMarketHistorySource(None, store, trading_days=())
            input_scope = "explicit_subset" if args.stock or args.etf else "local_universe"
            if input_scope == "local_universe":
                args.stock = list(source.prepared_codes("a_share"))
                args.etf = list(source.prepared_codes("exchange_etf"))
            if not args.stock and not args.etf:
                print("没有可扫描的本地证券，请先准备有限行情")
                return 1
            if args.date is None:
                row = store.db.execute(
                    "SELECT MAX(trade_date) AS latest FROM qs_bars "
                    "WHERE mode=? AND batch_id IN (SELECT batch_id FROM qs_releases "
                    "WHERE release_id IN (SELECT release_id FROM qs_current WHERE scope LIKE ?))",
                    ("qfq", "scanner:%"),
                ).fetchone()
                if not row or not row["latest"]:
                    print("没有可扫描的本地行情日期")
                    return 1
                args.date = date.fromisoformat(str(row["latest"]))
            assets = [(code, "a_share") for code in args.stock] + [
                (code, "exchange_etf") for code in args.etf
            ]
            securities = {
                code: ScanSecurity(
                    code,
                    names.get(code) or source.security_name(asset, code, args.date) or "",
                    asset,
                )
                for code, asset in assets
            }
            if scanner == "pattern":
                from quant_sys.pattern_radar import PatternRadarRequest, scan_pattern_radar

                result = scan_pattern_radar(
                    PatternRadarRequest(args.date, tuple(securities)),
                    source=source,
                    securities=securities,
                    output_dir=args.output_dir,
                    input_scope=input_scope,
                )
            elif scanner == "macd":
                from quant_sys.macd_market_scanner import MacdScannerRequest, scan_macd_momentum

                result = scan_macd_momentum(
                    MacdScannerRequest(args.date, tuple(securities)),
                    source=source,
                    securities=securities,
                    output_dir=args.output_dir,
                    input_scope=input_scope,
                )
            else:
                raise ValueError("invalid_scanner")
    except (StorageError, ImportError):
        print("扫描失败：数据库不可用或缺少依赖")
        return 1
    print(
        f"目标日 {result.target_date}，范围 {result.input_scope}：扫描 {result.scanned_count}，候选 {len(result.candidates)}，跳过 {len(result.skipped)}"
    )
    for item in getattr(result, "detections", ()):
        print(
            f"信号 {item.security_code} {item.name} 背离={item.has_divergence} "
            f"共振={item.combined} 形态={','.join(p[0] for p in item.bullish_patterns)}"
        )
    for item in result.candidates:
        level = getattr(item, "signal_level", getattr(item, "tradable_label", ""))
        print(f"{item.security_code} {item.name} {item.asset_type} {level}")
    for item in result.skipped:
        print(f"跳过 {item.security_code}: {item.reason}")
    for path in result.csv_paths:
        print(f"结果文件 {path}")
    return 0 if result.scanned_count else 1

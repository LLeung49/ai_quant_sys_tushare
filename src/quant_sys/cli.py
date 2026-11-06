"""Configuration presence/validity only: never echo user input."""

import argparse
import json
import math
import os
from urllib.parse import urlsplit


def main(argv=None):
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="command", required=True)
    check = sub.add_parser("config-check")
    check.add_argument("--require-live", action="store_true")
    sub.add_parser("data-demo")
    universe = sub.add_parser("refresh-universe", help="更新本地证券名单")
    universe.add_argument("--asset-type", choices=("a_share", "exchange_etf"), default="a_share")
    universe.add_argument("--sqlite", help="离线 SQLite 路径；省略时使用独立项目 MySQL")
    prepare = sub.add_parser("prepare-market", help="有限证券历史行情准备")
    prepare.add_argument("--date", help="目标交易日，省略使用上海当天")
    prepare.add_argument("--start", help="有限历史开始日期，必须配合 --code")
    prepare.add_argument("--asset-type", choices=("a_share", "exchange_etf"), required=True)
    prepare.add_argument("--code", action="append", help="有限证券代码，可重复指定")
    prepare.add_argument("--retry-missing", action="store_true", help="只补目标日缺口")
    prepare.add_argument("--sqlite", help="离线 SQLite 路径；省略时使用独立项目 MySQL")
    args = parser.parse_args(argv)
    if args.command == "refresh-universe":
        from quant_sys.market_prepare_cli import refresh_universe

        return refresh_universe(args)
    if args.command == "prepare-market":
        from quant_sys.market_prepare_cli import prepare_bounded

        return prepare_bounded(args)
    if args.command == "data-demo":
        from quant_sys.demo import run_demo

        print(run_demo())
        return 0
    statuses = {
        key: "configured" if os.environ.get(key, "").strip() else "missing"
        for key in ("TUSHARE_TOKEN", "DATABASE_URL")
    }
    try:
        url = urlsplit(os.environ.get("TUSHARE_API_URL", "https://t.xiaodefa.top/"))
        valid_url = (
            url.scheme == "https"
            and bool(url.hostname)
            and not url.username
            and not url.password
            and not url.query
            and not url.fragment
        )
    except ValueError:
        valid_url = False
    statuses["TUSHARE_API_URL"] = "valid" if valid_url else "invalid"
    for key, default, integer in (
        ("TUSHARE_TIMEOUT", "30", False),
        ("TUSHARE_MAX_RETRIES", "3", True),
    ):
        try:
            value = (
                int(os.environ.get(key, default))
                if integer
                else float(os.environ.get(key, default))
            )
            valid = math.isfinite(value) and (0 <= value <= 10 if integer else value > 0)
        except (ValueError, OverflowError):
            valid = False
        statuses[key] = "valid" if valid else "invalid"
    print(json.dumps(statuses, sort_keys=True))
    return int(
        "invalid" in statuses.values() or (args.require_live and "missing" in statuses.values())
    )


if __name__ == "__main__":
    raise SystemExit(main())

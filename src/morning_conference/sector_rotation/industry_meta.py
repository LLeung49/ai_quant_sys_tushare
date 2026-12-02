# -*- coding: utf-8 -*-
"""申万行业分类同步与查询，运行时数据源为 AKShare。"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from datetime import date, datetime, timezone
from typing import Any, Dict, List, Literal

from data_ingestion.db_config import (
    _connection_options,
    execute_many,
    execute_query,
    get_connection,
)
from data_ingestion.sw_industry_source import _AKShareLegacyCompat, _fetch_tushare_scope

_CATALOG_COLUMNS = ("行业代码", "行业名称", "上级行业")
_MEMBER_COLUMNS = ("证券代码", "证券名称")


def _require_columns(frame: Any, required: tuple[str, ...], source: str) -> None:
    missing = [name for name in required if name not in frame.columns]
    if missing:
        raise ValueError(f"{source} 缺少字段: {', '.join(missing)}")


def _canonical_stock_code(value: object) -> str:
    raw = str(value).strip().upper()
    if "." in raw:
        symbol, suffix = raw.split(".", 1)
        if suffix in {"SH", "SZ", "BJ"} and len(symbol) == 6 and symbol.isdigit():
            return f"{symbol}.{suffix}"
        raw = symbol
    symbol = raw.zfill(6)
    if len(symbol) != 6 or not symbol.isdigit():
        raise ValueError(f"无法识别证券代码: {value!r}")
    if symbol.startswith(("4", "8", "9")):
        suffix = "BJ"
    elif symbol.startswith(("5", "6", "7")):
        suffix = "SH"
    else:
        suffix = "SZ"
    return f"{symbol}.{suffix}"


def fetch_sw_classification_from_akshare(
    ak_module: Any | None = None,
) -> Dict[str, Dict[str, str]]:
    """先完整拉取申万二级行业和成分，再返回统一代码映射。"""
    if ak_module is None:
        import akshare as ak_module
    catalog = ak_module.sw_index_second_info()
    _require_columns(catalog, _CATALOG_COLUMNS, "sw_index_second_info")
    if catalog.empty:
        raise RuntimeError("AKShare 返回空的申万二级行业目录")

    classification: Dict[str, Dict[str, str]] = {}
    for item in catalog.loc[:, list(_CATALOG_COLUMNS)].to_dict("records"):
        industry_code = str(item["行业代码"]).strip().split(".", 1)[0]
        sector_2 = str(item["行业名称"]).strip()
        sector_1 = str(item["上级行业"]).strip()
        if not industry_code or not sector_1 or not sector_2:
            raise ValueError(f"申万行业目录存在空值: {item!r}")
        members = ak_module.index_component_sw(symbol=industry_code)
        _require_columns(
            members, _MEMBER_COLUMNS, f"index_component_sw({industry_code})"
        )
        for member in members.loc[:, list(_MEMBER_COLUMNS)].to_dict("records"):
            stock_code = _canonical_stock_code(member["证券代码"])
            current = {
                "stock_name": str(member["证券名称"]).strip() or stock_code,
                "sector_1": sector_1,
                "sector_2": sector_2,
            }
            prior = classification.get(stock_code)
            if prior is not None and prior != current:
                raise ValueError(
                    f"证券 {stock_code} 同时属于冲突的申万二级行业: "
                    f"{prior['sector_2']} / {sector_2}"
                )
            classification[stock_code] = current
    if not classification:
        raise RuntimeError("AKShare 申万二级行业成分为空")
    return classification


def upsert_stock_status(classification: Dict[str, Dict[str, str]]) -> int:
    """成功构建完整分类后，一次性 UPSERT 到现有状态表。"""
    if not classification:
        return 0
    rows = [
        (code, info.get("stock_name"), info.get("sector_1"), info.get("sector_2"))
        for code, info in sorted(classification.items())
    ]
    return execute_many(
        """
        INSERT INTO trade_stock_status (stock_code, stock_name, sector_1, sector_2)
        VALUES (%s, %s, %s, %s)
        ON DUPLICATE KEY UPDATE
            stock_name = VALUES(stock_name),
            sector_1 = COALESCE(VALUES(sector_1), sector_1),
            sector_2 = COALESCE(VALUES(sector_2), sector_2)
    """,
        rows,
    )


def sync_sw_classification(ak_module: Any | None = None) -> int:
    print("同步 AKShare 申万分类到 trade_stock_status")
    classification = fetch_sw_classification_from_akshare(ak_module)
    affected = upsert_stock_status(classification)
    print(f"[OK] 分类证券={len(classification)}，数据库影响行={affected}")
    return len(classification)


def list_sectors_from_db(level: int = 2) -> List[str]:
    field = "sector_1" if level == 1 else "sector_2"
    rows = execute_query(
        f"SELECT DISTINCT {field} AS name FROM trade_stock_status "
        f"WHERE {field} IS NOT NULL ORDER BY {field}"
    )
    return [row["name"] for row in rows]


def get_sector_member_codes(sector_name: str, level: int = 2) -> List[str]:
    field = "sector_1" if level == 1 else "sector_2"
    rows = execute_query(
        f"SELECT stock_code FROM trade_stock_status WHERE {field} = %s ORDER BY stock_code",
        (sector_name,),
    )
    return [row["stock_code"] for row in rows]


def get_industry_map(level: int = 2) -> Dict[str, str]:
    field = "sector_1" if level == 1 else "sector_2"
    rows = execute_query(
        f"SELECT stock_code, {field} AS name FROM trade_stock_status WHERE {field} IS NOT NULL"
    )
    return {row["stock_code"]: row["name"] for row in rows}


def list_all_stocks_with_sector(level: int = 2) -> List[Dict]:
    field = "sector_1" if level == 1 else "sector_2"
    return execute_query(
        f"SELECT stock_code, stock_name, {field} AS sector_name "
        f"FROM trade_stock_status WHERE {field} IS NOT NULL ORDER BY stock_code"
    )


@dataclass(frozen=True)
class IndustrySyncCommand:
    as_of_date: date
    industry_codes: tuple[str, ...]
    source_stage: Literal["akshare_baseline", "tushare"]


@dataclass(frozen=True)
class IndustrySyncResult:
    coverage_status: str
    industries: tuple[str, ...]
    current_members: tuple[str, ...]
    members_as_of: tuple[str, ...]
    coverage_counts: dict[str, int]
    source_provenance: str


def _validate_command(command: IndustrySyncCommand) -> None:
    if not isinstance(command.as_of_date, date) or not command.industry_codes:
        raise ValueError("industry_command_invalid")
    if len(command.industry_codes) != len(set(command.industry_codes)):
        raise ValueError("industry_scope_duplicate")
    if command.source_stage not in {"akshare_baseline", "tushare"}:
        raise ValueError("industry_source_stage_invalid")


def sync_sw_industry_members(
    command: IndustrySyncCommand, *, on_industry_collected=None
) -> IndustrySyncResult:
    """Write a finite, validated industry scope into the correct isolated database."""

    _validate_command(command)
    schema = _connection_options()["database"]
    if command.source_stage == "akshare_baseline":
        if schema != "ai_quant_sys_tushare_akshare_baseline":
            raise ValueError("akshare_baseline_schema_required")
        import akshare

        adapter = _AKShareLegacyCompat(akshare, command.industry_codes)
        classification = fetch_sw_classification_from_akshare(adapter)
        upsert_stock_status(classification)
        counts = {
            code: sum(
                1
                for info in classification.values()
                if info["sector_2"] == adapter.catalog_by_code[code]
            )
            for code in command.industry_codes
        }
        return IndustrySyncResult(
            "complete",
            command.industry_codes,
            tuple(sorted(classification)),
            (),
            counts,
            "AKShare current observation; historical membership unavailable",
        )

    if schema != "ai_quant_sys_tushare":
        raise ValueError("tushare_business_schema_required")
    catalog, members = _fetch_tushare_scope(
        command.industry_codes, on_industry_complete=on_industry_collected
    )
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    current = [member for member in members if member["is_current"]]
    current_codes = {member["stock_code"] for member in current}
    l2_names = {catalog[code]["industry_name"] for code in command.industry_codes}
    conn = get_connection()
    try:
        with conn.cursor() as cursor:
            for row in catalog.values():
                cursor.execute(
                    "INSERT INTO trade_sw_industry "
                    "(classification_version,industry_code,industry_name,industry_level,parent_code,is_published,source_observed_at) "
                    "VALUES ('SW2021',%s,%s,%s,%s,%s,%s) "
                    "ON DUPLICATE KEY UPDATE industry_name=VALUES(industry_name),industry_level=VALUES(industry_level),"
                    "parent_code=VALUES(parent_code),is_published=VALUES(is_published),source_observed_at=VALUES(source_observed_at)",
                    (
                        row["index_code"],
                        row["industry_name"],
                        int(row["level"][-1]),
                        None if row["level"] == "L1" else row["parent_code"],
                        None if row["is_pub"] in (None, "") else int(row["is_pub"]),
                        now,
                    ),
                )
            for member in members:
                cursor.execute(
                    "INSERT INTO trade_sw_member_history "
                    "(classification_version,stock_code,l1_code,l2_code,in_date,out_date,source_observed_at) "
                    "VALUES ('SW2021',%s,%s,%s,%s,%s,%s) "
                    "ON DUPLICATE KEY UPDATE out_date=VALUES(out_date),"
                    "source_observed_at=VALUES(source_observed_at)",
                    (
                        member["stock_code"],
                        member["l1_code"],
                        member["l2_code"],
                        member["in_date"],
                        member["out_date"],
                        now,
                    ),
                )
            if l2_names:
                placeholders = ",".join(["%s"] * len(l2_names))
                cursor.execute(
                    f"SELECT stock_code FROM trade_stock_status WHERE sector_2 IN ({placeholders}) FOR UPDATE",
                    tuple(sorted(l2_names)),
                )
                stale = [
                    row[0] for row in cursor.fetchall() if row[0] not in current_codes
                ]
                for stock_code in stale:
                    cursor.execute(
                        "UPDATE trade_stock_status SET sector_1=NULL,sector_2=NULL WHERE stock_code=%s",
                        (stock_code,),
                    )
            for member in current:
                l1 = catalog[member["l1_code"]]["industry_name"]
                l2 = catalog[member["l2_code"]]["industry_name"]
                cursor.execute(
                    "INSERT INTO trade_stock_status(stock_code,stock_name,sector_1,sector_2) "
                    "VALUES (%s,%s,%s,%s) ON DUPLICATE KEY UPDATE "
                    "stock_name=VALUES(stock_name),sector_1=VALUES(sector_1),sector_2=VALUES(sector_2)",
                    (member["stock_code"], member["stock_name"], l1, l2),
                )
            for code in command.industry_codes:
                cursor.execute(
                    "SELECT COUNT(*) FROM trade_sw_member_history WHERE classification_version='SW2021' AND l2_code=%s",
                    (code,),
                )
                if cursor.fetchone()[0] < sum(m["l2_code"] == code for m in members):
                    raise RuntimeError("industry_readback_mismatch")
        conn.commit()
    except Exception:
        conn.rollback()
        raise RuntimeError("industry_sync_failed") from None
    finally:
        conn.close()
    counts = {
        code: sum(m["l2_code"] == code and m["is_current"] for m in members)
        for code in command.industry_codes
    }
    as_of = (
        tuple(
            sorted(
                {
                    member["stock_code"]
                    for member in members
                    if member["in_date"] <= command.as_of_date
                    and (
                        member["out_date"] is None
                        or command.as_of_date < member["out_date"]
                    )
                }
            )
        )
        if command.as_of_date <= now.date()
        else ()
    )
    return IndustrySyncResult(
        "partial",
        tuple(sorted(catalog)),
        tuple(sorted(current_codes)),
        as_of,
        counts,
        "TuShare index_classify/index_member_all SW2021; historical coverage unverified",
    )


def list_sw_members_as_of(industry_code: str, as_of_date: date) -> tuple[str, ...]:
    """Read dated membership only from a previously validated SW2021 scope."""

    if not isinstance(as_of_date, date) or not isinstance(industry_code, str):
        raise ValueError("industry_query_invalid")
    catalog = execute_query(
        "SELECT industry_code, source_observed_at FROM trade_sw_industry WHERE classification_version='SW2021' "
        "AND industry_code=%s AND industry_level=2",
        (industry_code,),
    )
    if not catalog:
        raise RuntimeError("history_coverage_unverified")
    if as_of_date > catalog[0]["source_observed_at"].date():
        raise RuntimeError("history_future_unavailable")
    observed_at = catalog[0]["source_observed_at"]
    snapshot = execute_query(
        "SELECT stock_code FROM trade_sw_member_history WHERE classification_version='SW2021' "
        "AND l2_code=%s AND source_observed_at=%s LIMIT 1",
        (industry_code, observed_at),
    )
    if not snapshot:
        raise RuntimeError("history_coverage_unverified")
    rows = execute_query(
        "SELECT DISTINCT stock_code FROM trade_sw_member_history WHERE classification_version='SW2021' "
        "AND l2_code=%s AND in_date<=%s AND (out_date IS NULL OR out_date>%s) "
        "AND source_observed_at=%s ORDER BY stock_code",
        (industry_code, as_of_date, as_of_date, observed_at),
    )
    return tuple(row["stock_code"] for row in rows)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="同步 AKShare 申万分类到 trade_stock_status"
    )
    parser.add_argument("--show", action="store_true", help="只展示数据库已有行业")
    parser.add_argument("--level", type=int, choices=(1, 2), default=2)
    args = parser.parse_args(argv)
    if args.show:
        for index, sector in enumerate(list_sectors_from_db(args.level), 1):
            count = len(get_sector_member_codes(sector, args.level))
            print(f"[{index:>3}] {sector:<20s} 成分股 {count} 只")
        return 0
    sync_sw_classification()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

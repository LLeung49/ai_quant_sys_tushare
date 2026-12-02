"""Prepare finite C06 sector bars and audited member statistics."""

from dataclasses import asdict, dataclass
from datetime import date, datetime, timezone
from decimal import Decimal
from pathlib import Path
import re
from typing import Literal

import pymysql

from data_ingestion.db_config import _connection_options, get_connection
from data_ingestion.stock_listing_source import (
    fetch_stock_listing_intervals,
    is_listed_on,
)
from data_ingestion.sw_daily_source import SectorDailyBar, fetch_sw_daily

_CODE = re.compile(r"^[0-9]{6}[.]SI$")
_PARTIAL_INDUSTRIES = {
    "801992.SI": "membership_partial_known",
    "801217.SI": "membership_empty_unverified",
    "801768.SI": "membership_empty_unverified",
    "801786.SI": "membership_empty_unverified",
}
_COLUMNS = (
    "sector_name",
    "sector_level",
    "trade_date",
    "sector_code",
    "classification_version",
    "data_source",
    "change_pct",
    "stock_count",
    "rise_count",
    "fall_count",
    "flat_count",
    "limit_up",
    "limit_down",
    "top_stock",
    "top_stock_name",
    "top_stock_pct",
    "open_idx",
    "high_idx",
    "low_idx",
    "close_idx",
    "total_volume",
    "total_amount",
    "avg_turnover",
    "kline_stock_count",
    "coverage_status",
    "source_observed_at",
)


@dataclass(frozen=True)
class SectorMarketCommand:
    start_date: date
    end_date: date
    industry_codes: tuple[str, ...]
    source_stage: Literal["akshare_baseline", "tushare"]

    def __post_init__(self):
        if (
            not isinstance(self.start_date, date)
            or not isinstance(self.end_date, date)
            or self.start_date > self.end_date
        ):
            raise ValueError("date_range_invalid")
        if (
            not self.industry_codes
            or len(set(self.industry_codes)) != len(self.industry_codes)
            or any(not _CODE.fullmatch(code) for code in self.industry_codes)
        ):
            raise ValueError("industry_scope_invalid")
        if self.source_stage not in {"akshare_baseline", "tushare"}:
            raise ValueError("source_stage_invalid")


@dataclass(frozen=True)
class SectorDailyStats:
    stock_count: int
    kline_stock_count: int
    valid_previous_close_count: int
    rise_count: int
    fall_count: int
    flat_count: int
    top_stock: str | None
    top_stock_pct: Decimal | None
    total_volume: Decimal | None
    total_amount: Decimal | None
    coverage_status: Literal["complete", "partial"]
    coverage_reasons: tuple[str, ...]


@dataclass(frozen=True)
class SectorMarketResult:
    bars: tuple[SectorDailyBar, ...]
    statistics: tuple[SectorDailyStats, ...]
    coverage_status: Literal["complete", "partial", "failed"]
    coverage_counts: dict[str, int]
    source_provenance: str


def compute_member_statistics(member_codes, rows, coverage_reasons=()):
    members = tuple(dict.fromkeys(member_codes))
    by_code = {}
    for row in rows:
        code = row.get("stock_code")
        if code not in members:
            continue
        if code in by_code:
            raise ValueError("member_bar_duplicate")
        by_code[code] = row
    reasons = list(coverage_reasons)
    if not members:
        reasons.append("membership_empty_unverified")
    valid_rows, changes = {}, []
    rise = fall = flat = 0
    for code in members:
        row = by_code.get(code)
        if row is None or row.get("close") is None:
            reasons.append("missing_target_close")
            continue
        close = Decimal(str(row["close"]))
        if not close.is_finite() or close <= 0:
            raise ValueError("member_close_invalid")
        valid_rows[code] = row
        previous = row.get("previous_close")
        if previous is None:
            reasons.append("missing_previous_close")
            continue
        previous = Decimal(str(previous))
        if not previous.is_finite() or previous <= 0:
            reasons.append("missing_previous_close")
            continue
        change = close / previous - 1
        changes.append((code, change))
        if change > Decimal("0.0001"):
            rise += 1
        elif change < Decimal("-0.0001"):
            fall += 1
        else:
            flat += 1
    top = max(changes, key=lambda item: item[1]) if changes else (None, None)

    def total(field):
        values = []
        for row in valid_rows.values():
            value = row.get(field)
            if value is None:
                reasons.append("missing_" + field)
                continue
            number = Decimal(str(value))
            if not number.is_finite() or number < 0:
                raise ValueError("member_amount_volume_invalid")
            values.append(number)
        return sum(values, Decimal(0)) if len(values) == len(valid_rows) else None

    total_volume, total_amount = total("volume"), total("amount")
    unique_reasons = tuple(sorted(set(reasons)))
    return SectorDailyStats(
        len(members),
        len(valid_rows),
        len(changes),
        rise,
        fall,
        flat,
        top[0],
        None if top[1] is None else top[1] * 100,
        total_volume,
        total_amount,
        "partial" if unique_reasons or len(valid_rows) != len(members) else "complete",
        unique_reasons,
    )


def _query(connection, sql, params=()):
    with connection.cursor(pymysql.cursors.DictCursor) as cursor:
        cursor.execute(sql, params)
        return cursor.fetchall()


def _ensure_sector_table(connection):
    with connection.cursor() as cursor:
        cursor.execute("SHOW TABLES LIKE 'trade_sector_daily'")
        if cursor.fetchone() is None:
            ddl = (
                Path(__file__).resolve().parents[3] / "sql/003_sector_daily.mysql.sql"
            ).read_text()
            cursor.execute(ddl)
        cursor.execute("SHOW COLUMNS FROM trade_sector_daily")
        if tuple(row[0] for row in cursor.fetchall()) != _COLUMNS:
            raise RuntimeError("sector_table_incompatible")
        cursor.execute("SHOW INDEX FROM trade_sector_daily")
        indexes = {(row[2], row[4]) for row in cursor.fetchall()}
        if not {
            ("PRIMARY", "sector_name"),
            ("uq_sector_code_day", "sector_code"),
            ("idx_sector_daily_date", "trade_date"),
        }.issubset(indexes):
            raise RuntimeError("sector_table_incompatible")


def _members_for_industry(connection, industry_code, target_date):
    catalog = _query(
        connection,
        "SELECT industry_code,industry_name,industry_level,parent_code,is_published,source_observed_at FROM trade_sw_industry WHERE classification_version='SW2021' AND industry_code=%s",
        (industry_code,),
    )
    if not catalog:
        return (), None, ("membership_catalog_missing",), None
    item, reasons, codes = catalog[0], [], []
    if item["industry_level"] == 1:
        children = _query(
            connection,
            "SELECT industry_code FROM trade_sw_industry WHERE classification_version='SW2021' AND industry_level=2 AND parent_code=%s ORDER BY industry_code",
            (industry_code,),
        )
        child_codes = [row["industry_code"] for row in children]
        if not child_codes:
            reasons.append("l1_children_missing")
    else:
        child_codes = [industry_code]
    for child_code in child_codes:
        snapshot = _query(
            connection,
            "SELECT MAX(source_observed_at) AS observed_at FROM trade_sw_member_history WHERE classification_version='SW2021' AND l2_code=%s",
            (child_code,),
        )[0]["observed_at"]
        if snapshot is None:
            reasons.append(
                _PARTIAL_INDUSTRIES.get(child_code, "membership_snapshot_missing")
            )
            continue
        rows = _query(
            connection,
            "SELECT DISTINCT stock_code FROM trade_sw_member_history WHERE classification_version='SW2021' AND l2_code=%s AND source_observed_at=%s AND in_date<=%s AND (out_date IS NULL OR out_date>%s) ORDER BY stock_code",
            (child_code, snapshot, target_date, target_date),
        )
        if not rows:
            reasons.append("membership_empty_unverified")
        codes.extend(row["stock_code"] for row in rows)
        if child_code in _PARTIAL_INDUSTRIES:
            reasons.append(_PARTIAL_INDUSTRIES[child_code])
    if item["source_observed_at"].date() > target_date:
        reasons.append("membership_observed_after_target")
    return (
        tuple(sorted(set(codes))),
        item["industry_name"],
        tuple(sorted(set(reasons))),
        item,
    )


def _member_rows(connection, members, target_date):
    if not members:
        return []
    previous = _query(
        connection,
        "SELECT MAX(trade_date) AS trade_date FROM trade_stock_daily_qfq WHERE trade_date<%s",
        (target_date,),
    )[0]["trade_date"]
    placeholders = ",".join(["%s"] * len(members))
    rows = _query(
        connection,
        f"SELECT stock_code,trade_date,open_price,high_price,low_price,close_price,volume,amount FROM trade_stock_daily_qfq WHERE stock_code IN ({placeholders}) AND trade_date IN (%s,%s)",
        (*members, target_date, previous),
    )
    by_key = {(row["stock_code"], row["trade_date"]): row for row in rows}
    result = []
    for code in members:
        current = by_key.get((code, target_date))
        if current is None:
            continue
        prior = by_key.get((code, previous))
        result.append(
            {
                "stock_code": code,
                "open": current["open_price"],
                "high": current["high_price"],
                "low": current["low_price"],
                "close": current["close_price"],
                "previous_close": None if prior is None else prior["close_price"],
                "volume": current["volume"],
                "amount": current["amount"],
            }
        )
    return result


def _persist_rows(connection, bars, statistics, levels):
    sql = """INSERT INTO trade_sector_daily
        (sector_name,sector_level,trade_date,sector_code,classification_version,data_source,change_pct,stock_count,rise_count,fall_count,flat_count,limit_up,limit_down,top_stock,top_stock_name,top_stock_pct,open_idx,high_idx,low_idx,close_idx,total_volume,total_amount,avg_turnover,kline_stock_count,coverage_status,source_observed_at)
        VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,NULL,NULL,%s,NULL,%s,%s,%s,%s,%s,%s,%s,NULL,%s,%s,%s)
        ON DUPLICATE KEY UPDATE sector_name=VALUES(sector_name),data_source=VALUES(data_source),change_pct=VALUES(change_pct),stock_count=VALUES(stock_count),rise_count=VALUES(rise_count),fall_count=VALUES(fall_count),flat_count=VALUES(flat_count),limit_up=NULL,limit_down=NULL,top_stock=VALUES(top_stock),top_stock_name=NULL,top_stock_pct=VALUES(top_stock_pct),open_idx=VALUES(open_idx),high_idx=VALUES(high_idx),low_idx=VALUES(low_idx),close_idx=VALUES(close_idx),total_volume=VALUES(total_volume),total_amount=VALUES(total_amount),avg_turnover=NULL,kline_stock_count=VALUES(kline_stock_count),coverage_status=VALUES(coverage_status),source_observed_at=VALUES(source_observed_at)"""
    with connection.cursor() as cursor:
        for bar, stats, level in zip(bars, statistics, levels, strict=True):
            values = asdict(bar)
            observed = values["source_observed_at"]
            if observed.tzinfo is not None:
                observed = observed.astimezone(timezone.utc).replace(tzinfo=None)
            cursor.execute(
                sql,
                (
                    values["sector_name"],
                    level,
                    values["trade_date"],
                    values["sector_code"],
                    values["classification_version"],
                    values["data_source"],
                    values["change_pct"],
                    stats.stock_count,
                    stats.rise_count,
                    stats.fall_count,
                    stats.flat_count,
                    stats.top_stock,
                    stats.top_stock_pct,
                    values["open_idx"],
                    values["high_idx"],
                    values["low_idx"],
                    values["close_idx"],
                    values["total_volume"],
                    values["total_amount"],
                    stats.kline_stock_count,
                    stats.coverage_status,
                    observed,
                ),
            )


def _readback(connection, bars):
    with connection.cursor() as cursor:
        for bar in bars:
            cursor.execute(
                "SELECT close_idx,data_source FROM trade_sector_daily WHERE classification_version=%s AND sector_code=%s AND trade_date=%s",
                (bar.classification_version, bar.sector_code, bar.trade_date),
            )
            row = cursor.fetchone()
            if (
                row is None
                or Decimal(row[0]) != bar.close_idx
                or row[1] != bar.data_source
            ):
                raise RuntimeError("sector_readback_mismatch")


def _result(bars, statistics, provenance):
    status = (
        "partial"
        if any(s.coverage_status == "partial" for s in statistics)
        else "complete"
    )
    return SectorMarketResult(
        tuple(bars),
        tuple(statistics),
        status,
        {
            "bars": len(bars),
            "members": sum(s.stock_count for s in statistics),
            "valid_member_bars": sum(s.kline_stock_count for s in statistics),
            "valid_previous_closes": sum(
                s.valid_previous_close_count for s in statistics
            ),
        },
        provenance,
    )


def _prepare_tushare(command, connection):
    bars = fetch_sw_daily(command.industry_codes, command.start_date, command.end_date)
    statistics, levels = [], []
    member_batches = [
        _members_for_industry(connection, bar.sector_code, bar.trade_date)
        for bar in bars
    ]
    required = tuple(
        sorted({code for members, *_ in member_batches for code in members})
    )
    intervals = fetch_stock_listing_intervals(required) if required else {}
    if set(required) - intervals.keys():
        raise ValueError("listing_reference_incomplete")
    for bar, (members, name, reasons, catalog) in zip(
        bars, member_batches, strict=True
    ):
        members = _listed_members(members, bar.trade_date, intervals)
        if any(
            value.observed_at.date() > bar.trade_date for value in intervals.values()
        ):
            reasons = (*reasons, "listing_observed_after_target")
        if catalog is None:
            raise RuntimeError("industry_catalog_missing")
        if name != bar.sector_name:
            raise RuntimeError("industry_identity_mismatch")
        statistics.append(
            compute_member_statistics(
                members, _member_rows(connection, members, bar.trade_date), reasons
            )
        )
        levels.append(catalog["industry_level"])
    _persist_rows(connection, bars, statistics, levels)
    _readback(connection, bars)
    return _result(
        bars,
        statistics,
        "TuShare sw_daily SW2021; C05 observed membership batch; C01 qfq facts",
    )


def _prepare_baseline(command, connection):
    import akshare
    from morning_conference.sector_rotation.industry_meta import _canonical_stock_code
    from morning_conference.sector_rotation.sector_index_builder import (
        aggregate_sector_one_day,
    )

    catalog, bars, statistics = akshare.index_second_info_sw(), [], []
    for code in command.industry_codes:
        selected = catalog[catalog["行业代码"].astype(str) == code]
        if len(selected) != 1:
            raise ValueError("baseline_industry_unknown")
        name = str(selected.iloc[0]["行业名称"])
        frame = akshare.index_component_sw(symbol=code.split(".")[0])
        members = tuple(_canonical_stock_code(value) for value in frame["证券代码"])
        dates = _query(
            connection,
            "SELECT DISTINCT trade_date FROM trade_stock_daily_qfq WHERE trade_date BETWEEN %s AND %s ORDER BY trade_date",
            (command.start_date, command.end_date),
        )
        if not members or not dates:
            raise ValueError("baseline_input_empty")
        previous_index = Decimal("1000")
        for item in dates:
            day = item["trade_date"]
            previous = _query(
                connection,
                "SELECT MAX(trade_date) AS day FROM trade_stock_daily_qfq WHERE trade_date<%s",
                (day,),
            )[0]["day"]
            member_rows = _member_rows(connection, members, day)
            panel = {}
            for row in member_rows:
                panel[row["stock_code"], day] = {
                    "open": float(row["open"]),
                    "high": float(row["high"]),
                    "low": float(row["low"]),
                    "close": float(row["close"]),
                    "volume": float(row["volume"]),
                    "amount": float(row["amount"]),
                }
                if row["previous_close"] is not None:
                    panel[row["stock_code"], previous] = {
                        "close": float(row["previous_close"])
                    }
            legacy = aggregate_sector_one_day(
                name, 2, list(members), day, previous, float(previous_index), panel
            )
            if legacy is None:
                raise ValueError("baseline_member_prices_empty")
            previous_index = Decimal(str(legacy["close_idx"]))
            bars.append(
                SectorDailyBar(
                    code,
                    name,
                    day,
                    Decimal(str(legacy["open_idx"])),
                    Decimal(str(legacy["high_idx"])),
                    Decimal(str(legacy["low_idx"])),
                    Decimal(str(legacy["close_idx"])),
                    Decimal(str(legacy["change_pct"])),
                    Decimal(str(legacy["total_volume"])),
                    Decimal(str(legacy["total_amount"])),
                    "akshare_legacy_equal_weight_v1",
                    "SW2021",
                    datetime.now(timezone.utc),
                )
            )
            statistics.append(
                compute_member_statistics(
                    members, member_rows, ("membership_current_not_historical",)
                )
            )
    _persist_rows(connection, bars, statistics, [2] * len(bars))
    _readback(connection, bars)
    return _result(
        bars,
        statistics,
        "AKShare current members; isolated qfq; historical PIT unverified",
    )


def prepare_sector_market_data(command: SectorMarketCommand) -> SectorMarketResult:
    expected = (
        "ai_quant_sys_tushare_akshare_baseline"
        if command.source_stage == "akshare_baseline"
        else "ai_quant_sys_tushare"
    )
    if _connection_options()["database"] != expected:
        raise ValueError(command.source_stage + "_schema_required")
    connection = get_connection()
    try:
        _ensure_sector_table(connection)
        result = (
            _prepare_baseline(command, connection)
            if command.source_stage == "akshare_baseline"
            else _prepare_tushare(command, connection)
        )
        connection.commit()
        return result
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


@dataclass(frozen=True)
class SectorWindowBackfillCommand:
    target_date: date = date(2026, 11, 19)
    observations: int = 61
    sector_levels: tuple[int, ...] = (1, 2)
    source_stage: Literal["tushare"] = "tushare"
    execute: bool = False

    def __post_init__(self):
        if self.target_date != date(2026, 11, 19):
            raise ValueError("target_date_invalid")
        if self.observations != 61:
            raise ValueError("observations_invalid")
        if self.sector_levels != (1, 2):
            raise ValueError("sector_levels_invalid")
        if self.source_stage != "tushare":
            raise ValueError("source_stage_invalid")
        if not isinstance(self.execute, bool):
            raise ValueError("execute_invalid")


@dataclass(frozen=True)
class SectorWindowExecutionContext:
    trade_dates: tuple[date, ...]
    catalog: dict[int, tuple[str, ...]]
    catalog_counts: dict[int, int]
    audit_key_count: int
    request_budget: int


@dataclass(frozen=True)
class SectorWindowBarResult:
    bars: tuple[SectorDailyBar, ...]
    gaps: dict[tuple[int, str], str]


@dataclass(frozen=True)
class SectorReadiness:
    level: int
    status: Literal["READY", "PARTIAL"]
    eligible_industries: int
    coverage_ratio: float
    reasons: tuple[str, ...]


@dataclass(frozen=True)
class SectorWindowBackfillResult:
    mode: Literal["preview", "execute"]
    context: SectorWindowExecutionContext
    bars: tuple[SectorDailyBar, ...] = ()
    gaps: dict[tuple[int, str], str] | None = None
    readiness: dict[int, SectorReadiness] | None = None


@dataclass(frozen=True)
class SectorWindowPreparedRows:
    bars: tuple[SectorDailyBar, ...]
    statistics: tuple[SectorDailyStats, ...]
    levels: tuple[int, ...]
    gaps: dict[tuple[int, str], str]


@dataclass(frozen=True)
class SectorWindowInputs:
    catalog: dict[str, dict]
    children: dict[str, tuple[str, ...]]
    membership: tuple[dict, ...]
    member_bars: dict[tuple[str, date], dict]
    previous_dates: dict[date, date | None]


def derive_sector_window_context(snapshot, observations=61):
    dates = tuple(snapshot.get("trade_dates", ()))
    if len(dates) < observations or len(set(dates)) < observations:
        raise ValueError("trade_window_insufficient")
    dates = tuple(sorted(dates)[-observations:])
    raw_catalog = snapshot.get("catalog", {})
    catalog = {
        int(level): tuple(sorted(set(codes))) for level, codes in raw_catalog.items()
    }
    if set(catalog) != {1, 2}:
        raise ValueError("sector_catalog_incomplete")
    keys = sum(len(codes) for codes in catalog.values()) * len(dates)
    return SectorWindowExecutionContext(
        dates,
        catalog,
        {level: len(codes) for level, codes in catalog.items()},
        keys,
        sum(len(codes) for codes in catalog.values()),
    )


def fetch_sector_window_bars(
    industry_codes,
    fetcher,
    start_date,
    end_date,
    expected_observations=61,
    level=1,
    expected_dates=None,
    on_work_item=None,
):
    bars, gaps = [], {}
    for code in tuple(industry_codes):
        try:
            rows = tuple(fetcher((code,), start_date, end_date))
        except ValueError as exc:
            if str(exc) == "source_empty":
                rows = ()
            else:
                raise
        if not rows:
            gaps[(level, code)] = "source_empty"
            if on_work_item is not None:
                for day in expected_dates or ():
                    on_work_item(level, code, day, "unavailable")
            continue
        if any(getattr(row, "sector_code", code) != code for row in rows):
            raise ValueError("source_scope_invalid")
        days = {
            getattr(row, "trade_date")
            if hasattr(row, "trade_date")
            else row["trade_date"]
            for row in rows
        }
        expected = None if expected_dates is None else set(expected_dates)
        if len(days) != expected_observations or (
            expected is not None and days != expected
        ):
            gaps[(level, code)] = "source_gap"
            if on_work_item is not None and expected_dates is not None:
                for day in expected_dates:
                    on_work_item(level, code, day, "unavailable")
            continue
        bars.extend(rows)
        if on_work_item is not None:
            for day in expected_dates or sorted(days):
                on_work_item(level, code, day, "available")
    return SectorWindowBarResult(tuple(bars), gaps)


def audit_sector_window_readiness(
    coverage_by_level,
    target_date_coverage,
    minimum_industries=20,
    minimum_coverage=0.80,
):
    audits = {}
    for level in (1, 2):
        counts = coverage_by_level.get(level, {})
        target = target_date_coverage.get(level, {})
        if isinstance(target, dict):
            eligible = sum(
                1
                for code, observations in counts.items()
                if observations == 61
                and target.get(code) is not None
                and target[code] >= minimum_coverage
            )
            coverage = eligible / len(counts) if counts else 0.0
        else:
            eligible = sum(1 for observations in counts.values() if observations == 61)
            coverage = float(target)
        reasons = []
        if eligible < minimum_industries:
            reasons.append("eligible_industries_below_minimum")
        if coverage < minimum_coverage:
            reasons.append("target_date_coverage_below_minimum")
        audits[level] = SectorReadiness(
            level,
            "READY" if not reasons else "PARTIAL",
            eligible,
            coverage,
            tuple(reasons),
        )
    return audits


def load_sector_window_context(connection, command):
    dates = _query(
        connection,
        "SELECT DISTINCT trade_date FROM trade_stock_daily_qfq "
        "WHERE trade_date<=%s ORDER BY trade_date DESC LIMIT %s",
        (command.target_date, command.observations),
    )
    catalog_rows = _query(
        connection,
        "SELECT industry_code,industry_level FROM trade_sw_industry "
        "WHERE classification_version='SW2021' AND industry_level IN (1,2) "
        "ORDER BY industry_level,industry_code",
    )
    catalog = {1: [], 2: []}
    for row in catalog_rows:
        level, code = int(row["industry_level"]), row["industry_code"]
        if level not in catalog or not _CODE.fullmatch(code):
            raise RuntimeError("industry_catalog_invalid")
        catalog[level].append(code)
    if len(catalog[1]) != 31 or len(catalog[2]) != 134:
        raise RuntimeError("industry_catalog_count_mismatch")
    return derive_sector_window_context(
        {
            "trade_dates": [row["trade_date"] for row in dates],
            "catalog": catalog,
        },
        command.observations,
    )


def backfill_sector_windows(command, fetcher=None, *, on_work_item=None):
    if _connection_options()["database"] != "ai_quant_sys_tushare":
        raise ValueError("tushare_schema_required")
    connection = get_connection()
    try:
        context = load_sector_window_context(connection, command)
        if not command.execute:
            return SectorWindowBackfillResult("preview", context, gaps={})
        prepared = _collect_sector_window_rows(
            connection, context, fetcher or fetch_sw_daily, on_work_item
        )
        _ensure_sector_table(connection)
        _persist_rows(connection, prepared.bars, prepared.statistics, prepared.levels)
        _readback(connection, prepared.bars)
        connection.commit()
        coverage = {1: {}, 2: {}}
        for bar, level in zip(prepared.bars, prepared.levels, strict=True):
            coverage[level][bar.sector_code] = (
                coverage[level].get(bar.sector_code, 0) + 1
            )
        target_coverage = {1: {}, 2: {}}
        for bar, stats, level in zip(
            prepared.bars,
            prepared.statistics,
            prepared.levels,
            strict=True,
        ):
            if bar.trade_date != command.target_date:
                continue
            target_coverage[level][bar.sector_code] = (
                stats.kline_stock_count / stats.stock_count
                if stats.stock_count
                else None
            )
        return SectorWindowBackfillResult(
            "execute",
            context,
            prepared.bars,
            prepared.gaps,
            audit_sector_window_readiness(coverage, target_coverage),
        )
    except Exception:
        if command.execute:
            connection.rollback()
        raise
    finally:
        connection.close()


def _load_sector_window_inputs(connection, context):
    catalog_rows = _query(
        connection,
        "SELECT industry_code,industry_name,industry_level,parent_code,is_published,"
        "source_observed_at FROM trade_sw_industry "
        "WHERE classification_version='SW2021' AND industry_level IN (1,2)",
    )
    catalog = {row["industry_code"]: row for row in catalog_rows}
    children = {}
    for row in catalog_rows:
        if row["industry_level"] == 2 and row["parent_code"]:
            children.setdefault(row["parent_code"], []).append(row["industry_code"])
    children = {code: tuple(sorted(values)) for code, values in children.items()}
    membership = tuple(
        _query(
            connection,
            "SELECT h.stock_code,h.l1_code,h.l2_code,h.in_date,h.out_date,"
            "h.source_observed_at FROM trade_sw_member_history h "
            "JOIN (SELECT l2_code,MAX(source_observed_at) observed_at "
            "FROM trade_sw_member_history WHERE classification_version='SW2021' "
            "GROUP BY l2_code) latest ON latest.l2_code=h.l2_code "
            "AND latest.observed_at=h.source_observed_at "
            "WHERE h.classification_version='SW2021' AND h.in_date<=%s "
            "AND (h.out_date IS NULL OR h.out_date>%s)",
            (context.trade_dates[-1], context.trade_dates[0]),
        )
    )
    prior = _query(
        connection,
        "SELECT MAX(trade_date) AS trade_date FROM trade_stock_daily_qfq "
        "WHERE trade_date<%s",
        (context.trade_dates[0],),
    )[0]["trade_date"]
    if prior is None:
        raise RuntimeError("previous_trade_date_missing")
    qfq_rows = _query(
        connection,
        "SELECT stock_code,trade_date,close_price,volume,amount "
        "FROM trade_stock_daily_qfq WHERE trade_date BETWEEN %s AND %s",
        (prior, context.trade_dates[-1]),
    )
    member_bars = {(row["stock_code"], row["trade_date"]): row for row in qfq_rows}
    if len(member_bars) != len(qfq_rows):
        raise RuntimeError("member_bar_duplicate")
    ordered = (prior, *context.trade_dates)
    previous_dates = {
        day: ordered[index] for index, day in enumerate(context.trade_dates)
    }
    return SectorWindowInputs(
        catalog, children, membership, member_bars, previous_dates
    )


def _window_members(inputs, code, day):
    catalog = inputs.catalog.get(code)
    if catalog is None:
        raise RuntimeError("industry_catalog_missing")
    l2_codes = (
        inputs.children.get(code, ()) if catalog["industry_level"] == 1 else (code,)
    )
    reasons = []
    if catalog["industry_level"] == 1 and not l2_codes:
        reasons.append("l1_children_missing")
    members = {
        row["stock_code"]
        for row in inputs.membership
        if row["l2_code"] in l2_codes
        and row["in_date"] <= day
        and (row["out_date"] is None or row["out_date"] > day)
    }
    observed_l2 = {row["l2_code"] for row in inputs.membership}
    for l2_code in l2_codes:
        if l2_code not in observed_l2:
            reasons.append(
                _PARTIAL_INDUSTRIES.get(l2_code, "membership_snapshot_missing")
            )
        if l2_code in _PARTIAL_INDUSTRIES:
            reasons.append(_PARTIAL_INDUSTRIES[l2_code])
    if not members:
        reasons.append("membership_empty_unverified")
    if catalog["source_observed_at"].date() > day:
        reasons.append("membership_observed_after_target")
    return tuple(sorted(members)), tuple(sorted(set(reasons))), catalog


def _window_member_rows(inputs, members, day):
    previous = inputs.previous_dates[day]
    rows = []
    for code in members:
        current = inputs.member_bars.get((code, day))
        if current is None:
            continue
        prior = inputs.member_bars.get((code, previous))
        rows.append(
            {
                "stock_code": code,
                "close": current["close_price"],
                "previous_close": None if prior is None else prior["close_price"],
                "volume": current["volume"],
                "amount": current["amount"],
            }
        )
    return rows


def _collect_sector_window_rows(connection, context, fetcher, on_work_item=None):
    bars, statistics, levels, gaps = [], [], [], {}
    inputs = _load_sector_window_inputs(connection, context)
    required = tuple(sorted({row["stock_code"] for row in inputs.membership}))
    intervals = fetch_stock_listing_intervals(required) if required else {}
    if set(required) - intervals.keys():
        raise ValueError("listing_reference_incomplete")
    expected_dates = set(context.trade_dates)
    start_date, end_date = context.trade_dates[0], context.trade_dates[-1]
    for level, codes in context.catalog.items():
        fetched = fetch_sector_window_bars(
            codes,
            fetcher,
            start_date,
            end_date,
            expected_observations=len(context.trade_dates),
            level=level,
            expected_dates=context.trade_dates,
            on_work_item=on_work_item,
        )
        gaps.update(fetched.gaps)
        for bar in fetched.bars:
            if bar.trade_date not in expected_dates:
                raise RuntimeError("source_scope_invalid")
            members, reasons, catalog = _window_members(
                inputs, bar.sector_code, bar.trade_date
            )
            members = _listed_members(members, bar.trade_date, intervals)
            if any(
                value.observed_at.date() > bar.trade_date
                for value in intervals.values()
            ):
                reasons = (*reasons, "listing_observed_after_target")
            if int(catalog["industry_level"]) != level:
                raise RuntimeError("industry_catalog_mismatch")
            if catalog["industry_name"] != bar.sector_name:
                raise RuntimeError("industry_identity_mismatch")
            bars.append(bar)
            statistics.append(
                compute_member_statistics(
                    members,
                    _window_member_rows(inputs, members, bar.trade_date),
                    reasons,
                )
            )
            levels.append(level)
    return SectorWindowPreparedRows(tuple(bars), tuple(statistics), tuple(levels), gaps)


# C06-M02 deliberately writes a narrower contract than the existing bar upsert.
_RECALC_COLUMNS = (
    "stock_count",
    "rise_count",
    "fall_count",
    "flat_count",
    "top_stock",
    "top_stock_pct",
    "kline_stock_count",
    "coverage_status",
)
_RECALC_OUTPUT_DIRECTORY = Path(__file__).resolve().parents[3] / "outputs"
_RECALC_RULE = "c06_listed_intersection_v1"


@dataclass(frozen=True)
class SectorMemberRecalculationCommand:
    target_date: date = date(2026, 11, 19)
    execute: bool = False

    def __post_init__(self):
        if type(self.target_date) is not date or self.target_date != date(2026, 11, 19):
            raise ValueError("target_date_invalid")
        if type(self.execute) is not bool:
            raise ValueError("execute_invalid")


@dataclass(frozen=True)
class SectorMemberRecalculationResult:
    mode: str
    status: str
    changed_industry_days: int
    updated_industry_days: int
    member_statistics: tuple
    readiness_by_level: dict
    member_exclusions: tuple = ()
    missing_member_bars: tuple = ()
    unresolved_listings: tuple = ()
    request_count: int = 0
    retry_count: int = 0
    protected_columns_before: str = ""
    protected_columns_after: str = ""
    input_fingerprint: str = ""
    listing_observed_at: str = ""


def _json_value(value):
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    if isinstance(value, Decimal):
        return str(value)
    raise TypeError("audit_value_invalid")


def _fingerprint(value):
    import hashlib
    import json

    return hashlib.sha256(
        json.dumps(
            value,
            default=_json_value,
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
        ).encode()
    ).hexdigest()


def _audit_path(operation):
    if operation == "listing":
        return _RECALC_OUTPUT_DIRECTORY / "c06_listing_intervals_2026-11-19.json"
    return (
        _RECALC_OUTPUT_DIRECTORY
        / f"c06_member_recalculation_2026-11-19_{operation}.json"
    )


def _save_recalculation_audit(path, payload):
    import json
    import os
    import tempfile

    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", dir=path.parent, prefix=path.name, suffix=".tmp", delete=False
        ) as handle:
            temporary = Path(handle.name)
            json.dump(
                payload,
                handle,
                default=_json_value,
                ensure_ascii=False,
                sort_keys=True,
                indent=2,
            )
            handle.flush()
            os.fsync(handle.fileno())
        temporary.replace(path)
    finally:
        if temporary is not None and temporary.exists():
            temporary.unlink()


def _read_audit(path, error):
    import json

    try:
        value = json.loads(path.read_text())
        if not isinstance(value, dict):
            raise ValueError
        return value
    except (OSError, ValueError):
        raise ValueError(error) from None


def _load_listing_evidence(required_codes):
    from data_ingestion.stock_listing_source import _parse_row

    evidence = _read_audit(_audit_path("listing"), "listing_evidence_missing")
    rows = evidence.get("rows", [])
    if (
        evidence.get("target_date") != "2026-11-19"
        or evidence.get("boundary_semantics") != "first_nonlisted_day"
        or not isinstance(rows, list)
        or evidence.get("fingerprint")
        != _fingerprint({k: v for k, v in evidence.items() if k != "fingerprint"})
    ):
        raise ValueError("listing_evidence_invalid")
    try:
        observed = datetime.fromisoformat(evidence["observed_at"])
        intervals = {}
        for row in rows:
            interval = _parse_row(row, observed)
            if interval.stock_code in intervals:
                raise ValueError("listing_reference_duplicate")
            intervals[interval.stock_code] = interval
    except (TypeError, KeyError, ValueError):
        raise ValueError("listing_evidence_invalid") from None
    if set(required_codes) - intervals.keys():
        raise ValueError("listing_reference_incomplete")
    return intervals, evidence["fingerprint"]


def _begin_member_recalculation(connection, execute):
    with connection.cursor() as cursor:
        cursor.execute("SELECT DATABASE()")
        if cursor.fetchone()[0] != "ai_quant_sys_tushare":
            raise ValueError("tushare_schema_required")
        cursor.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ")
        cursor.execute(
            "START TRANSACTION"
            if execute
            else "START TRANSACTION WITH CONSISTENT SNAPSHOT, READ ONLY"
        )


def _load_member_recalculation_snapshot(connection, execute=False):
    # Locking range reads prevent a concurrent refresh or insertion between
    # fingerprint validation and the statistics UPDATE. No source table is changed.
    shared = " LOCK IN SHARE MODE" if execute else ""
    context = load_sector_window_context(connection, SectorWindowBackfillCommand())
    if (
        context.trade_dates[0] != date(2026, 8, 19)
        or context.trade_dates[-1] != date(2026, 11, 19)
        or len(context.trade_dates) != 61
    ):
        raise ValueError("recalculation_window_invalid")
    catalog = _query(
        connection,
        "SELECT * FROM trade_sw_industry WHERE classification_version='SW2021' ORDER BY industry_code"
        + shared,
    )
    history = _query(
        connection,
        "SELECT * FROM trade_sw_member_history WHERE classification_version='SW2021' ORDER BY l2_code,stock_code,in_date"
        + shared,
    )
    latest = {}
    for row in history:
        latest[row["l2_code"]] = max(
            latest.get(row["l2_code"], row["source_observed_at"]),
            row["source_observed_at"],
        )
    membership = [
        r
        for r in history
        if r["source_observed_at"] == latest[r["l2_code"]]
        and r["in_date"] <= context.trade_dates[-1]
        and (r["out_date"] is None or r["out_date"] > context.trade_dates[0])
    ]
    prior = _query(
        connection,
        "SELECT MAX(trade_date) AS day FROM trade_stock_daily_qfq WHERE trade_date<%s",
        (context.trade_dates[0],),
    )[0]["day"]
    if prior is None:
        raise ValueError("previous_trade_date_missing")
    # Read/lock the actual date range, including gaps, not just existing member
    # keys: newly arriving bars must also invalidate a reviewed preview.
    qfq = _query(
        connection,
        "SELECT stock_code,trade_date,close_price,volume,amount,rebuild_validation_status,rebuild_fingerprint FROM trade_stock_daily_qfq WHERE trade_date BETWEEN %s AND %s ORDER BY stock_code,trade_date"
        + shared,
        (prior, context.trade_dates[-1]),
    )
    rows = _query(
        connection,
        "SELECT "
        + ",".join(_COLUMNS)
        + " FROM trade_sector_daily WHERE trade_date BETWEEN %s AND %s ORDER BY sector_code,trade_date"
        + (" FOR UPDATE" if execute else ""),
        (context.trade_dates[0], context.trade_dates[-1]),
    )
    by_code = {}
    catalog_map = {r["industry_code"]: r for r in catalog}
    for row in rows:
        item = catalog_map.get(row["sector_code"])
        if (
            row["data_source"] != "tushare_sw_daily_v1"
            or row["classification_version"] != "SW2021"
            or item is None
            or row["sector_name"] != item["industry_name"]
            or row["sector_level"] != item["industry_level"]
        ):
            raise ValueError("recalculation_source_or_identity_conflict")
        by_code.setdefault(row["sector_code"], []).append(row["trade_date"])
    if not rows or any(
        len(v) != 61 or set(v) != set(context.trade_dates) for v in by_code.values()
    ):
        raise ValueError("recalculation_sector_window_incomplete")
    return dict(
        catalog=catalog,
        membership=membership,
        membership_history=history,
        qfq=qfq,
        rows=rows,
        trade_dates=context.trade_dates,
        previous_trade_date=prior,
    )


def _required_listing_codes(snapshot):
    return tuple(sorted({r["stock_code"] for r in snapshot["membership"]}))


def _listed_members(members, day, intervals):
    if set(members) - intervals.keys():
        raise ValueError("listing_reference_incomplete")
    return tuple(code for code in members if is_listed_on(intervals[code], day))


def _calculate_member_recalculation(snapshot, intervals):
    required = _required_listing_codes(snapshot)
    if set(required) - intervals.keys():
        raise ValueError("listing_reference_incomplete")
    dates = snapshot["trade_dates"]
    previous_dates = dict(
        zip(dates, (snapshot["previous_trade_date"], *dates[:-1]), strict=True)
    )
    catalog = {r["industry_code"]: r for r in snapshot["catalog"]}
    children = {}
    for row in snapshot["catalog"]:
        if row["industry_level"] == 2:
            children.setdefault(row["parent_code"], []).append(row["industry_code"])
    member_bars = {}
    for row in snapshot["qfq"]:
        key = row["stock_code"], row["trade_date"]
        if key in member_bars:
            raise ValueError("member_bar_duplicate")
        if row.get("rebuild_validation_status") == "valid":
            member_bars[key] = row
    inputs = SectorWindowInputs(
        catalog, children, tuple(snapshot["membership"]), member_bars, previous_dates
    )
    daily, exclusions, missing = [], [], []
    counts, ratios = {1: {}, 2: {}}, {1: {}, 2: {}}
    protected = [
        {key: r[key] for key in _COLUMNS if key not in _RECALC_COLUMNS}
        for r in snapshot["rows"]
    ]
    for old in snapshot["rows"]:
        code, day = old["sector_code"], old["trade_date"]
        raw, reasons, item = _window_members(inputs, code, day)
        eligible = _listed_members(raw, day, intervals)
        l2_codes = children.get(code, ()) if item["industry_level"] == 1 else (code,)
        for member in sorted(set(raw) - set(eligible)):
            interval = intervals[member]
            original = [
                r
                for r in snapshot["membership"]
                if r["stock_code"] == member
                and r["l2_code"] in l2_codes
                and r["in_date"] <= day
                and (r["out_date"] is None or day < r["out_date"])
            ]
            exclusions.append(
                dict(
                    sector_code=code,
                    trade_date=day.isoformat(),
                    stock_code=member,
                    reason="not_yet_listed"
                    if day < interval.list_date
                    else "delisted_before_or_on_day",
                    list_date=interval.list_date,
                    delist_date=interval.delist_date,
                    industry_intervals=original,
                )
            )
        for member in eligible:
            if (member, day) not in member_bars:
                missing.append(
                    dict(
                        sector_code=code, trade_date=day.isoformat(), stock_code=member
                    )
                )
        # Even if the denominator changes, an existing partial row cannot be
        # certified complete without evidence explaining every old partial reason.
        retained = (
            (*reasons, "existing_partial_preserved")
            if old["coverage_status"] == "partial"
            else reasons
        )
        if any(value.observed_at.date() > day for value in intervals.values()):
            retained = (*retained, "listing_observed_after_target")
        stats = compute_member_statistics(
            eligible, _window_member_rows(inputs, eligible, day), retained
        )
        values = {column: getattr(stats, column) for column in _RECALC_COLUMNS}
        if values["top_stock_pct"] is not None:
            values["top_stock_pct"] = values["top_stock_pct"].quantize(
                Decimal("0.000001")
            )
        if (
            old["top_stock_name"] is not None
            and old["top_stock"] != values["top_stock"]
        ):
            raise ValueError("top_stock_name_would_be_stale")
        ratio = (
            stats.kline_stock_count / stats.stock_count if stats.stock_count else None
        )
        daily.append(
            dict(
                sector_code=code,
                sector_level=old["sector_level"],
                trade_date=day.isoformat(),
                old={c: old[c] for c in _RECALC_COLUMNS},
                new=values,
                coverage_ratio=ratio,
                coverage_reasons=stats.coverage_reasons,
            )
        )
        level = old["sector_level"]
        counts[level][code] = counts[level].get(code, 0) + 1
        if day == dates[-1]:
            ratios[level][code] = ratio
    readiness = {}
    for level, audit in audit_sector_window_readiness(counts, ratios).items():
        total = sum(r["industry_level"] == level for r in snapshot["catalog"])
        readiness[level] = dict(
            asdict(audit),
            catalog_count=total,
            published_industries=len(counts[level]),
            catalog_eligible_ratio=audit.eligible_industries / total if total else None,
            missing_catalog_codes=sorted(
                set(
                    r["industry_code"]
                    for r in snapshot["catalog"]
                    if r["industry_level"] == level
                )
                - counts[level].keys()
            ),
        )
    return dict(
        member_statistics=daily,
        member_exclusions=exclusions,
        missing_member_bars=missing,
        unresolved_listings=[],
        readiness_by_level=readiness,
        protected_columns_before=_fingerprint(protected),
    )


def _update_member_statistics(connection, snapshot, report):
    updates = {
        (r["sector_code"], r["trade_date"]): r["new"]
        for r in report["member_statistics"]
    }
    with connection.cursor() as cursor:
        for old in snapshot["rows"]:
            new = updates[old["sector_code"], old["trade_date"].isoformat()]
            cursor.execute(
                "UPDATE trade_sector_daily SET "
                + ",".join(c + "=%s" for c in _RECALC_COLUMNS)
                + " WHERE sector_name=%s AND sector_level=%s AND trade_date=%s AND sector_code=%s AND classification_version=%s AND data_source=%s",
                (
                    *[new[c] for c in _RECALC_COLUMNS],
                    *[
                        old[c]
                        for c in (
                            "sector_name",
                            "sector_level",
                            "trade_date",
                            "sector_code",
                            "classification_version",
                            "data_source",
                        )
                    ],
                ),
            )
    after = _query(
        connection,
        "SELECT "
        + ",".join(_COLUMNS)
        + " FROM trade_sector_daily WHERE trade_date BETWEEN %s AND %s ORDER BY sector_code,trade_date FOR UPDATE",
        (snapshot["trade_dates"][0], snapshot["trade_dates"][-1]),
    )
    if len(after) != len(snapshot["rows"]):
        raise RuntimeError("recalculation_readback_mismatch")
    for old, actual in zip(snapshot["rows"], after, strict=True):
        expected = dict(
            old, **updates[old["sector_code"], old["trade_date"].isoformat()]
        )
        if actual != expected:
            raise RuntimeError("recalculation_readback_mismatch")
    return report["protected_columns_before"]


def recalculate_sector_member_statistics(
    command: SectorMemberRecalculationCommand,
) -> SectorMemberRecalculationResult:
    if _connection_options()["database"] != "ai_quant_sys_tushare":
        raise ValueError("tushare_schema_required")
    preview = None
    if command.execute:
        preview = _read_audit(_audit_path("preview"), "successful_preview_required")
        if preview.get("status") != "previewed":
            raise ValueError("successful_preview_required")
    connection = None
    committed = False
    try:
        connection = get_connection()
        _begin_member_recalculation(connection, command.execute)
        snapshot = _load_member_recalculation_snapshot(connection, command.execute)
        intervals, listing_fingerprint = _load_listing_evidence(
            _required_listing_codes(snapshot)
        )
        fingerprint = _fingerprint(
            dict(snapshot=snapshot, listing=listing_fingerprint, rule=_RECALC_RULE)
        )
        if command.execute and fingerprint != preview.get("input_fingerprint"):
            raise RuntimeError("recalculation_input_changed")
        report = _calculate_member_recalculation(snapshot, intervals)
        changed = sum(row["old"] != row["new"] for row in report["member_statistics"])
        protected_after = report["protected_columns_before"]
        if command.execute:
            if (
                _load_listing_evidence(_required_listing_codes(snapshot))[1]
                != listing_fingerprint
            ):
                raise RuntimeError("recalculation_input_changed")
            protected_after = _update_member_statistics(connection, snapshot, report)
            connection.commit()
            committed = True
        else:
            connection.rollback()
        result = SectorMemberRecalculationResult(
            "execute" if command.execute else "preview",
            "written" if committed else "previewed",
            changed,
            changed if committed else 0,
            tuple(report["member_statistics"]),
            report["readiness_by_level"],
            tuple(report["member_exclusions"]),
            tuple(report["missing_member_bars"]),
            (),
            0,
            0,
            report["protected_columns_before"],
            protected_after,
            fingerprint,
            max((v.observed_at.isoformat() for v in intervals.values()), default=""),
        )
        _save_recalculation_audit(_audit_path(result.mode), asdict(result))
        return result
    except Exception as exc:
        if not committed and connection is not None:
            connection.rollback()
        if not committed:
            operation = "execute" if command.execute else "preview"
            _save_recalculation_audit(
                _audit_path(operation),
                dict(mode=operation, status="failed", updated_industry_days=0),
            )
        if committed:
            raise RuntimeError("recalculation_committed_audit_failed") from exc
        raise
    finally:
        if connection is not None:
            connection.close()


def _refresh_listing_evidence(target_date=date(2026, 11, 19)):
    SectorMemberRecalculationCommand(target_date)
    if _connection_options()["database"] != "ai_quant_sys_tushare":
        raise ValueError("tushare_schema_required")
    connection = get_connection()
    try:
        _begin_member_recalculation(connection, False)
        snapshot = _load_member_recalculation_snapshot(connection)
        required = _required_listing_codes(snapshot)
    finally:
        connection.rollback()
        connection.close()
    intervals = fetch_stock_listing_intervals(required)
    evidence = dict(
        target_date=target_date.isoformat(),
        boundary_semantics="first_nonlisted_day",
        observed_at=max(v.observed_at for v in intervals.values()).isoformat(),
        rows=intervals.raw_rows,
        request_count=intervals.request_count,
        retry_count=intervals.retry_count,
    )
    evidence["fingerprint"] = _fingerprint(evidence)
    _save_recalculation_audit(_audit_path("listing"), evidence)
    _save_recalculation_audit(
        _audit_path("preview"),
        dict(mode="preview", status="invalidated", updated_industry_days=0),
    )
    return dict(
        mode="evidence_refresh",
        status="evidence_refreshed",
        request_count=intervals.request_count,
        retry_count=intervals.retry_count,
        required_stock_count=len(required),
        fingerprint=evidence["fingerprint"],
    )

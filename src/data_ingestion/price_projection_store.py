"""独立原始/前复权/后复权日线表的固定写入边界。

本模块把 QMT ``dividend_type`` 映射到唯一允许写入的三张新表，并集中维护其 UPSERT。
它刻意不知道旧 ``trade_stock_daily`` 的写入 SQL：即使新采集任务发生故障，也不会污染
正在使用的旧前复权链路。旧表只能由独立的、人工确认后的对账修复脚本写入。
"""

from datetime import date, datetime, timezone
import hashlib
import json

try:  # Package import for tests and application modules.
    from .db_config import execute_many, execute_query, get_connection
    from .market_row_validation import validate_market_row, validate_projection_batch
except ImportError:  # Direct ``python 8-...py`` execution.
    from db_config import execute_many, execute_query, get_connection
    from market_row_validation import validate_market_row, validate_projection_batch


TABLE_BY_DIVIDEND_TYPE = {
    # 该白名单同时是防误写保护：未知 QMT 模式不能拼接为任意表名。
    "none": "trade_stock_daily_raw",
    "front": "trade_stock_daily_qfq",
    "back": "trade_stock_daily_bfq",
}

RAW_INSERT_SQL = """
-- 原始行情是交易事实；重复下载同一日期时以供应商最新值幂等覆盖。
INSERT INTO trade_stock_daily_raw
    (stock_code, trade_date, open_price, high_price, low_price, close_price,
     volume, amount, pre_close, suspend_flag, data_source,
     rebuild_batch_id, rebuild_source, rebuild_fetched_at, rebuild_fingerprint,
     rebuild_validation_status)
VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, 'valid')
ON DUPLICATE KEY UPDATE
    open_price = VALUES(open_price), high_price = VALUES(high_price),
    low_price = VALUES(low_price), close_price = VALUES(close_price),
    volume = VALUES(volume), amount = VALUES(amount),
    pre_close = VALUES(pre_close), suspend_flag = VALUES(suspend_flag),
    data_source = VALUES(data_source),
    rebuild_batch_id = VALUES(rebuild_batch_id),
    rebuild_source = VALUES(rebuild_source),
    rebuild_fetched_at = VALUES(rebuild_fetched_at),
    rebuild_fingerprint = VALUES(rebuild_fingerprint),
    rebuild_validation_status = VALUES(rebuild_validation_status),
    updated_at = CURRENT_TIMESTAMP
"""

QFQ_INSERT_SQL = """
-- 独立前复权投影；adjustment_asof 记录本行已包含到哪个权益事件版本。
INSERT INTO trade_stock_daily_qfq
    (stock_code, trade_date, open_price, high_price, low_price, close_price,
     volume, amount, turnover_rate, adjustment_asof,
     rebuild_batch_id, rebuild_source, rebuild_fetched_at, rebuild_fingerprint,
     rebuild_validation_status)
VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, 'valid')
ON DUPLICATE KEY UPDATE
    open_price = VALUES(open_price), high_price = VALUES(high_price),
    low_price = VALUES(low_price), close_price = VALUES(close_price),
    volume = VALUES(volume), amount = VALUES(amount),
    turnover_rate = VALUES(turnover_rate),
    adjustment_asof = VALUES(adjustment_asof),
    rebuild_batch_id = VALUES(rebuild_batch_id),
    rebuild_source = VALUES(rebuild_source),
    rebuild_fetched_at = VALUES(rebuild_fetched_at),
    rebuild_fingerprint = VALUES(rebuild_fingerprint),
    rebuild_validation_status = VALUES(rebuild_validation_status),
    refreshed_at = CURRENT_TIMESTAMP
"""

BFQ_INSERT_SQL = """
-- 独立后复权投影；正常新增权益事件通常只需增量写入，历史修订才由任务表回补。
INSERT INTO trade_stock_daily_bfq
    (stock_code, trade_date, open_price, high_price, low_price, close_price,
     volume, amount, turnover_rate, adjustment_asof,
     rebuild_batch_id, rebuild_source, rebuild_fetched_at, rebuild_fingerprint,
     rebuild_validation_status)
VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, 'valid')
ON DUPLICATE KEY UPDATE
    open_price = VALUES(open_price), high_price = VALUES(high_price),
    low_price = VALUES(low_price), close_price = VALUES(close_price),
    volume = VALUES(volume), amount = VALUES(amount),
    turnover_rate = VALUES(turnover_rate),
    adjustment_asof = VALUES(adjustment_asof),
    rebuild_batch_id = VALUES(rebuild_batch_id),
    rebuild_source = VALUES(rebuild_source),
    rebuild_fetched_at = VALUES(rebuild_fetched_at),
    rebuild_fingerprint = VALUES(rebuild_fingerprint),
    rebuild_validation_status = VALUES(rebuild_validation_status),
    refreshed_at = CURRENT_TIMESTAMP
"""

INSERT_SQL_BY_DIVIDEND_TYPE = {
    "none": RAW_INSERT_SQL,
    "front": QFQ_INSERT_SQL,
    "back": BFQ_INSERT_SQL,
}

DEFAULT_WRITE_CHUNK_SIZE = 10000
PROTECTED_OVERLAP_SQL = {
    "raw": "SELECT open_price,high_price,low_price,close_price,volume,amount,pre_close,suspend_flag FROM trade_stock_daily_raw WHERE stock_code=%s AND trade_date=%s FOR UPDATE",
    "qfq": "SELECT open_price,high_price,low_price,close_price,volume,amount,turnover_rate FROM trade_stock_daily_qfq WHERE stock_code=%s AND trade_date=%s FOR UPDATE",
    "hfq": "SELECT open_price,high_price,low_price,close_price,volume,amount,turnover_rate FROM trade_stock_daily_bfq WHERE stock_code=%s AND trade_date=%s FOR UPDATE",
}
REFRESH_REPLAY_SQL = {
    "raw": "SELECT trade_date,open_price,high_price,low_price,close_price,volume,amount,pre_close,suspend_flag FROM trade_stock_daily_raw WHERE stock_code=%s ORDER BY trade_date FOR UPDATE",
    "qfq": "SELECT trade_date,open_price,high_price,low_price,close_price,volume,amount,turnover_rate FROM trade_stock_daily_qfq WHERE stock_code=%s ORDER BY trade_date FOR UPDATE",
    "hfq": "SELECT trade_date,open_price,high_price,low_price,close_price,volume,amount,turnover_rate FROM trade_stock_daily_bfq WHERE stock_code=%s ORDER BY trade_date FOR UPDATE",
}

LATEST_DATE_SQL_BY_DIVIDEND_TYPE = {
    # 每个模式单独取游标，再由采集器选择最早日期以保证三张表日期对齐。
    "none": "SELECT stock_code, MAX(trade_date) AS max_date FROM trade_stock_daily_raw GROUP BY stock_code",
    "front": "SELECT stock_code, MAX(trade_date) AS max_date FROM trade_stock_daily_qfq GROUP BY stock_code",
    "back": "SELECT stock_code, MAX(trade_date) AS max_date FROM trade_stock_daily_bfq GROUP BY stock_code",
}


def _daily_metadata(
    row: dict,
    adjustment_asof: date | None,
    fetched_at: datetime,
) -> tuple[str, str, datetime, str]:
    source = str(row.get("data_source") or "akshare")
    batch_date = adjustment_asof or date.fromisoformat(str(row["trade_date"])[:10])
    batch_id = f"daily-{source}-{batch_date:%Y%m%d}"
    payload = {
        key: row.get(key)
        for key in (
            "stock_code",
            "trade_date",
            "open_price",
            "high_price",
            "low_price",
            "close_price",
            "volume",
            "amount",
            "pre_close",
            "suspend_flag",
            "turnover_rate",
            "data_source",
        )
    }
    payload["adjustment_asof"] = adjustment_asof
    fingerprint = hashlib.sha256(
        json.dumps(payload, sort_keys=True, default=str, separators=(",", ":")).encode(
            "utf-8"
        )
    ).hexdigest()
    return (
        batch_id,
        str(row.get("rebuild_source") or f"{source}_daily"),
        fetched_at,
        fingerprint,
    )


def table_for_mode(dividend_type: str) -> str:
    """返回模式的固定目标表；拒绝未知模式，防止动态 SQL 表名注入/误写。"""
    try:
        return TABLE_BY_DIVIDEND_TYPE[dividend_type]
    except KeyError as exc:
        raise ValueError(f"Unsupported dividend type: {dividend_type}") from exc


def _validate_rows(dividend_type: str, rows: list[dict]) -> None:
    """Reject the complete write when any row could corrupt persisted prices."""
    failures = []
    for row in rows:
        result = validate_market_row(
            row, allow_negative_price=(dividend_type == "front")
        )
        failures.extend(issue for issue in result.issues if issue.severity == "error")
    if failures:
        detail = "; ".join(
            f"{issue.stock_code}/{issue.trade_date}/{issue.field}: {issue.code}"
            for issue in failures[:10]
        )
        if len(failures) > 10:
            detail += f"; ... {len(failures) - 10} more"
        raise ValueError(f"market row validation failed: {detail}")


def get_existing_latest_dates(dividend_type: str) -> dict[str, str]:
    """取得一种模式中每个代码的最新落库日期，供上层决定增量起点。"""
    table_for_mode(dividend_type)
    rows = execute_query(LATEST_DATE_SQL_BY_DIVIDEND_TYPE[dividend_type])
    return {
        row["stock_code"]: row["max_date"].strftime("%Y%m%d")
        for row in rows
        if row["max_date"]
    }


def write_daily_rows(
    dividend_type: str,
    rows: list[dict],
    adjustment_asof: date | None,
) -> int:
    """将同一模式的一批行幂等写入其固定表，返回驱动报告的影响行数。

    原始数据和复权投影刻意使用不同列集：前者保留昨收/停牌事实，后者保留权益事件版本。
    空列表不发 SQL，避免调用方将无行情响应误记为成功写入。
    """
    if not rows:
        return 0
    table_for_mode(dividend_type)
    _validate_rows(dividend_type, rows)
    fetched_at = datetime.now(timezone.utc).replace(tzinfo=None)
    if dividend_type == "none":
        values = [
            (
                row["stock_code"],
                row["trade_date"],
                row["open_price"],
                row["high_price"],
                row["low_price"],
                row["close_price"],
                row["volume"],
                row["amount"],
                row.get("pre_close"),
                row.get("suspend_flag"),
                row.get("data_source", "akshare"),
                *_daily_metadata(row, adjustment_asof, fetched_at),
            )
            for row in rows
        ]
    else:
        values = [
            (
                row["stock_code"],
                row["trade_date"],
                row["open_price"],
                row["high_price"],
                row["low_price"],
                row["close_price"],
                row["volume"],
                row["amount"],
                row.get("turnover_rate"),
                adjustment_asof,
                *_daily_metadata(row, adjustment_asof, fetched_at),
            )
            for row in rows
        ]
    return execute_many(INSERT_SQL_BY_DIVIDEND_TYPE[dividend_type], values)


def _guard_tushare_window(cursor, rows_by_mode, adjustment_asof):
    """Lock existing windows in the write transaction; never mix static snapshots."""
    flat = [row for rows in rows_by_mode.values() for row in rows]
    codes = {row["stock_code"] for row in flat}
    sources = {row.get("rebuild_source") for row in flat}
    if (
        len(codes) != 1
        or len(sources) != 1
        or any(row.get("data_source") != "tushare" for row in flat)
        or not validate_projection_batch(rows_by_mode).is_valid
    ):
        raise ValueError("batch_validation_failed")
    source = next(iter(sources))
    incoming = {
        date.fromisoformat(str(row["trade_date"])[:10]) for row in rows_by_mode["none"]
    }
    stock = source == "ts_stk_factor_pro_v1"
    if source not in {"ts_stk_factor_pro_v1", "ts_fund_ratio_v1"}:
        raise ValueError("batch_validation_failed")
    if (stock and adjustment_asof is not None) or (
        not stock and adjustment_asof != max(incoming)
    ):
        raise ValueError("requires_full_reprojection")
    code = next(iter(codes))
    existing = {}
    lock_sql = {
        "none": "SELECT trade_date,NULL,rebuild_source FROM trade_stock_daily_raw WHERE stock_code=%s ORDER BY trade_date FOR UPDATE",
        "front": "SELECT trade_date,adjustment_asof,rebuild_source FROM trade_stock_daily_qfq WHERE stock_code=%s ORDER BY trade_date FOR UPDATE",
        "back": "SELECT trade_date,adjustment_asof,rebuild_source FROM trade_stock_daily_bfq WHERE stock_code=%s ORDER BY trade_date FOR UPDATE",
    }
    for mode in TABLE_BY_DIVIDEND_TYPE:
        cursor.execute(lock_sql[mode], (code,))
        existing[mode] = list(cursor.fetchall())
    windows = [{row[0] for row in rows} for rows in existing.values()]
    if stock and any(
        row[2] == "ts_stock_ratio_v1"
        for mode in ("front", "back")
        for row in existing[mode]
    ):
        raise ValueError("requires_full_reprojection")
    all_days = set().union(*windows)
    if not all_days:
        return
    must_cover = (
        stock
        or any(window != windows[0] for window in windows)
        or any(row[2] != source for rows in existing.values() for row in rows)
        or any(
            row[1] != adjustment_asof
            for mode in ("front", "back")
            for row in existing[mode]
        )
    )
    if max(incoming) < max(all_days) or (
        must_cover and not all_days.issubset(incoming)
    ):
        raise ValueError("requires_full_reprojection")


def _read_incremental_state(code, *, latest_only=False):
    """Capture a prior state which will be checked again under write locks."""
    conn = get_connection()
    cursor = conn.cursor()
    try:
        rows = []
        for query in (
            "SELECT trade_date,NULL,rebuild_source,rebuild_fetched_at FROM trade_stock_daily_raw WHERE stock_code=%s ORDER BY trade_date",
            "SELECT trade_date,adjustment_asof,rebuild_source,rebuild_fetched_at FROM trade_stock_daily_qfq WHERE stock_code=%s ORDER BY trade_date",
            "SELECT trade_date,adjustment_asof,rebuild_source,rebuild_fetched_at FROM trade_stock_daily_bfq WHERE stock_code=%s ORDER BY trade_date",
        ):
            if latest_only:
                query = query.replace(
                    " FROM ",
                    ",open_price,high_price,low_price,close_price,volume,amount FROM ",
                    1,
                ).replace("ORDER BY trade_date", "ORDER BY trade_date DESC LIMIT 1")
            cursor.execute(query, (code,))
            rows.append(list(cursor.fetchall()))
        return rows
    finally:
        cursor.close()
        conn.close()


def _fund_increment_anchor(factors, previous_date, incoming, stored_anchor):
    from decimal import Decimal, InvalidOperation

    try:
        if not isinstance(stored_anchor, date) or stored_anchor > previous_date:
            raise ValueError("requires_full_reprojection")
        required = {previous_date, *incoming}
        if not required.issubset(factors):
            raise ValueError("requires_full_reprojection")
        values = [Decimal(str(factors[day])) for day in required]
        if any(
            not value.is_finite() or value <= 0 or value != values[0]
            for value in values
        ):
            raise ValueError("requires_full_reprojection")
        return stored_anchor
    except (InvalidOperation, TypeError, KeyError):
        raise ValueError("requires_full_reprojection") from None


def _guard_tushare_increment(
    cursor,
    rows_by_mode,
    adjustment_asof,
    previous_date,
    expected,
    *,
    stock_factors=None,
    fund_factors=None,
):
    """Reject a short append if its observed history changed before taking locks."""
    flat = [row for rows in rows_by_mode.values() for row in rows]
    codes = {row.get("stock_code") for row in flat}
    sources = {row.get("rebuild_source") for row in flat}
    if (
        len(codes) != 1
        or (stock_factors is None and len(sources) != 1)
        or any(row.get("data_source") != "tushare" for row in flat)
        or not validate_projection_batch(rows_by_mode).is_valid
        or len(expected) != 3
    ):
        raise ValueError("requires_full_reprojection")
    source = next(iter(sources)) if stock_factors is None else "ts_stock_ratio_v1"
    incoming = {
        date.fromisoformat(str(row["trade_date"])[:10]) for row in rows_by_mode["none"]
    }
    if (
        source not in {"ts_stk_factor_pro_v1", "ts_fund_ratio_v1", "ts_stock_ratio_v1"}
        or not incoming
        or min(incoming) <= previous_date
        or (source == "ts_stk_factor_pro_v1" and adjustment_asof is not None)
        or (source == "ts_fund_ratio_v1" and adjustment_asof != max(incoming))
    ):
        raise ValueError("requires_full_reprojection")
    if stock_factors is not None:
        from decimal import Decimal, InvalidOperation

        try:
            values = [Decimal(str(value)) for value in stock_factors.values()]
            if (
                {row.get("rebuild_source") for row in rows_by_mode["none"]}
                != {"ts_stock_daily_v1"}
                or any(
                    {row.get("rebuild_source") for row in rows_by_mode[mode]}
                    != {"ts_stock_ratio_v1"}
                    for mode in ("front", "back")
                )
                or previous_date not in stock_factors
                or adjustment_asof not in stock_factors
                or not incoming.issubset(stock_factors)
                or adjustment_asof != max(incoming)
                or not values
                or any(
                    not value.is_finite() or value <= 0 or value != values[0]
                    for value in values
                )
            ):
                raise ValueError("requires_full_reprojection")
        except (InvalidOperation, TypeError):
            raise ValueError("requires_full_reprojection") from None
        try:
            _validate_stock_ratio_candidate(
                rows_by_mode, adjustment_asof, adjustment_asof, stock_factors
            )
        except ValueError:
            raise ValueError("requires_full_reprojection") from None
    code = next(iter(codes))
    queries = (
        "SELECT trade_date,NULL,rebuild_source,rebuild_fetched_at FROM trade_stock_daily_raw WHERE stock_code=%s ORDER BY trade_date FOR UPDATE",
        "SELECT trade_date,adjustment_asof,rebuild_source,rebuild_fetched_at FROM trade_stock_daily_qfq WHERE stock_code=%s ORDER BY trade_date FOR UPDATE",
        "SELECT trade_date,adjustment_asof,rebuild_source,rebuild_fetched_at FROM trade_stock_daily_bfq WHERE stock_code=%s ORDER BY trade_date FOR UPDATE",
    )
    locked = []
    for query in queries:
        if stock_factors is not None:
            query = query.replace(
                " FROM ",
                ",open_price,high_price,low_price,close_price,volume,amount FROM ",
                1,
            ).replace(
                "ORDER BY trade_date FOR UPDATE",
                "ORDER BY trade_date DESC LIMIT 1 FOR UPDATE",
            )
        cursor.execute(query, (code,))
        locked.append(list(cursor.fetchall()))
    windows = [{row[0] for row in rows} for rows in locked]
    if (
        locked != [list(rows) for rows in expected]
        or not windows[0]
        or any(window != windows[0] for window in windows)
        or max(windows[0]) != previous_date
        or any(row[3] is None for rows in locked for row in rows)
        or (
            stock_factors is None
            and any(row[2] != source for rows in locked for row in rows)
        )
        or (
            stock_factors is not None
            and (
                any(
                    row[2] not in {"ts_stk_factor_pro_v1", "ts_stock_daily_v1"}
                    for row in locked[0]
                )
                or any(
                    row[2] != "ts_stock_ratio_v1" for rows in locked[1:] for row in rows
                )
                or len({row[1] for row in locked[1]}) != 1
                or any(
                    not isinstance(row[1], date) or row[1] > previous_date
                    for rows in locked[1:]
                    for row in rows
                )
            )
        )
    ):
        raise ValueError("requires_full_reprojection")
    if fund_factors is not None:
        if source != "ts_fund_ratio_v1" or stock_factors is not None:
            raise ValueError("requires_full_reprojection")
        return _fund_increment_anchor(
            fund_factors, previous_date, incoming, locked[1][-1][1]
        )
    return None


def write_projection_batch(
    rows_by_mode: dict[str, list[dict]], adjustment_asof: date | None
) -> int:
    """Write one instrument's three validated projections atomically."""
    return _write_projection_batch(rows_by_mode, adjustment_asof)


def _write_qfq_refresh_with_increment(
    qfq_rows,
    raw_increment,
    hfq_increment,
    adjustment_asof,
    observed_full_state,
    protected_overlap_digests,
):
    """Atomically refresh qfq while appending only new raw/hfq dates."""
    if (
        len(observed_full_state) != 3
        or any(not rows for rows in observed_full_state)
        or bool(raw_increment) != bool(hfq_increment)
    ):
        raise ValueError("refresh_scope_invalid")
    for mode, rows in (
        ("front", qfq_rows),
        ("none", raw_increment),
        ("back", hfq_increment),
    ):
        if not rows:
            if mode == "front":
                raise ValueError("refresh_scope_invalid")
            continue
        _validate_rows(mode, rows)

    all_rows = qfq_rows + raw_increment + hfq_increment
    codes = {row.get("stock_code") for row in all_rows}
    sources = {row.get("rebuild_source") for row in all_rows}
    if (
        len(codes) != 1
        or len(sources) != 1
        or any(row.get("data_source") != "tushare" for row in all_rows)
        or next(iter(sources), None) not in {"ts_stk_factor_pro_v1", "ts_fund_ratio_v1"}
    ):
        raise ValueError("refresh_scope_invalid")

    code = next(iter(codes))
    source = next(iter(sources))
    dates = {
        mode: {date.fromisoformat(str(row["trade_date"])[:10]) for row in rows}
        for mode, rows in (
            ("qfq", qfq_rows),
            ("raw", raw_increment),
            ("hfq", hfq_increment),
        )
    }
    if (
        any(
            len(dates[mode]) != len(rows)
            for mode, rows in (
                ("qfq", qfq_rows),
                ("raw", raw_increment),
                ("hfq", hfq_increment),
            )
        )
        or any(row.get("stock_code") != code for row in all_rows)
        or dates["raw"] != dates["hfq"]
        or not dates["raw"] <= dates["qfq"]
    ):
        raise ValueError("refresh_scope_invalid")
    stock = source == "ts_stk_factor_pro_v1"
    if (stock and adjustment_asof is not None) or (
        not stock and adjustment_asof != max(dates["qfq"])
    ):
        raise ValueError("refresh_scope_invalid")

    conn = get_connection()
    cursor = conn.cursor()
    fetched_at = datetime.now(timezone.utc).replace(tzinfo=None)
    lock_queries = (
        "SELECT trade_date,NULL,rebuild_source,rebuild_fetched_at FROM trade_stock_daily_raw WHERE stock_code=%s ORDER BY trade_date FOR UPDATE",
        "SELECT trade_date,adjustment_asof,rebuild_source,rebuild_fetched_at FROM trade_stock_daily_qfq WHERE stock_code=%s ORDER BY trade_date FOR UPDATE",
        "SELECT trade_date,adjustment_asof,rebuild_source,rebuild_fetched_at FROM trade_stock_daily_bfq WHERE stock_code=%s ORDER BY trade_date FOR UPDATE",
    )
    try:
        locked = []
        for query in lock_queries:
            cursor.execute(query, (code,))
            locked.append(list(cursor.fetchall()))
        if locked != [list(rows) for rows in observed_full_state]:
            raise ValueError("refresh_state_drift")
        if stock and any(
            row[2] == "ts_stock_ratio_v1" for rows in locked[1:] for row in rows
        ):
            raise ValueError("requires_full_reprojection")
        existing_days = [{row[0] for row in rows} for rows in locked]
        qfq_days = dates["qfq"]
        if any(not days for days in existing_days):
            raise ValueError("refresh_scope_invalid")
        is_replay = (
            qfq_days == existing_days[1]
            and dates["raw"] <= existing_days[0]
            and dates["hfq"] <= existing_days[2]
        )
        if is_replay:
            expected_by_mode = {
                "qfq": qfq_rows,
                "raw": raw_increment,
                "hfq": hfq_increment,
            }
            fields_by_mode = {
                "qfq": (
                    "open_price",
                    "high_price",
                    "low_price",
                    "close_price",
                    "volume",
                    "amount",
                    "turnover_rate",
                ),
                "raw": (
                    "open_price",
                    "high_price",
                    "low_price",
                    "close_price",
                    "volume",
                    "amount",
                    "pre_close",
                    "suspend_flag",
                ),
                "hfq": (
                    "open_price",
                    "high_price",
                    "low_price",
                    "close_price",
                    "volume",
                    "amount",
                    "turnover_rate",
                ),
            }
            replay_matches = True
            for mode, expected_rows in expected_by_mode.items():
                cursor.execute(REFRESH_REPLAY_SQL[mode], (code,))
                stored_rows = {row[0]: row[1:] for row in cursor.fetchall()}
                for row in expected_rows:
                    day = date.fromisoformat(str(row["trade_date"])[:10])
                    stored = stored_rows.get(day)
                    expected = tuple(row.get(field) for field in fields_by_mode[mode])
                    if (
                        stored is None
                        or len(stored) != len(expected)
                        or any(
                            not _same_market_value(left, right)
                            for left, right in zip(stored, expected)
                        )
                    ):
                        if dates["raw"] or dates["hfq"]:
                            raise ValueError("refresh_state_drift")
                        replay_matches = False
                        break
                if not replay_matches:
                    break
            if replay_matches:
                conn.commit()
                return 0
        if (
            qfq_days != existing_days[1] | dates["raw"]
            or (dates["raw"] and min(dates["raw"]) <= max(existing_days[0]))
            or (dates["hfq"] and min(dates["hfq"]) <= max(existing_days[2]))
        ):
            raise ValueError("refresh_scope_invalid")
        for key, expected_digest in protected_overlap_digests.items():
            try:
                mode, day_text = key.split(":", 1)
                day = date.fromisoformat(day_text)
                query = PROTECTED_OVERLAP_SQL[mode]
            except (ValueError, KeyError):
                raise ValueError("refresh_scope_invalid") from None
            cursor.execute(query, (code, day))
            values = cursor.fetchall()
            actual_digest = hashlib.sha256(
                json.dumps(
                    values, sort_keys=True, default=str, separators=(",", ":")
                ).encode()
            ).hexdigest()
            if len(values) != 1 or actual_digest != expected_digest:
                raise ValueError("refresh_state_drift")

        modes = (
            ("front", qfq_rows),
            ("none", raw_increment),
            ("back", hfq_increment),
        )
        affected = 0
        for mode, rows in modes:
            if not rows:
                continue
            if mode == "none":
                values = [
                    (
                        row["stock_code"],
                        row["trade_date"],
                        row["open_price"],
                        row["high_price"],
                        row["low_price"],
                        row["close_price"],
                        row["volume"],
                        row["amount"],
                        row.get("pre_close"),
                        row.get("suspend_flag"),
                        row.get("data_source", "tushare"),
                        *_daily_metadata(row, adjustment_asof, fetched_at),
                    )
                    for row in rows
                ]
            else:
                values = [
                    (
                        row["stock_code"],
                        row["trade_date"],
                        row["open_price"],
                        row["high_price"],
                        row["low_price"],
                        row["close_price"],
                        row["volume"],
                        row["amount"],
                        row.get("turnover_rate"),
                        adjustment_asof,
                        *_daily_metadata(row, adjustment_asof, fetched_at),
                    )
                    for row in rows
                ]
            cursor.executemany(INSERT_SQL_BY_DIVIDEND_TYPE[mode], values)
            affected += len(values)
        conn.commit()
        return affected
    except Exception:
        conn.rollback()
        raise
    finally:
        cursor.close()
        conn.close()


def _same_market_value(left, right) -> bool:
    if left is None or right is None:
        return left is right
    try:
        from decimal import Decimal, InvalidOperation

        return Decimal(str(left)) == Decimal(str(right))
    except InvalidOperation:
        return left == right


def _write_projection_batch(
    rows_by_mode,
    adjustment_asof,
    *,
    incremental_state=None,
    observed_full_state=None,
    stock_factors=None,
    fund_factors=None,
):
    if set(rows_by_mode) != set(TABLE_BY_DIVIDEND_TYPE):
        raise ValueError("all three market projections are required")
    for mode, rows in rows_by_mode.items():
        table_for_mode(mode)
        if not rows:
            raise ValueError(f"empty {mode} market projection")
        _validate_rows(mode, rows)

    conn = get_connection()
    cursor = conn.cursor()
    affected = 0
    fetched_at = datetime.now(timezone.utc).replace(tzinfo=None)
    fund_anchor = None
    try:
        if any(
            row.get("data_source") == "tushare"
            for rows in rows_by_mode.values()
            for row in rows
        ):
            if incremental_state is None:
                _guard_tushare_window(cursor, rows_by_mode, adjustment_asof)
                if observed_full_state is not None:
                    code = rows_by_mode["none"][0]["stock_code"]
                    locked = []
                    for query in (
                        "SELECT trade_date,NULL,rebuild_source,rebuild_fetched_at FROM trade_stock_daily_raw WHERE stock_code=%s ORDER BY trade_date FOR UPDATE",
                        "SELECT trade_date,adjustment_asof,rebuild_source,rebuild_fetched_at FROM trade_stock_daily_qfq WHERE stock_code=%s ORDER BY trade_date FOR UPDATE",
                        "SELECT trade_date,adjustment_asof,rebuild_source,rebuild_fetched_at FROM trade_stock_daily_bfq WHERE stock_code=%s ORDER BY trade_date FOR UPDATE",
                    ):
                        cursor.execute(query, (code,))
                        locked.append(list(cursor.fetchall()))
                    if locked != [list(rows) for rows in observed_full_state]:
                        raise ValueError("requires_full_reprojection")
            else:
                previous_date, observed = incremental_state
                fund_anchor = _guard_tushare_increment(
                    cursor,
                    rows_by_mode,
                    adjustment_asof,
                    previous_date,
                    observed,
                    stock_factors=stock_factors,
                    fund_factors=fund_factors,
                )
        for mode in ("none", "front", "back"):
            rows = rows_by_mode[mode]
            mode_asof = (
                incremental_state[1][1][0][1]
                if stock_factors is not None and mode == "front"
                else fund_anchor
                if fund_anchor is not None and mode == "front"
                else adjustment_asof
            )
            if mode == "none":
                values = [
                    (
                        row["stock_code"],
                        row["trade_date"],
                        row["open_price"],
                        row["high_price"],
                        row["low_price"],
                        row["close_price"],
                        row["volume"],
                        row["amount"],
                        row.get("pre_close"),
                        row.get("suspend_flag"),
                        row.get("data_source", "akshare"),
                        *_daily_metadata(row, adjustment_asof, fetched_at),
                    )
                    for row in rows
                ]
            else:
                values = [
                    (
                        row["stock_code"],
                        row["trade_date"],
                        row["open_price"],
                        row["high_price"],
                        row["low_price"],
                        row["close_price"],
                        row["volume"],
                        row["amount"],
                        row.get("turnover_rate"),
                        mode_asof,
                        *_daily_metadata(row, mode_asof, fetched_at),
                    )
                    for row in rows
                ]
            affected += cursor.executemany(INSERT_SQL_BY_DIVIDEND_TYPE[mode], values)
        conn.commit()
        return affected
    except Exception:
        conn.rollback()
        raise
    finally:
        cursor.close()
        conn.close()


def write_daily_rows_batch(
    dividend_type: str,
    rows: list[dict],
    adjustment_asofs: dict[str, date | None],
    chunk_size: int = DEFAULT_WRITE_CHUNK_SIZE,
) -> int:
    """批量 UPSERT 多只股票的一种价格模式。

    该函数仅供日常增量采集使用。每只股票的 ``adjustment_asof`` 可能不同，不能把
    整个批次误写成同一个权益版本；原始模式不使用该字段。单股票历史刷新仍使用
    :func:`write_daily_rows`，保持调用边界简单。
    """
    if not rows:
        return 0
    if chunk_size <= 0:
        raise ValueError("chunk_size must be greater than zero")
    table_for_mode(dividend_type)
    _validate_rows(dividend_type, rows)
    fetched_at = datetime.now(timezone.utc).replace(tzinfo=None)
    if dividend_type == "none":
        values = [
            (
                row["stock_code"],
                row["trade_date"],
                row["open_price"],
                row["high_price"],
                row["low_price"],
                row["close_price"],
                row["volume"],
                row["amount"],
                row.get("pre_close"),
                row.get("suspend_flag"),
                row.get("data_source", "akshare"),
                *_daily_metadata(
                    row, adjustment_asofs.get(row["stock_code"]), fetched_at
                ),
            )
            for row in rows
        ]
    else:
        values = [
            (
                row["stock_code"],
                row["trade_date"],
                row["open_price"],
                row["high_price"],
                row["low_price"],
                row["close_price"],
                row["volume"],
                row["amount"],
                row.get("turnover_rate"),
                adjustment_asofs.get(row["stock_code"]),
                *_daily_metadata(
                    row, adjustment_asofs.get(row["stock_code"]), fetched_at
                ),
            )
            for row in rows
        ]
    affected = 0
    for offset in range(0, len(values), chunk_size):
        chunk_affected = execute_many(
            INSERT_SQL_BY_DIVIDEND_TYPE[dividend_type],
            values[offset : offset + chunk_size],
        )
        affected += chunk_affected or 0
    return affected


def _validate_stock_track_bases(qfq_asof, hfq_asof, factors):
    """Check anchor equivalence only; full-window verification is still required."""
    from decimal import Decimal, InvalidOperation

    if (
        not isinstance(qfq_asof, date)
        or not isinstance(hfq_asof, date)
        or qfq_asof > hfq_asof
    ):
        raise ValueError("adjustment_basis_invalid")
    try:
        front = Decimal(str(factors[qfq_asof]))
        back = Decimal(str(factors[hfq_asof]))
        if not front.is_finite() or not back.is_finite() or front <= 0 or front != back:
            raise ValueError("adjustment_basis_invalid")
    except (KeyError, TypeError, InvalidOperation) as exc:
        raise ValueError("adjustment_basis_invalid") from exc
    return qfq_asof, hfq_asof


def _validate_stock_ratio_candidate(rows_by_mode, qfq_asof, hfq_asof, factors):
    """Verify candidate tracks and both anchors before the transaction is opened."""
    from .tushare_market_provider import _project_stock_from_raw

    _validate_stock_track_bases(qfq_asof, hfq_asof, factors)
    if set(rows_by_mode) != {"none", "front", "back"}:
        raise ValueError("stock_ratio_candidate_invalid")
    raw = rows_by_mode["none"]
    if not raw or any(
        row.get("data_source") != "tushare"
        or row.get("rebuild_source")
        not in {"ts_stk_factor_pro_v1", "ts_stock_daily_v1"}
        for row in raw
    ):
        raise ValueError("stock_ratio_candidate_invalid")
    expected = _project_stock_from_raw(tuple(raw), factors, hfq_asof)
    for mode in ("front", "back"):
        incoming = rows_by_mode[mode]
        expected_rows = expected.rows_by_mode[mode]
        if len(incoming) != len(expected_rows):
            raise ValueError("stock_ratio_candidate_invalid")
        keyed = {
            (row["stock_code"], str(row["trade_date"])[:10]): row for row in incoming
        }
        if len(keyed) != len(incoming):
            raise ValueError("stock_ratio_candidate_invalid")
        for target in expected_rows:
            actual = keyed.get((target["stock_code"], str(target["trade_date"])[:10]))
            if (
                actual is None
                or actual.get("data_source") != "tushare"
                or actual.get("rebuild_source") != "ts_stock_ratio_v1"
            ):
                raise ValueError("stock_ratio_candidate_invalid")
            for field in (
                "open_price",
                "high_price",
                "low_price",
                "close_price",
                "volume",
                "amount",
            ):
                if not _same_market_value(actual.get(field), target.get(field)):
                    raise ValueError("stock_ratio_candidate_invalid")


_STOCK_RATIO_LOCK_SQL = {
    "none": "SELECT trade_date,open_price,high_price,low_price,close_price,volume,amount,pre_close,suspend_flag,data_source,rebuild_source,rebuild_batch_id,rebuild_fetched_at,rebuild_fingerprint,rebuild_validation_status FROM trade_stock_daily_raw WHERE stock_code=%s ORDER BY trade_date FOR UPDATE",
    "front": "SELECT trade_date,open_price,high_price,low_price,close_price,volume,amount,turnover_rate,adjustment_asof,rebuild_source,rebuild_batch_id,rebuild_fetched_at,rebuild_fingerprint,rebuild_validation_status FROM trade_stock_daily_qfq WHERE stock_code=%s ORDER BY trade_date FOR UPDATE",
    "back": "SELECT trade_date,open_price,high_price,low_price,close_price,volume,amount,turnover_rate,adjustment_asof,rebuild_source,rebuild_batch_id,rebuild_fetched_at,rebuild_fingerprint,rebuild_validation_status FROM trade_stock_daily_bfq WHERE stock_code=%s ORDER BY trade_date FOR UPDATE",
}


def _write_stock_ratio_transaction(rows_by_mode, qfq_asof, hfq_asof, factors, observed):
    """Atomically apply a fully verified stock window after locking its previous rows."""
    _validate_stock_ratio_candidate(rows_by_mode, qfq_asof, hfq_asof, factors)
    if set(observed) != {"none", "front", "back"}:
        raise ValueError("stock_ratio_scope_invalid")
    raw = rows_by_mode["none"]
    code = raw[0]["stock_code"]
    days = {date.fromisoformat(str(r["trade_date"])[:10]) for r in raw}
    existing = {mode: {r[0] for r in observed[mode]} for mode in observed}
    if any(len(existing[m]) != len(observed[m]) for m in observed):
        raise ValueError("stock_ratio_scope_invalid")
    if any(not existing[m].issubset(days) for m in observed):
        raise ValueError("stock_ratio_scope_invalid")
    by_day = {date.fromisoformat(str(r["trade_date"])[:10]): r for r in raw}
    fields = (
        "open_price",
        "high_price",
        "low_price",
        "close_price",
        "volume",
        "amount",
        "pre_close",
        "suspend_flag",
        "data_source",
        "rebuild_source",
    )
    for old in observed["none"]:
        row = by_day[old[0]]
        if any(
            not _same_market_value(value, row.get(field))
            for field, value in zip(fields, old[1:])
        ):
            raise ValueError("stock_ratio_raw_changed")
    for mode in ("front", "back"):
        incoming = {
            date.fromisoformat(str(row["trade_date"])[:10]): row
            for row in rows_by_mode[mode]
        }
        for old in observed[mode]:
            if old[7] is not None and not _same_market_value(
                old[7], incoming[old[0]].get("turnover_rate")
            ):
                raise ValueError("stock_ratio_turnover_changed")
    conn = get_connection()
    cursor = conn.cursor()
    fetched_at = datetime.now(timezone.utc).replace(tzinfo=None)
    try:
        for mode in ("none", "front", "back"):
            cursor.execute(_STOCK_RATIO_LOCK_SQL[mode], (code,))
            if list(cursor.fetchall()) != list(observed[mode]):
                raise ValueError("stock_ratio_state_drift")
        affected = 0
        for mode in ("none", "front", "back"):
            rows = [
                r
                for r in rows_by_mode[mode]
                if mode != "none"
                or date.fromisoformat(str(r["trade_date"])[:10]) not in existing["none"]
            ]
            asof = qfq_asof if mode == "front" else hfq_asof
            previous_rows = {row[0]: row for row in observed[mode]}
            values = []
            for row in rows:
                if mode != "none":
                    previous = previous_rows.get(
                        date.fromisoformat(str(row["trade_date"])[:10])
                    )
                    candidate = tuple(
                        row.get(field)
                        for field in (
                            "open_price",
                            "high_price",
                            "low_price",
                            "close_price",
                            "volume",
                            "amount",
                            "turnover_rate",
                        )
                    ) + (asof, row.get("rebuild_source"))
                    if previous is not None:
                        old_values = previous[1:8]
                        same_values = all(
                            _same_market_value(left, right)
                            for left, right in zip(old_values, candidate[:7])
                        )
                        same_source = previous[9] == row.get("rebuild_source")
                        equivalent_asof = mode == "back" or previous[8] == asof
                        if same_values and same_source and equivalent_asof:
                            continue
                common = (
                    row["stock_code"],
                    row["trade_date"],
                    row["open_price"],
                    row["high_price"],
                    row["low_price"],
                    row["close_price"],
                    row["volume"],
                    row["amount"],
                )
                if mode == "none":
                    values.append(
                        (
                            *common,
                            row.get("pre_close"),
                            row.get("suspend_flag"),
                            row["data_source"],
                            *_daily_metadata(row, asof, fetched_at),
                        )
                    )
                else:
                    values.append(
                        (
                            *common,
                            row.get("turnover_rate"),
                            asof,
                            *_daily_metadata(row, asof, fetched_at),
                        )
                    )
            if values:
                cursor.executemany(INSERT_SQL_BY_DIVIDEND_TYPE[mode], values)
                affected += len(values)
        conn.commit()
        return affected
    except Exception:
        conn.rollback()
        raise
    finally:
        cursor.close()
        conn.close()


def _read_stock_ratio_state(code):
    """Read all protected fields; the write transaction must re-lock and compare."""
    import re

    if not isinstance(code, str) or not re.fullmatch(r"\d{6}\.(SH|SZ|BJ)", code):
        raise ValueError("stock_ratio_scope_invalid")
    conn = get_connection()
    cursor = conn.cursor()
    try:
        state = {}
        for mode in ("none", "front", "back"):
            cursor.execute(
                _STOCK_RATIO_LOCK_SQL[mode].removesuffix(" FOR UPDATE"), (code,)
            )
            state[mode] = list(cursor.fetchall())
        return state
    finally:
        cursor.close()
        conn.close()

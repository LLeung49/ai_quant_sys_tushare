"""Return-regression fit of ETFs to an SW2 sector close series."""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date, datetime

import pandas as pd


@dataclass(frozen=True)
class ReturnExposureResult:
    etf_code: str
    corr: float
    beta: float
    r_squared: float
    residual_vol: float
    sector_fit_score: float
    sample_count: int
    confidence_status: str
    window_start_date: date | None = None
    window_end_date: date | None = None
    price_as_of_date: date | None = None


@dataclass(frozen=True)
class ReturnExposureFailure:
    etf_code: str
    failure_reason: str


def assess_return_exposure(
    etf_closes: Mapping[str, pd.Series],
    sector_close: pd.Series,
    window: int = 60,
    min_samples: int = 50,
) -> tuple[list[ReturnExposureResult], list[ReturnExposureFailure]]:
    """Calculate auditable ETF/sector return fits, retaining rejected ETFs."""

    if window < 1 or min_samples < 1:
        raise ValueError("window and min_samples must be positive")
    effective_min_samples = max(50, min_samples)

    sector = _recent_close(sector_close, window)
    sector_reason = _close_failure(sector)
    results: list[ReturnExposureResult] = []
    failures: list[ReturnExposureFailure] = []

    for raw_code, raw_close in etf_closes.items():
        code = str(raw_code)
        etf = _recent_close(raw_close, window)
        reason = _close_failure(etf)
        if reason:
            failures.append(ReturnExposureFailure(code, reason))
            continue
        if sector_reason:
            failures.append(ReturnExposureFailure(code, sector_reason))
            continue
        if sector.index[-1] not in etf.index:
            failures.append(ReturnExposureFailure(code, "stale_price_data"))
            continue

        aligned_closes = pd.concat(
            [etf.rename("etf"), sector.rename("sector")],
            axis=1,
            join="outer",
            sort=False,
        ).reindex(sector.index)
        common = aligned_closes.notna().all(axis=1)
        trailing_start = len(common) - 1
        while trailing_start >= 0 and bool(common.iloc[trailing_start]):
            trailing_start -= 1
        consecutive_closes = aligned_closes.iloc[trailing_start + 1 :]
        aligned = consecutive_closes.pct_change(fill_method=None).iloc[1:].dropna()
        if any(_return_failure(aligned[column]) for column in ("etf", "sector")):
            failures.append(ReturnExposureFailure(code, "nonfinite_return_data"))
            continue

        sample_count = len(aligned)
        if sample_count < effective_min_samples:
            reason = (
                "insufficient_consecutive_common_returns"
                if int(common.sum()) >= effective_min_samples + 1
                else "insufficient_common_returns"
            )
            failures.append(ReturnExposureFailure(code, reason))
            continue

        x = aligned["sector"]
        y = aligned["etf"]
        variance = float(((x - x.mean()) ** 2).mean())
        if not math.isfinite(variance) or variance == 0.0:
            failures.append(ReturnExposureFailure(code, "zero_sector_return_variance"))
            continue
        etf_variance = float(((y - y.mean()) ** 2).mean())
        if not math.isfinite(etf_variance) or etf_variance == 0.0:
            failures.append(ReturnExposureFailure(code, "zero_etf_return_variance"))
            continue
        covariance = float(((x - x.mean()) * (y - y.mean())).mean())
        beta = covariance / variance
        corr = float(x.corr(y))
        if not all(math.isfinite(value) for value in (beta, corr)):
            failures.append(ReturnExposureFailure(code, "nonfinite_regression_output"))
            continue
        r_squared = corr**2
        alpha = float(y.mean() - beta * x.mean())
        residual = y - (alpha + beta * x)
        residual_vol = float(residual.std(ddof=0) * math.sqrt(252.0))
        if not math.isfinite(residual_vol):
            failures.append(ReturnExposureFailure(code, "nonfinite_regression_output"))
            continue
        score = max(beta, 0.0) * max(corr, 0.0) * r_squared / (1.0 + residual_vol)
        results.append(
            ReturnExposureResult(
                etf_code=code,
                corr=corr,
                beta=beta,
                r_squared=r_squared,
                residual_vol=residual_vol,
                sector_fit_score=score,
                sample_count=sample_count,
                confidence_status=(
                    "qualified"
                    if beta > 0 and corr > 0 and r_squared >= 0.25
                    else "low_confidence"
                ),
                window_start_date=_index_date(consecutive_closes.index[0]),
                window_end_date=_index_date(consecutive_closes.index[-1]),
                price_as_of_date=_index_date(consecutive_closes.index[-1]),
            )
        )

    results.sort(
        key=lambda item: (-item.sector_fit_score, -item.r_squared, item.etf_code)
    )
    failures.sort(key=lambda item: (item.etf_code, item.failure_reason))
    return results, failures


def _recent_close(close: pd.Series, window: int) -> pd.Series:
    if not isinstance(close, pd.Series):
        return pd.Series(dtype=float)
    return pd.to_numeric(close.sort_index().tail(window + 1), errors="coerce")


def _close_failure(close: pd.Series) -> str | None:
    if close.empty or close.isna().any() or not close.map(math.isfinite).all():
        return "nonfinite_close_data"
    return None


def _return_failure(returns: pd.Series) -> bool:
    return bool(returns.isna().any() or not returns.map(math.isfinite).all())


def _index_date(value: object) -> date | None:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if isinstance(value, pd.Timestamp):
        return value.date()
    return None


def assess(etf_closes, sector_close):
    """Apply stricter input checks, then use the fixed legacy regression."""

    def positive(value):
        try:
            return math.isfinite(float(value)) and float(value) > 0
        except (TypeError, ValueError, OverflowError):
            return False

    if not isinstance(sector_close, pd.Series) or sector_close.index.has_duplicates:
        return [], [("sector", "invalid_dates")]
    if sector_close.empty or not sector_close.map(positive).all():
        return [], [("sector", "invalid_price")]
    clean = {}
    rejected = []
    for code, series in etf_closes.items():
        if not isinstance(series, pd.Series) or series.index.has_duplicates:
            rejected.append((code, "invalid_dates"))
        elif series.empty or not series.map(positive).all():
            rejected.append((code, "invalid_price"))
        else:
            clean[code] = series
    result, failures = assess_return_exposure(clean, sector_close)
    return result[:3], rejected + [(x.etf_code, x.failure_reason) for x in failures]


DATASET = "tushare_local_sw2_etf_v1"


def is_etf_security(security):
    return security.get("asset_type") == "exchange_etf"


def trailing_common_dates(calendar, sector, etf):
    start = len(calendar)
    while start and calendar[start - 1] in sector and calendar[start - 1] in etf:
        start -= 1
    return calendar[start:]


def plan_digest(plan):
    import hashlib
    import json

    data = {
        key: value
        for key, value in plan.items()
        if key not in ("plan_digest", "mapping_table")
    }
    return hashlib.sha256(
        json.dumps(data, sort_keys=True, ensure_ascii=False).encode()
    ).hexdigest()


def validate_plan_digest(plan, expected):
    if expected and plan_digest(plan) != expected:
        raise ValueError("plan_digest_mismatch")


def load_inventory_files(target):
    import json
    from pathlib import Path

    root = Path(__file__).resolve().parents[3]
    day = str(target)
    manifests = sorted((root / "data/market_universe").glob(f"universe_{day}_*.json"))
    reports = sorted((root / "outputs").glob(f"market_update_{day}_*.json"))
    if len(manifests) != 1 or len(reports) != 1:
        raise ValueError("universe_or_report_ambiguous_or_missing")
    manifest = json.loads(manifests[0].read_text())
    report = json.loads(reports[0].read_text())
    if (
        manifest.get("target_date") != day
        or manifest.get("provider") != "tushare"
        or manifest.get("quality", {}).get("status") != "passed"
        or report.get("target_date") != day
    ):
        raise ValueError("universe_or_report_invalid")
    statuses = {r["security_code"]: r["status"] for r in report["securities"]}
    codes = {
        code for code, data in manifest["securities"].items() if is_etf_security(data)
    }
    eligible = {
        code for code in codes if statuses.get(code) in ("updated", "unchanged")
    }
    return eligible, {
        "universe_file": manifests[0].name,
        "observed_at_utc": manifest.get("observed_at_utc"),
        "report_file": reports[0].name,
        "etfs_total": len(codes),
        "etfs_excluded_status": len(codes - eligible),
    }


def preview(target, connection):
    """Read only from an already connected database and calculate a bounded plan."""
    from collections import Counter, defaultdict
    import numpy as np
    import pymysql

    eligible, inventory = load_inventory_files(target)
    with connection.cursor(pymysql.cursors.DictCursor) as cur:
        cur.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ")
        cur.execute("SET TRANSACTION READ ONLY")
        cur.execute("START TRANSACTION WITH CONSISTENT SNAPSHOT")
        cur.execute(
            "SELECT DISTINCT trade_date FROM trade_sector_daily WHERE sector_level=2 AND classification_version='SW2021' AND data_source='tushare_sw_daily_v1' AND trade_date<=%s ORDER BY trade_date DESC LIMIT 61",
            (target,),
        )
        dates = sorted(row["trade_date"] for row in cur.fetchall())
        if not dates or dates[-1] != target:
            raise ValueError("target_sector_date_missing")
        cur.execute(
            "SELECT sector_code,sector_name,trade_date,close_idx,coverage_status FROM trade_sector_daily WHERE sector_level=2 AND classification_version='SW2021' AND data_source='tushare_sw_daily_v1' AND trade_date BETWEEN %s AND %s ORDER BY sector_code,trade_date",
            (dates[0], target),
        )
        sectors = defaultdict(list)
        for row in cur.fetchall():
            sectors[(row["sector_code"], row["sector_name"])].append(row)
        cur.execute(
            "SELECT stock_code,trade_date,close_price,rebuild_source,rebuild_validation_status,adjustment_asof FROM trade_stock_daily_qfq WHERE trade_date BETWEEN %s AND %s ORDER BY stock_code,trade_date",
            (dates[0], target),
        )
        rows = defaultdict(list)
        for row in cur.fetchall():
            if row["stock_code"] in eligible:
                rows[row["stock_code"]].append(row)
        cur.execute(
            "SELECT COLUMN_NAME,DATA_TYPE,COLUMN_TYPE,IS_NULLABLE FROM information_schema.columns WHERE table_schema=DATABASE() AND table_name='trade_sector_etf_map'"
        )
        columns = {row["COLUMN_NAME"].lower(): row for row in cur.fetchall()}
        existing = []
        if columns:
            import re
            from pathlib import Path

            ddl = (
                Path(__file__).resolve().parents[3] / "sql/008_sector_etf_map.mysql.sql"
            ).read_text()
            definitions = re.findall(
                r"^\s{4}([a-z][a-z0-9_]*)\s+((?:BIGINT|TINYINT|SMALLINT|VARCHAR|DATETIME|DATE|DECIMAL|ENUM)(?:\([^\n]*?\))?)([^\n]*)",
                ddl,
                re.MULTILINE | re.IGNORECASE,
            )
            required = {
                name.lower(): (
                    typ.lower().replace(" ", ""),
                    "NOT NULL" not in tail.upper(),
                )
                for name, typ, tail in definitions
            }
            if not required.keys() <= columns.keys() or any(
                re.sub(
                    r"^(bigint|tinyint|smallint)\(\d+\)$",
                    r"\1",
                    columns[k]["COLUMN_TYPE"].lower().replace(" ", ""),
                )
                != typ
                or (columns[k]["IS_NULLABLE"] == "YES") != nullable
                for k, (typ, nullable) in required.items()
            ):
                raise ValueError("mapping_schema_incompatible")
            cur.execute(
                "SELECT INDEX_NAME,COLUMN_NAME,SEQ_IN_INDEX,NON_UNIQUE FROM information_schema.statistics WHERE table_schema=DATABASE() AND table_name='trade_sector_etf_map' ORDER BY INDEX_NAME,SEQ_IN_INDEX"
            )
            indexes = defaultdict(list)
            for index in cur.fetchall():
                indexes[index["INDEX_NAME"]].append(
                    (index["COLUMN_NAME"].lower(), index["NON_UNIQUE"])
                )
            if indexes.get("uk_sector_etf_map") != [
                (c, 0)
                for c in (
                    "sector_level",
                    "sector_name",
                    "etf_code",
                    "mapping_type",
                    "effective_from",
                )
            ] or [x[0] for x in indexes.get("idx_sector_etf_effective", [])] != [
                "sector_level",
                "sector_name",
                "effective_from",
                "effective_to",
            ]:
                raise ValueError("mapping_schema_incompatible")
            cur.execute(
                "SELECT * FROM trade_sector_etf_map WHERE sector_level=2 AND mapping_type IN ('return_exposure_derived','return_mapping_quality_failure') ORDER BY sector_name,effective_from,etf_code"
            )
            existing = [
                {
                    k: v
                    if v is None or isinstance(v, (str, int, float, bool))
                    else str(v)
                    for k, v in row.items()
                }
                for row in cur.fetchall()
            ]
    connection.rollback()
    excluded = Counter()
    etfs = {}
    for code in sorted(eligible):
        items = rows.get(code, [])
        if not items or items[-1]["trade_date"] != target:
            excluded["target_price_missing"] += 1
            continue
        if any(
            r["rebuild_source"] != "ts_fund_ratio_v1"
            or r["rebuild_validation_status"] != "valid"
            for r in items
        ):
            excluded["invalid_source_or_quality"] += 1
            continue
        bases = {r["adjustment_asof"] for r in items}
        if None in bases or len(bases) != 1:
            excluded["mixed_or_missing_anchor"] += 1
            continue
        try:
            v = {r["trade_date"]: float(r["close_price"]) for r in items}
            if any(not math.isfinite(x) or x <= 0 for x in v.values()):
                raise ValueError
        except (ValueError, TypeError):
            excluded["invalid_price"] += 1
            continue
        etfs[code] = (v, next(iter(bases)))
    results = []
    errors = Counter()
    for (code, name), sector_rows in sectors.items():
        if code in {"801078.SI", "801890.SI"}:
            errors["isolated_sector"] += 1
            continue
        values = {r["trade_date"]: float(r["close_idx"]) for r in sector_rows}
        if target not in values or any(
            not math.isfinite(v) or v <= 0 for v in values.values()
        ):
            errors["invalid_or_missing_sector"] += 1
            continue
        candidates = []
        for etf_code, (etf_values, anchor) in etfs.items():
            ds = trailing_common_dates(dates, values, etf_values)
            if len(ds) < 51:
                errors["insufficient_common_returns"] += 1
                continue
            xs = np.array([values[d] for d in ds])
            ys = np.array([etf_values[d] for d in ds])
            x = xs[1:] / xs[:-1] - 1
            y = ys[1:] / ys[:-1] - 1
            variance = np.mean((x - x.mean()) ** 2)
            yvar = np.mean((y - y.mean()) ** 2)
            if variance == 0 or yvar == 0:
                errors["zero_variance"] += 1
                continue
            beta = float(np.mean((x - x.mean()) * (y - y.mean())) / variance)
            corr = float(np.corrcoef(x, y)[0, 1])
            r2 = corr * corr
            residual = y - (y.mean() - beta * x.mean() + beta * x)
            vol = float(np.std(residual) * np.sqrt(252))
            score = max(beta, 0) * max(corr, 0) * r2 / (1 + vol)
            candidates.append(
                {
                    "etf_code": etf_code,
                    "corr": corr,
                    "beta": beta,
                    "r_squared": r2,
                    "residual_vol": vol,
                    "sector_fit_score": score,
                    "sample_count": len(x),
                    "confidence_status": "qualified"
                    if beta > 0 and corr > 0 and r2 >= 0.25
                    else "low_confidence",
                    "window_start_date": str(ds[0]),
                    "window_end_date": str(target),
                    "adjustment_asof": str(anchor),
                }
            )
        candidates.sort(
            key=lambda x: (-x["sector_fit_score"], -x["r_squared"], x["etf_code"])
        )
        results.append(
            {
                "sector_code": code,
                "sector_name": name,
                "coverage_status": sector_rows[-1]["coverage_status"],
                "mappings": candidates[:3],
            }
        )
    plan = {
        "target": str(target),
        "dataset": DATASET,
        "source_provider": DATASET,
        "price_source": DATASET,
        "etf_physical_source": "ts_fund_ratio_v1",
        "sector_physical_source": "tushare_sw_daily_v1",
        "sector_adjustment_asof": "not_applicable",
        "window_start": str(dates[0]),
        "universe": inventory,
        "eligible_etfs": len(etfs),
        "etf_adjustment_asof": {k: str(v[1]) for k, v in etfs.items()},
        "etf_exclusions": dict(excluded),
        "sector_count": len(results),
        "mapping_count": sum(len(r["mappings"]) for r in results),
        "failure_events": sum(not r["mappings"] for r in results),
        "pair_exclusions": dict(errors),
        "mapping_table": "existing" if columns else "missing",
        "existing_events": existing,
        "sectors": results,
    }
    plan["plan_digest"] = plan_digest(plan)
    return plan


def persist_sector(connection, target, event):
    """Replace one date event atomically, preserving other event dates."""
    import hashlib
    from datetime import timedelta

    name = event["sector_name"]
    config = hashlib.sha256(b"sw2_return_regression_v1:60:50").hexdigest()
    try:
        with connection.cursor() as cur:
            cur.execute(
                "SELECT id FROM trade_sector_etf_map WHERE sector_level=2 AND sector_name=%s AND mapping_type IN ('return_exposure_derived','return_mapping_quality_failure') FOR UPDATE",
                (name,),
            )
            cur.execute(
                "DELETE FROM trade_sector_etf_map WHERE sector_level=2 AND sector_name=%s AND effective_from=%s AND mapping_type IN ('return_exposure_derived','return_mapping_quality_failure')",
                (name, target),
            )
            mappings = event["mappings"]
            items = mappings or [{"etf_code": "__NO_QUALIFIED_ETF__"}]
            for rank, item in enumerate(items, 1):
                failed = not mappings
                values = (
                    2,
                    name,
                    item["etf_code"],
                    "return_mapping_quality_failure"
                    if failed
                    else "return_exposure_derived",
                    "sw2_return_regression_v1",
                    int(rank == 1 and not failed),
                    target,
                    None,
                    target,
                    DATASET,
                    0,
                    0,
                    "sw2_return_regression_v1",
                    config,
                    0 if failed else rank,
                    "current_mapping",
                    "failed" if failed else "qualified",
                    "no_return_exposure_with_sufficient_observations"
                    if failed
                    else None,
                    60,
                    item.get("window_start_date"),
                    item.get("window_end_date"),
                    item.get("sample_count"),
                    item.get("corr"),
                    item.get("beta"),
                    item.get("r_squared"),
                    item.get("residual_vol"),
                    item.get("sector_fit_score"),
                    item.get("confidence_status"),
                    DATASET,
                    target,
                    "tushare_market_universe",
                )
                cur.execute(
                    """INSERT INTO trade_sector_etf_map (sector_level,sector_name,etf_code,mapping_type,mapping_method,is_primary,effective_from,effective_to,source_as_of_date,source_provider,exposure_weight,coverage_ratio,mapping_version,config_hash,rank_no,membership_asof_mode,quality_status,failure_reason,lookback_trading_days,window_start_date,window_end_date,sample_count,corr,beta,r_squared,residual_vol,sector_fit_score,confidence_status,price_source,price_as_of_date,universe_source) VALUES ("""
                    + ",".join(["%s"] * len(values))
                    + ")",
                    values,
                )
            cur.execute(
                "SELECT DISTINCT effective_from FROM trade_sector_etf_map WHERE sector_level=2 AND sector_name=%s AND mapping_type IN ('return_exposure_derived','return_mapping_quality_failure') ORDER BY effective_from",
                (name,),
            )
            dates = [row[0] for row in cur.fetchall()]
            for i, day in enumerate(dates):
                end = dates[i + 1] - timedelta(days=1) if i + 1 < len(dates) else None
                cur.execute(
                    "UPDATE trade_sector_etf_map SET effective_to=%s WHERE sector_level=2 AND sector_name=%s AND effective_from=%s AND mapping_type IN ('return_exposure_derived','return_mapping_quality_failure')",
                    (end, name, day),
                )
        connection.commit()
        return len(items)
    except Exception:
        connection.rollback()
        raise

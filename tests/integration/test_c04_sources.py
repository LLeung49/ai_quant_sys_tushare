"""C04 legacy scanner against physical tables in the isolated test schema."""

from datetime import date, timedelta
import importlib.util
import json
from pathlib import Path

import pandas as pd
import pytest
from test_c01_mysql import database  # noqa: F401

pytestmark = pytest.mark.mysql
ROOT = Path(__file__).resolve().parents[2]


def test_legacy_scanner_loads_stock_and_etf_from_qfq_as_of_target(
    database,  # noqa: F811
):
    connection, _ = database
    cases = json.loads(
        (ROOT / "tests/fixtures/c04/macd_scanner_cases.json").read_text()
    )
    target = date(2026, 9, 18)
    with connection.cursor() as cursor:
        for case in cases:
            dates = pd.bdate_range(end=target, periods=len(case["close"]))
            for day, close, volume in zip(
                dates, case["close"], case["volume"], strict=True
            ):
                cursor.execute(
                    """INSERT INTO trade_stock_daily_qfq
                    (stock_code, trade_date, open_price, high_price, low_price, close_price,
                     volume, amount, rebuild_batch_id, rebuild_source, rebuild_fingerprint,
                     rebuild_validation_status) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                    (
                        case["security_code"],
                        day.date(),
                        close,
                        close,
                        close,
                        close,
                        volume,
                        10000,
                        "integration",
                        "fixture",
                        "a" * 64,
                        "valid",
                    ),
                )
            cursor.execute(
                """INSERT INTO trade_stock_daily_qfq
                (stock_code, trade_date, open_price, high_price, low_price, close_price,
                 volume, amount, rebuild_batch_id, rebuild_source, rebuild_fingerprint,
                 rebuild_validation_status) VALUES (%s,%s,1,1,1,1,1,1,%s,%s,%s,%s)""",
                (
                    case["security_code"],
                    target + timedelta(days=1),
                    "future",
                    "fixture",
                    "b" * 64,
                    "valid",
                ),
            )
    connection.commit()
    spec = importlib.util.spec_from_file_location(
        "legacy_c04_mysql", ROOT / "src/pattern_detection/10-MACD全市场扫描选股.py"
    )
    scanner = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(scanner)
    frames = scanner.batch_load_recent(days_back=120, end_date=str(target))
    assert set(frames) == {case["security_code"] for case in cases}
    for case in cases:
        frame = frames[case["security_code"]]
        assert len(frame) == len(case["close"])
        assert frame.index[-1].date() == target
        assert frame["close"].tolist() == case["close"]
        passed, details = scanner.step1_filter_macd_momentum_trend(frame)
        assert passed is True
        assert details == case["expected"]


def test_formal_scanner_reads_physical_qfq_with_controlled_factor(
    database,  # noqa: F811
    monkeypatch,
    tmp_path,
):
    """Physical SQL and vendor-boundary test; no live provider call."""
    connection, _ = database
    cases = json.loads(
        (ROOT / "tests/fixtures/c04/macd_scanner_cases.json").read_text()
    )
    target = date(2026, 9, 18)
    dates = pd.bdate_range(end=target, periods=len(cases[0]["close"]))
    with connection.cursor() as cursor:
        for case in cases:
            source = (
                "ts_stk_factor_pro_v1"
                if case["security_code"] == "600519.SH"
                else "ts_fund_ratio_v1"
            )
            for day, close, volume in zip(
                dates, case["close"], case["volume"], strict=True
            ):
                cursor.execute(
                    """INSERT INTO trade_stock_daily_qfq
                    (stock_code, trade_date, open_price, high_price, low_price, close_price,
                     volume, amount, rebuild_batch_id, rebuild_source, rebuild_fingerprint,
                     rebuild_validation_status) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                    (
                        case["security_code"],
                        day.date(),
                        close,
                        close,
                        close,
                        close,
                        volume,
                        10000,
                        "integration",
                        source,
                        "a" * 64,
                        "valid",
                    ),
                )
    connection.commit()
    spec = importlib.util.spec_from_file_location(
        "formal_c04_mysql", ROOT / "src/pattern_detection/10-MACD全市场扫描选股.py"
    )
    scanner = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(scanner)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(
        scanner.market_universe,
        "_read_universe_snapshot",
        lambda day: {
            "securities": {
                "600519.SH": {"asset_type": "a_share", "name": "测试股票"},
                "510300.SH": {"asset_type": "exchange_etf", "name": "测试ETF"},
            },
            "quality": {"status": "passed"},
            "observed_at_utc": "2026-09-18T08:00:00+00:00",
        },
    )

    class ControlledFactor:
        def request(self, api_name, parameters, fields):
            assert api_name == "stk_factor_pro"
            day = pd.to_datetime(parameters["trade_date"]).date()
            idx = list(dates.date).index(day)
            dif = 1.1 if day == target else 0.9
            return {
                "fields": list(fields),
                "items": [
                    [
                        "600519.SH",
                        day.strftime("%Y%m%d"),
                        cases[0]["close"][idx],
                        2 * (dif - 1),
                        dif,
                        1.0,
                    ]
                ],
            }

    monkeypatch.setattr(scanner, "TushareTransport", ControlledFactor)
    result = scanner.scan_macd_market(scanner.MacdScannerRequest(target))
    assert (result.status, result.selected_count, result.scanned_count) == (
        "complete",
        2,
        2,
    )
    assert result.stock_csv and result.etf_csv and result.report_path
    assert pd.read_csv(result.stock_csv).loc[0, "代码"] == "600519.SH"
    assert pd.read_csv(result.etf_csv).loc[0, "代码"] == "510300.SH"


@pytest.mark.akshare
@pytest.mark.tushare
def test_existing_project_source_samples_legacy_macd_comparison():
    """Read finite existing samples; do not request data or change either schema."""
    import math

    import pymysql

    from data_ingestion import db_config

    spec = importlib.util.spec_from_file_location(
        "legacy_c04_source_comparison",
        ROOT / "src/pattern_detection/10-MACD全市场扫描选股.py",
    )
    scanner = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(scanner)
    options = db_config._connection_options()
    frames = {}
    for source, schema in (
        ("AKShare", "ai_quant_sys_tushare_akshare_baseline"),
        ("TuShare", "ai_quant_sys_tushare"),
    ):
        connection = pymysql.connect(**{**options, "database": schema})
        try:
            with connection.cursor(pymysql.cursors.DictCursor) as cursor:
                cursor.execute("START TRANSACTION READ ONLY")
                for code in ("600519.SH", "510300.SH"):
                    cursor.execute(
                        """SELECT trade_date, open_price, high_price, low_price,
                                  close_price, volume
                           FROM trade_stock_daily_qfq
                           WHERE stock_code=%s AND trade_date<=%s
                           ORDER BY trade_date DESC LIMIT 120""",
                        (code, date(2026, 9, 18)),
                    )
                    rows = cursor.fetchall()
                    assert len(rows) == 120, (source, code, len(rows))
                    frame = pd.DataFrame(rows).sort_values("trade_date")
                    assert frame.trade_date.is_unique
                    assert frame.trade_date.iloc[-1] == date(2026, 9, 18)
                    frame = frame.set_index("trade_date").astype(float)
                    frame.columns = ["open", "high", "low", "close", "volume"]
                    assert all(math.isfinite(value) for value in frame.to_numpy().flat)
                    passed, details = scanner.step1_filter_macd_momentum_trend(frame)
                    frames[source, code] = frame
                    print(
                        f"{source} {code}: rows=120, matched={passed}, details={details}"
                    )
        finally:
            connection.rollback()
            connection.close()

    for code in ("600519.SH", "510300.SH"):
        comparison = pd.concat(
            [
                frames["AKShare", code].close.rename("a"),
                frames["TuShare", code].close.rename("b"),
            ],
            axis=1,
            join="inner",
        )
        assert len(comparison) == 120
        difference = (comparison.a - comparison.b).abs()
        print(
            f"{code}: common_days=120, max_close_difference={difference.max():.6f}, "
            f"last_close_difference={difference.iloc[-1]:.6f}"
        )

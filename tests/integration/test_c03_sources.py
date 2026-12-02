"""Physical MySQL radar query in the dedicated, explicitly empty test schema."""

from datetime import date, timedelta
import importlib.util
import json
from pathlib import Path
import sys

import pytest
from test_c01_mysql import database  # noqa: F401

from data_ingestion import market_universe

pytestmark = pytest.mark.mysql


def test_radar_reads_real_qfq_table_and_stops_at_target(
    database,  # noqa: F811
    monkeypatch,
    tmp_path,
):
    connection, _ = database
    fixture = json.loads(
        (
            Path(__file__).parents[1] / "fixtures/c03/pattern_positive_cases.json"
        ).read_text()
    )
    rows = fixture["cases"]["CDLHAMMER"]["rows"]
    target = date(2026, 9, 18)
    codes = ("600519.SH", "510300.SH")
    with connection.cursor() as cursor:
        for code in codes:
            for i, values in enumerate(rows):
                day = target - timedelta(days=len(rows) - i - 1)
                cursor.execute(
                    """INSERT INTO trade_stock_daily_qfq
                    (stock_code, trade_date, open_price, high_price, low_price, close_price,
                     volume, amount, rebuild_batch_id, rebuild_source, rebuild_fingerprint,
                     rebuild_validation_status) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                    (
                        code,
                        day,
                        *values,
                        10000,
                        "integration",
                        "fixture",
                        "a" * 64,
                        "valid",
                    ),
                )
            # The future row must not contaminate the target-day result.
            cursor.execute(
                """INSERT INTO trade_stock_daily_qfq
                (stock_code, trade_date, open_price, high_price, low_price, close_price,
                 volume, amount, rebuild_batch_id, rebuild_source, rebuild_fingerprint,
                 rebuild_validation_status) VALUES (%s,%s,10,10,10,10,100,1000,%s,%s,%s,%s)""",
                (
                    code,
                    target + timedelta(days=1),
                    "future",
                    "other",
                    "b" * 64,
                    "valid",
                ),
            )
    connection.commit()
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(market_universe, "_SNAPSHOT_DIRECTORY", tmp_path / "universe")
    market_universe._save_universe_snapshot(
        {
            codes[0]: {"asset_type": "a_share", "name": "测试股票"},
            codes[1]: {"asset_type": "exchange_etf", "name": "测试ETF"},
        },
        target,
    )
    path = Path(__file__).parents[2] / "src/pattern_detection/9-形态选股雷达.py"
    spec = importlib.util.spec_from_file_location("c03_mysql_radar", path)
    radar = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, spec.name, radar)
    spec.loader.exec_module(radar)
    observed = []
    original_scan = radar.scan_one

    def capture_scan(frame, **kwargs):
        value = original_scan(frame, **kwargs)
        observed.append(json.loads(json.dumps(value, default=lambda item: item.item())))
        return value

    monkeypatch.setattr(radar, "scan_one", capture_scan)
    result = radar.scan_pattern_radar(
        radar.PatternRadarRequest(target_date=target, security_codes=codes)
    )
    assert result.status == "complete"
    assert (
        result.selected_count,
        result.scanned_count,
        result.skipped_count,
        result.failed_count,
    ) == (2, 2, 0, 0)
    assert result.data_sources == ("fixture",)
    assert observed == [fixture["cases"]["CDLHAMMER"]["expected"]] * 2

    # The physical query must not feed invalid rows to the algorithm.
    with connection.cursor() as cursor:
        cursor.execute(
            "UPDATE trade_stock_daily_qfq SET rebuild_validation_status=%s "
            "WHERE stock_code=%s AND trade_date=%s",
            ("invalid", codes[0], target),
        )
    connection.commit()
    result = radar.scan_pattern_radar(
        radar.PatternRadarRequest(target_date=target, security_codes=codes)
    )
    assert result.status == "partial"
    assert result.skip_reasons == {codes[0]: "data_invalid"}
    assert result.scanned_count == 1


@pytest.mark.akshare
@pytest.mark.tushare
def test_existing_source_samples_are_readable_and_scannable(monkeypatch):
    """Compare existing project data only; no vendor request or database writes."""
    import math

    import pandas as pd
    import pymysql

    from data_ingestion import db_config

    path = Path(__file__).parents[2] / "src/pattern_detection/9-形态选股雷达.py"
    spec = importlib.util.spec_from_file_location("c03_source_comparison", path)
    radar = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, spec.name, radar)
    spec.loader.exec_module(radar)

    options = db_config._connection_options()
    sources = {
        "AKShare": "ai_quant_sys_tushare_akshare_baseline",
        "TuShare": "ai_quant_sys_tushare",
    }
    frames = {}
    results = {}
    for source, schema in sources.items():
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
                    result = radar.scan_one(frame)
                    frames[source, code] = frame
                    results[source, code] = result
                    print(
                        f"{source} {code}: rows={len(frame)}, "
                        f"divergence={result['has_divergence']}, "
                        f"patterns={result['bullish_patterns']}, "
                        f"combined={result['combined']}"
                    )
        finally:
            connection.rollback()
            connection.close()

    for code in ("600519.SH", "510300.SH"):
        comparison = pd.concat(
            [
                frames["AKShare", code].close.rename("close_a"),
                frames["TuShare", code].close.rename("close_b"),
            ],
            axis=1,
            join="inner",
        )
        assert len(comparison) == 120, (code, len(comparison))
        fields = ("has_divergence", "bullish_patterns", "combined")
        differing_fields = [
            field
            for field in fields
            if results["AKShare", code][field] != results["TuShare", code][field]
        ]
        difference = (comparison.close_a - comparison.close_b).abs()
        print(
            f"{code}: common_days={len(comparison)}, differing_scan_fields={differing_fields}, "
            f"max_close_difference={difference.max():.6f}, "
            f"last_close_difference={difference.iloc[-1]:.6f}"
        )

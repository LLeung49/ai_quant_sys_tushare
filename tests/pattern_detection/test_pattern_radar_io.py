"""I/O boundaries for the fixed legacy pattern radar."""

import importlib.util
import sys
import types
from pathlib import Path

import pandas as pd


def test_history_below_minimum_returns_empty_without_error(monkeypatch):
    names = types.ModuleType("pattern_detection.instrument_names")
    names.get_scan_names = lambda codes: {}
    monkeypatch.setitem(sys.modules, names.__name__, names)
    path = Path(__file__).parents[2] / "src/pattern_detection/9-形态选股雷达.py"
    spec = importlib.util.spec_from_file_location("c03_legacy_radar", path)
    radar = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(radar)
    dates = pd.bdate_range(end="2026-09-18", periods=59)
    rows = [
        {
            "stock_code": "600519.SH",
            "trade_date": day.date(),
            "open_price": 10,
            "high_price": 11,
            "low_price": 9,
            "close_price": 10,
            "volume": 100,
            "rebuild_validation_status": "valid",
        }
        for day in dates
    ]
    monkeypatch.setattr(radar, "execute_query", lambda sql, params: rows)

    assert radar.batch_load_recent(end_date="2026-09-18") == {}


def test_sixty_bars_through_target_are_eligible(monkeypatch):
    names = types.ModuleType("pattern_detection.instrument_names")
    names.get_scan_names = lambda codes: {}
    monkeypatch.setitem(sys.modules, names.__name__, names)
    path = Path(__file__).parents[2] / "src/pattern_detection/9-形态选股雷达.py"
    spec = importlib.util.spec_from_file_location("c03_legacy_radar", path)
    radar = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(radar)
    dates = pd.bdate_range(end="2026-09-18", periods=60)
    rows = [
        {
            "stock_code": "600519.SH",
            "trade_date": day.date(),
            "open_price": 10,
            "high_price": 11,
            "low_price": 9,
            "close_price": 10,
            "volume": 100,
            "rebuild_validation_status": "valid",
        }
        for day in dates
    ]
    monkeypatch.setattr(radar, "execute_query", lambda sql, params: rows)
    result = radar.batch_load_recent(end_date="2026-09-18")
    assert list(result) == ["600519.SH"]
    assert len(result["600519.SH"]) == 60


def test_missing_name_service_falls_back_to_code_without_network(monkeypatch):
    from data_ingestion import db_config

    monkeypatch.setattr(db_config, "execute_query", lambda *args: [])
    path = Path(__file__).parents[2] / "src/pattern_detection/instrument_names.py"
    spec = importlib.util.spec_from_file_location("c03_instrument_names", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert module.get_scan_names(["600519.SH"]) == {"600519.SH": "600519.SH"}


def test_missing_universe_is_partial_and_does_not_guess_category(monkeypatch):
    from datetime import date
    from data_ingestion import market_universe

    path = Path(__file__).parents[2] / "src/pattern_detection/9-形态选股雷达.py"
    spec = importlib.util.spec_from_file_location("c03_pattern_radar", path)
    radar = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, spec.name, radar)
    spec.loader.exec_module(radar)
    monkeypatch.setattr(market_universe, "_read_universe_snapshot", lambda *_: None)
    assert hasattr(radar, "PatternRadarRequest")
    assert hasattr(radar, "scan_pattern_radar")
    result = radar.scan_pattern_radar(
        radar.PatternRadarRequest(
            target_date=date(2026, 9, 18), security_codes=("600519.SH",)
        )
    )
    assert result.status == "partial"
    assert (result.selected_count, result.scanned_count, result.skipped_count) == (
        1,
        0,
        1,
    )
    assert result.skip_reasons["600519.SH"] == "category_unknown"


def test_explicit_universe_scans_only_target_day_and_counts_missing(
    monkeypatch, tmp_path
):
    from datetime import date
    from data_ingestion import market_universe

    path = Path(__file__).parents[2] / "src/pattern_detection/9-形态选股雷达.py"
    spec = importlib.util.spec_from_file_location("c03_pattern_radar_case", path)
    radar = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, spec.name, radar)
    spec.loader.exec_module(radar)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(
        market_universe,
        "_read_universe_snapshot",
        lambda *_: {
            "provider": "tushare",
            "completeness": "unverified",
            "securities": {
                "600519.SH": {"asset_type": "a_share", "name": "贵州茅台"},
                "510300.SH": {"asset_type": "exchange_etf", "name": "沪深300ETF"},
            },
        },
    )
    dates = pd.bdate_range(end="2026-09-18", periods=60)
    rows = [
        {
            "stock_code": "600519.SH",
            "trade_date": day.date(),
            "open_price": 10,
            "high_price": 11,
            "low_price": 9,
            "close_price": 10,
            "volume": 100,
            "rebuild_validation_status": "valid",
        }
        for day in dates
    ]
    calls = []

    def query(sql, params=None):
        calls.append((sql, params))
        return rows

    monkeypatch.setattr(radar, "execute_query", query)
    result = radar.scan_pattern_radar(
        radar.PatternRadarRequest(
            target_date=date(2026, 9, 18), security_codes=("600519.SH", "510300.SH")
        )
    )
    assert result.status == "partial"
    assert (
        result.selected_count,
        result.scanned_count,
        result.skipped_count,
        result.failed_count,
    ) == (2, 1, 1, 0)
    assert result.skip_reasons["510300.SH"] == "target_date_missing"
    assert calls[0][1][1] == "2026-09-18"
    assert result.stock_csv is None and result.etf_csv is None


def test_snapshot_category_controls_csv_and_fallback_name(monkeypatch, tmp_path):
    from datetime import date
    from data_ingestion import market_universe

    path = Path(__file__).parents[2] / "src/pattern_detection/9-形态选股雷达.py"
    spec = importlib.util.spec_from_file_location("c03_pattern_radar_csv", path)
    radar = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, spec.name, radar)
    spec.loader.exec_module(radar)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(
        market_universe,
        "_read_universe_snapshot",
        lambda *_: {
            "provider": "tushare",
            "securities": {
                "600519.SH": {"asset_type": "a_share", "name": None},
                "510300.SH": {"asset_type": "exchange_etf", "name": "沪深300ETF"},
            },
        },
    )
    dates = pd.bdate_range(end="2026-09-18", periods=60)
    rows = [
        {
            "stock_code": code,
            "trade_date": day.date(),
            "open_price": 10,
            "high_price": 11,
            "low_price": 9,
            "close_price": 10,
            "volume": 100,
            "rebuild_validation_status": "valid",
        }
        for code in ("600519.SH", "510300.SH")
        for day in dates
    ]
    monkeypatch.setattr(radar, "execute_query", lambda *args: rows)
    monkeypatch.setattr(
        radar,
        "scan_one",
        lambda *args, **kwargs: {
            "has_divergence": False,
            "bullish_patterns": [("测试形态", "TEST", 200)],
            "combined": False,
            "close": 10.0,
            "change_pct": 0.0,
            "vol_ratio": 2.0,
            "macd": 0.0,
        },
    )
    result = radar.scan_pattern_radar(
        radar.PatternRadarRequest(
            target_date=date(2026, 9, 18), security_codes=("600519.SH", "510300.SH")
        )
    )
    assert result.status == "complete"
    assert result.name_status["600519.SH"] == "code_fallback"
    assert result.stock_csv is not None and result.etf_csv is not None
    assert result.stock_csv.read_bytes().startswith(b"\xef\xbb\xbf")
    assert list(pd.read_csv(result.stock_csv)["代码"]) == ["600519.SH"]
    assert list(pd.read_csv(result.etf_csv)["代码"]) == ["510300.SH"]


def test_database_failure_is_sanitized_and_conserves_counts(monkeypatch):
    from datetime import date
    from data_ingestion import market_universe

    path = Path(__file__).parents[2] / "src/pattern_detection/9-形态选股雷达.py"
    spec = importlib.util.spec_from_file_location("c03_pattern_radar_error", path)
    radar = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, spec.name, radar)
    spec.loader.exec_module(radar)
    monkeypatch.setattr(
        market_universe,
        "_read_universe_snapshot",
        lambda *_: {
            "provider": "tushare",
            "securities": {
                "600519.SH": {"asset_type": "a_share", "name": "贵州茅台"},
            },
        },
    )

    def fail(*args):
        raise RuntimeError("fake-password-secret")

    monkeypatch.setattr(radar, "execute_query", fail)
    result = radar.scan_pattern_radar(
        radar.PatternRadarRequest(
            target_date=date(2026, 9, 18), security_codes=("600519.SH", "510300.SH")
        )
    )
    assert result.status == "failed"
    assert (
        result.selected_count,
        result.scanned_count,
        result.skipped_count,
        result.failed_count,
    ) == (2, 0, 1, 1)
    assert "fake-password-secret" not in repr(result)


def test_target_cutoff_warmup_and_source_from_rows(monkeypatch, tmp_path):
    from datetime import date
    from data_ingestion import market_universe

    path = Path(__file__).parents[2] / "src/pattern_detection/9-形态选股雷达.py"
    spec = importlib.util.spec_from_file_location("c03_pattern_radar_cutoff", path)
    radar = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, spec.name, radar)
    spec.loader.exec_module(radar)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(
        market_universe,
        "_read_universe_snapshot",
        lambda *_: {
            "provider": "tushare",
            "securities": {
                "600519.SH": {"asset_type": "a_share", "name": "贵州茅台"},
            },
        },
    )
    dates = pd.bdate_range(end="2026-09-18", periods=59).append(
        pd.DatetimeIndex(["2026-09-21"])
    )
    rows = [
        {
            "stock_code": "600519.SH",
            "trade_date": day.date(),
            "open_price": 10,
            "high_price": 11,
            "low_price": 9,
            "close_price": 10,
            "volume": 100,
            "rebuild_validation_status": "valid",
            "rebuild_source": "akshare_daily",
        }
        for day in dates
    ]
    monkeypatch.setattr(radar, "execute_query", lambda *args: rows)
    result = radar.scan_pattern_radar(
        radar.PatternRadarRequest(
            target_date=date(2026, 9, 18), security_codes=("600519.SH",)
        )
    )
    assert result.skip_reasons == {"600519.SH": "warmup_insufficient"}
    assert result.data_sources == ("akshare_daily",)
    assert result.scanned_count == 0


def test_invalid_etf_suffix_is_not_scanned_even_if_snapshot_claims_etf(monkeypatch):
    from datetime import date
    from data_ingestion import market_universe

    path = Path(__file__).parents[2] / "src/pattern_detection/9-形态选股雷达.py"
    spec = importlib.util.spec_from_file_location("c03_pattern_radar_etf", path)
    radar = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, spec.name, radar)
    spec.loader.exec_module(radar)
    monkeypatch.setattr(
        market_universe,
        "_read_universe_snapshot",
        lambda *_: {
            "provider": "tushare",
            "securities": {
                "000001.OF": {"asset_type": "exchange_etf", "name": "场外基金"},
            },
        },
    )
    monkeypatch.setattr(
        radar, "execute_query", lambda *args: (_ for _ in ()).throw(AssertionError())
    )
    result = radar.scan_pattern_radar(
        radar.PatternRadarRequest(
            target_date=date(2026, 9, 18), security_codes=("000001.OF",)
        )
    )
    assert result.skip_reasons == {"000001.OF": "category_unknown"}


def test_mixed_sources_for_one_security_are_not_scanned(monkeypatch, tmp_path):
    from datetime import date
    from data_ingestion import market_universe

    path = Path(__file__).parents[2] / "src/pattern_detection/9-形态选股雷达.py"
    spec = importlib.util.spec_from_file_location("c03_pattern_radar_mixed", path)
    radar = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, spec.name, radar)
    spec.loader.exec_module(radar)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(
        market_universe,
        "_read_universe_snapshot",
        lambda *_: {
            "securities": {"600519.SH": {"asset_type": "a_share", "name": "贵州茅台"}},
        },
    )
    dates = pd.bdate_range(end="2026-09-18", periods=60)
    rows = [
        {
            "stock_code": "600519.SH",
            "trade_date": day.date(),
            "open_price": 10,
            "high_price": 11,
            "low_price": 9,
            "close_price": 10,
            "volume": 100,
            "rebuild_validation_status": "valid",
            "rebuild_source": "akshare_daily" if i == 0 else "ts_stk_factor_pro_v1",
        }
        for i, day in enumerate(dates)
    ]
    monkeypatch.setattr(radar, "execute_query", lambda *args: rows)
    result = radar.scan_pattern_radar(
        radar.PatternRadarRequest(
            target_date=date(2026, 9, 18), security_codes=("600519.SH",)
        )
    )
    assert result.skip_reasons == {"600519.SH": "data_invalid"}
    assert result.scanned_count == 0


def test_direct_entry_fails_safely_when_database_has_no_target(monkeypatch, capsys):
    import runpy
    from data_ingestion import db_config

    monkeypatch.setattr(db_config, "execute_query", lambda *args: [])
    path = Path(__file__).parents[2] / "src/pattern_detection/9-形态选股雷达.py"
    import pytest

    with pytest.raises(SystemExit) as stopped:
        runpy.run_path(str(path), run_name="__main__")
    assert stopped.value.code != 0
    assert "failed" in capsys.readouterr().out


def test_real_snapshot_is_reused_without_network_and_stale_csv_not_reported(
    monkeypatch, tmp_path
):
    from datetime import date
    from data_ingestion import market_universe

    target = date(2026, 9, 18)
    market_universe._save_universe_snapshot(
        {
            "600519.SH": {
                "asset_type": "a_share",
                "name": "贵州茅台",
                "list_date": None,
            },
            "510300.SH": {
                "asset_type": "exchange_etf",
                "name": "ETF",
                "list_date": None,
            },
        },
        target,
    )
    monkeypatch.chdir(tmp_path)
    (tmp_path / "outputs").mkdir()
    stale = tmp_path / "outputs/候选池_股票_2026-09-18.csv"
    stale.write_text("older result", encoding="utf-8")
    path = Path(__file__).parents[2] / "src/pattern_detection/9-形态选股雷达.py"
    spec = importlib.util.spec_from_file_location("c03_snapshot_end_to_end", path)
    radar = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, spec.name, radar)
    spec.loader.exec_module(radar)
    dates = pd.bdate_range(end=target, periods=60)
    rows = [
        {
            "stock_code": code,
            "trade_date": day.date(),
            "open_price": 10,
            "high_price": 11,
            "low_price": 9,
            "close_price": 10,
            "volume": 100,
            "rebuild_validation_status": "valid",
            "rebuild_source": "test_source",
        }
        for code in ("600519.SH", "510300.SH")
        for day in dates
    ]
    monkeypatch.setattr(radar, "execute_query", lambda *args: rows)
    result = radar.scan_pattern_radar(radar.PatternRadarRequest(target_date=target))
    assert result.status == "partial"  # upstream completeness is unverified
    assert (result.selected_count, result.scanned_count, result.skipped_count) == (
        2,
        2,
        0,
    )
    assert result.stock_csv is None and result.etf_csv is None
    assert stale.read_text() == "older result"


def test_direct_entry_reports_unverified_st_when_stock_name_missing(
    monkeypatch, capsys, tmp_path
):
    import runpy
    from datetime import date
    import pytest
    from data_ingestion import db_config, market_universe

    target = date(2026, 9, 18)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(
        market_universe,
        "_read_universe_snapshot",
        lambda *_: {
            "securities": {"600519.SH": {"asset_type": "a_share", "name": "600519.SH"}}
        },
    )
    dates = pd.bdate_range(end=target, periods=60)
    rows = [
        {
            "stock_code": "600519.SH",
            "trade_date": day.date(),
            "open_price": 10,
            "high_price": 11,
            "low_price": 9,
            "close_price": 10,
            "volume": 100,
            "rebuild_validation_status": "valid",
            "rebuild_source": "fixture",
        }
        for day in dates
    ]
    monkeypatch.setattr(
        db_config,
        "execute_query",
        lambda sql, *args: [{"latest": target}] if "MAX(" in sql else rows,
    )
    path = Path(__file__).parents[2] / "src/pattern_detection/9-形态选股雷达.py"
    with pytest.raises(SystemExit):
        runpy.run_path(str(path), run_name="__main__")
    assert "ST" in capsys.readouterr().out


def test_future_listing_is_skipped_and_listing_day_becomes_eligible(
    monkeypatch, tmp_path
):
    from datetime import date
    from data_ingestion import market_universe

    path = Path(__file__).parents[2] / "src/pattern_detection/9-形态选股雷达.py"
    spec = importlib.util.spec_from_file_location("c03_listing_day", path)
    radar = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, spec.name, radar)
    spec.loader.exec_module(radar)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(
        market_universe,
        "_read_universe_snapshot",
        lambda *_: {
            "securities": {
                "588560.SH": {
                    "asset_type": "exchange_etf",
                    "name": "ETF",
                    "list_date": "2026-11-20",
                }
            }
        },
    )
    queries = []
    monkeypatch.setattr(
        radar, "execute_query", lambda *args: queries.append(args) or []
    )
    before = radar.scan_pattern_radar(
        radar.PatternRadarRequest(target_date=date(2026, 11, 17))
    )
    assert before.skip_reasons == {"588560.SH": "not_yet_listed"}
    assert (before.selected_count, before.scanned_count, before.skipped_count) == (
        1,
        0,
        1,
    )
    assert not queries
    on_listing = radar.scan_pattern_radar(
        radar.PatternRadarRequest(target_date=date(2026, 11, 20))
    )
    assert on_listing.skip_reasons["588560.SH"] != "not_yet_listed"
    assert len(queries) == 1


def test_missing_listing_date_does_not_assert_not_yet_listed(monkeypatch, tmp_path):
    from datetime import date
    from data_ingestion import market_universe

    path = Path(__file__).parents[2] / "src/pattern_detection/9-形态选股雷达.py"
    spec = importlib.util.spec_from_file_location("c03_unknown_listing", path)
    radar = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, spec.name, radar)
    spec.loader.exec_module(radar)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(
        market_universe,
        "_read_universe_snapshot",
        lambda *_: {
            "securities": {
                "562711.SH": {
                    "asset_type": "exchange_etf",
                    "name": "ETF",
                    "list_date": None,
                }
            }
        },
    )
    queries = []
    monkeypatch.setattr(
        radar, "execute_query", lambda *args: queries.append(args) or []
    )
    result = radar.scan_pattern_radar(
        radar.PatternRadarRequest(target_date=date(2026, 11, 17))
    )
    assert result.skip_reasons["562711.SH"] != "not_yet_listed"
    assert len(queries) == 1


def test_invalid_listing_date_does_not_enter_scan(monkeypatch, tmp_path):
    import pytest
    from datetime import date
    from data_ingestion import market_universe

    path = Path(__file__).parents[2] / "src/pattern_detection/9-形态选股雷达.py"
    spec = importlib.util.spec_from_file_location("c03_bad_listing", path)
    radar = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, spec.name, radar)
    spec.loader.exec_module(radar)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(
        market_universe,
        "_read_universe_snapshot",
        lambda *_: {
            "securities": {
                "588560.SH": {
                    "asset_type": "exchange_etf",
                    "name": "ETF",
                    "list_date": "bad-date",
                }
            }
        },
    )
    monkeypatch.setattr(
        radar, "execute_query", lambda *args: pytest.fail("invalid date reached SQL")
    )
    result = radar.scan_pattern_radar(
        radar.PatternRadarRequest(target_date=date(2026, 11, 17))
    )
    assert result.skip_reasons == {"588560.SH": "data_invalid"}


def test_user_confirmed_unlisted_only_through_observation_date(monkeypatch, tmp_path):
    from datetime import date
    from data_ingestion import market_universe

    path = Path(__file__).parents[2] / "src/pattern_detection/9-形态选股雷达.py"
    spec = importlib.util.spec_from_file_location("c03_confirmed_listing", path)
    radar = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, spec.name, radar)
    spec.loader.exec_module(radar)
    monkeypatch.chdir(tmp_path)
    asset = {
        "asset_type": "exchange_etf",
        "name": "上证指数增强ETF鹏华",
        "list_date": None,
    }
    monkeypatch.setattr(
        market_universe,
        "_read_universe_snapshot",
        lambda *_: {"securities": {"562710.SH": asset}},
    )
    queries = []
    monkeypatch.setattr(
        radar, "execute_query", lambda *args: queries.append(args) or []
    )
    for target in (date(2026, 11, 17), date(2026, 11, 19)):
        result = radar.scan_pattern_radar(radar.PatternRadarRequest(target_date=target))
        assert result.skip_reasons == {"562710.SH": "not_yet_listed"}
    assert not queries
    result = radar.scan_pattern_radar(
        radar.PatternRadarRequest(target_date=date(2026, 11, 20))
    )
    assert result.skip_reasons["562710.SH"] != "not_yet_listed"
    assert len(queries) == 1
    asset["list_date"] = "2026-11-18"
    result = radar.scan_pattern_radar(
        radar.PatternRadarRequest(target_date=date(2026, 11, 19))
    )
    assert result.skip_reasons["562710.SH"] != "not_yet_listed"
    assert len(queries) == 2


def test_announcement_confirmed_funds_skip_only_through_observed_date(
    monkeypatch, tmp_path
):
    from datetime import date
    from data_ingestion import market_universe

    path = Path(__file__).parents[2] / "src/pattern_detection/9-形态选股雷达.py"
    spec = importlib.util.spec_from_file_location("c03_announcement_listing", path)
    radar = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, spec.name, radar)
    spec.loader.exec_module(radar)
    monkeypatch.chdir(tmp_path)
    assets = {
        code: {"asset_type": "exchange_etf", "name": code, "list_date": None}
        for code in ("581000.SH", "158900.SZ", "588560.SH")
    }
    monkeypatch.setattr(
        market_universe, "_read_universe_snapshot", lambda *_: {"securities": assets}
    )
    queries = []
    monkeypatch.setattr(
        radar, "execute_query", lambda *args: queries.append(args) or []
    )
    result = radar.scan_pattern_radar(
        radar.PatternRadarRequest(target_date=date(2026, 11, 17))
    )
    assert result.skip_reasons == dict.fromkeys(assets, "not_yet_listed")
    assert result.selected_count == result.skipped_count == 3
    assert not queries
    result = radar.scan_pattern_radar(
        radar.PatternRadarRequest(target_date=date(2026, 11, 20))
    )
    assert set(result.skip_reasons.values()) == {"target_date_missing"}
    assert len(queries) == 1


def test_scan_reports_snapshot_observation_and_unverified_completeness(
    monkeypatch, tmp_path, capsys
):
    from datetime import date
    from data_ingestion import market_universe

    path = Path(__file__).parents[2] / "src/pattern_detection/9-形态选股雷达.py"
    spec = importlib.util.spec_from_file_location("c03_snapshot_observation", path)
    radar = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, spec.name, radar)
    spec.loader.exec_module(radar)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(
        market_universe,
        "_read_universe_snapshot",
        lambda *_: {
            "observed_at_utc": "2026-11-19T02:00:00+00:00",
            "completeness": "unverified",
            "securities": {
                "600519.SH": {
                    "asset_type": "a_share",
                    "name": "测试",
                    "list_date": None,
                }
            },
        },
    )
    monkeypatch.setattr(radar, "execute_query", lambda *args: [])
    result = radar.scan_pattern_radar(
        radar.PatternRadarRequest(target_date=date(2026, 11, 17))
    )
    output = capsys.readouterr().out
    assert "2026-11-19T02:00:00+00:00" in output
    assert "unverified" in output
    assert result.status == "partial"


def test_invalid_validation_status_excludes_security_even_with_enough_bars(
    monkeypatch, tmp_path
):
    from datetime import date
    from data_ingestion import market_universe

    path = Path(__file__).parents[2] / "src/pattern_detection/9-形态选股雷达.py"
    spec = importlib.util.spec_from_file_location("c03_invalid_validation", path)
    radar = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, spec.name, radar)
    spec.loader.exec_module(radar)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(
        market_universe,
        "_read_universe_snapshot",
        lambda *_: {
            "securities": {
                "600519.SH": {
                    "asset_type": "a_share",
                    "name": "测试",
                    "list_date": None,
                }
            }
        },
    )
    days = pd.bdate_range(end="2026-09-18", periods=70)
    rows = [
        {
            "stock_code": "600519.SH",
            "trade_date": day.date(),
            "open_price": 10,
            "high_price": 11,
            "low_price": 9,
            "close_price": 10,
            "volume": 100,
            "rebuild_source": "fixture",
            "rebuild_validation_status": "valid" if i != 10 else "invalid",
        }
        for i, day in enumerate(days)
    ]
    queries = []
    monkeypatch.setattr(
        radar, "execute_query", lambda sql, *args: queries.append(sql) or rows
    )
    result = radar.scan_pattern_radar(
        radar.PatternRadarRequest(target_date=date(2026, 9, 18))
    )
    assert "rebuild_validation_status" in queries[0]
    assert result.skip_reasons == {"600519.SH": "data_invalid"}
    assert result.scanned_count == 0


def test_checked_universe_complete_with_valid_rows_and_known_unlisted(
    monkeypatch, tmp_path
):
    from datetime import date
    from data_ingestion import market_universe

    path = Path(__file__).parents[2] / "src/pattern_detection/9-形态选股雷达.py"
    spec = importlib.util.spec_from_file_location("c03_daily_success", path)
    radar = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, spec.name, radar)
    spec.loader.exec_module(radar)
    monkeypatch.chdir(tmp_path)
    snapshot = {
        "quality": {"status": "passed"},
        "completeness": "unverified",
        "securities": {
            "600519.SH": {
                "asset_type": "a_share",
                "name": "股票",
                "list_date": "2001-08-27",
            },
            "562710.SH": {
                "asset_type": "exchange_etf",
                "name": "ETF",
                "list_date": None,
            },
        },
    }
    monkeypatch.setattr(market_universe, "_read_universe_snapshot", lambda *_: snapshot)
    rows = [
        {
            "stock_code": "600519.SH",
            "trade_date": day.date(),
            "open_price": 10,
            "high_price": 11,
            "low_price": 9,
            "close_price": 10,
            "volume": 100,
            "rebuild_validation_status": "valid",
            "rebuild_source": "fixture",
        }
        for day in pd.bdate_range(end="2026-11-17", periods=60)
    ]
    monkeypatch.setattr(radar, "execute_query", lambda *_: rows)
    result = radar.scan_pattern_radar(
        radar.PatternRadarRequest(target_date=date(2026, 11, 17))
    )
    assert result.status == "complete"
    assert (
        result.selected_count,
        result.scanned_count,
        result.skipped_count,
        result.failed_count,
    ) == (2, 1, 1, 0)
    assert result.skip_reasons == {"562710.SH": "not_yet_listed"}
    snapshot["quality"]["status"] = "anomalous"
    assert (
        radar.scan_pattern_radar(
            radar.PatternRadarRequest(target_date=date(2026, 11, 17))
        ).status
        == "partial"
    )
    snapshot["quality"]["status"] = "passed"
    monkeypatch.setattr(radar, "execute_query", lambda *_: [])
    assert (
        radar.scan_pattern_radar(
            radar.PatternRadarRequest(target_date=date(2026, 11, 17))
        ).status
        == "partial"
    )


def test_scan_exception_identifies_failed_code_without_sensitive_details(
    monkeypatch, tmp_path
):
    from datetime import date
    from data_ingestion import market_universe

    path = Path(__file__).parents[2] / "src/pattern_detection/9-形态选股雷达.py"
    spec = importlib.util.spec_from_file_location("c03_failed_code", path)
    radar = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, spec.name, radar)
    spec.loader.exec_module(radar)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(
        market_universe,
        "_read_universe_snapshot",
        lambda *_: {
            "quality": {"status": "passed"},
            "securities": {"600519.SH": {"asset_type": "a_share", "name": "股票"}},
        },
    )
    rows = [
        {
            "stock_code": "600519.SH",
            "trade_date": day.date(),
            "open_price": 10,
            "high_price": 11,
            "low_price": 9,
            "close_price": 10,
            "volume": 100,
            "rebuild_validation_status": "valid",
            "rebuild_source": "fixture",
        }
        for day in pd.bdate_range(end="2026-11-17", periods=60)
    ]
    monkeypatch.setattr(radar, "execute_query", lambda *_: rows)

    def fail(*args, **kwargs):
        raise RuntimeError("private secret")

    monkeypatch.setattr(radar, "scan_one", fail)
    result = radar.scan_pattern_radar(
        radar.PatternRadarRequest(target_date=date(2026, 11, 17))
    )
    assert result.failed_count == 1
    assert result.failure_reasons == {"600519.SH": "scan_failed"}
    assert result.status == "partial"


def test_daily_report_persists_quality_and_per_code_failures(monkeypatch, tmp_path):
    import json
    from datetime import date

    path = Path(__file__).parents[2] / "src/pattern_detection/9-形态选股雷达.py"
    spec = importlib.util.spec_from_file_location("c03_report_test", path)
    radar = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, spec.name, radar)
    spec.loader.exec_module(radar)
    result = radar.PatternRadarResult(
        date(2026, 11, 17),
        "partial",
        2,
        0,
        1,
        1,
        None,
        None,
        "observed_universe",
        {"562710.SH": "not_yet_listed"},
        {},
        (),
        {"600519.SH": "scan_failed"},
        "2026-11-19T02:00:00+00:00",
        {"status": "passed", "counts": {"stock_sh": 1}},
    )
    report = radar._write_pattern_radar_report(result, directory=tmp_path)
    data = json.loads(report.read_text())
    assert data["target_date"] == "2026-11-17"
    assert data["scope"] == "observed_universe"
    assert data["historical_membership_complete"] is False
    assert data["universe_quality"]["status"] == "passed"
    assert data["failure_reasons"] == {"600519.SH": "scan_failed"}
    assert data["skip_reasons"] == {"562710.SH": "not_yet_listed"}
    assert (
        data["selected_count"]
        == data["scanned_count"] + data["skipped_count"] + data["failed_count"]
    )


def test_progress_records_each_selected_security_once(monkeypatch, tmp_path):
    """Catches duplicate/missing terminal events across the two scan loops."""
    from datetime import date
    from data_ingestion import market_universe

    path = Path(__file__).parents[2] / "src/pattern_detection/9-形态选股雷达.py"
    spec = importlib.util.spec_from_file_location("c03_progress_events", path)
    radar = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, spec.name, radar)
    spec.loader.exec_module(radar)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(
        market_universe,
        "_read_universe_snapshot",
        lambda *_: {
            "quality": {"status": "passed"},
            "securities": {
                "bad-code": {"asset_type": "a_share", "name": "坏代码"},
                "600519.SH": {"asset_type": "a_share", "name": "股票"},
            },
        },
    )
    rows = [
        {
            "stock_code": "600519.SH",
            "trade_date": day.date(),
            "open_price": 10,
            "high_price": 11,
            "low_price": 9,
            "close_price": 10,
            "volume": 100,
            "rebuild_validation_status": "valid",
            "rebuild_source": "fixture",
        }
        for day in pd.bdate_range(end="2026-11-17", periods=60)
    ]
    monkeypatch.setattr(radar, "execute_query", lambda *_: rows)

    class Observer:
        def __init__(self):
            self.total = None
            self.events = []

        def start(self, total):
            self.total = total

        def complete_security(self, security_code, status, reason):
            self.events.append((security_code, status, reason))

        def finish(self):
            raise AssertionError("report writer, not scanner, owns finished")

        def close(self):
            pass

    observer = Observer()
    result = radar.scan_pattern_radar(
        radar.PatternRadarRequest(target_date=date(2026, 11, 17)),
        progress=observer,
    )

    assert observer.total == result.selected_count == 2
    assert observer.events == [
        ("bad-code", "skipped", "category_unknown"),
        ("600519.SH", "scanned", None),
    ]
    assert len({code for code, _, _ in observer.events}) == result.selected_count
    assert result.selected_count == (
        result.scanned_count + result.skipped_count + result.failed_count
    )


def test_text_progress_is_low_frequency_and_has_no_terminal_controls():
    """Catches per-security non-TTY logging and carriage-return leakage."""
    import io

    path = Path(__file__).parents[2] / "src/pattern_detection/9-形态选股雷达.py"
    spec = importlib.util.spec_from_file_location("c03_text_progress", path)
    radar = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = radar
    spec.loader.exec_module(radar)
    stream = io.StringIO()
    now = [0.0]
    progress = radar._TextPatternRadarProgress(stream=stream, monotonic=lambda: now[0])

    progress.start(205)
    for index in range(1, 206):
        progress.complete_security(
            f"{index:06d}.SZ",
            "skipped" if index == 205 else "scanned",
            "target_date_missing" if index == 205 else None,
        )
    progress.finish()

    lines = stream.getvalue().splitlines()
    assert [line.rsplit("phase=", 1)[1] for line in lines] == [
        "started",
        "running",
        "running",
        "finished",
    ]
    assert "completed=205 total=205 scanned=204 skipped=1 failed=0" in lines[-1]
    assert "\r" not in stream.getvalue() and "\x1b" not in stream.getvalue()


def test_text_progress_emits_running_after_sixty_seconds():
    """Catches a stalled small run becoming invisible in captured logs."""
    import io

    path = Path(__file__).parents[2] / "src/pattern_detection/9-形态选股雷达.py"
    spec = importlib.util.spec_from_file_location("c03_timed_progress", path)
    radar = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = radar
    spec.loader.exec_module(radar)
    stream = io.StringIO()
    now = [0.0]
    progress = radar._TextPatternRadarProgress(stream=stream, monotonic=lambda: now[0])
    progress.start(2)
    now[0] = 60.0
    progress.complete_security("600519.SH", "failed", "scan_failed")

    assert (
        stream.getvalue().splitlines()[-1].endswith("current=600519.SH phase=running")
    )


def test_tty_progress_uses_one_tqdm_and_closes_once(monkeypatch):
    """Catches multiple bars and leaked dynamic lines in interactive runs."""
    path = Path(__file__).parents[2] / "src/pattern_detection/9-形态选股雷达.py"
    spec = importlib.util.spec_from_file_location("c03_tty_progress", path)
    radar = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = radar
    spec.loader.exec_module(radar)
    bars = []

    class FakeBar:
        def __init__(self, **kwargs):
            self.kwargs = kwargs
            self.n = 0
            self.total = kwargs["total"]
            self.close_count = 0
            self.postfixes = []
            bars.append(self)

        def reset(self, *, total):
            self.n = 0
            self.total = total

        def update(self, amount):
            self.n += amount

        def set_postfix(self, *, refresh, **values):
            assert refresh is False
            self.postfixes.append(values)

        def close(self):
            self.close_count += 1

    class TtyStream:
        def isatty(self):
            return True

    monkeypatch.setattr(radar, "tqdm", FakeBar)
    progress = radar._new_pattern_radar_progress(TtyStream())
    progress.start(2)
    progress.complete_security("600519.SH", "scanned", None)
    progress.complete_security("510300.SH", "skipped", "target_date_missing")
    progress.finish()
    progress.close()

    assert len(bars) == 1
    assert bars[0].kwargs["mininterval"] >= 0.5
    assert (bars[0].n, bars[0].total, bars[0].close_count) == (2, 2, 1)
    assert bars[0].postfixes[-1] == {
        "current": "510300.SH",
        "scanned": 1,
        "skipped": 1,
        "failed": 0,
    }


def test_reason_summary_is_aggregated_and_deterministic():
    """Catches a regression back to per-security console output."""
    path = Path(__file__).parents[2] / "src/pattern_detection/9-形态选股雷达.py"
    spec = importlib.util.spec_from_file_location("c03_reason_summary", path)
    radar = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = radar
    spec.loader.exec_module(radar)

    assert (
        radar._format_reason_counts(
            {
                "600519.SH": "warmup_insufficient",
                "510300.SH": "target_date_missing",
                "000001.SZ": "warmup_insufficient",
            }
        )
        == "target_date_missing=1, warmup_insufficient=2"
    )


def test_ratio_source_is_accepted_without_mixing(monkeypatch, tmp_path):
    from datetime import date
    from data_ingestion import market_universe

    path = Path(__file__).parents[2] / "src/pattern_detection/9-形态选股雷达.py"
    spec = importlib.util.spec_from_file_location("c03_ratio_source", path)
    radar = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, spec.name, radar)
    spec.loader.exec_module(radar)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(
        market_universe,
        "_read_universe_snapshot",
        lambda *_: {
            "provider": "tushare",
            "securities": {"600519.SH": {"asset_type": "a_share", "name": "样本"}},
        },
    )
    rows = [
        {
            "stock_code": "600519.SH",
            "trade_date": day.date(),
            "open_price": 10,
            "high_price": 11,
            "low_price": 9,
            "close_price": 10,
            "volume": 100,
            "rebuild_validation_status": "valid",
            "rebuild_source": "ts_stock_ratio_v1",
        }
        for day in pd.bdate_range(end="2026-09-18", periods=120)
    ]
    monkeypatch.setattr(radar, "execute_query", lambda *args: rows)
    result = radar.scan_pattern_radar(
        radar.PatternRadarRequest(
            target_date=date(2026, 9, 18), security_codes=("600519.SH",)
        )
    )
    assert result.scanned_count == 1
    assert result.data_sources == ("ts_stock_ratio_v1",)


def test_empty_candidate_export_is_unchanged_in_summary_mode(
    monkeypatch, tmp_path, capsys
):
    path = Path(__file__).parents[2] / "src/pattern_detection/9-形态选股雷达.py"
    spec = importlib.util.spec_from_file_location("c03_empty_export", path)
    radar = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, spec.name, radar)
    spec.loader.exec_module(radar)
    monkeypatch.chdir(tmp_path)
    empty = {
        "scan_date": "2026-12-07",
        "names": {},
        "asset_types": {},
        "combined": [],
        "divergence": [],
        "patterns": [],
    }
    assert radar.export_candidate_pool(empty, show_details=False) is None
    assert "过滤后无候选标的" in capsys.readouterr().out
    assert not list((tmp_path / "outputs").glob("*.csv"))

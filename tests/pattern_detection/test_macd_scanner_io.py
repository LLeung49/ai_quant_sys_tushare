"""Frozen legacy CSV behaviour, independently of market data and MySQL."""

import importlib.util
import json
import io
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[2]


def test_legacy_csv_headers_encoding_groups_and_no_result(tmp_path, monkeypatch):
    spec = importlib.util.spec_from_file_location(
        "legacy_c04_io", ROOT / "src/pattern_detection/10-MACD全市场扫描选股.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    monkeypatch.chdir(tmp_path)
    detail = {
        "close": 10.0,
        "change_pct": 1.0,
        "dif": 0.2,
        "dea": 0.1,
        "macd_hist": 0.1,
        "vol_ratio": 1.7,
        "vol_ratio_gc": 1.6,
        "gc_label": "T-0",
        "gc_dif": 0.2,
        "gc_dea": 0.1,
    }
    module.export_macd_pool_csv(
        "2026-09-18",
        [{**detail, "code": "600519.SH"}, {**detail, "code": "510300.SH"}],
        {"600519.SH": "样本股票"},
    )
    files = sorted((tmp_path / "outputs").glob("*.csv"))
    assert len(files) == 2
    for file in files:
        assert file.read_bytes().startswith(b"\xef\xbb\xbf")
        df = pd.read_csv(file, encoding="utf-8-sig")
        assert len(df.columns) == 14
        assert list(df.columns)[:4] == ["代码", "名称", "标的类型", "交易过滤"]
        if "ETF" in file.name:
            assert df.loc[0, "名称"] == "510300.SH"
    before = {file: file.read_bytes() for file in files}
    module.export_macd_pool_csv("2026-09-19", [], {})
    assert {file: file.read_bytes() for file in files} == before
    assert not list((tmp_path / "outputs").glob("*2026-09-19.csv"))


def test_legacy_loader_55_bar_threshold_and_120_tail(monkeypatch):
    spec = importlib.util.spec_from_file_location(
        "legacy_c04_loader", ROOT / "src/pattern_detection/10-MACD全市场扫描选股.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    dates = pd.bdate_range(end="2026-09-18", periods=130)
    rows = []
    for code, take in (("600519.SH", 130), ("510300.SH", 55), ("159919.SZ", 54)):
        for date in dates[-take:]:
            rows.append(
                {
                    "stock_code": code,
                    "trade_date": date,
                    "open_price": 10,
                    "high_price": 11,
                    "low_price": 9,
                    "close_price": 10,
                    "volume": 100,
                }
            )
    calls = []

    def fake_query(sql, params):
        calls.append(params)
        return rows

    monkeypatch.setattr(module, "execute_query", fake_query)
    loaded = module.batch_load_recent(days_back=120, end_date="2026-09-18")
    assert set(loaded) == {"600519.SH", "510300.SH"}
    assert len(loaded["600519.SH"]) == 120
    assert len(loaded["510300.SH"]) == 55
    assert calls[0][1] == "2026-09-18"


@pytest.fixture
def scanner(monkeypatch, tmp_path):
    spec = importlib.util.spec_from_file_location(
        "c04_market_scanner", ROOT / "src/pattern_detection/10-MACD全市场扫描选股.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    monkeypatch.chdir(tmp_path)
    cases = json.loads(
        (ROOT / "tests/fixtures/c04/macd_scanner_cases.json").read_text()
    )
    target = pd.Timestamp("2026-09-18").date()
    dates = pd.bdate_range(end=target, periods=len(cases[0]["close"]))
    rows = [
        {
            "stock_code": case["security_code"],
            "trade_date": day.date(),
            "open_price": close,
            "high_price": close,
            "low_price": close,
            "close_price": close,
            "volume": volume,
            "rebuild_source": "ts_stk_factor_pro_v1"
            if case["security_code"] == "600519.SH"
            else "ts_fund_ratio_v1",
            "rebuild_validation_status": "valid",
        }
        for case in cases
        for day, close, volume in zip(dates, case["close"], case["volume"], strict=True)
    ]
    assets = {
        "600519.SH": {"asset_type": "a_share", "name": "测试股票", "list_date": None},
        "510300.SH": {"asset_type": "exchange_etf", "name": "", "list_date": None},
    }
    monkeypatch.setattr(
        module.market_universe,
        "_read_universe_snapshot",
        lambda day: {
            "securities": assets,
            "quality": {"status": "passed"},
            "observed_at_utc": "2026-09-18T08:00:00+00:00",
        },
    )
    monkeypatch.setattr(module, "execute_query", lambda sql, params=None: rows)

    def factor_data(day):
        fields = [
            "ts_code",
            "trade_date",
            "close_qfq",
            "macd_qfq",
            "macd_dif_qfq",
            "macd_dea_qfq",
        ]
        idx = list(dates.date).index(day)
        dif = 1.1 if idx == len(dates) - 1 else 0.9
        dea = 1.0
        return {
            "fields": fields,
            "items": [
                [
                    "600519.SH",
                    day.strftime("%Y%m%d"),
                    cases[0]["close"][idx],
                    2 * (dif - dea),
                    dif,
                    dea,
                ]
            ],
        }

    class Transport:
        def request(self, api_name, parameters, fields):
            assert api_name == "stk_factor_pro"
            return factor_data(pd.to_datetime(parameters["trade_date"]).date())

    monkeypatch.setattr(module, "TushareTransport", Transport)
    return module, rows, factor_data, target


def test_scan_stock_vendor_etf_qfq_and_csv(scanner):
    module, _, _, target = scanner
    result = module.scan_macd_market(module.MacdScannerRequest(target))
    assert (
        result.status,
        result.selected_count,
        result.scanned_count,
        result.skipped_count,
        result.failed_count,
    ) == ("complete", 2, 2, 0, 0)
    assert result.stock_csv and result.etf_csv and result.report_path
    for path in (result.stock_csv, result.etf_csv):
        assert path.read_bytes().startswith(b"\xef\xbb\xbf")
        assert len(pd.read_csv(path).columns) == 14
    assert pd.read_csv(result.etf_csv).loc[0, "名称"] == "510300.SH"
    assert set(result.data_sources) >= {"ts_stk_factor_pro_macd_qfq", "qfq_talib_macd"}
    assert (
        json.loads(result.report_path.read_text())["historical_membership_complete"]
        is False
    )


def test_stock_vendor_t1_cross_uses_cross_day_volume(scanner, monkeypatch):
    module, rows, factor_data, target = scanner
    stock = [row for row in rows if row["stock_code"] == "600519.SH"]
    stock[-2]["volume"] = 300
    stock[-1]["volume"] = 100
    cross_day = stock[-2]["trade_date"].strftime("%Y%m%d")

    class T1Transport:
        def request(self, api_name, parameters, fields):
            result = factor_data(pd.to_datetime(parameters["trade_date"]).date())
            if parameters["trade_date"] == cross_day:
                result["items"][0][4] = 1.1
                result["items"][0][3] = 0.2
            return result

    monkeypatch.setattr(module, "TushareTransport", T1Transport)
    result = module.scan_macd_market(module.MacdScannerRequest(target, ("600519.SH",)))
    assert result.status == "complete"
    assert pd.read_csv(result.stock_csv).loc[0, "金叉时点"] == "T-1 (前一日)"


@pytest.mark.parametrize(
    "problem", ["missing", "price_mismatch", "duplicate", "fetch_failed"]
)
def test_stock_factor_failure_does_not_fall_back(scanner, monkeypatch, problem):
    module, _, factor_data, target = scanner

    class FaultyTransport:
        def request(self, api_name, parameters, fields):
            if problem == "fetch_failed":
                raise RuntimeError("secret upstream error")
            data = factor_data(pd.to_datetime(parameters["trade_date"]).date())
            if problem == "missing":
                data["items"] = []
            elif problem == "price_mismatch":
                data["items"][0][2] += 1
            else:
                data["items"] *= 2
            return data

    monkeypatch.setattr(module, "TushareTransport", FaultyTransport)
    result = module.scan_macd_market(module.MacdScannerRequest(target))
    assert result.status == "partial"
    assert result.scanned_count == 1
    assert result.skipped_count + result.failed_count == 1
    assert result.etf_csv and result.stock_csv is None
    assert "secret" not in result.report_path.read_text()
    audit = json.loads(result.report_path.read_text())["security_sources"]
    assert audit["600519.SH"]["indicator"] is None
    assert audit["510300.SH"]["indicator"] == "qfq_talib_macd"


def test_invalid_qfq_and_database_failure_are_accounted(scanner, monkeypatch):
    module, rows, _, target = scanner
    rows[0]["rebuild_validation_status"] = "invalid"
    result = module.scan_macd_market(module.MacdScannerRequest(target))
    assert result.skip_reasons["600519.SH"] == "data_invalid"
    assert (
        result.selected_count
        == result.scanned_count + result.skipped_count + result.failed_count
    )

    def db_failed(*args, **kwargs):
        raise RuntimeError("secret database string")

    monkeypatch.setattr(module, "execute_query", db_failed)
    result = module.scan_macd_market(module.MacdScannerRequest(target))
    assert result.failed_count == 2
    assert result.status == "failed"
    assert "secret" not in result.report_path.read_text()


def test_akshare_baseline_rows_are_not_mixed_with_live_stock_factor(scanner):
    module, rows, _, target = scanner
    for row in rows:
        if row["stock_code"] == "600519.SH":
            row["rebuild_source"] = "akshare_daily"
    result = module.scan_macd_market(module.MacdScannerRequest(target))
    assert result.skip_reasons["600519.SH"] == "source_mismatch"
    assert result.scanned_count == 1
    assert result.etf_csv and result.stock_csv is None


def test_future_qfq_row_is_rejected_before_indicator_request(scanner, monkeypatch):
    module, rows, _, target = scanner
    rows.append({**rows[0], "trade_date": pd.Timestamp("2026-09-19").date()})

    class ForbiddenTransport:
        def request(self, *args, **kwargs):
            raise AssertionError("indicator_request_should_not_happen")

    monkeypatch.setattr(module, "TushareTransport", ForbiddenTransport)
    result = module.scan_macd_market(module.MacdScannerRequest(target, ("600519.SH",)))
    assert result.skip_reasons == {"600519.SH": "data_invalid"}
    assert result.scanned_count == 0


@pytest.mark.parametrize("fault", ["nan", "column_scale", "saturated"])
def test_invalid_vendor_indicator_is_visible(scanner, monkeypatch, fault):
    module, _, factor_data, target = scanner

    class InvalidTransport:
        def request(self, api_name, parameters, fields):
            data = factor_data(pd.to_datetime(parameters["trade_date"]).date())
            if fault == "nan":
                data["items"][0][4] = float("nan")
            elif fault == "column_scale":
                data["items"][0][3] = 5.0
            else:
                data["items"] *= 10000
            return data

    monkeypatch.setattr(module, "TushareTransport", InvalidTransport)
    result = module.scan_macd_market(module.MacdScannerRequest(target, ("600519.SH",)))
    assert result.status == ("failed" if fault == "saturated" else "partial")
    assert result.scanned_count == 0
    assert result.skipped_count + result.failed_count == 1
    assert result.stock_csv is None


def test_unknown_category_and_not_yet_listed_never_request_factor(scanner, monkeypatch):
    module, _, _, target = scanner

    def snapshot(day):
        return {
            "securities": {
                "600519.SH": {"asset_type": "a_share", "list_date": "2026-09-19"},
                "510300.SH": {"asset_type": "exchange_etf", "list_date": None},
            },
            "quality": {"status": "passed"},
            "observed_at_utc": "2026-09-18T08:00:00+00:00",
        }

    monkeypatch.setattr(module.market_universe, "_read_universe_snapshot", snapshot)

    class ForbiddenTransport:
        def request(self, *args, **kwargs):
            raise AssertionError("unlisted_stock_requested")

    monkeypatch.setattr(module, "TushareTransport", ForbiddenTransport)
    result = module.scan_macd_market(
        module.MacdScannerRequest(target, ("600519.SH", "510300.SH", "000001.OF"))
    )
    assert result.status == "partial"
    assert result.skip_reasons == {
        "600519.SH": "not_yet_listed",
        "000001.OF": "category_unknown",
    }
    assert result.scanned_count == 1
    assert result.selected_count == 3


def test_missing_target_date_fails_with_counted_codes(scanner, monkeypatch):
    module, _, _, _ = scanner
    monkeypatch.setattr(module, "execute_query", lambda *args, **kwargs: [])
    result = module.scan_macd_market(
        module.MacdScannerRequest(security_codes=("600519.SH",))
    )
    assert result.status == "failed"
    assert result.target_date is None
    assert result.failure_reasons == {"600519.SH": "target_date_unavailable"}
    assert result.selected_count == result.failed_count == 1


class _FakeProgress:
    def __init__(self):
        self.events = []

    def start(self, total):
        self.events.append(("start", total))

    def complete_security(self, security_code, status, reason):
        self.events.append(("complete", security_code, status, reason))

    def finish(self):
        self.events.append(("finish",))

    def close(self):
        self.events.append(("close",))


def test_progress_observer_receives_one_final_state_per_security(scanner):
    module, _, _, target = scanner
    progress = _FakeProgress()
    result = module.scan_macd_market(
        module.MacdScannerRequest(target), progress=progress
    )
    completed = [event for event in progress.events if event[0] == "complete"]
    assert progress.events[0] == ("start", 2)
    assert len(completed) == result.selected_count
    assert {event[1] for event in completed} == {"600519.SH", "510300.SH"}
    assert progress.events[-1] == ("finish",)
    assert sum(event[2] == "scanned" for event in completed) == result.scanned_count


def test_tty_progress_backend_is_single_instance_and_text_backend_is_stable():
    spec = importlib.util.spec_from_file_location(
        "c04_progress", ROOT / "src/pattern_detection/10-MACD全市场扫描选股.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    stream = io.StringIO()
    observer = module.MacdScannerTextProgress(stream=stream, clock=lambda: 0.0)
    observer.start(2)
    observer.complete_security("600519.SH", "scanned", None)
    observer.complete_security("510300.SH", "skipped", "warmup_insufficient")
    observer.finish()
    text = stream.getvalue()
    assert "phase=started" in text
    assert "phase=finished" in text
    assert "600519.SH" not in text
    assert "\x1b" not in text


@pytest.mark.parametrize("price_mismatch", [False, True])
def test_stock_ratio_source_retains_vendor_macd_price_guard(
    scanner, monkeypatch, price_mismatch
):
    module, rows, factor_data, target = scanner
    for row in rows:
        if row["stock_code"] == "600519.SH":
            row["rebuild_source"] = "ts_stock_ratio_v1"

    class Source:
        def request(self, api_name, parameters, fields):
            result = factor_data(pd.to_datetime(parameters["trade_date"]).date())
            if price_mismatch:
                result["items"][0][2] += 1
            return result

    monkeypatch.setattr(module, "TushareTransport", Source)
    result = module.scan_macd_market(module.MacdScannerRequest(target, ("600519.SH",)))
    if price_mismatch:
        assert (
            result.skip_reasons["600519.SH"] == "indicator_price_or_semantics_mismatch"
        )
    else:
        assert result.scanned_count == 1

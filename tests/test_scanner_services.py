import csv
from dataclasses import replace
from datetime import date, timedelta
from decimal import Decimal

from quant_sys.macd_market_scanner import MacdScannerRequest, scan_macd_momentum
from quant_sys.market import CanonicalBar
from quant_sys.pattern_radar import PatternRadarRequest, scan_pattern_radar
from quant_sys.scanner_windows import ScanSecurity

TARGET = date(2025, 10, 30)


def bars(code, count):
    base = CanonicalBar(
        code,
        TARGET,
        Decimal("10"),
        Decimal("11"),
        Decimal("9"),
        Decimal("10"),
        Decimal("100"),
        Decimal("1000"),
        "qfq",
        "lot",
        "CNY",
        "fixture",
        "v1",
        TARGET,
    )
    return tuple(
        replace(base, trade_date=TARGET - timedelta(days=i)) for i in reversed(range(count))
    )


class Source:
    def load_window(self, asset_type, code, target, count):
        return bars(code, 60 if code == "600000.SH" else 40)


def test_pattern_candidate_and_insufficient_window(monkeypatch, tmp_path):
    monkeypatch.setattr(
        "quant_sys.pattern_radar.scan_one",
        lambda _: {
            "has_divergence": True,
            "divergence_info": {
                "prev_price": 10.0,
                "recent_price": 9.8,
                "prev_macd": -1.0,
                "recent_macd": -0.8,
                "days_apart": 45,
            },
            "bullish_patterns": [("看涨吞没", "CDLENGULFING", 100)],
            "close": 10.0,
            "change_pct": 2.0,
            "macd": -0.8,
            "vol_ratio": 1.2,
            "combined": True,
        },
    )
    securities = {
        code: ScanSecurity(code, "样本", "a_share") for code in ("600000.SH", "000001.SZ")
    }
    result = scan_pattern_radar(
        PatternRadarRequest(TARGET, tuple(securities)),
        source=Source(),
        securities=securities,
        output_dir=tmp_path,
    )
    assert result.candidates[0].signal_level == "A-双重共振"
    assert result.detections[0].has_divergence
    assert result.skipped[0].reason == "insufficient_history"
    assert len(result.csv_paths) == 1


def test_pattern_radar_retains_detection_but_excludes_st_export(monkeypatch, tmp_path):
    monkeypatch.setattr(
        "quant_sys.pattern_radar.scan_one",
        lambda _: {
            "has_divergence": True,
            "divergence_info": {
                "prev_price": 10.0,
                "recent_price": 9.8,
                "prev_macd": -1.0,
                "recent_macd": -0.8,
                "days_apart": 45,
            },
            "bullish_patterns": [("看涨吞没", "CDLENGULFING", 100)],
            "close": 10.0,
            "change_pct": 2.0,
            "macd": -0.8,
            "vol_ratio": 1.2,
            "combined": True,
        },
    )
    security = ScanSecurity("600000.SH", "示例ST", "a_share")
    result = scan_pattern_radar(
        PatternRadarRequest(TARGET, (security.code,)),
        source=Source(),
        securities={security.code: security},
        output_dir=tmp_path,
    )
    assert len(result.detections) == 1
    assert result.candidates == ()
    assert result.csv_paths == ()


def test_macd_csv_keeps_st_row(monkeypatch, tmp_path):
    monkeypatch.setattr(
        "quant_sys.macd_market_scanner.step1_filter_macd_momentum_trend",
        lambda _: (
            True,
            {
                "close": 10.0,
                "change_pct": 2.0,
                "dif": 0.3,
                "dea": 0.2,
                "macd_hist": 0.1,
                "vol_ratio": 0.9,
                "vol_ratio_gc": 1.5,
                "gc_offset": 1,
                "gc_dif": 0.2,
                "gc_dea": 0.15,
            },
        ),
    )
    securities = {"600000.SH": ScanSecurity("600000.SH", "示例ST", "a_share")}
    result = scan_macd_momentum(
        MacdScannerRequest(TARGET, tuple(securities)),
        source=Source(),
        securities=securities,
        output_dir=tmp_path,
    )
    with open(result.csv_paths[0], encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == 1
    assert rows[0]["交易过滤"] == "ST/涨跌停/流动性不足"

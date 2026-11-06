import json
from dataclasses import replace
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from quant_sys.market import CanonicalBar
from quant_sys.pattern_radar import PatternRadarRequest, scan_one, scan_pattern_radar
from quant_sys.scanner_windows import ScanSecurity

import math

from quant_sys.pattern_radar import detect_bottom_divergence


def test_divergence_requires_strict_improvement():
    close = [12.0] * 60
    close[10] = 10.0
    close[55] = 9.8
    dif = [-1.0] * 60
    dif[55] = -0.9
    hit, details = detect_bottom_divergence(close, dif, require_prev_downtrend=False)
    assert hit
    assert details["prev_price"] == 10.0
    assert details["recent_price"] == 9.8
    # 1/16 is exactly representable, avoiding an ambiguous binary 0.05 boundary.
    dif[55] = -0.9375
    assert not detect_bottom_divergence(
        close, dif, min_macd_diff=0.0625, require_prev_downtrend=False
    )[0]
    dif[10] = math.nan
    assert not detect_bottom_divergence(close, dif, require_prev_downtrend=False)[0]


# B02: additive tests; the original strict-improvement assertion above is kept.
TARGET = date(2025, 10, 30)
CODE = "600000.SH"


def fixture_data():
    return json.loads((Path(__file__).parent / "fixtures/pattern_radar_bars.json").read_text())


def make_bars(count=60, code=CODE):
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
        "synthetic",
        "v1",
        TARGET,
    )
    return tuple(
        replace(base, trade_date=TARGET - timedelta(days=i)) for i in reversed(range(count))
    )


class LocalSource:
    def __init__(self, bars):
        self.bars = bars
        self.calls = []

    def load_window(self, asset_type, code, target, count):
        self.calls.append((asset_type, code, target, count))
        return self.bars[-count:]


def radar(source, tmp_path, *, name="合成股票", asset_type="a_share", codes=(CODE,)):
    return scan_pattern_radar(
        PatternRadarRequest(TARGET, codes),
        source=source,
        securities={CODE: ScanSecurity(CODE, name, asset_type)},
        output_dir=tmp_path,
    )


def signal(*, divergence=True, pattern=True, ratio=1.2, combined=True, change=2.0):
    return {
        "has_divergence": divergence,
        "divergence_info": {
            "prev_price": 10.0,
            "recent_price": 9.8,
            "prev_macd": -1.0,
            "recent_macd": -0.8,
            "days_apart": 45,
        }
        if divergence
        else {},
        "bullish_patterns": [("看涨吞没", "CDLENGULFING", 100)] if pattern else [],
        "close": 10.0,
        "change_pct": change,
        "macd": -0.8,
        "vol_ratio": ratio,
        "combined": combined,
    }


@pytest.mark.parametrize("label", ["none", "divergence", "combined", "pattern"])
def test_fixed_price_fixture_matches_actual_talib_and_legacy(label):
    fixture = fixture_data()
    assert fixture["synthetic"] is True
    assert fixture["commit"] == "bb0f96d493f6634a08a21750d96bcdd606231926"
    assert (
        fixture["source_sha256"]
        == "177aec1acb0bf5b209e5bc83d40faca0cdd6894ab5d1de3cd8e2c8908c018407"
    )
    case = fixture["cases"][label]
    data = {k: SimpleNamespace(values=np.asarray(v)) for k, v in case["ohlcv"].items()}
    assert json.loads(json.dumps(scan_one(data))) == case["expected"]


@pytest.mark.parametrize(
    "count,scanned,reason",
    [(59, 0, "insufficient_history"), (60, 1, None), (120, 1, None), (121, 1, None)],
)
def test_window_size_and_requested_cap(tmp_path, count, scanned, reason):
    source = LocalSource(make_bars(count))
    result = radar(source, tmp_path)
    assert result.scanned_count == scanned
    assert [s.reason for s in result.skipped] == ([reason] if reason else [])
    assert source.calls == [("a_share", CODE, TARGET, 120)]


@pytest.mark.parametrize(
    "mode,reason",
    [
        ("empty", "missing_history"),
        ("stale", "missing_target_day"),
        ("anchor", "invalid_history"),
        ("code", "invalid_history"),
        ("raw", "invalid_history"),
        ("duplicate", "invalid_history"),
        ("order", "invalid_history"),
        ("nan", "invalid_history"),
        ("negative_volume", "invalid_history"),
        ("envelope", "invalid_history"),
        ("non_numeric", "invalid_history"),
    ],
)
def test_bad_windows_are_distinct_from_no_signal(tmp_path, mode, reason):
    bars = list(make_bars())
    if mode == "empty":
        bars = []
    elif mode == "stale":
        bars = list(make_bars(61))[:-1]
    elif mode == "anchor":
        bars[0] = replace(bars[0], adjustment_anchor=TARGET - timedelta(days=1))
    elif mode == "code":
        bars[0] = replace(bars[0], stock_code="000001.SZ")
    elif mode == "raw":
        bars[0] = replace(bars[0], price_mode="raw")
    elif mode == "duplicate":
        bars[0] = bars[1]
    elif mode == "order":
        bars[0], bars[1] = bars[1], bars[0]
    elif mode == "nan":
        bars[0] = SimpleNamespace(**(vars(bars[0]) | {"close_price": Decimal("NaN")}))
    elif mode == "negative_volume":
        bars[0] = SimpleNamespace(**(vars(bars[0]) | {"volume": Decimal("-1")}))
    elif mode == "envelope":
        bars[0] = SimpleNamespace(**(vars(bars[0]) | {"high_price": Decimal("8")}))
    elif mode == "non_numeric":
        bars[0] = SimpleNamespace(**(vars(bars[0]) | {"close_price": None}))
    result = radar(LocalSource(bars), tmp_path)
    assert result.scanned_count == 0
    assert result.candidates == ()
    assert [(s.security_code, s.reason) for s in result.skipped] == [(CODE, reason)]


@pytest.mark.parametrize(
    "name,asset,reason",
    [
        ("", "a_share", "unknown_security_name"),
        ("合成", "unknown", "unknown_asset_type"),
    ],
)
def test_unknown_reference_never_reads_history(tmp_path, name, asset, reason):
    source = LocalSource(make_bars())
    result = radar(source, tmp_path, name=name, asset_type=asset)
    assert source.calls == []
    assert result.skipped[0].reason == reason


@pytest.mark.parametrize("codes", [(), ("invalid",), (None,), ("",), "600000.SH"])
def test_invalid_scope_fails_before_read_or_output(tmp_path, codes):
    source = LocalSource(make_bars())
    with pytest.raises(ValueError, match="invalid_request"):
        radar(source, tmp_path, codes=codes)
    assert not source.calls
    assert list(tmp_path.iterdir()) == []


def test_duplicate_codes_are_scanned_once_and_no_hit_is_not_skipped(tmp_path):
    source = LocalSource(make_bars())
    result = radar(source, tmp_path, codes=(CODE, CODE))
    assert result.scanned_count == 1
    assert result.detections == result.candidates == result.skipped == result.csv_paths == ()
    assert len(source.calls) == 1
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize(
    "recent,hit",
    [
        (-19.0, False),
        (math.nextafter(-19.0, 0), True),
        (-19.1, False),
        (float("inf"), False),
        (float("nan"), False),
    ],
)
def test_exact_five_percent_and_neighbours(recent, hit):
    close = [12.0] * 60
    close[10], close[55] = 10.0, 9.8
    dif = [-20.0] * 60
    dif[55] = recent
    assert detect_bottom_divergence(close, dif, require_prev_downtrend=False)[0] is hit


@pytest.mark.parametrize("previous", [0.0, 1e-8, -1e-8, math.nan, math.inf, -math.inf])
def test_invalid_previous_dif_is_not_divergence(previous):
    close = [12.0] * 60
    close[10], close[55] = 10.0, 9.8
    dif = [-20.0] * 60
    dif[10], dif[55] = previous, -1.0
    assert detect_bottom_divergence(close, dif, require_prev_downtrend=False) == (False, {})


@pytest.mark.parametrize("strength", [-100, 0, 99, 100, 200])
def test_all_ten_pattern_functions_use_last_bar_and_signal_threshold(monkeypatch, strength):
    import talib
    from quant_sys.pattern_radar import BULLISH_PATTERNS, scan_bullish_patterns

    for function in BULLISH_PATTERNS:
        monkeypatch.setattr(talib, function, lambda *args: np.array([200, strength]))
    data = np.array([10.0, 10.0])
    expected = [(name, function, strength) for function, name in BULLISH_PATTERNS.items()]
    assert scan_bullish_patterns(data, data, data, data) == (expected if strength >= 100 else [])


@pytest.mark.parametrize(
    "ratio,strength,combined",
    [(0.99, 100, False), (1.0, 100, True), (0.3, 200, True), (0.29, 200, True)],
)
def test_combined_uses_unrounded_ratio_or_strong_pattern(monkeypatch, ratio, strength, combined):
    import talib
    from quant_sys.pattern_radar import BULLISH_PATTERNS

    monkeypatch.setattr(
        "quant_sys.pattern_radar.detect_bottom_divergence", lambda *a, **k: (True, {})
    )
    monkeypatch.setattr(talib, "MACD", lambda *a, **k: (np.full(60, -0.8), None, None))
    monkeypatch.setattr(talib, "SMA", lambda *a, **k: np.full(60, 100.0))
    for i, function in enumerate(BULLISH_PATTERNS):
        monkeypatch.setattr(
            talib, function, lambda *a, value=strength if i == 0 else 0: np.array([value])
        )
    data = {k: SimpleNamespace(values=np.full(60, 10.0)) for k in ("open", "high", "low", "close")}
    data["volume"] = SimpleNamespace(values=np.full(60, 100 * ratio))
    assert scan_one(data)["combined"] is combined


@pytest.mark.parametrize(
    "name,allowed",
    [("ST合成", False), ("st合成", False), ("St合成", True), ("sT合成", True), ("合成股票", True)],
)
def test_name_filter_matches_legacy_case_sensitive_rule(monkeypatch, tmp_path, name, allowed):
    monkeypatch.setattr("quant_sys.pattern_radar.scan_one", lambda _: signal())
    result = radar(LocalSource(make_bars()), tmp_path, name=name)
    assert len(result.detections) == 1
    assert bool(result.candidates) is allowed
    assert bool(result.csv_paths) is allowed


@pytest.mark.parametrize(
    "divergence,pattern,combined,ratio,level",
    [
        (True, True, True, 0.3, "A-双重共振"),
        (True, True, True, 0.29, None),
        (True, False, False, 0.99, None),
        (True, False, False, 1.0, "B-底背离放量"),
        (False, True, False, 1.49, None),
        (False, True, False, 1.5, "C-形态放量"),
    ],
)
def test_export_level_and_volume_boundaries(
    monkeypatch, tmp_path, divergence, pattern, combined, ratio, level
):
    import csv

    monkeypatch.setattr(
        "quant_sys.pattern_radar.scan_one",
        lambda _: signal(divergence=divergence, pattern=pattern, combined=combined, ratio=ratio),
    )
    result = radar(LocalSource(make_bars()), tmp_path)
    assert [c.signal_level for c in result.candidates] == ([level] if level else [])
    if level:
        path = Path(result.csv_paths[0])
        assert path.read_bytes().startswith(b"\xef\xbb\xbf")
        with path.open(encoding="utf-8-sig", newline="") as stream:
            reader = csv.DictReader(stream)
            rows = list(reader)
            assert reader.fieldnames == [
                "信号等级",
                "代码",
                "名称",
                "类型",
                "收盘价",
                "涨跌幅%",
                "量比",
                "K线形态",
                "MACD",
                "背离前价",
                "背离近价",
                "背离前MACD",
                "背离近MACD",
                "背离间距日",
            ]
        assert len(rows) == 1
        assert rows[0]["信号等级"] == level
        if level.startswith("B"):
            assert rows[0]["K线形态"] == ""
        if level.startswith("C"):
            assert all(rows[0][k] == "" for k in reader.fieldnames[9:])
    else:
        assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize(
    "change,allowed", [(9.89, True), (9.9, False), (-9.89, True), (-9.9, False)]
)
def test_export_change_boundary_retains_unfiltered_signal(monkeypatch, tmp_path, change, allowed):
    monkeypatch.setattr("quant_sys.pattern_radar.scan_one", lambda _: signal(change=change))
    result = radar(LocalSource(make_bars()), tmp_path)
    assert len(result.detections) == 1
    assert bool(result.candidates) is allowed


def test_csv_groups_assets_by_reference_and_sorts_levels_then_volume(monkeypatch, tmp_path):
    import csv

    codes = ("600000.SH", "000001.SZ", "510300.SH", "000002.SZ")
    # The ETF uses an unusual prefix deliberately: explicit reference wins over
    # the old prefix heuristic, and this is an intentional migration difference.
    securities = {
        c: ScanSecurity(c, "合成", "exchange_etf" if c == "000002.SZ" else "a_share") for c in codes
    }
    outcomes = iter(
        [
            signal(divergence=False, combined=False, ratio=1.5),
            signal(ratio=1.2),
            signal(ratio=2.0),
            signal(divergence=False, combined=False, ratio=2.0),
        ]
    )
    monkeypatch.setattr("quant_sys.pattern_radar.scan_one", lambda _: next(outcomes))

    class Source:
        def load_window(self, asset, code, target, count):
            return make_bars(code=code)

    result = scan_pattern_radar(
        PatternRadarRequest(TARGET, codes),
        source=Source(),
        securities=securities,
        output_dir=tmp_path,
    )
    assert [c.security_code for c in result.candidates] == [codes[2], codes[1], codes[3], codes[0]]
    assert {Path(p).name for p in result.csv_paths} == {
        "候选池_股票_2025-10-30.csv",
        "候选池_ETF基金_2025-10-30.csv",
    }
    stock, etf = [
        list(csv.DictReader(Path(p).read_text(encoding="utf-8-sig").splitlines()))
        for p in result.csv_paths
    ]
    assert [r["代码"] for r in stock] == [codes[2], codes[1], codes[0]]
    assert all(r["类型"] == "个股" for r in stock)
    assert [r["代码"] for r in etf] == [codes[3]] and etf[0]["类型"] == "ETF/基金"


def test_empty_run_does_not_claim_or_remove_previous_same_date_csv(tmp_path):
    previous = tmp_path / "候选池_股票_2025-10-30.csv"
    previous.write_text("older artifact")
    result = radar(LocalSource(make_bars()), tmp_path)
    assert result.csv_paths == ()
    assert previous.read_text() == "older artifact"


def test_display_detection_keeps_old_numeric_fields_even_when_not_exported(monkeypatch, tmp_path):
    monkeypatch.setattr("quant_sys.pattern_radar.scan_one", lambda _: signal())
    result = radar(LocalSource(make_bars()), tmp_path, name="ST合成")
    (detection,) = result.detections
    assert (detection.close, detection.change_pct, detection.macd) == (10.0, 2.0, -0.8)
    assert result.candidates == ()


@pytest.mark.parametrize(
    "target,scope", [("2025-10-30", "explicit_subset"), (TARGET, "full_market")]
)
def test_invalid_date_or_scope_label_fails_before_io(tmp_path, target, scope):
    source = LocalSource(make_bars())
    with pytest.raises(ValueError, match="invalid_request"):
        scan_pattern_radar(
            PatternRadarRequest(target, (CODE,)),
            source=source,
            securities={},
            output_dir=tmp_path,
            input_scope=scope,
        )
    assert source.calls == [] and list(tmp_path.iterdir()) == []


def test_separate_legacy_export_loops_do_not_silently_deduplicate(monkeypatch, tmp_path):
    # Fix the branch contract independently of how scan_one normally produces
    # combined=True for this combination of inputs.
    monkeypatch.setattr(
        "quant_sys.pattern_radar.scan_one", lambda _: signal(combined=False, ratio=1.5)
    )
    result = radar(LocalSource(make_bars()), tmp_path)
    assert [item.signal_level for item in result.candidates] == ["B-底背离放量", "C-形态放量"]


def test_negative_adjusted_prices_with_valid_envelope_are_not_rejected(tmp_path):
    bars = tuple(
        replace(
            b,
            open_price=Decimal("-10"),
            high_price=Decimal("-9"),
            low_price=Decimal("-11"),
            close_price=Decimal("-10"),
        )
        for b in make_bars()
    )
    result = radar(LocalSource(bars), tmp_path)
    assert result.scanned_count == 1 and result.skipped == ()

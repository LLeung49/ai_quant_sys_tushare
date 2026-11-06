"""B02 local-only CLI and console compatibility checks."""

import json
import os
import subprocess
import sys
from contextlib import closing
from datetime import date, timedelta
from pathlib import Path

import pytest

from quant_sys.pattern_radar import (
    DivergenceDetail,
    PatternDetection,
    PatternRadarResult,
)
from quant_sys.scanner_cli import main
from quant_sys.scanner_market_data import PrepareMarketHistory, prepare_market_history
from quant_sys.scanner_market_source import TushareMarketHistorySource
from quant_sys.storage import SQLiteReleaseStore

TARGET = date(2025, 10, 30)
CODE = "600000.SH"


def seed_database(path, label="combined"):
    fixture = json.loads((Path(__file__).parent / "fixtures/pattern_radar_bars.json").read_text())
    values = fixture["cases"][label]["ohlcv"]
    days = tuple(TARGET - timedelta(days=i) for i in reversed(range(120)))

    class OfflineTransport:
        def request(self, api, params, fields):
            assert params["ts_code"] == CODE
            if api == "daily":
                items = [
                    [
                        CODE,
                        d.strftime("%Y%m%d"),
                        *[values[k][i] for k in ("open", "high", "low", "close", "volume")],
                        100,
                    ]
                    for i, d in enumerate(days)
                ]
            else:
                assert api == "adj_factor"
                items = [[CODE, d.strftime("%Y%m%d"), 1] for d in days]
            return {"fields": list(fields), "items": items}

    with closing(SQLiteReleaseStore(path)) as store:
        source = TushareMarketHistorySource(
            OfflineTransport(), store, trading_days=days, expected_days={CODE: days}
        )
        result = prepare_market_history(
            PrepareMarketHistory("a_share", "bounded_history", TARGET, (CODE,), days[0]), source
        )
        assert result.status == "success"


def args(path, *extra):
    return [
        "--date",
        str(TARGET),
        "--stock",
        CODE,
        "--name",
        f"{CODE}=合成股票",
        "--sqlite",
        str(path),
        *extra,
    ]


def detection(code, *, combined=False, divergence=True, patterns=(), ratio=1.2, asset="a_share"):
    return PatternDetection(
        code,
        "合成股票",
        asset,
        divergence,
        patterns,
        combined,
        ratio,
        DivergenceDetail(10.0, 9.8, -1.0, -0.8, 45) if divergence else None,
        10.0,
        2.0,
        -0.8,
    )


def mocked_result(monkeypatch, rows):
    result = PatternRadarResult(TARGET, "explicit_subset", len(rows), tuple(rows), (), (), ())
    monkeypatch.setattr("quant_sys.pattern_radar.scan_pattern_radar", lambda *a, **kw: result)


def test_console_restores_asset_signal_groups_and_explanations(monkeypatch, tmp_path, capsys):
    rows = [
        detection(CODE, combined=True, patterns=(("看涨吞没", "CDLENGULFING", 200),)),
        detection("000001.SZ", ratio=1.5),
        detection(
            "510300.SH",
            divergence=False,
            patterns=(("锤子线", "CDLHAMMER", 100),),
            asset="exchange_etf",
        ),
    ]
    mocked_result(monkeypatch, rows)
    assert main("pattern", args(tmp_path / "empty.sqlite")) == 0
    out = capsys.readouterr().out
    for text in (
        "股票 - 双重共振 (1",
        "股票 - 仅MACD底背离 (1",
        "ETF/基金 - 仅看涨K线形态 (1",
        "价10.0->9.8",
        "MACD-1.0->-0.8",
        "强",
        "45日",
        "10.00",
        "+2.00%",
        "1.5x",
        "形态命中分布",
    ):
        assert text in out
    assert "MACD底背离: 2" in out
    assert "看涨K线形态: 2" in out
    assert "双重共振: 1" in out


def test_console_orders_combined_by_pattern_count_then_ratio(monkeypatch, tmp_path, capsys):
    p = (("看涨吞没", "CDLENGULFING", 100),)
    rows = [
        detection("600001.SH", combined=True, patterns=p, ratio=3),
        detection("600002.SH", combined=True, patterns=p + p, ratio=1),
        detection("600003.SH", combined=True, patterns=p + p, ratio=2),
    ]
    mocked_result(monkeypatch, rows)
    assert main("pattern", args(tmp_path / "empty.sqlite")) == 0
    out = capsys.readouterr().out
    assert out.index("600003.SH") < out.index("600002.SH") < out.index("600001.SH")


def test_console_limits_single_signal_display_without_changing_total(monkeypatch, tmp_path, capsys):
    rows = [detection(f"{600000 + i:06}.SH", ratio=i + 1) for i in range(31)]
    mocked_result(monkeypatch, rows)
    assert main("pattern", args(tmp_path / "empty.sqlite")) == 0
    out = capsys.readouterr().out
    assert "600030.SH" in out and "600000.SH" not in out
    assert out.index("600030.SH") < out.index("600029.SH")
    assert "还有 1 只" in out and "MACD底背离: 31" in out


def test_actual_chinese_script_runs_from_installed_package_without_secrets(tmp_path):
    path = tmp_path / "prepared.sqlite"
    seed_database(path)
    output = tmp_path / "outputs"
    root = Path(__file__).resolve().parents[1]
    script = root / "src/pattern_detection/9-形态选股雷达.py"
    env = {
        k: v
        for k, v in os.environ.items()
        if k not in ("TUSHARE_TOKEN", "TUSHARE_API_URL", "DATABASE_URL", "PYTHONPATH")
    }
    done = subprocess.run(
        [sys.executable, str(script), *args(path, "--output-dir", str(output))],
        cwd=tmp_path,
        env=env,
        capture_output=True,
        text=True,
        timeout=20,
    )
    assert done.returncode == 0, done.stdout + done.stderr
    assert "股票 - 双重共振 (1" in done.stdout
    assert "扫描 1" in done.stdout and "候选 1" in done.stdout
    assert (output / "候选池_股票_2025-10-30.csv").exists()
    assert "Traceback" not in done.stderr


def test_default_range_and_date_use_prepared_local_history(tmp_path, capsys):
    path = tmp_path / "prepared.sqlite"
    seed_database(path, "none")
    assert (
        main(
            "pattern",
            [
                "--name",
                f"{CODE}=合成股票",
                "--sqlite",
                str(path),
                "--output-dir",
                str(tmp_path / "out"),
            ],
        )
        == 0
    )
    out = capsys.readouterr().out
    assert "2025-10-30" in out and "local_universe" in out
    assert "扫描 1，候选 0，跳过 0" in out


def test_unknown_name_is_visible_and_returns_no_scannable_result(tmp_path, capsys):
    path = tmp_path / "prepared.sqlite"
    seed_database(path)
    assert main("pattern", ["--date", str(TARGET), "--stock", CODE, "--sqlite", str(path)]) == 1
    assert "unknown_security_name" in capsys.readouterr().out


def test_output_write_failure_returns_safe_failure(tmp_path, capsys):
    path = tmp_path / "prepared.sqlite"
    seed_database(path)
    blocker = tmp_path / "not-a-directory"
    blocker.write_text("keep")
    assert main("pattern", args(path, "--output-dir", str(blocker))) == 1
    out = capsys.readouterr().out
    assert "扫描失败" in out and "Traceback" not in out
    assert blocker.read_text() == "keep"


@pytest.mark.parametrize("option", ["--stock", "--etf"])
def test_invalid_code_cli_rejected_before_database(option, tmp_path):
    with pytest.raises(SystemExit) as exc:
        main("pattern", [option, "bad", "--sqlite", str(tmp_path / "never-created.sqlite")])
    assert exc.value.code == 2
    assert not (tmp_path / "never-created.sqlite").exists()


def test_invalid_sqlite_path_is_safe_database_failure(tmp_path, capsys):
    blocker = tmp_path / "parent-file"
    blocker.write_text("keep")
    assert main("pattern", args(blocker / "db.sqlite")) == 1
    out = capsys.readouterr().out
    assert "扫描失败" in out and "Traceback" not in out
    assert blocker.read_text() == "keep"

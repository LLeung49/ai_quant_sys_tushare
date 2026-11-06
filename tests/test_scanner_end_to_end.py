from datetime import date, timedelta

from quant_sys.macd_market_scanner import MacdScannerRequest, scan_macd_momentum
from quant_sys.pattern_radar import PatternRadarRequest, scan_pattern_radar
from quant_sys.scanner_market_data import PrepareMarketHistory, prepare_market_history
from quant_sys.scanner_market_source import TushareMarketHistorySource
from quant_sys.scanner_windows import ScanSecurity
from quant_sys.scanner_cli import main as scanner_cli
from quant_sys.storage import SQLiteReleaseStore


def test_offline_provider_to_real_talib_scanners(tmp_path):
    target = date(2025, 10, 30)
    days = tuple(target - timedelta(days=i) for i in reversed(range(65)))
    code = "600000.SH"

    class Transport:
        def request(self, api, params, fields):
            dates = [
                d
                for d in days
                if params["start_date"] <= d.strftime("%Y%m%d") <= params["end_date"]
            ]
            if api == "daily":
                items = [[code, d.strftime("%Y%m%d"), 10, 11, 9, 10, 100, 100] for d in dates]
            else:
                items = [[code, d.strftime("%Y%m%d"), 1] for d in dates]
            return {"fields": list(fields), "items": items}

    store = SQLiteReleaseStore(tmp_path / "offline.sqlite")
    source = TushareMarketHistorySource(
        Transport(), store, trading_days=days, expected_days={code: days}
    )
    result = prepare_market_history(
        PrepareMarketHistory("a_share", "bounded_history", target, (code,), days[0]), source
    )
    assert result.status == "success"
    securities = {code: ScanSecurity(code, "合成股票", "a_share")}
    radar = scan_pattern_radar(
        PatternRadarRequest(target, (code,)),
        source=source,
        securities=securities,
        output_dir=tmp_path,
    )
    macd = scan_macd_momentum(
        MacdScannerRequest(target, (code,)),
        source=source,
        securities=securities,
        output_dir=tmp_path,
    )
    assert radar.scanned_count == 1 and not radar.skipped
    assert macd.scanned_count == 1 and not macd.skipped
    assert not macd.candidates
    store.close()
    args = [
        "--date",
        target.isoformat(),
        "--stock",
        code,
        "--name",
        f"{code}=合成股票",
        "--sqlite",
        str(tmp_path / "offline.sqlite"),
        "--output-dir",
        str(tmp_path),
    ]
    assert scanner_cli("pattern", args) == 0
    assert scanner_cli("macd", args) == 0
    default_args = [
        "--name",
        f"{code}=合成股票",
        "--sqlite",
        str(tmp_path / "offline.sqlite"),
        "--output-dir",
        str(tmp_path),
    ]
    assert scanner_cli("pattern", default_args) == 0
    assert scanner_cli("macd", default_args) == 0

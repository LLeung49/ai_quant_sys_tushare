from types import SimpleNamespace

import numpy as np
import talib

from quant_sys.macd_market_scanner import step1_filter_macd_momentum_trend


def test_crossover_day_volume_can_pass(monkeypatch):
    close = np.full(60, 10.0)
    volume = np.full(60, 100.0)
    volume[-2] = 150.0
    volume[-1] = 90.0
    dif = np.full(60, 0.1)
    dea = np.full(60, 0.1)
    dif[-2:] = (0.2, 0.3)
    dea[-2:] = (0.15, 0.2)
    monkeypatch.setattr(talib, "MACD", lambda *args, **kwargs: (dif, dea, dif - dea))
    monkeypatch.setattr(talib, "SMA", lambda *args, **kwargs: np.full(60, 100.0))
    data = {"close": SimpleNamespace(values=close), "volume": SimpleNamespace(values=volume)}
    matched, result = step1_filter_macd_momentum_trend(data)
    assert matched
    assert result["vol_ratio"] == 0.9
    assert result["vol_ratio_gc"] == 1.5
    assert result["gc_offset"] == 1

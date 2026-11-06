"""Fixed-seed baseline hashes from the read-only legacy commit.

The expected values were produced with numpy 2.4.6 and TA-Lib 0.6.8 by
executing only the relevant legacy function ASTs, without accessing a database.
"""

import hashlib
import json
from types import SimpleNamespace

import numpy as np

from quant_sys.macd_market_scanner import step1_filter_macd_momentum_trend
from quant_sys.pattern_radar import scan_one


def digest(value):
    payload = json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(payload.encode()).hexdigest()


def test_pattern_radar_matches_fixed_legacy_output():
    rng = np.random.default_rng(12)
    output = []
    for _ in range(200):
        close = 30 + np.cumsum(rng.normal(0, 0.25, 120))
        open_ = close + rng.normal(0, 0.1, 120)
        high = np.maximum(open_, close) + 0.1
        low = np.minimum(open_, close) - 0.1
        volume = rng.uniform(100, 500, 120)
        data = {
            key: SimpleNamespace(values=value)
            for key, value in zip(
                ("open", "high", "low", "close", "volume"), (open_, high, low, close, volume)
            )
        }
        output.append(scan_one(data))
    assert digest(output) == "c402531ff2ceee2aec1402153ee684a707865acc976a9e6e8fb2412c2217c6f0"


def test_macd_filter_matches_fixed_legacy_output():
    rng = np.random.default_rng(14)
    output = []
    for _ in range(200):
        close = 20 + np.cumsum(rng.normal(0.05, 0.5, 120))
        volume = rng.uniform(100, 500, 120)
        data = {"close": SimpleNamespace(values=close), "volume": SimpleNamespace(values=volume)}
        output.append(step1_filter_macd_momentum_trend(data))
    assert digest(output) == "8edb3d6f61e4a4490b848f1b5ffbd7e22d32538a58d55d8ee37d253e68702820"

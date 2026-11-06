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

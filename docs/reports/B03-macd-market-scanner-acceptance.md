# B03 MACD 扫描验收记录

状态：**PARTIAL**（2026-11-05）。

固定旧 commit 的 `step1_filter_macd_momentum_trend` 只读提取到内存，在 NumPy 2.4.6 / TA-Lib 0.6.8 下，对固定随机种子的 200 组 120 根合成数据与新实现逐项比较：200/200 一致，其中 4 组命中。固定基线摘要位于 `tests/test_legacy_scanner_regression.py`。

`tests/test_macd_market_scanner.py` 验证金叉日量比达到阈值而最新日未达标时仍通过；`tests/test_scanner_services.py` 验证 ST 命中仍保留在 CSV 并标记交易过滤；`tests/test_scanner_end_to_end.py` 使用模拟行情、SQLite 和真实 TA-Lib 验证主链。

限制：入口目前需显式代码和类别，历史名称需要点时证据或人工提供；尚无全市场范围验收、真实 ETF 因子/单位验收或全部旧版边界和显示对照。不可把函数对照或单股票真实样本称为完整迁移。

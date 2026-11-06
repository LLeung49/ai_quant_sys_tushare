# B02 形态雷达验收记录

状态：**PARTIAL**（2026-11-05）。

固定旧 commit 的 `scan_one` 等函数只读提取到内存，在 NumPy 2.4.6 / TA-Lib 0.6.8 下，对固定随机种子的 200 组 120 根合成 OHLCV 与新实现逐项比较：200/200 一致，其中 25 组有背离或形态。离线回归以固定基线摘要保存在 `tests/test_legacy_scanner_regression.py`，不依赖网络或旧库。

`tests/test_scanner_services.py` 验证了 A 级候选、预热不足和 ST 信号展示但不导出；`tests/test_scanner_end_to_end.py` 使用模拟行情、SQLite 和真实 TA-Lib 跑通读取。真实端点单股票内存链路各扫描器各处理 1 只，未验证全市场。

限制：实际使用入口目前需显式代码和类别；历史名称不具备点时证据时需人工提供；没有完整全市场输入、历史状态覆盖或全部旧版显示/错误路径对照，不能视为整卡验收通过。

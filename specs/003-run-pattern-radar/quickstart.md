# 验证指南

实施前先确认 C02 回填与共享限频状态；不重启回填、不清理正式库。C03 正在实施。以下步骤中，实际完成和未完成的证据以验收记录为准；回填期间使用隔离环境，勿修改正在使用的 `.venv`。

1. 在隔离环境核验 TA-Lib 安装与真实十种函数，确认旧源码固定 commit/hash，运行旧 AKShare 样本基线。
2. `/private/tmp/c03-radar-verify/bin/python -m pytest tests/pattern_detection tests/data_ingestion/test_market_universe_snapshot.py`：运行名单、算法和文件离线边界测试。
3. 使用项目既有标记机制显式运行 `tests/integration/test_c03_sources.py`，仅针对固定测试库或授权的有限只读样本；不清理正式库和 AKShare 基线库。
4. 检查两类 CSV、目标日、名单观察时间、数量守恒和异常；全市场验收另等 C02 回填和每日入口实跑证据。

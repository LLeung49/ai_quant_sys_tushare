# C12 验证计划（NOT_RUN）

1. `.venv/bin/pytest -q tests/morning_conference/test_etf_candidates.py tests/api/test_etf_candidates_api.py`：固定旧 selector 和 20 日证据同输入离线对照，映射缺表、质量/时点、qfq 和 MACD 缺口及只读 SQL 测试。
2. 运行 `.venv/bin/pytest -q` 及适用变更文件的 `.venv/bin/ruff check`，记录实际结果；默认不连接数据库或行情源。
3. 以正式项目库只读连接/事务，有限盘点本地 C11/C10 成功日期和映射表存在性/结构，调用 GET；记录日、层级、候选和不可用原因。不得建表、创建视图、写日志、补映射或联网。
4. 若映射表缺失或无合格记录，以 `not_available` 和真实覆盖限制交付，不从 ETF 名称、相关性或离线 fixture 构造正式候选。

# M1-03 单交易日股票受控发布｜验收方案

文档性质：模式 A（开发前）；所有状态为 ⚪ NOT_RUN。

| 项目 | 命令/场景 | 预期 | 状态 |
| --- | --- | --- | --- |
| 单元/闭环 | `.venv/bin/pytest tests/test_stock_publish.py -q` | 完整 Mock 三接口发布 raw/qfq/hfq；读取 qfq 一行 | ⚪ NOT_RUN |
| 缺换手率 | 同测试的 `daily_basic` 空响应 | 不发布，旧 current 不变 | ⚪ NOT_RUN |
| 缺因子 | 同测试的 `adj_factor` 空响应 | 不发布，旧 current 不变 | ⚪ NOT_RUN |
| 日期错位 | 同测试的错位 daily 行 | 不发布，安全错误 | ⚪ NOT_RUN |
| 离线回归 | `.venv/bin/pytest -q` | 默认无网络/真实库 | ⚪ NOT_RUN |
| 静态门禁 | `.venv/bin/ruff check src tests`、format check | 零问题 | ⚪ NOT_RUN |

真实端点/MySQL 发布不在本验收方案自动执行范围；需操作者提供有限日期和证券集合后另行记录。

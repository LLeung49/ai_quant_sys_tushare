# C02 验证指引（部分已有实现；本版任务待审阅）

1. 先审阅 C02 原料卡及任务，任务确认前不要执行业务改动。
2. 默认 `.venv/bin/pytest -q`、`.venv/bin/ruff check src tests`、`.venv/bin/ruff format --check src tests`；测试不访问网络或数据库。
3. 以文档化显式开关分别运行 AKShare、TuShare 和固定测试库 MySQL 的有限验收，记录命令、范围和结果；成功不得扩大解释为全市场覆盖。
4. 报告 `docs/reports/C02-market-update-acceptance.md` 区分执行与 NOT_RUN，人工核对业务数量、缺口及 SQL 回读。默认只预览；真实写入及全市场历史执行遵循用户授权边界。

5. 验证生效、迟到、修订、事件为空、两端相同但中间历史修订、中断重试及并发，分别记录真实请求和写入范围。
6. 日常增量与对账的请求范围须分开记录，定期完整历史读取不得宣传为增量；未完成最终验收保持 PARTIAL。全市场历史下载尚未授权。


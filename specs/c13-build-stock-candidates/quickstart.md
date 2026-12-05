# C13 验证计划（NOT_RUN）

1. `.venv/bin/pytest -q tests/morning_conference/test_stock_trend_candidates.py tests/api/test_stock_trend_candidates_api.py`：固定旧函数同输入对照、已确认字段/分位修正与旧输出差异、旧分母、历史成员及质量门禁、只读 SQL 和 API 测试。
2. 完整离线 `.venv/bin/pytest -q`、适用 `.venv/bin/ruff check` 及 C11/C12/C09 回归；记录实际命令、输出和警告，不以 fixture 作为真实覆盖。
3. 后续经允许的本机只读一致事务盘点既有日期、trend_follow 行业、成员、行情和历史 `rr_5` 排名，读取 GET 与上游对账；不写库、不发实时 TuShare、不拉 AKShare、不补数。
4. 将真实样本、可用/partial/不可用、历史观察时点、复权基准及旧/新差异写入 `docs/reports/C13-stock-candidates-acceptance.md`；历史或身份不足如实受限。

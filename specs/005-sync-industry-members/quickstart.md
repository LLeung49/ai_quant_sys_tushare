# C05 有限验证指引（2026-11-24 已执行）

1. 固定旧 blob 与最小依赖，只读核查正式库 `trade_stock_status` DDL；不打印连接值。
2. 临时 AKShare 基线库仅选有限行业运行旧链，记录请求、结果及四类旧 SQL 回读。网络失败即失败。
3. 共享预算内有限探测 TuShare `SW2021` 目录及当前/历史成员，核对权限、字段、页满、版本及 `out_date`。429 后停止额外探测。
4. 默认离线：

```bash
.venv/bin/pytest -q tests/morning_conference/test_industry_meta.py tests/data_ingestion/test_sw_industry_source.py
.venv/bin/pytest -q
.venv/bin/ruff check src tests
.venv/bin/ruff format --check src tests
git diff --check
```

5. 独立测试库物理核验：`C01_RUN_MYSQL=1 .venv/bin/pytest -q tests/integration/test_sw_industry_mysql.py`；测试内部强制路由到空 `ai_quant_sys_tushare_test`。最终结果 2 passed。
6. 六项实测证据见 `docs/reports/C05-industry-members-acceptance.md`；有限范围不等于全市场或历史全集覆盖。

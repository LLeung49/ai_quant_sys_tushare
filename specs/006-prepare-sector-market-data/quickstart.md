# C06 验证指引（计划，NOT_RUN）

先只读核验正式 `trade_sector_daily`、C01 单位、C05 覆盖及 `sw_daily` 实际服务契约；固定旧源码后于隔离 AKShare 库跑有限基线，再在明确授权范围内跑 TuShare。网络失败不能算通过。

```bash
.venv/bin/pytest -q tests/morning_conference/test_sector_market_data.py tests/data_ingestion/test_sw_daily_source.py
C01_RUN_MYSQL=1 .venv/bin/pytest -q tests/integration/test_sector_daily_mysql.py
.venv/bin/pytest -q
.venv/bin/ruff check src tests
.venv/bin/ruff format --check src tests
git diff --check
```

旧 fixture 预期收盘 1025、涨跌各 1、成交额 300 万元；官方 fixture 收盘 1234 且不混入旧序列。测试库必须确认 `ai_quant_sys_tushare_test`。所有命令是实施计划，当前未运行。

# C02-M02 验证指南

**当前状态：** 实施及离线验证已完成，固定测试库验收已通过；正式有限行情写、全市场及扫描仍按各自范围单独处理。最新结果见`docs/reports/C02-M02-market-increments-acceptance.md`。

## 环境和保护范围

- 默认使用离线fixture与mock，不触发TuShare/AKShare业务接口。
- 旧库绝不连接。正式库不用于集成测试；MySQL用例只允许固定`ai_quant_sys_tushare_test`，执行前断言库名。
- 不改`.specify/feature.json`（应仍指向008），不清理其他工作区改动。
- 真实来源探测、测试库MySQL、正式有限写和全市场运行互相独立，不能由离线测试授权推导。

## 专项离线测试

测试与对应fixture先落地再实现，按增量顺序执行：

```bash
.venv/bin/python -m pytest -q tests/data_ingestion/test_tushare_market_provider.py
.venv/bin/python -m pytest -q tests/data_ingestion/test_market_daily_batch.py
.venv/bin/python -m pytest -q tests/test_price_projection_store.py
.venv/bin/python -m pytest -q tests/data_ingestion/test_market_update.py
```

核心断言包括：事件unknown仍可由其他完整证据支持限定增量；证据不足/冲突零写；批量因子只取用一次；qfq历史变化不改raw/hfq旧行；qfq修复及三轨新增同事务；漂移/故障回滚、重跑幂等；软预算不冒充硬截止；旧目标缺行只报告；阶段计数守恒及错误脱敏。

## 外层离线及静态门禁

```bash
.venv/bin/python -m pytest -q
.venv/bin/ruff check src/data_ingestion/market_update.py src/data_ingestion/market_daily_batch.py src/data_ingestion/price_projection_store.py src/data_ingestion/tushare_transport.py tests/data_ingestion/test_market_update.py tests/data_ingestion/test_market_daily_batch.py tests/data_ingestion/test_tushare_market_provider.py tests/test_price_projection_store.py tests/integration/test_c02_mysql.py
.venv/bin/ruff format --check src/data_ingestion/market_update.py src/data_ingestion/market_daily_batch.py src/data_ingestion/price_projection_store.py src/data_ingestion/tushare_transport.py tests/data_ingestion/test_market_update.py tests/data_ingestion/test_market_daily_batch.py tests/data_ingestion/test_tushare_market_provider.py tests/test_price_projection_store.py tests/integration/test_c02_mysql.py
git diff --check
```

记录真实退出码和项目当前适用门禁；不引用其他切片测试计数。未配置门禁标NOT_CONFIGURED，网络失败不是通过。

## MySQL和来源实测（单独范围）

MySQL仅在获得固定测试库范围授权后运行`tests/integration/test_c02_mysql.py`。清理测试数据前必须断言数据库精确等于`ai_quant_sys_tushare_test`；验证三轨事务、qfq修复旧raw/hfq保护、回滚、幂等和双连接漂移。

真实来源探测前先列有限股票/ETF、目标日期、接口、最多尝试次数及退出条件；只读记录接口返回字段、覆盖、分页、耗时和错误，不写库。不得默认全市场或下载五年历史。

正式有限写、全市场补跑、扫描器验收需要另行明确范围和授权。任何未做项目保持NOT_RUN。

## 验收报告

将证据写入原料卡白名单内的`docs/reports/C02-M02-market-increments-acceptance.md`。分开报告离线功能、固定测试库、来源、正式写、真实性能、下游扫描；逐项对照11文件白名单和上游约束。不得声称未实测的加速、每日重刷数量或20日完成周期。

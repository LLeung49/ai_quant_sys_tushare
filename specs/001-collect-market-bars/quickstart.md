# C01实施后的验证指南

日期2026-11-17。C01已完成A→B及有限验收：163项离线、8项MySQL、2项只读主接口、A/B各2项真实落库通过。默认本地配置已指向正式库；实际操作仍显式选择来源和范围，旧表结构冲突先停止，测试只能用固定测试库。完整证据见[验收报告](../../docs/reports/C01-market-bars-acceptance.md)。

## 1. 准备最小环境

Python3.11.5–3.11.x，AKShare已固定1.20.45；依赖清单/锁已生成：

```bash
uv sync --frozen
uv run pytest -q
uv run ruff check src tests
uv run ruff format --check src tests
git diff --check
```

本轮已完成锁与frozen核验；不使用已删旧项目的`--extra api`或quant-sys命令。默认测试完全离线；真实开关默认关，未执行标NOT_RUN。保留原四份测试，不继承旧339等计数。

```bash
uv run pytest -q tests/data_ingestion/test_akshare_market_provider.py tests/data_ingestion/test_market_collection_cli.py tests/data_ingestion/test_market_row_validation.py tests/test_price_projection_store.py
uv run python 'src/data_ingestion/8-原始行情与复权数据采集.py' --help
```

预期原回归通过、import/--help零网络/DB；无效代码/日期/范围应在取数前拒绝。dry-run会取数，只保证零写，不能称离线。

## 2. 真实MySQL验证

本机三个目标库的授权已由用户执行并实际核验通过。新环境可参考[README](../../README.md)的统一库名建库/授权步骤。通过环境变量或被忽略的项目本地配置设置DATABASE_URL，**不把连接串放在命令行/报告中**。由本地MySQL管理工具创建明确独立schema：自动测试`ai_quant_sys_tushare_test`、AKShare临时对照`ai_quant_sys_tushare_akshare_baseline`、TuShare长期正式`ai_quant_sys_tushare`。只给目标库权限，不选择旧库。配置不存在时如实报告，不借用别库。

先将DATABASE_URL对准`ai_quant_sys_tushare_test`并保持该测试库为空；测试fixture会按`sql/001_market_daily_tables.mysql.sql`建立并清理自己创建的三表，无需预先手动建表。已有未知表时停止，不能为通过测试清空它们；正式库和临时对照库均不得用于此测试。

```bash
C01_RUN_MYSQL=1 uv run pytest -q tests/integration/test_c01_mysql.py
```

预期information_schema证明三张BASE TABLE、18/16/16列、精度/NULL/主键/日期索引正确；旧七列SELECT真实读取；合成两证券×两日×三轨12行量额/价格可核对。第2/3轨失败三表旧hash不变；重跑无重复；混快照/部分覆盖拒绝。SQLite/Fake不能替代这些证据。

## 3. A真实AKShare基线（B实施前必须通过）

安全切换DATABASE_URL到AKShare临时对照库`ai_quant_sys_tushare_akshare_baseline`、核对相同DDL；不复制旧.env。首次workers=1、股票ETF分别运行：

```bash
C01_RUN_MYSQL=1 C01_RUN_AKSHARE=1 uv run python 'src/data_ingestion/8-原始行情与复权数据采集.py' --provider akshare --stock-code 600519.SH --start-date 2026-09-17 --end-date 2026-09-18 --workers 1
C01_RUN_MYSQL=1 C01_RUN_AKSHARE=1 uv run python 'src/data_ingestion/8-原始行情与复权数据采集.py' --provider akshare --stock-code 510300.SH --start-date 2026-09-17 --end-date 2026-09-18 --workers 1
```

记录实际逐证券结果、三表日期/规范内容hash及旧SQL回读，保留实际AKShare来源/回退及整数量行为。pending不是通过，网络失败不是通过；本轮A已通过，随后才实施B；后续新环境也保留此迁移顺序。

## 4. B离线与真实TuShare

完成B实现后先离线专属断言：

```bash
uv run pytest -q tests/data_ingestion/test_tushare_market_provider.py tests/data_ingestion/test_c01_collection.py tests/data_ingestion/test_db_config.py
```

股票10/5/20直接映射，ETF4/3.2/4.8、量额一次换算、小数精度、分页/超时/脱敏、NULL基准、部分覆盖及回滚全部必须验证。

安全切到正式业务库`ai_quant_sys_tushare`，本地TuShare凭据/服务基址按项目既有安全方式加载，不发送或打印配置值：

```bash
C01_RUN_MYSQL=1 C01_RUN_TUSHARE=1 uv run python 'src/data_ingestion/8-原始行情与复权数据采集.py' --provider tushare --stock-code 600519.SH --start-date 2026-09-17 --end-date 2026-09-18 --workers 1
C01_RUN_MYSQL=1 C01_RUN_TUSHARE=1 uv run python 'src/data_ingestion/8-原始行情与复权数据采集.py' --provider tushare --etf-code 510300.SH --start-date 2026-09-17 --end-date 2026-09-18 --workers 1
```

```bash
C01_RUN_MYSQL=1 C01_RUN_TUSHARE=1 uv run pytest -q tests/integration/test_c01_sources.py
```

集成测试按开关分别只选择对应来源；A的真实来源测试可在A门禁使用C01_RUN_AKSHARE。只有显式MySQL开关允许写入。A/B价格可能不同，报告逐项说明来源/单位/复权基准，不能强制相同，也不把股票静态快照称为点时历史。

## 5. 全量回归与交付

关闭真实开关后重跑第1节全量命令。验收落盘docs/reports/C01-market-bars-acceptance.md，含12AC、11上游约束、六证据及每项实际命令/结果。本轮A/B/MySQL及适用门禁已通过；新增运行若未过应如实标PARTIAL，不继承本次结果。下一卡C02需另编原料卡。结构/字段含义查docs/DATA_DICTIONARY.md，来源hash/适配差异查C01-source-import-manifest.md，均由实施任务创建。

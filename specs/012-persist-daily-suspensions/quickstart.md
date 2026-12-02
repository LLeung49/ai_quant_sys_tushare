# C02-M03 验证指南

任务审查及实现已开始。以下命令是验证入口；实际结果和未完成项以 `docs/reports/C02-M03-daily-suspensions-acceptance.md` 为准。

## 目录定位

Git仍为`reinit/legacy-akshare-baseline`。SpecKit命令必须每次带：

```bash
SPECIFY_FEATURE_DIRECTORY=specs/012-persist-daily-suspensions SPECIFY_FEATURE_NO_PERSIST=1 bash .specify/scripts/bash/check-prerequisites.sh --json --require-spec --require-tasks --include-tasks
```

它定位文档，不切分支，也不提供隔离。2026-11-27只读核对共享`.specify/feature.json`指向`specs/008-backfill-sector-windows`，本卡不修改该指针。无extensions.yml/constitution.md，不重建或运行hook。

## 默认离线

```bash
.venv/bin/python -m pytest -q tests/data_ingestion/test_market_suspension_store.py tests/data_ingestion/test_market_update.py tests/data_ingestion/test_market_gap.py tests/data_ingestion/test_c01_collection.py tests/data_ingestion/test_market_collection_cli.py
.venv/bin/python -m pytest -q
git diff --check
```

适用Ruff check和format --check文件白名单见原料卡§10。只评估真实exit code和输出，不沿用历史计数；已有Starlette弃用警告须如实报告。不得为修复新测试放宽旧断言或把MySQL deselect计为通过。

合成演示应证明：两停牌日+20普通日仅2个事实键，价格新增0行；同样事实重试3次仍2键；删除报告后仍可查询；11-26停牌不排除11-27缺口；价格晚到后的读取不再返回停牌确认。

## 固定测试库MySQL（单独授权后）

```bash
C01_RUN_MYSQL=1 .venv/bin/python -m pytest -q tests/integration/test_market_suspension_mysql.py
```

测试内部必须安全派生现有连接凭据到固定`ai_quant_sys_tushare_test`（不输出值），连接前核对配置、连接后SELECT DATABASE断言；不能直接使用正式配置。拒绝已有同名测试表，不清理已有行业表，只清理本次创建对象。核验7列/主键/索引/UTC、幂等、回滚、三轨旧行不变和双连接后到价格反证。

本卡MySQL测试通过也不能关闭M02已有的计数失败。新SQL文件不因测试准备而自动应用正式库。

## 有限来源与正式迁移（分别授权）

有限来源仅复用suspend_d既有适配：指定一个交易日，最多2只股票的对应记录和ETF不得推断的负例；无适合真实正例则记录未覆盖。保留字段/日期/代码及观察时间脱敏摘要，不显示配置。所有尝试沿共享限流预算，错误不算通过；不新增全市场历史取数。

正式迁移前只读核查同名表结构、明确证券/日期及回退安排，再经授权应用`sql/005_security_daily_suspension.mysql.sql`；不删除/ALTER行情表。不自动开展历史补录、全市场运行、扫描、定时或部署。

## 管理查询示例

以下参数化查询在表实际建立且获得访问范围授权后使用，本轮不执行：

```sql
SELECT stock_code,trade_date,evidence_status,evidence_source,last_observed_at
FROM trade_security_daily_suspension
WHERE trade_date=%s
ORDER BY stock_code;
```

原始表查询展示曾确认事实及更正状态；业务判断只使用统一读服务（排除有效价格冲突）。确认停牌不代表当天有K线、可扫描或历史已完整。

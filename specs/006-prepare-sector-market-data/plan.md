# C06 实施计划

**输入**：[规格](spec.md)、[原料卡](../../docs/raw-materials/c06-prepare-sector-market-data.md)。**阶段**：任务审阅，尚未开发。

## 前置与技术栈

Python 3.11、现有 `.venv`/pytest/Ruff、Pandas/NumPy、PyMySQL、现有 httpx 传输；凭据沿用环境变量/忽略的 `.env`，不输出。固定旧 commit 只读；保持当前 `reinit/legacy-akshare-baseline` 及既有未提交工作。已物理确认 `db_config.py`、`tushare_transport.py`、C05 `industry_meta.py` 和两份 SQL 非空；功能不等于数据覆盖完整。

## 路径与职责

| 文件 | 责任 |
| --- | --- |
| `src/morning_conference/sector_rotation/sector_index_builder.py` | 固定旧代码及隔离 AKShare 基线 |
| `src/data_ingestion/sw_daily_source.py` | `sw_daily` 有界取数、字段/日期/单位校验 |
| `src/morning_conference/sector_rotation/sector_market_data.py` | `SectorMarketCommand`、统计、覆盖与写入协调 |
| `src/data_ingestion/tushare_transport.py` | 仅新增 `sw_daily` 类型及运行白名单 |
| `sql/003_sector_daily.mysql.sql` | 原料卡 §7.1 的旧字段兼容表与代码、来源及覆盖字段 |
| `tests/morning_conference/test_sector_market_data.py`、`tests/data_ingestion/test_sw_daily_source.py`、`tests/integration/test_sector_daily_mysql.py`、`tests/fixtures/c06/sector_market.json` | fixture、离线验证与独立 MySQL 实表 |
| `tests/data_ingestion/test_tushare_market_provider.py` | 白名单、拒绝其他接口、现有限流/429 回归 |
| `docs/reports/C06-sector-interface-research.md`、`docs/reports/C06-sector-market-acceptance.md` | 物理核验、分阶段有限源研究与六项验收 |

## 数据与顺序

1. 先只读核查正式表和 C01 量额物理口径、C05 实际查询/覆盖能力及限流；固定旧源码 SHA、最小依赖。仅字段存在不能证明单位与覆盖。
2. 准备 fixture、失败先行测试和目标 DDL；独立空测试库先验旧 21 列与旧实际 SQL。
3. 在临时 AKShare 库跑旧算法和真实有限样本；正式路径不得引用旧合成作为回退。
4. 仅将 `sw_daily` 加入现有传输白名单；有限中转探测字段、权限、4000 页限制、单位、日期/版本并记录。来源文档候选为 `vol` 万股×100→旧表的手、`amount` 万元×10000→元；真实口径未证前保持不可写。
5. 正式服务分片取行情、读取目标日成员与个股事实；源版本、代码、名称、日期、单位校验后按原料卡结构事务写入。行情和统计覆盖分别报告；缺成员及停牌不按零成交或平盘填补。
6. 完成 C05 缺口/历史可得性约束、独立 MySQL SQL、有限两源对照及全量离线回归；六证据验收。

## 红线和阻断

既有 `list_sw_members_as_of` 返回代码元组，不能从返回值推断完整性或历史当时可知；在覆盖不能证明时返回 partial/NULL，不能用事后更新的成员快照声称 PIT 完整。零成员不能以空响应证明。`trade_sector_daily` 名称唯一键与行业改名/旧表存量若冲突必须停止写入并修订方案；基线与正式序列禁止混用。文件白名单、用户确认的边界及限流不可绕过。

## 测试策略

按原料卡第 8/10 节先 fixture 和失败用例，再实现；默认离线，真实 MySQL 与来源测试显式启用。需验证旧 1025、新 1234、涨跌分母、单位、C05 不可用、4000 行饱和、429、独立物理 SQL、异常保旧和重复运行。六项证据区分 PASS、PARTIAL、NOT_RUN；采集有限数据须遵守用户授权。

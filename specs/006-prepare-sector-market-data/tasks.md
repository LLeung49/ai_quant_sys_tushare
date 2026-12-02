# Tasks：C06 行业日行情及必要成员统计

**输入**：[规格](spec.md)、[计划](plan.md)、[原料卡](../../docs/raw-materials/c06-prepare-sector-market-data.md)。  
**状态**：有限功能验收完成，数据覆盖 PARTIAL；逐项证据见 C06 接口研究、验收报告与 STATUS。任务编号表示执行顺序，不授权全量历史、自动定时、提交或部署。

## Phase 1：旧源、前序及物理事实

- [x] T001 在 `docs/reports/C06-sector-interface-research.md` 记录固定旧 commit 的 `sector_index_builder.py`、每日入口、data loader、K 线 repository 的 blob、函数签名、21 列 SQL、默认参数与最小依赖；只读，不连接旧库。
- [x] T002 在 `docs/reports/C06-sector-interface-research.md` 只读核对正式 `trade_sector_daily` 是否存在、DDL、索引和已有数据规模；核对 `sql/001_market_daily_tables.mysql.sql`、C01 代码及有限事实的量额单位，记录转换证据；冲突或未知时禁止写入。
- [x] T003 在 `docs/reports/C06-sector-interface-research.md` 核对 `src/morning_conference/sector_rotation/industry_meta.py` 的 C05 查询与 `trade_sw_industry/trade_sw_member_history` 物理范围，包括 `801992.SI`、三个未发布空行业、两只无源归属股票及 source-observed 时间；证明元组不等于完整覆盖或当时可知。
- [x] T004 在 `docs/reports/C06-sector-interface-research.md` 检查 `src/data_ingestion/tushare_transport.py` 实际同 checkout 锁、重试占位和业务码 429；核对同机采集并发，跨 checkout/主机共享未证。记录现有 `sw_daily` 未放行；白名单修改仅限 T012。

## Phase 2：离线 Harness 与物理表

- [x] T005 [P] 在 `tests/fixtures/c06/sector_market.json` 固定两股前收 10/20、收盘 11/19、前指数 1000、金额 100/200 万、官方收盘 1234、成员变动、部分行业、停牌及空/满页样本。
- [x] T006 [P] 在 `tests/morning_conference/test_sector_market_data.py` 写失败先行测试：旧等权 1025、涨跌各 1、成交额 300 万、缺前收分母、L1 子行业缺口、`801992.SI` 部分、未发布空响应、目标日成员及历史可得性；不得以当前成员回填历史。
- [x] T007 [P] 在 `tests/data_ingestion/test_sw_daily_source.py` 写失败先行测试：字段、代码/日期、SW2021、OHLC、量额 Decimal 单位转换、重复、空响应、4000 行饱和、非法数据、429 和范围外数据；网络默认隔离。
- [x] T008 在 `sql/003_sector_daily.mysql.sql` 落实原料卡 §7.1 的旧 21 列、类型/空值与行业代码、版本、来源、覆盖、观察时点及名称主键/代码唯一键/日期索引；既有表冲突不得破坏性覆盖。
- [x] T009 在 `tests/integration/test_sector_daily_mysql.py` 写隔离空 `ai_quant_sys_tushare_test` 物理 DDL、旧 21 列、data loader 与 350 根 K 线 SQL、NULL、事务回滚和幂等测试；仅测试库允许创建/清理。

## Phase 3：US1 旧 AKShare 基线（P1）

**独立验收**：旧 fixture 输出 1025、涨跌各 1、300 万元；真实有限 AKShare 当前成员及旧个股事实在临时库跑通。

- [x] T010 [US1] 从固定 commit 选择性复制 `src/morning_conference/sector_rotation/sector_index_builder.py`，保留旧函数及原始算法，环境适配与原 blob 差异写入 `docs/reports/C06-sector-interface-research.md`。
- [x] T011 [US1] 在 `src/morning_conference/sector_rotation/sector_market_data.py` 接入 `SectorMarketCommand(source_stage='akshare_baseline')`，仅向 `ai_quant_sys_tushare_akshare_baseline` 写有限基线，并运行 T005/T006/T009 与真实有限 AKShare 基线，记录实际来源/成员时间，不伪造历史 PIT。

## Phase 4：US2 TuShare 官方日线（P1）

**独立验收**：源 fixture 1234 保持 1234，与旧 1025 分开；旧 SQL 在独立物理表可读，失败保旧。

- [x] T012 [US2] 在 `src/data_ingestion/tushare_transport.py` 仅添加 `sw_daily` 的类型和运行白名单，并在 `tests/data_ingestion/test_tushare_market_provider.py` 覆盖允许该接口、其他未授权接口拒绝、共享限流与 429 原行为。
- [x] T013 [US2] 在 `src/data_ingestion/sw_daily_source.py` 实现有限行业/日期分片、字段/代码/日期/版本/OHLC/唯一性与 4000 行饱和校验；按 T002 核实的旧表单位和 T014 实测的中转单位转换，文档候选为 `vol ×100` 万股→手、`amount ×10000` 万元→元，不确定即阻断发布。
- [x] T014 [US2] 在 `docs/reports/C06-sector-interface-research.md` 记录有界 `sw_daily` 的权限、请求范围、字段、返回数据单位与日期、历史/分页和结果；只在共享预算下进行，网络失败、空或未证单位不得判通过。
- [x] T015 [US2] 在 `src/morning_conference/sector_rotation/sector_market_data.py` 实现 TuShare 分阶段、来源隔离、目标表事务写入与真实回读；按 T002 的现存结构核验结果执行 `sql/003_sector_daily.mysql.sql`，不拼接旧合成序列或覆盖未兼容数据。

## Phase 5：US3 按目标日成员统计（P1）

**独立验收**：已证成员的涨跌分母可对账；C05 未证历史、L1 子行业缺口及 `801992.SI` 返回 partial/NULL，不泄露未来信息。

- [x] T016 [US3] 在 `src/morning_conference/sector_rotation/sector_market_data.py` 以 C05 目标日成员及 C01 目标日/前交易日事实计算成员数、有效收盘、涨/跌/平、领涨、量额与可审计缺口；L1 同版全部 L2 子行业覆盖并去重，缺子行业不可标 complete。
- [x] T017 [US3] 在 `src/morning_conference/sector_rotation/sector_market_data.py` 对未知覆盖、事后观察而无当时可得性证据、`801992.SI` 部分批次、三个空行业、停牌和缺前收显式 partial/NULL；无证涨跌停与平均换手率为 NULL，旧基线占位 0 不作正式数据。
- [x] T018 [US3] 在 `tests/morning_conference/test_sector_market_data.py` 和 `tests/integration/test_sector_daily_mysql.py` 验证日期变动前后、旧批次/历史观测时间、L1 子行业缺口、分母守恒、NULL 不变成 0、故障回滚、重跑及范围外保旧。

## Final：验收与交付证据

- [x] T019 在 `docs/reports/C06-sector-market-acceptance.md` 汇总外层门禁、专属 Harness、白名单物理存在与旧 SQL、前序回归、上游不变量、剩余真实联调六项证据；将功能与数据覆盖分开标 PASS/PARTIAL/NOT_RUN，并更新 `docs/STATUS.md`。

## 依赖、并行与白名单核对

顺序：T001–T004 → T005–T009 → T010–T011 → T012–T015 → T016–T018 → T019。T005/T006/T007 为不同文件，可并行准备；基线必须先于正式 TuShare 改造。US1 可单独核验但不等于整卡交付。用户未要求子代理，本计划不自动派发。

| 原料卡 §11 交付物 | 任务 |
| --- | --- |
| `src/morning_conference/sector_rotation/sector_index_builder.py` | T001、T010–T011 |
| `src/data_ingestion/sw_daily_source.py` | T007、T013–T014 |
| `src/morning_conference/sector_rotation/sector_market_data.py` | T006、T011、T015–T018 |
| `src/data_ingestion/tushare_transport.py` | T004、T012 |
| `tests/data_ingestion/test_tushare_market_provider.py` | T012 |
| `sql/003_sector_daily.mysql.sql` | T002、T008–T009、T015 |
| `tests/morning_conference/test_sector_market_data.py` | T006、T018 |
| `tests/data_ingestion/test_sw_daily_source.py` | T007、T013 |
| `tests/integration/test_sector_daily_mysql.py` | T009、T018 |
| `tests/fixtures/c06/sector_market.json` | T005 |
| `docs/reports/C06-sector-interface-research.md` | T001–T004、T010–T011、T014 |
| `docs/reports/C06-sector-market-acceptance.md` | T019 |

**三态结论：齐 12/12；缺 0；多 0。** SpecKit 文档和项目要求的 `docs/STATUS.md` 为流程记录。原料卡 §9 排除的页面、评分、调度、ETF 映射、旧库与全量历史均未列入实施。§3.1 的六组约束分别由 T001/T010–T011、T007/T012–T015、T002/T008–T009/T015、T003/T006/T016–T018、T002/T009/T019、T004/T012/T014 承接；任何覆盖证据未证均不可伪称完整。

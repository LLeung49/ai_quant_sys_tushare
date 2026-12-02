# Tasks: C05 申万一二级分类与成员

**Input**: [spec.md](spec.md)、[plan.md](plan.md)、[原料卡](../../docs/raw-materials/c05-sync-industry-members.md)  
**Status**: C05 功能按已确认的 TuShare 口径验收；数据覆盖 PARTIAL。测试/fixture 排在对应实现前。  
**范围**: 仅 C05。任务编号是执行顺序，不授权自动全量抓取、提交或部署。

## Phase 1: Setup and source evidence

- [x] T001 固定旧 `industry_meta.py`、旧单测、行业消费者的 blob 和最小导入链，在 `docs/reports/C05-industry-interface-research.md` 记录来源、哈希、原始运行方式与基线边界。
- [x] T002 只读核对正式库 `trade_stock_status` 的实际 DDL、主键、列及已有行，并在 `docs/reports/C05-industry-interface-research.md` 记录与 `sql/002_sw_industry_members.mysql.sql` 目标结构的差异；结构冲突时停止修改库并回原料卡审查。
- [x] T003 检查 `src/data_ingestion/tushare_transport.py` 实际共享预算、重试与业务码 429 行为，有限核验 AKShare、TuShare 字段/权限/历史 `out_date` 及 2000 行饱和行为，脱敏记录于 `docs/reports/C05-industry-interface-research.md`；未经证实的历史查询保持不可用。

## Phase 2: Foundational Harness and schema

- [x] T004 [P] 按原料卡 §10 创建 `tests/fixtures/c05/sw_industry.json`：两级目录、四只旧版股票、退出/改归属、零成员、父码冲突及页满样本。
- [x] T005 [P] 在 `tests/morning_conference/test_industry_meta.py` 写失败先行的旧四查询兼容、限定范围保旧、历史日期两侧及冲突测试，断言方法名和输出契约与原料卡 §6 一致。
- [x] T006 [P] 在 `tests/data_ingestion/test_sw_industry_source.py` 写失败先行的两源字段、`SW2021` 父子码、`is_new=Y/N`、重复、缺列、空响应、2000 行饱和及 429 计数/退避测试；在 `tests/data_ingestion/test_tushare_market_provider.py` 补两个接口放行与其他接口仍拒绝的传输回归。
- [x] T007 在 `sql/002_sw_industry_members.mysql.sql` 定义最小兼容 `trade_stock_status` 与 `trade_sw_industry`、`trade_sw_member_history` 的完整列、主键和索引；保留已有正式表数据，不写破坏性迁移。
- [x] T008 在 `tests/integration/test_sw_industry_mysql.py` 写失败先行的独立空 `ai_quant_sys_tushare_test` DDL/旧四 SQL/事务回滚/历史时点实表测试；数据库名非测试库即拒绝执行。

## Phase 3: User Story 1 — AKShare current baseline (P1)

**Independent test**: 旧 fixture 四股当前归属与固定旧函数一致；有限 AKShare 基线只写临时库，旧 SQL 真实可读。

- [x] T009 [US1] 选择性复制固定旧源码至 `src/morning_conference/sector_rotation/industry_meta.py`，先保持旧函数名、默认 `level=2`、SQL 列语义和冲突行为；必要环境改动在 `docs/reports/C05-industry-interface-research.md` 与原 blob 逐项对照。
- [x] T010 [US1] 在 `src/data_ingestion/sw_industry_source.py` 增加用户确认的旧 `sw_index_second_info()`→本地 `index_second_info_sw()` 最小方法名包装，并实现 AKShare 有限目录/逐 L2 成员基线适配；在 `src/morning_conference/sector_rotation/industry_meta.py` 接入 `IndustrySyncCommand(source_stage='akshare_baseline')`。只写临时基线库当前投影，不造历史日期；运行 T004/T005/T008 相关测试及有限真实基线。

## Phase 4: User Story 2 — TuShare direct current members (P1)

**Independent test**: `SW2021` 行业代码/父级与当前成员一致；三张物理表及旧 SQL 可读；失败保旧、重跑幂等。

- [x] T011 [US2] 在 `src/data_ingestion/tushare_transport.py` 仅加入 `index_classify`、`index_member_all` 的类型及运行白名单；在 `src/data_ingestion/sw_industry_source.py` 实现两接口的有界请求、字段/父子/版本/日期/唯一性/页满校验，复用并实测共享 200 次/分钟预算及业务码 429 退避；中转契约不符则停止并更新 `docs/reports/C05-industry-interface-research.md`。
- [x] T012 [US2] 在 `src/morning_conference/sector_rotation/industry_meta.py` 实现正式 `sync_sw_industry_members` 的限定范围事务写入、目录/成员/旧当前投影一致性回读、覆盖状态和脱敏报告；范围外不动，空响应不清空。运行 T006/T008 相关测试与有限真实两源对照。

## Phase 5: User Story 3 — dated historical membership (P2)

**Independent test**: 已证历史区间的前/内/后查询正确；边界或覆盖未知时明确不可用，不查当前列。

- [x] T013 [US3] 在 `src/morning_conference/sector_rotation/industry_meta.py` 实现 `list_sw_members_as_of(industry_code,as_of_date)` 的版本/覆盖门禁和有证据的有效期查询；`out_date` 语义未证时拒绝争议日，历史修订保留可审计范围。运行 T005/T008 历史测试。

  2026-11-25 已按用户确认的半开业务规则实现基于 TuShare 观察批次的查询，独立 MySQL 测试通过；源历史全集仍未证，正式库仅单行业。功能按用户确认的来源口径完成验收；全市场及来源历史全集覆盖仍为 PARTIAL。

## Final phase: verification and acceptance

- [x] T014 在 `docs/reports/C05-industry-members-acceptance.md` 记录专属离线、独立 MySQL 物理 SQL、有限 AKShare/TuShare、全量前序回归、Ruff/diff、白名单物理核对和上游约束六项证据；功能与数据覆盖分别判定，未证项目写 NOT_RUN/PARTIAL。

## Dependencies and white-list check

执行顺序：T001–T003 → T004–T008（fixture/测试先于实现）→ T009–T010 → T011–T012 → T013 → T014。相互独立文件的 T004/T005/T006 可并行准备；本轮不使用子代理。MVP 是 US1 AKShare 当前读取基线，不能代替整卡交付。

| 原料卡 §11 文件 | 对应任务 |
| --- | --- |
| `src/morning_conference/sector_rotation/industry_meta.py` | T009–T010、T012–T013 |
| `src/data_ingestion/sw_industry_source.py` | T010–T011 |
| `src/data_ingestion/tushare_transport.py` | T011 |
| `sql/002_sw_industry_members.mysql.sql` | T007 |
| `tests/morning_conference/test_industry_meta.py` | T005 |
| `tests/data_ingestion/test_sw_industry_source.py` | T006 |
| `tests/integration/test_sw_industry_mysql.py` | T008 |
| `tests/fixtures/c05/sw_industry.json` | T004 |
| `tests/data_ingestion/test_tushare_market_provider.py` | T006、T011 |
| `docs/reports/C05-industry-interface-research.md` | T001–T003、T009、T011 |
| `docs/reports/C05-industry-members-acceptance.md` | T014 |

**三态结论：齐 11/11；缺 0；多 0。** 用户本轮确认仅增加两个接口名的传输白名单与对应回归；不扩展传输改造范围。SpecKit 文档与项目要求的 `docs/STATUS.md` 状态更新属于流程记录，不是新增业务交付概念。原料卡 §9 禁止的 C06 行情、ETF 映射、页面、全量历史、旧库、远端及定时均无任务。上游 3.1 六项约束分别由 T001/T010、T003/T011、T002/T007/T008、T004–T013、T003/T006/T011 和 T014 覆盖。

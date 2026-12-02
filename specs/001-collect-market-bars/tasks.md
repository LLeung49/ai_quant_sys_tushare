# Tasks: C01 股票与ETF有限行情采集

**Input**: 本目录spec.md、plan.md、research.md、data-model.md、contracts/market-collection.md、quickstart.md及确认原料卡。
**状态**: 2026-11-17，29项任务及C01有限DoD完成；本地未提交。命令和限制见验收报告。
**纪律**: 测试先行/伴随实现；A真实通过才改B；无commit/push/部署，未开启C02。

## Phase 1: Setup

- [x] T001 审查确认后执行speckit-analyze，以任务书/TechnicalSolution→卡§3.1→spec/plan/tasks→测试纵向核查12FR/12AC/11约束、签名/范围和下文文件映射；只在`specs/001-collect-market-bars/spec.md`、`plan.md`、`tasks.md`及同目录设计文档修订已授权内容，0阻断才进入T002；不恢复旧宪章、不改四初始文档。
- [x] T002 在`pyproject.toml`、`uv.lock`配置Python3.11及卡内最小依赖/pytest/ruff/src导入；生成锁后uv sync --frozen，核对安装依赖实际签名；在`.env.example`、`.gitignore`保留空占位/本地配置与输出忽略，未批准新依赖/配置键不得引入；差异记`docs/reports/C01-source-import-manifest.md`。

## Phase 2: Foundational（只带C01必需条件）

- [x] T003 在`tests/conftest.py`建立默认禁socket/HTTP/DB与无凭据环境隔离，明确C01_RUN_MYSQL/AKSHARE/TUSHARE显式分流；真实未运行不计PASS，不通过自动skip掩盖失败。
- [x] T004 在`tests/data_ingestion/test_db_config.py`先写连接前schema白名单、旧库/未知库拒绝、import/--help零IO、配置异常无值泄露断言；仅合成配置；T009适配后运行，先观察真实行为失败，不把缺模块当业务RED。
- [x] T005 在`tests/integration/test_c01_mysql.py`先写结构/旧SELECT/Decimal回读及第2/3表故障、幂等测试骨架：仅固定测试库ai_quant_sys_tushare_test，真实开关独立；核对18/16/16列、BASE TABLE/NULL/PK/日期索引，拒绝未知存量清理。
- [x] T006 按卡§7.2逐字建`sql/001_market_daily_tables.mysql.sql`三表DDL及`docs/DATA_DICTIONARY.md`逐字段含义/精度/NULL/键/索引/来源/读写方和唯一volume扩展理由；只生成文件，目标库结构冲突不自动ALTER/DROP/TRUNCATE。

## Phase 3: User Story 1 — AKShare有限基线 (P1，首个可演示结果)

**独立验收**：原回归、安全/范围Harness及真实MySQL通过；600519.SH和510300.SH各两日实际A三轨回读。网络失败/pending不计跑通。

### Tests first

- [x] T007 [US1] 从固定commit复制`tests/data_ingestion/test_akshare_market_provider.py`、`test_market_collection_cli.py`、`test_market_row_validation.py`、`tests/test_price_projection_store.py`；逐文件blob/内容hash记`docs/reports/C01-source-import-manifest.md`，不删原负qfq/仿射/事务断言，不执行尚未安全适配模块。
- [x] T008 [US1] 先按原样复制`src/data_ingestion/__init__.py`、`8-原始行情与复权数据采集.py`、`market_provider.py`、`akshare_market_provider.py`、`market_row_validation.py`、`price_projection_store.py`、`db_config.py`、`market_gap.py`、`akshare_market_fallback.py`、`price_projection_integrity.py`；在`docs/reports/C01-source-import-manifest.md`记录固定commit/blob/复制后SHA256；只读旧仓库，不复制旧.env、不执行原默认CLI。

### Safety adaptation and baseline

- [x] T009 [US1] 在任何源码运行前安全适配`src/data_ingestion/db_config.py`：保留函数签名、去旧默认值/旧配置查找，明确DATABASE_URL和A/B/test schema连接前白名单；运行T004，保证import零IO与脱敏；原始hash/安全diff单列，不改AKShare算法。
- [x] T010 [US1] 在`tests/data_ingestion/test_c01_collection.py`先写显式范围1/10/11只、1/365/366日、未来/反向日期、缺代码/起止、workers、OF/类别冲突、dry-run、历史停牌空响应/pending及安全退出码测试；保留原CLI内部测试，安全入口行为另测。
- [x] T011 [US1] 最小适配`src/data_ingestion/8-原始行情与复权数据采集.py`：显式provider/代码/日期，禁默认名单/missing-only，workers1–2、空停牌接受集、真实开关、--help零IO、dry-run不查停牌/不写；保留run_collection签名，封安全摘要与0/1/2退出，旧details不打印；T010逐项通过。
- [x] T012 [US1] 核对并必要适配`src/data_ingestion/price_projection_store.py`新库三表UPSERT/原单证券事务、UTC元数据及volume Decimal绑定；T005/原存储测试先行，不改A算法/整数口径，不为适配重写原校验；差异同步`docs/reports/C01-source-import-manifest.md`。
- [x] T013 [US1] 执行原四份测试及`tests/data_ingestion/test_db_config.py`、`test_c01_collection.py`；核对默认零外部IO，记录新测试实际计数/结果到`docs/reports/C01-market-bars-acceptance.md`，不得继承归档计数或放宽原断言。
- [x] T014 [US1] 显式开启MySQL执行`tests/integration/test_c01_mysql.py`：仅在固定ai_quant_sys_tushare_test空测试库创建三表、information_schema/旧七列SQL、合成12行/Decimal、重跑与故障rollback实测；更新`docs/DATA_DICTIONARY.md`实际验证状态和验收报告，禁止以Fake/SQLite替代。
- [x] T015 [US1] 在`tests/integration/test_c01_sources.py`加入固定两只/两日A来源验证，AKShare临时对照库ai_quant_sys_tushare_akshare_baseline分别执行原料卡AKShare命令及SQL回读，留真实来源/单位/日期/hash和原整数行为到`docs/reports/C01-market-bars-acceptance.md`；**A真实股票+ETF、MySQL和原回归全通过才允许T016–T023**，失败不可切源冒充完成。

## Phase 4: User Story 2 — TuShare替换 (P2，依赖A实测门禁)

**独立验收**：股票成品10/5/20逐值映射、ETF4/3.2/4.8及量额fixture全过；B库两类真实样本/旧SQL回读，解释与A来源差异。

### Tests first

- [x] T016 [US2] 在`tests/data_ingestion/test_tushare_market_provider.py`先写Fake transport与股票成品三轨独立值/禁止daily-adj_factor请求，ETF公式/尺度、代码资产隔离、缺列/行长/重复日期/目标日/因子/非法OHLC、量额精度/溢出/零量化、10000/5000/2000饱和/拆日/重复页、超时/限流/响应含敏感串脱敏断言。

### Implementation

- [x] T017 [US2] 新增`src/data_ingestion/tushare_transport.py`，只卡内TushareTransport.request签名及三API，受控HTTP无重定向、30秒最多3次、解包fields/items；异常仅安全码，不回显请求/响应/内部异常；以T016可控HTTP/Fake断言验证。
- [x] T018 [US2] 新增`src/data_ingestion/tushare_market_provider.py`，保持fetch_batch签名/旧MarketBatch；显式asset_types分流，股票stk_factor_pro直接映射；ETF日线/同日因子必要适配Decimal50位；量手/额×1000一次，精度/溢出拒绝，日期二分满页有界，股票未知基准None/非点时说明及逐证券来源provenance齐备；T016全过。
- [x] T019 [US2] 在`tests/data_ingestion/test_c01_collection.py`、`tests/integration/test_c01_mysql.py`先补股票NULL源基准/静态完整窗口、ETF双锚点/完整重投影、部分窗口requires_full_reprojection、历史覆盖更新目标拒绝、检查写入同事务和失败三表hash保持测试；原校验断言不减弱。
- [x] T020 [US2] 最小调整`src/data_ingestion/price_projection_store.py`、`market_row_validation.py`及`8-原始行情与复权数据采集.py`，writer日期允许date|None、传实际源基准、事务内窗口/最新目标检查与必要锁定、Decimal边界/规范指纹、rebuild_source标签；不新建版本/锁表，不统一伪造end_date源锚点；通过T019及原回归。
- [x] T021 [US2] 在`src/data_ingestion/8-原始行情与复权数据采集.py`接B provider/显式--etf-code，保留A调用与run_collection/单证券事务，来源错误只安全码、不自动回AKShare；在`tests/data_ingestion/test_c01_collection.py`验证混合类别/输出/目标日/开关。
- [x] T022 [US2] 执行`tests/data_ingestion/test_tushare_market_provider.py`、`test_c01_collection.py`、原四份回归及`tests/integration/test_c01_mysql.py`，真实Decimal/NULL/双锚点/事务证据记`docs/reports/C01-market-bars-acceptance.md`；股票直取不能被测试公式替代。
- [x] T023 [US2] 扩展`tests/integration/test_c01_sources.py`，在正式业务库ai_quant_sys_tushare运行两类固定两日TuShare采集及旧SQL，按接口/抓取时刻/单位/来源基准/日期/规范hash与A分列对照；更新`docs/reports/C01-market-bars-acceptance.md`和源码清单B差异；任何未过如实PARTIAL，不扩成全市场历史。

## Phase 5: User Story 3 — 混合失败与恢复验证 (P3)

**独立验收**：失败证券旧三轨不变，其他成功者保留且整轮非success；未知库连接前拒绝，日志无敏感串。基础安全已在T003–T014交付，本阶段只补跨边界验证。

- [x] T024 [US3] 在`tests/data_ingestion/test_c01_collection.py`和`tests/integration/test_c01_mysql.py`补两证券第二/第三表失败、成功者提交/失败者保旧、pending旧main差异、重跑恢复、混合来源/异常敏感串不出日志测试，先验证当前安全摘要/rollback边界。
- [x] T025 [US3] 根据T024在`src/data_ingestion/8-原始行情与复权数据采集.py`与`price_projection_store.py`核验并补齐逐证券错误安全映射/退出码/事务边界（仅已有契约）；实际执行`tests/integration/test_c01_mysql.py`故障与恢复，报告失败前后hash和非success状态，不篡改断言。
- [x] T026 [US3] 重跑`tests/data_ingestion/test_db_config.py`、`test_c01_collection.py`及显式`tests/integration/test_c01_mysql.py`，核对import/--help/默认测试零IO、凭据无输出、AKShare临时对照库与TuShare正式库隔离、测试清理只允许固定ai_quant_sys_tushare_test、业务SQL只访问三表，记录`docs/reports/C01-market-bars-acceptance.md`，不得扫描/修改旧库或qs来证明隔离。

## Phase 6: Polish & Cross-Cutting Concerns

- [x] T027 执行`uv sync --frozen`、全量pytest、ruff check/format --check src tests及git diff --check，对应`pyproject.toml`/`uv.lock`；关闭真实开关跑离线回归，真实测试另列，原风格必要改动在`docs/reports/C01-source-import-manifest.md`留证；未配置类型工具写NOT_CONFIGURED，不伪报通过。
- [x] T028 核对`docs/DATA_DICTIONARY.md`、源码清单、`README.md`与`specs/001-collect-market-bars/quickstart.md`实际操作一致；复核本目录spec/plan/tasks/research/data-model/contracts/requirements全部8文档及`docs/reports/C01-tushare-interface-research.md`证据边界，修订仅限已授权事实；不动四初始文档，不把旧版本库/点时回测写成已交。
- [x] T029 在`docs/reports/C01-market-bars-acceptance.md`完成六证据（外层、专属Harness、文件大小行数/真实三表旧SQL、原回归、11约束/12AC、人工剩余项），逐项实测结论；同步`docs/STATUS.md`、`docs/raw-materials/README.md`，全部门禁真实满足才勾完/标完成，否则保留PARTIAL及阻断，不启动C02。

## Dependencies & Execution Order

T001→T002→T003–T006→T007→T008→T009→T010→T011→T012→T013→T014→T015真实A门禁→T016→T017→T018→T019→T020→T021→T022→T023→T024→T025→T026→T027→T028→T029。T004/T005骨架可在T003后分别编写，但来源模块安全适配前不导入执行；缺模块不当业务RED。T006先只文件设计，不隐式连库。

每任务通过相应断言再推进；原样源码先hash再修改，T009前不运行。US3基础保护依赖已经进入US1/US2；各故事可独立展示结果，但B不能绕开A。首个MVP为US1，不代表C01完成；继续自动串行到六证据或真实门禁阻断，不以局部测试绿停工。

## Parallel Opportunities

本轮无并行执行任务授权；清单不标[P]，实施默认串行。若以后分工，T004安全测试与T005 MySQL测试骨架可在T003后各写各文件，合并前仍核对T009/T014；US1/US2不可跨A门禁并行，US3与US2共享文件不并行。只读文档核对可批量运行，不新增共享写入竞态。

## 架构约束与验收覆盖

| 上游ID | Spec | 落地/验证任务 | 原料卡验收 |
| --- | --- | --- | --- |
| FLOW-01 | FR-001 | T001、T007–T015（A门禁）、T023 | AC-01 |
| MIG-01 | FR-002 | T005、T006、T012、T014、T020、T022 | AC-02 |
| MIG-02 | FR-003 | T002、T008、T009、T014、T023、T026 | AC-11 |
| ASSET-01 | FR-004 | T010、T015、T016、T018、T021、T023 | AC-03 |
| DATA-01 | FR-005、FR-011 | T005、T014、T016–T018、T022 | AC-04、AC-09 |
| DATE-01 | FR-006 | T016、T018–T020、T022、T023 | AC-06 |
| SAFE-01 | FR-007、FR-012 | T010–T014、T019–T026 | AC-05、AC-10 |
| SEC-01 | FR-008、FR-011 | T002–T004、T009、T011、T017、T024–T027 | AC-07 |
| LIMIT-01 | FR-009 | T010、T011、T015、T021、T023 | AC-08 |
| META-01 | FR-004 | T010、T011、T016、T018、T021 | AC-03 |
| DIRECT-01 | FR-010 | T001（调查/DDL先决）、T006、T016–T018、T023 | AC-03、AC-12 |

第9节不做项：没有自动名单/日历/日更/补采/扫描/申万/页面/交易任务；market_gap等仅闭包，不开放能力。无拟调整架构决定或申请例外。下面白名单映射“齐”是计划覆盖，不是所有文件已存在。

## 第11节交付物逐文件映射

| 路径 | 负责/验证任务 | 当前状态 |
| --- | --- | --- |
| `src/data_ingestion/__init__.py` | T008 | 存在，已核验 |
| `src/data_ingestion/8-原始行情与复权数据采集.py` | T008、T010–T011、T020–T021、T025 | 存在，已核验 |
| `src/data_ingestion/market_provider.py` | T008 | 存在，已核验 |
| `src/data_ingestion/akshare_market_provider.py` | T008、T013、T015 | 存在，已核验 |
| `src/data_ingestion/market_row_validation.py` | T008、T013、T020 | 存在，已核验 |
| `src/data_ingestion/price_projection_store.py` | T008、T012、T019–T020、T025 | 存在，已核验 |
| `src/data_ingestion/db_config.py` | T008–T009 | 存在，已核验 |
| `src/data_ingestion/market_gap.py` | T008 | 存在，已核验 |
| `src/data_ingestion/akshare_market_fallback.py` | T008 | 存在，已核验 |
| `src/data_ingestion/price_projection_integrity.py` | T008 | 存在，已核验 |
| `src/data_ingestion/tushare_market_provider.py` | T016、T018 | 存在，已核验 |
| `src/data_ingestion/tushare_transport.py` | T016–T017 | 存在，已核验 |
| `sql/001_market_daily_tables.mysql.sql` | T006、T014 | 存在，已核验 |
| `tests/data_ingestion/test_akshare_market_provider.py` | T007、T013、T022 | 存在，已核验 |
| `tests/data_ingestion/test_market_collection_cli.py` | T007、T013、T022 | 存在，已核验 |
| `tests/data_ingestion/test_market_row_validation.py` | T007、T013、T022 | 存在，已核验 |
| `tests/test_price_projection_store.py` | T007、T012–T013、T022 | 存在，已核验 |
| `tests/conftest.py` | T003 | 存在，已核验 |
| `tests/data_ingestion/test_tushare_market_provider.py` | T016–T018、T022 | 存在，已核验 |
| `tests/data_ingestion/test_c01_collection.py` | T010–T011、T019、T021、T024–T026 | 存在，已核验 |
| `tests/data_ingestion/test_db_config.py` | T004、T009、T013、T026 | 存在，已核验 |
| `tests/integration/test_c01_mysql.py` | T005、T014、T019、T022、T024–T026 | 存在，已核验 |
| `tests/integration/test_c01_sources.py` | T015、T023 | 存在，已核验 |
| `pyproject.toml` | T002、T027 | 存在，已核验 |
| `uv.lock` | T002、T027 | 存在，已核验 |
| `.env.example` | T002 | 存在，已核验 |
| `.gitignore` | T002 | 存在，已核验 |
| `docs/DATA_DICTIONARY.md` | T006、T014、T028 | 存在，已核验 |
| `docs/reports/C01-tushare-interface-research.md` | T001、T028 | 存在，已核验 |
| `docs/reports/C01-source-import-manifest.md` | T002、T007–T009、T023、T027 | 存在，已核验 |
| `docs/reports/C01-market-bars-acceptance.md` | T013–T015、T022–T029 | 存在，已核验 |
| `README.md` | T028 | 存在，已核验 |
| `docs/STATUS.md` | T029 | 存在，已核验 |
| `docs/raw-materials/README.md` | T029 | 存在，已核验 |
| `specs/001-collect-market-bars/spec.md` | T001、T028（本轮已生成，实施再复核） | 存在，已核验 |
| `specs/001-collect-market-bars/plan.md` | T001、T028（本轮已生成，实施再复核） | 存在，已核验 |
| `specs/001-collect-market-bars/tasks.md` | T001、T028（本轮已生成，实施再复核） | 存在，已核验 |
| `specs/001-collect-market-bars/research.md` | T001、T028（本轮已生成，实施再复核） | 存在，已核验 |
| `specs/001-collect-market-bars/data-model.md` | T001、T028（本轮已生成，实施再复核） | 存在，已核验 |
| `specs/001-collect-market-bars/quickstart.md` | T001、T028（本轮已生成，实施再复核） | 存在，已核验 |
| `specs/001-collect-market-bars/contracts/market-collection.md` | T001、T028（本轮已生成，实施再复核） | 存在，已核验 |
| `specs/001-collect-market-bars/checklists/requirements.md` | T001、T028（本轮已生成，实施再复核） | 存在，已核验 |

白名单共42个文件，全部有负责/验证任务；缺0、多0。工具上下文`.specify/feature.json`由specify更新，不属于业务公开概念，未改其他工具/技能。物理交付完整性留待T029实际核验，当前不能报功能PASS。

## 历史执行检查点（2026-11-17，授权前）

T002–T013已完成对应环境/骨架/源码导入及离线验证；T005是测试编写任务，真实执行仍属T014，不能把其勾选当MySQL通过。原62项回归+22项DB安全+24项CLI=108项离线通过，7项真实测试默认deselected/NOT_RUN。另显式只读AKShare主接口测试2项通过，无历史回退/DB。T014遇本机MySQL创建专用库1044权限不足，待管理员按README配置；T015完整落库基线未过，因此T016以后未开始。

## 用户校准：数据库命名

按用户本轮明确要求更新全部后续任务/代码/配置/建库授权语句：正式ai_quant_sys_tushare、固定测试ai_quant_sys_tushare_test、迁移期临时AKShare对照ai_quant_sys_tushare_akshare_baseline；不按切片或日期分库。先前T014的1044是旧临时命名的实测，新名称权限本轮未重测；不据此改写历史成功/失败。正式库既有数据保留，不自动迁移、改名或删除库。

## 最终执行检查点（2026-11-17）

用户完成授权后T014真实MySQL8项通过、T015真实A两类落库通过，随后T016–T023实现TuShare并完成离线/真实B。T024–T026真实服务器故障、混合失败与恢复/安全结果验证通过；T027–T029完成frozen安装、163离线/14显式真实测试、独立审查修复及六证据/42文件闭环。无未解决Critical/Important。C01只交有限显式采集，C02自动名单/日更/补采未实施。

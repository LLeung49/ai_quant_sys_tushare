# Tasks: C02-M03 每日停牌事实持久化

**Input**: 本目录spec.md、plan.md、research.md、data-model.md、contracts/daily-suspensions.md及quickstart.md。
**Status**: M03限定功能范围已核验并按用户同意的历史过程偏差收口；标记完成的五项不表示缺失的历史证据已补回。最新实测和外部边界以 `docs/reports/C02-M03-daily-suspensions-acceptance.md` 与 `docs/STATUS.md` 为准；不能将离线通过视为全市场验收。
**Tests**: 原料卡明确要求测试先行；新增测试须观察对应行为失败，再写实现，不删除旧断言。
**Workspace**: 用户已批准本轮在当前分支编制文档，C02全市场优化收口后统一审查合主干；不自动切分支、commit、merge、push。业务实施前须明确沿用当前工作区的执行范围，不把文档例外默认为更大操作授权。

## Phase 1: Setup

- [x] T001 在 `docs/STATUS.md` 记录当前工作区授权、前序文件/测试基线、M02历史11通过1失败及后续13通过事实和M03范围；复核 `specs/012-persist-daily-suspensions/` 八份文档与原料卡一致。共享feature指针当前为`specs/008-backfill-sector-windows`；阶段前摘要缺失如实记录，不覆盖他卡成果。**用户接受历史偏差：实施前摘要不可补回；勾选表示核对动作收口，不证明原摘要存在。**
- [x] T002 在 `tests/fixtures/c02/daily_suspensions.json` 建立合成两停牌日+20普通日、三轨起点、范围外、目标晚于末行情、无基线/不同起点、ETF、日内/R、重复/饱和、旧观察及并发价格场景；所有字段日期明确，测试实际读取fixture。（FR-001、003–009）

## Phase 2: Foundational

- [x] T003 在 `tests/data_ingestion/test_market_suspension_store.py` 先写契约和输入保护测试：两个数据类/两个函数签名逐字对齐、source固定、UTC观察、空输入零IO、起点不一致/无基线/范围外零写、参数范围倒置失败；用合成DB连接验证，不触真实IO。（FR-002–006、015–017）**用户接受历史偏差：最早仅有导入错误，不能证明业务断言全部先红；覆盖已验证。**
- [x] T004 在 `sql/005_security_daily_suspension.mysql.sql` 写原料卡完整7列DDL：VARCHAR(16)/DATE/ENUM(confirmed,revoked,conflict)/VARCHAR(32)/两个DATETIME(6)全部NOT NULL，resolution_reason VARCHAR(64)可空，联合PK和日期状态索引；在 `src/data_ingestion/market_suspension_store.py` 定义已定模型、schema检查及安全输入边界。DDL无自动应用、无旧表DROP/ALTER、无新配置。（FR-001–005、016–017）

## Phase 3: User Story 1 - 准确日期的稀疏事实 (P1)

独立验收：2个正向停牌日只产生2个键、三轨新增0行；重放3次不增行；范围规则逐个验证。

- [x] T005 [US1] 在 `tests/data_ingestion/test_market_suspension_store.py` 先写事务保存反例：首次时间不变、更新/不变计数按事实键、同证券多日原子回滚、跨证券失败独立、实际价格冲突新建0行；目标日可晚于MAX行情，三轨起点当日存在价格则冲突。（FR-001、004–006、008–009、011）**用户接受历史偏差：部分反例在实现后补写，不能追认全部测试先行；覆盖已验证。**
- [x] T006 [US1] 在 `src/data_ingestion/market_suspension_store.py` 实现 `persist_confirmed_suspensions`，按证券稳定顺序事务、事务内重读三轨起点及准确日期价格，只写新表；先commit再计数，DB错误脱敏；无基线/不一致/范围外明确未解决，不修改三轨writer。（FR-001–006、008–009、011）
- [x] T007 [US1] 在 `tests/data_ingestion/test_market_suspension_store.py` 先写按证券/日期读取、100只分组、同连接价格冲突过滤、缺表/读失败抛错、空输入零IO、revoked/conflict不返回的反例；无记录不推断正常。（FR-008、014–015、018）
- [x] T008 [US1] 在 `src/data_ingestion/market_suspension_store.py` 实现 `read_confirmed_suspension_dates`，只读、有界日期、有效范围及实际价格冲突过滤；返回每个请求代码的frozenset，DB失败不伪装空，读取不持久化更正。（FR-008–009、014–015、018）

## Phase 4: User Story 2 - 日更与补缺按同日复用 (P1)

独立验收：预置US1事实后删除报告仍能解释同日无价，次日不沿用；日更/补缺/有限入口一致。

- [x] T009 [US2] 在 `tests/data_ingestion/test_market_update.py` 先写所有停牌出口的持久化覆盖反例：目标日快路径、连续缺日、普通单证券核验、批量缓存携带和历史缺日；确认只写报告时失败；覆盖写失败pending、其他缺口不被清除、dry-run零写且无新请求、ETF不推断、日历非法日期不得构造事实。（FR-003–005、010–015）**用户接受历史偏差：部分回归在接线后补写，不能追认全部测试先行；覆盖已验证。**
- [x] T010 [US2] 在 `src/data_ingestion/market_suspension_store.py` 增加私有证据观察适配，复用既有 `_reference_rows` 和TuShareTransport的按日/有界单证券参数；在 `tests/data_ingestion/test_market_suspension_store.py` 验证S空时间段、R/日内、页满5000、重复、错误代码/日期、空/429的保真行为；不改market_universe公共接口、不新增逻辑来源查询。（FR-003、007、013、016）
- [x] T011 [US2] 在 `src/data_ingestion/market_update.py` 接入新模块：库存分组读取准确日期持久化事实，复用已校验日历和同日观察；覆盖T009所有出口并先保存再报持久化成功；保持价格日期、三轨事务、历史维护、扫描门禁和已有日更事实；100只场景无逐证券事件请求放大。（FR-010–015、018）
- [x] T012 [US2] 在 `tests/data_ingestion/test_market_gap.py`、`tests/data_ingestion/test_c01_collection.py`、`tests/data_ingestion/test_market_collection_cli.py` 先写11-26不解释11-27、旧raw末日标记不排除目标缺口、读取失败非成功、无日期兼容返回空、main显式传end_date且CLI选项不变测试。（FR-010、012、015、018）
- [x] T013 [US2] 在 `src/data_ingestion/market_gap.py` 和 `src/data_ingestion/8-原始行情与复权数据采集.py` 改用准确日期统一读取，保留find_missing_market_codes签名及一参get_latest_suspended_codes可调用；后者新增可选target_date供内部传end_date，无日期安全返回空，不以旧日标记确认全天停牌；失败按原出口脱敏。（FR-010、015–016、018）

## Phase 5: User Story 3 - 更正与冲突可见 (P2)

独立验收：一条已确认事实受到明确更正、空响应、旧观察和实际价格反证时分别得到预期状态；不创建新的负状态键。

- [x] T014 [US3] 在 `tests/data_ingestion/test_market_suspension_store.py` 先写新同日R/日内只更正已有键、空/失败/饱和不撤销、别日R无影响、S过滤缺席不撤销、旧观察不覆盖、同时间矛盾拒绝、first_confirmed_at永不变的反例。（FR-006–008）**用户接受历史偏差：部分反例在实现后补写，不能追认全部测试先行；覆盖已验证。**
- [x] T015 [US3] 在 `src/data_ingestion/market_suspension_store.py` 私有处理明确观察更正：无新键的revoked/conflict更新和较新正向恢复；稳定reason且不泄漏原文，写侧发现价格反证标既有conflict；在 `src/data_ingestion/market_update.py` 消费同份观察中的更正，不增加来源请求。（FR-006–009、013、016）
- [x] T016 [US3] 在 `tests/data_ingestion/test_market_suspension_store.py` 和 `tests/data_ingestion/test_market_update.py` 覆盖晚到价格、状态存储失败但价格已提交、必需读取失败、撤销后不排缺、报告删除恢复及混合多证券结果归属；修正本卡实现至通过，不改旧行情算法/公差。（FR-008–012、015、018）

## Phase 6: Polish & Cross-Cutting Concerns

- [x] T017 在 `tests/integration/test_market_suspension_mysql.py` 编写显式mysql Harness：连接前派生固定测试配置、连接后断言ai_quant_sys_tushare_test，只创建/清理自有缺失对象；真实7列/PK/索引/UTC、2键幂等、失败回滚、三轨全列摘要不变、双连接价格晚到及已有行业表留存。此任务编写/收集用例，不等于执行或通过。（FR-002、006、008–009、017）
- [x] T018 更新 `docs/DATA_DICTIONARY.md` 新表字典、 `docs/raw-materials/README.md` 的C02维护卡串行依赖、原料卡 `docs/raw-materials/c02-m03-persist-daily-suspensions.md` 的已确认状态和 `docs/STATUS.md` 证据；价格/状态范围与来源未实测明确分开。（FR-002、004–005、018）
- [x] T019 按 `specs/012-persist-daily-suspensions/quickstart.md` 运行离线专项、默认全套、原料卡白名单Ruff check/format --check与git diff --check；在 `docs/reports/C02-M03-daily-suspensions-acceptance.md` 记录真实命令、exit和日志，未选择MySQL/来源用例不得计通过。（FR-001–018）
- [x] T020 在 `docs/reports/C02-M03-daily-suspensions-acceptance.md` 做六证据对照：外层门禁、Harness、文件存在与物理验收、前序回归、原料卡§3.1强约束、剩余真实项；M02历史失败及后续修正独立列出，不声明全市场完成。
- [x] T021 仅取得本卡固定测试库执行授权后运行 `tests/integration/test_market_suspension_mysql.py`，将物理库名、事务/回滚/幂等/冲突结果记入 `docs/reports/C02-M03-daily-suspensions-acceptance.md`；未授权保持NOT_RUN，不勾为实测完成。（FR-017）
- [x] T022 按 `specs/012-persist-daily-suspensions/quickstart.md` 有限核验股票正例及ETF不推断负例：同日股票真实S与ETF真实空响应各一只，ETF响应离线重放后pending且零停牌写入；记录真实范围及限制。（FR-003、013、017）
- [x] T023 只有另外明确正式迁移/有限写证券日期范围后，检查同名对象再应用 `sql/005_security_daily_suspension.mysql.sql` 并有限回读，将结果记入 `docs/reports/C02-M03-daily-suspensions-acceptance.md`；禁止连带全市场回填/扫描，未授权NOT_RUN。（FR-002、017）
- [x] T024 在 `specs/012-persist-daily-suspensions/tasks.md`、 `docs/STATUS.md` 和 `docs/reports/C02-M03-daily-suspensions-acceptance.md` 核对已执行状态、文件白名单、约束和遗留；不修改共享feature指针及其他切片成果，C02全市场优化收口后由用户统一审查合主干，无自动commit/merge。历史证据缺失和未验证项仍按报告开放。

## Dependencies & Execution Order

T001 → T002–T004 → US1(T005–T008) → US2(T009–T013) → US3(T014–T016) → T017–T020；T021/T022/T023分别受外部范围门约束，最后T024汇总实际完成及未完成。

US2/US3依赖US1的事实存取，不是跨切片环；每个故事可在基座完成后用自己的合成场景独立验证。当前共享同一业务模块和同一数据库，不安排并行代理/并行真实运行。可分离的静态文件核对可以批量读取；同模块测试与实现仍顺序处理。没有[P]任务是有意避免共享文件冲突。

## Implementation Strategy

MVP先实现US1，证明稀疏、起点和幂等；然后接入US2，最后补齐US3更正和并发反证。MVP只是验证阶段，不能跳过后续任务提前宣称整卡完成。每项先测试后实现，测试失败就定位，不靠调宽断言完成。外部任务未授权时不执行、不计通过，离线部分可交付但整体验收PARTIAL。

## 白名单三态核对

**齐：25个文档/交付路径均有责任任务；缺：0；多：0。** 其中17条原料卡主清单路径+8份明确SpecKit文档；这是计划覆盖，不是已交付文件存在证明。

| 路径 | 任务 |
| --- | --- |
| docs/raw-materials/c02-m03-persist-daily-suspensions.md | T018 |
| src/data_ingestion/market_suspension_store.py | T004、T006、T008、T010、T015 |
| sql/005_security_daily_suspension.mysql.sql | T004、T023 |
| src/data_ingestion/market_update.py | T011、T015–T016 |
| src/data_ingestion/market_gap.py | T013 |
| src/data_ingestion/8-原始行情与复权数据采集.py | T013 |
| tests/data_ingestion/test_market_suspension_store.py | T003、T005、T007、T010、T014、T016 |
| tests/data_ingestion/test_market_update.py | T009、T016 |
| tests/data_ingestion/test_market_gap.py | T012 |
| tests/data_ingestion/test_c01_collection.py | T012 |
| tests/data_ingestion/test_market_collection_cli.py | T012 |
| tests/fixtures/c02/daily_suspensions.json | T002 |
| tests/integration/test_market_suspension_mysql.py | T017、T021 |
| docs/DATA_DICTIONARY.md | T018 |
| docs/reports/C02-M03-daily-suspensions-acceptance.md | T019–T024 |
| docs/raw-materials/README.md | T018 |
| docs/STATUS.md | T001、T018、T024 |
| specs/012-persist-daily-suspensions/spec.md | T001 |
| specs/012-persist-daily-suspensions/plan.md | T001 |
| specs/012-persist-daily-suspensions/tasks.md | T001、T024 |
| specs/012-persist-daily-suspensions/research.md | T001 |
| specs/012-persist-daily-suspensions/data-model.md | T001 |
| specs/012-persist-daily-suspensions/quickstart.md | T001、T019、T022 |
| specs/012-persist-daily-suspensions/contracts/daily-suspensions.md | T001 |
| specs/012-persist-daily-suspensions/checklists/requirements.md | T001 |

## 需求与上游约束覆盖

| FR | 负责落地/验证任务 |
| --- | --- |
| FR-001、002 | T002–T008、T017–T018 |
| FR-003 | T002、T009–T010、T022 |
| FR-004、005 | T003、T005–T006、T009–T011 |
| FR-006、007 | T005–T006、T010、T014–T015、T017 |
| FR-008、009 | T005–T008、T014–T017 |
| FR-010 | T009–T013 |
| FR-011、012 | T005–T006、T009–T013、T016 |
| FR-013、014 | T007–T011、T015 |
| FR-015、016 | T003–T004、T009–T013、T016 |
| FR-017 | T017、T019–T023 |
| FR-018 | T007–T013、T016、T018 |

原料卡§3.1承接：一卡流程/白名单T001/T024；旧表和算法T004/T017/T019；用户稀疏起点T002–T008；股票/ETF正负例T009/T010/T022；不造价/三轨保护T005/T017；安全库T017/T021/T023；共享200/min与复用T009/T010/T011；离线/凭据T003/T019/T022；Web/扫描/每日入口保护T013/T019/T024。

无拟新增架构例外；用户确认任务后已在当前工作区开始实施，尚未提交或合并。固定测试库、有限来源及正式库单键建表写入按各自已确认范围执行；全市场回填或扫描不在授权范围，详情见验收记录。

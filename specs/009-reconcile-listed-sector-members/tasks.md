# Tasks: C06-M02 每日上市有效成员统计

**Input**: 本目录spec/plan/research/data-model/contracts；原卡c06-m02。
**Status**: 用户已确认；analyze无阻断项，28项已完成。功能PASS、数据覆盖PARTIAL，见正式验收报告。
**Tests**: 原料卡要求Test-first，每组测试先RED再实现即时GREEN，不能删断言/skip/放宽公差。

## Format

`- [x] Tnnn [P?] [USn?] 描述及完整文件路径`；未标P任务顺序执行。

## Phase 1: Setup

- [x] T001 核实实际.venv/PyMySQL/httpx/pytest/Ruff环境、现有公共签名与固定旧builder哈希，记录H0及受保护文件/feature指针基线至 docs/reports/C06-M02-listed-members-acceptance.md；不新增依赖、切分支或恢复旧宪章。
- [x] T002 在业务adapter实现前有限只读核验stock_basic全部实际L/D及必要P请求形式、字段/交易所/页满/日期；取得delist_date为停止上市生效日的明确说明和边界样本，记录 docs/reports/C06-M02-listed-members-acceptance.md。未核实即停止；不能用空行情推断边界。最多9逻辑/27尝试，实际计数脱敏留证。

## Phase 2: Foundational

- [x] T003 创建完整 tests/fixtures/c06/listed_membership_intervals.json：61交易日日历/必要前一日、两层目录/成员、上市退市/提前行业退出边界、当前/前收及每日期望；保存66只审计代码/日期对照，必须被测试物理加载，不能只存元数据。
- [x] T004 先写 tests/data_ingestion/test_stock_listing_source.py 的RED测试：StockListingInterval完整字段/代码唯一/交易所；list_date必填合法，delist_date只对验证未退市可空，D缺日、逆序、坏日期、缺代码/字段、冲突重复、6000满页及网络/429耗尽全拒绝；6次L/D、必要P及9/27预算和重试实数。
- [x] T005 在 src/data_ingestion/stock_listing_source.py 实现原卡固定StockListingInterval/fetch_stock_listing_intervals/is_listed_on签名，复用transport和脱敏失败；日期区间左闭右开，不按当前状态删除历史，单批返回全部required_stock_codes或失败。即时跑T004变绿。

## Phase 3: User Story 1 — 逐日预览 (P1)

- [x] T006 [US1] 在 tests/morning_conference/test_sector_member_recalculation.py 先写RED测试并加载fixture：8/19排除、8/20含、11/12含、11/13及19排除，当前D历史保留；提前行业退出与一级多子行业去重；3有效2有行情=2/3，缺前收不补平、无成员计数0/领涨NULL/ratio NULL/partial。
- [x] T007 [US1] 在 tests/morning_conference/test_sector_member_recalculation.py 先写RED测试：固定目标/61日/31+134目录、同源现有窗，异常缺日/键/来源冲突拒绝；未知上市证据整批失败，合法缺行情留分母，qfq质量无效列为真实缺口；已知801992/空子行业/事后观察partial不消失。
- [x] T008 [US1] 在 tests/morning_conference/test_sector_member_recalculation.py 先写RED测试：刷新/default preview/execute互斥、其他日期非零拒绝，preview零业务写/零源请求，缺证据不联网；刷新仅stock_basic且使旧preview失效，JSON状态/输出字段按契约，不调sw_daily或个股接口。
- [x] T009 [US1] 在 src/morning_conference/sector_rotation/sector_market_data.py 定义原卡SectorMemberRecalculationCommand及Result，推导固定范围/全部相关历史候选/必要前一日与质量字段，原始行业区间只读，复用同一每日上市过滤和compute_member_statistics阈值±0.0001。
- [x] T010 [US1] 在 src/morning_conference/sector_rotation/sector_market_data.py 实现冻结证据加载/完整校验及preview：一致SQL快照、确定性指纹覆盖目录/最新成员批次/qfq质量及使用字段/行业26列和键/上市证据/规则，逐行业日旧新值及逐证券日排除/缺口；两层readiness保留既有算法另列完整目录分母。
- [x] T011 [US1] 在 scripts/recalculate_c06_sector_members.py 实现有限证据刷新和默认preview模式，接入服务、稳定JSON/失败非零，按契约保存忽略outputs产物；失败不留下误导性成功preview，实际request_count/retry_count分开记录。
- [x] T012 [US1] 运行 tests/data_ingestion/test_stock_listing_source.py 与 tests/morning_conference/test_sector_member_recalculation.py 专项，证明来源区间/fixture/preview故事独立可验、无默认网络/凭据/数据库；记录实际命令/退出码至 docs/reports/C06-M02-listed-members-acceptance.md，不能引用历史通过数。

## Phase 4: User Story 2 — 受控修复 (P2)

- [x] T013 [US2] 在 tests/morning_conference/test_sector_member_recalculation.py 先写RED测试：无成功preview拒绝，目录/成员/qfq/目标行/冻结证据任一漂移均拒绝；top_stock_name非空且代码变化报top_stock_name_would_be_stale；回读不符/中途异常rollback，幂等受影响0行允许，以最终值核验。
- [x] T014 [US2] 在 tests/integration/test_sector_member_recalculation_mysql.py 先建显式mysql Harness，物理断言ai_quant_sys_tushare_test，按既有四表DDL准备自有fixture；测试8列UPDATE/18列保护、完整身份键/行数、范围外/C05/C01不变及旧消费SQL可读；预置非NULL top_stock_name、limit_up、avg_turnover和NULL，不清理测试前已有对象。
- [x] T015 [US2] 在 tests/integration/test_sector_member_recalculation_mysql.py 先补RED并发/失败测试，覆盖目标行与源目录/成员/qfq漂移被锁或拒绝、事务中途异常/回读不符全回滚，以及同输入重新preview/execute幂等。
- [x] T016 [US2] 在 src/morning_conference/sector_rotation/sector_market_data.py 实现execute预检与一致事务：成功preview、稳定锁序、目标及参与计算源范围的一致读取/锁和全部指纹校验；来源文件写前复核，非空名称变化写前停止，漂移要求重preview。
- [x] T017 [US2] 在 src/morning_conference/sector_rotation/sector_market_data.py 实现仅原卡8列的显式UPDATE，不用_persist_rows/upsert、不插行；WHERE完整身份/分类/来源/日期，26列逐键回读验证8列目标值和18列原值、键集合/行数/源事实；任意异常rollback，commit后才报written及updated计数。
- [x] T018 [US2] 在 scripts/recalculate_c06_sector_members.py 接入显式execute与已有成功preview，零源请求，固定outputs执行审计记录保护摘要/差异/状态；审计写失败必须明确数据库提交状态，不能把已commit伪装未写。
- [x] T019 [US2] 实跑 tests/morning_conference/test_sector_member_recalculation.py 离线及 tests/integration/test_sector_member_recalculation_mysql.py 显式隔离MySQL，核对SQL物理契约/回滚/幂等，真实失败不算成功；结果、限制、测试库身份与清理范围记录 docs/reports/C06-M02-listed-members-acceptance.md。

## Phase 5: User Story 3 — 两条正式入口 (P3)

- [x] T020 [P] [US3] 在 tests/morning_conference/test_sector_market_data.py 先写RED回归：普通TuShare批次共享上市证据且按日过滤、缺上市区间任何写前拒绝、有效无行情留分母、partial保留，preview零来源IO，AKShare原断言不变。
- [x] T021 [P] [US3] 在 tests/morning_conference/test_sector_windows.py 先写RED回归：61日两层批次只获取一次全部所需上市证据、逐日边界与一级并集、未知区间零发布、空集/缺前收/事后观察partial；保留原61日同源及10空行情目录断言。
- [x] T022 [US3] 在 src/morning_conference/sector_rotation/sector_market_data.py 将普通_prepare_tushare和窗口_collect_sector_window_rows接入同一上市adapter/日期过滤，完整证据预检先于业务写，每批一次而非每行业日请求；现有preview和AKShare基线行为不变，不改前序公共契约。
- [x] T023 [US3] 实跑 tests/morning_conference/test_sector_market_data.py 与 tests/morning_conference/test_sector_windows.py 两条正式路径回归，对同一fixture的有效成员集合/统计交叉比较，校验无删除原断言、加skip或放宽容差，记录 docs/reports/C06-M02-listed-members-acceptance.md。

## Phase 6: Polish & cross-cutting acceptance

- [x] T024 执行原卡§8专项及全部默认离线回归、8个Python白名单文件Ruff check/format、diff检查；固定builder/DDL/依赖锁/扫描器/C07受保护基线不变，未配置门禁NOT_CONFIGURED，全局旧问题单列不冒充绿；记录 docs/reports/C06-M02-listed-members-acceptance.md。
- [x] T025 有限正式只读preflight断言ai_quant_sys_tushare物理四表/26列/键、两层目录与61日同源窗口、成员/qfq质量、冻结参考完整性及来源边界证据；全部满足后运行刷新和preview，逐证券展示双区间/排除/真实缺行情，记录 docs/reports/C06-M02-listed-members-acceptance.md，不得预设124全合格。
- [x] T026 在成功preview差异可审阅且执行授权/工具审批满足后，显式运行有限execute并完整回读两层新旧成员统计、18列/键/源事实保护与readiness；若门禁不满足停写，记录失败或NOT_RUN与原因至 docs/reports/C06-M02-listed-members-acceptance.md，不执行C07或下载行情。
- [x] T027 核对10项交付物物理存在/非空，将外层门禁、Inner Harness、真实物理表/SQL、前序全回归、不变量/原卡§3.1逐项证据、剩余真实/人工项写入 docs/reports/C06-M02-listed-members-acceptance.md；功能与数据PARTIAL分开，完整正文保留关键结论，不只链接忽略JSON。
- [x] T028 更新 docs/STATUS.md 与本切片tasks真实状态，核对阶段新增改动仅10项白名单及允许流程文档；保留既有脏工作区/008指针，列Review要点和剩余步骤，不commit/push/部署/定时。

## Dependencies & independent test criteria

T001→T002是来源与环境硬前置；T003→T004→T005是fixture与adapter。US1 T006–T012依赖这些前置，独立交付可解释的零写预览（最小演示范围，不等于切片完成）；US2 T013–T019依赖成功preview，独立在固定测试库验证事务保护；US3 T020–T023依赖adapter/共享过滤，独立mock验证两个正式入口。T024–T028在三故事完成后收口。

```mermaid
flowchart LR
  H[T001-T002 来源与环境门禁] --> F[T003-T005 fixture与adapter]
  F --> U1[T006-T012 US1 preview]
  U1 --> U2[T013-T019 US2 execute]
  U2 --> U3[T020-T023 US3 正式入口]
  U3 --> D[T024-T028 回归与六证据]
```

## Parallel opportunities

仅T020/T021涉及不同测试文件且前置相同，可并行准备；这是工作独立性说明，不授权自动派生子代理。US1/US2均修改同一服务和测试，必须顺序；不得同时写同文件。独立检查可批量运行，真实外部调用遵循共享预算。

## 上游约束覆盖 / FR traceability

| 原卡§3.1强约束（按原序） | 落地/验证任务 | 对应FR |
|---|---|---|
| 固定旧源码、最小迁移 | T001,T020,T024 | FR-010,014 |
| 旧表/8列/物理SQL | T014–T019,T027 | FR-007,008,009 |
| 直接源、契约先核实 | T002,T004,T005,T025 | FR-003,004 |
| 历史区间/可得时间 | T003,T006,T009,T021,T022 | FR-001,011 |
| 缺失不填0、失败保旧/幂等 | T006,T007,T013–T019 | FR-002,004,009 |
| 正式/测试库隔离 | T014,T019,T025,T026 | FR-013 |
| 200共享、实数重试计数 | T002,T004,T005,T011,T025 | FR-003,012 |
| 股票/ETF/三轨/标签保留 | T020,T023,T024,T028 | FR-010,014 |
| 默认离线、真实失败非成功 | T008,T012,T019,T024,T027 | FR-005,013,014 |
| 固定有限窗口、无C07 | T007,T009,T025,T026,T028 | FR-006,011 |
| 凭据/工作区/不发布 | T001,T011,T024,T028 | FR-013 |

其他FR覆盖：FR-005 T008/T010/T011/T018；FR-008 T013/T016；FR-012 T010/T011/T018/T027。原卡§8九项验收情境全部分别落在T003–T026；§9不做项由T024/T028受保护基线与diff核验。无拟调整架构决定/申请例外。

## 白名单三态核对

| 白名单路径 | 主要任务 |
|---|---|
| `src/data_ingestion/stock_listing_source.py` | T005 |
| `src/morning_conference/sector_rotation/sector_market_data.py` | T009/T010/T016/T017/T022 |
| `scripts/recalculate_c06_sector_members.py` | T011/T018 |
| `tests/fixtures/c06/listed_membership_intervals.json` | T003 |
| `tests/data_ingestion/test_stock_listing_source.py` | T004 |
| `tests/morning_conference/test_sector_member_recalculation.py` | T006/T007/T008/T013 |
| `tests/morning_conference/test_sector_market_data.py` | T020 |
| `tests/morning_conference/test_sector_windows.py` | T021 |
| `tests/integration/test_sector_member_recalculation_mysql.py` | T014/T015 |
| `docs/reports/C06-M02-listed-members-acceptance.md` | T027 |

计划覆盖：齐10/10、缺0、多0（流程文档与STATUS单列允许）；物理交付物10/10已核对；最终实测见验收报告。

## Mandatory review stop（已由用户“继续”解除）

按numi-slice-dev阶段五停在此处。用户审阅任务与上游约束并回复继续后，才运行speckit-analyze及实施。本轮确认原料卡不代替尚未展示的任务审查；后续真实写库仍需满足来源证据、成功preview及实际授权门禁。

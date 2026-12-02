# Tasks: C02-M02 轻量化行情增量与前复权维护

**状态：** 用户已审阅任务范围；T003有限来源核验和T016固定测试库验证已完成。正式行情写入、全市场运行及扫描仍各有独立范围门。任务依据[原料卡](../../docs/raw-materials/c02-m02-verify-market-increments.md)、[规格](spec.md)、[计划](plan.md)及[接口契约](contracts/market-update.md)。

测试先行。目标TuShare服务的有限只读契约核验（T003）是任何行情业务代码改动的前置门；若接口/字段/覆盖不符，停止相关实现并回到方案审阅。真实来源、MySQL、正式写和全市场运行互不替代，各需自己的范围授权。

## Phase 1：准备和来源契约门

- [x] T001 核对工作区、008 feature指针、既有入口/表契约和其他任务成果；在 `docs/reports/C02-M02-market-increments-acceptance.md` 建立NOT_RUN验收记录及受保护状态清单。不得连接数据库或来源。（FR-001、022–024）
- [x] T002 在 `tests/fixtures/c02/increment_evidence.json` 建立合成股票、ETF、普通增量、事件unknown充分/不足、qfq变化、基准冲突、停牌/新上市/缺口、旧目标、舍入边界及qfq混合事务样本；不放真实响应或敏感数据。（FR-002–005、007–010、015、021–022）
- [x] T003 **[独立授权门，业务实现前]** 获得明确范围授权后，仅对股票 `920067.BJ` 的 `stk_factor_pro`、ETF `158900.SZ` 的 `fund_daily` 与 `fund_adj` 各发1次只读请求，区间为2026-11-20至2026-11-24（含）。串行执行、总计3次物理请求、无重试；均返回HTTP/业务成功。股票响应含raw/qfq/hfq OHLC字段，2行（11-23/24），三轨各覆盖2行且示例收盘价相同；ETF日行情与因子各2行、日期相同，因子均为1.0，满足当前适配输入形态。样本未返回11-20至22日期，原因未知；样本不能证明基准变化场景、量纲或全市场覆盖。无数据库连接、写入或其他来源请求。（FR-002–003、019–021、024）

## Phase 2：请求及批量数据

- [x] T004 [测试先行] 在 `tests/data_ingestion/test_tushare_market_provider.py` 覆盖共享请求时隙、attempt/retry计数、HTTP/业务429退避、deadline检查、错误分类脱敏及锁状态异常拒绝；只用临时锁和mock，不访问真实来源。（FR-019–020、023）
- [x] T005 [实现] 在 `src/data_ingestion/tushare_transport.py` 落实必要的本机共享协调、兼容旧锁顺序、共享429冷却、真实计数和软预算；保留公共request签名，不新增严格取消框架或多机全局保证。（FR-019–020）
- [x] T006 [测试先行] 在 `tests/data_ingestion/test_market_daily_batch.py` 覆盖三轨逐证券逐日覆盖/单位/重复/截断、股票因子复用、ETF既有分页和首页复核、raw到货但其他轨失败的独立事实及合法无价样本。（FR-002–003、006、021–022）
- [x] T007 [实现] 在 `src/data_ingestion/market_daily_batch.py` 复用批量因子并保留各轨取得/失败事实；不增加全页双读、独立因子重复请求或公共数据类型。（FR-002–003、006、021）

## Phase 3：事务与数据保护

- [x] T008 [测试先行] 在 `tests/test_price_projection_store.py` 覆盖普通三轨追加，以及qfq完整历史+raw/hfq仅新增日期的混合写入；断言旧raw/hfq全部业务/审计字段不变、失败全回滚、重跑幂等、漂移拒绝及现有窗口守卫保持。（FR-008、010）
- [x] T009 [测试先行，执行待授权] 在 `tests/integration/test_c02_mysql.py` 补固定测试库真实事务、双连接漂移和旧行保护用例；测试执行须先断言库名恰为`ai_quant_sys_tushare_test`。当前仅完成用例编写和离线收集准备，未连接MySQL。（FR-008、010、023）
- [x] T010 [实现] 在 `src/data_ingestion/price_projection_store.py` 保留公共writer及普通守卫，只新增满足上述契约的最小私有qfq混合范围事务；不实现旧目标自动INSERT，不改DDL/表字段。（FR-008–010、015、022）

## Phase 4：日常增量与历史维护

- [x] T011 [测试先行] 在 `tests/data_ingestion/test_market_update.py` 覆盖先读批库存再批量取数、缓存因子/重叠复用、候选检查后才作qfq判定、事件unknown但其他证据充分、证据不足/正向冲突、停牌/新上市/旧报告缺证、预览零写及旧目标缺行只报告。（FR-001、004–007、011、015、022）
- [x] T012 [实现] 在 `src/data_ingestion/market_update.py` 汇总为一条日更路径：分组读取库存与必要状态；复用已取行情/因子；三轨做共同质量检查，qfq额外检查起点、因子桥、真实重叠和基准；充分才调用既有普通writer，缺证/冲突不写且保留原因。（FR-003–007、010–011、015）
- [x] T013 [测试先行] 在 `tests/data_ingestion/test_market_update.py` 增加历史required优先、required/due去重、初始软预算、ceil(N/20)上限、对账一致零改写、后段失败保留已提交事实、旧目标核验及证券/证券日轨报告守恒和敏感哨兵断言。（FR-012–019、024）
- [x] T014 [实现] 在 `src/data_ingestion/market_update.py` 实现全名单日更后的限量历史阶段和兼容分阶段报告：先必要qfq修复、再例行对账；显式依赖T010的混合范围事务；旧目标缺行给精确范围及已有显式修复路径；必要未完成与例行积压分开；C03/C04未经门禁标not_evaluated。（FR-012–019、024）

## Phase 5：离线验收及授权后的外部证据

- [x] T015 运行适用的专项离线测试、项目默认离线回归、白名单Ruff check/format及diff检查；在验收报告记录真实命令、退出码、计数、失败和修复，不引用其他切片计数。（FR-001–024）
- [x] T016 取得固定测试库执行范围授权后运行T009的MySQL用例，先断言固定测试库；记录qfq修复与新增同行事务、raw/hfq旧行保护、回滚、幂等和并发漂移。无授权保持NOT_RUN，不连接其他库。（FR-008、010、023）
- [ ] T017 只有在另有明确范围授权后，才进行正式有限写、全市场运行或下游扫描验收；三者分别记录证券与行数、qfq重刷数量、来源尝试、阶段耗时、unfinished及扫描门禁。无授权各项保留NOT_RUN，不自动补跑、部署、定时、commit或push。（FR-014、016–024）

T017进展（2026-11-28）：用户授权的两证券普通增量、全名单运行与扫描均曾执行并留证；全名单与扫描覆盖仍PARTIAL。其后M04修订复权口径，首次新路线全名单运行及子集扫描也为PARTIAL，沪深已有行迁移正在运行；目标日缺行、历史缺口及完整扫描门禁仍待核对。故T017保持开放，不能把“已授权/已执行”解释为验收通过。详见`docs/reports/C02-M02-market-increments-acceptance.md`和`docs/reports/C02-M04-stock-adjustment-acceptance.md`。

## 依赖顺序

```text
T001 -> T002 -> T003 [target-service read-only authorization gate]
T003 -> T004 -> T005
T003 -> T006 -> T007
T003 -> (T008, T009) -> T010
T003, T005, T007, T010 -> T011 -> T012 -> T013 -> T014
T005, T007, T010, T012, T014 -> T015
T009 -> T016 [fixed test database authorization gate]
T017 [separate formal-write / all-market / downstream authorization]
```

T003已通过有限范围门。实施白名单内每项修改须有对应测试先行；真实来源、测试库、正式写入与全市场运行仍按各自授权门执行。

## 白名单三态核对

对照原料卡§11的11个路径：

| 白名单路径（逐字） | 对应任务 | 状态 |
|---|---|---|
| `src/data_ingestion/market_update.py` | T012、T014 | 齐 |
| `src/data_ingestion/market_daily_batch.py` | T007 | 齐 |
| `src/data_ingestion/price_projection_store.py` | T010 | 齐 |
| `src/data_ingestion/tushare_transport.py` | T005 | 齐 |
| `tests/data_ingestion/test_market_update.py` | T011、T013 | 齐 |
| `tests/data_ingestion/test_market_daily_batch.py` | T006 | 齐 |
| `tests/data_ingestion/test_tushare_market_provider.py` | T004 | 齐 |
| `tests/test_price_projection_store.py` | T008 | 齐 |
| `tests/integration/test_c02_mysql.py` | T009、T016 | 齐 |
| `tests/fixtures/c02/increment_evidence.json` | T002 | 齐 |
| `docs/reports/C02-M02-market-increments-acceptance.md` | T001、T015–T017 | 齐 |

缺：无。多：无。未计划新公共证据模块、事件模块、DDL、CLI或扫描器改动。

## 上游约束覆盖核对

| 原料卡§3.1约束 | 负责任务/验证 |
|---|---|
| 原子卡→规格/计划/任务审阅后实施 | 当前任务待审；T003前置门与本任务流程停点 |
| 固定旧源码只读、旧库禁连、三库隔离、保留并发任务成果 | T001、T009、T016–T017；T016固定测试库断言 |
| TuShare成品优先：股票三轨，ETF既有适配 | T003、T006–T007、T011–T012 |
| 旧消费表/字段和DDL保持 | T001、T008–T010、T015 |
| 股票+ETF、三轨基本完整、未知不等于无事件 | T002–T003、T006、T011–T012 |
| 五年默认、有效交易日/无价规则、保留更早历史 | T002、T011–T014 |
| 日更后限量对账，禁止无条件历史下载 | T013–T014、T017 |
| 所有接口共享200/min保守预算、重试计次和退避 | T004–T005、T017 |
| 事务、幂等、漂移保护；qfq修复不改raw/hfq旧行 | T008–T010、T016 |
| 不改扫描器/API/Web/每日入口/C08，保留下游质量门禁 | T001、T012、T014–T015、T017 |
| 默认离线，各类外部执行范围分开 | T001、T004、T009、T015–T017 |
| 凭据、日志与恢复材料安全 | T001、T003–T005、T015–T017 |

未对上游架构约束提出例外或后置。T003只验证小样本接口形态；覆盖及基准变化仍由离线反例和后续独立验收承担。T016已在固定测试库通过；T017正式有限写/全市场/扫描仍需其各自范围授权，不因M03单键写入而视为完成。

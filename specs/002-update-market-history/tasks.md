# C02 任务清单（已确认并完成有限验收）

用户已确认日常增量、定向重刷和定期对账方案，并同意在已披露的接口完整性证据尚未穷尽时继续。任务完成情况以有限离线、真实来源和隔离 MySQL 证据为准；全市场运行、对账耗时和持续权限不在已验证范围内。

## 阶段 0：准备和契约

- [x] T001 复核 `docs/raw-materials/c02-update-market-history.md`、`docs/TechnicalSolution.md`、C01 三表及依赖；保护 `docs/STATUS.md` 中记录的现有数据和工作区。
- [x] T002 在 `docs/reports/C02-interface-research.md` 补齐 TuShare 名单分区完整性、页满判定及 AKShare 限定样本资格与有效范围；无法证明时保持明确未验证，不伪报全量。
- [x] T003 确认 `specs/002-update-market-history/spec.md`、`specs/002-update-market-history/plan.md`、`specs/002-update-market-history/research.md`、`specs/002-update-market-history/data-model.md`、`specs/002-update-market-history/contracts/market-update.md`、`specs/002-update-market-history/quickstart.md`、`specs/002-update-market-history/checklists/requirements.md` 与本任务、C02 物理表一致；执行分析后再实施。

## 阶段 A：AKShare 名单、缺口与有限基线

- [x] T004 [US1] 先在 `tests/data_ingestion/test_market_universe.py` 写股票、ETF、非 ETF、非法代码、重复、空名单、日历无覆盖和真实名单不完整离线失败反例。
- [x] T005 [US2] 先在 `tests/data_ingestion/test_market_update.py` 写 5 自然年、内部缺口、新证券、跨轨缺失、上市日未知、非交易日及数量守恒离线反例。
- [x] T006 [US3] 先在 `tests/test_price_projection_store.py` 和 `tests/integration/test_c02_mysql.py` 写逐证券第二/第三轨失败、回滚、并发与旧数据不丢失的测试；集成测试默认不连接 MySQL。
- [x] T007 [US1] 在 `src/data_ingestion/market_universe.py` 实现 AKShare 有限名单和交易日历适配，保留来源/观察时刻；不得假称 ETF 927 行为全量。
- [x] T008 [US2] 在 `src/data_ingestion/market_gap.py`、`src/data_ingestion/market_update.py` 根据三表各日期、日历及明确窗口规划缺口，按卡片强类型契约输出；默认预览。
- [x] T009 [US2] 在 `src/data_ingestion/8-原始行情与复权数据采集.py` 保留 C01 显式有限入口；拟在 `src/data_ingestion/market_update.py` 增加 C02 模块入口，接受 `--provider`、`--target-date`、`--start-date`、`--stock-code`、`--etf-code`、`--execute`，默认预览；上述入口字面量用户已确认并回写原料卡。
- [x] T010 [US4] 在 `tests/integration/test_c02_sources.py` 建显式开关有限 AKShare 股票/ETF 基线；运行到临时对照库，按同代码同日期查询三表与保旧验证，记录结果到 `docs/reports/C02-market-update-acceptance.md`；未通过不得推进 B。

## 阶段 B：TuShare 自动名单及安全补采

- [x] T011 [US1] 在 `tests/data_ingestion/test_market_universe.py` 先写 SSE/SZSE/BSE 名单、OF 过滤、空上市日期/中文名、页满、冲突及失败脱敏的反例。
- [x] T012 [US1] 在 `src/data_ingestion/tushare_transport.py` 精确允许 `stock_basic`、`etf_basic`、`trade_cal`、`suspend_d`，在 `src/data_ingestion/market_universe.py` 实现对应来源与分区完整性保护。
- [x] T013 [US3] 先在 `tests/data_ingestion/test_market_update.py` 写目标日全天停牌、盘中停牌、ETF 空行情、源未到齐及部分失败保旧反例，再在 `src/data_ingestion/market_update.py` 落实。
- [x] T014 [US2] 在 `tests/data_ingestion/test_tushare_market_provider.py` 覆盖超过 365 天的单响应窗口、上限与饱和拒绝拆页；因子换锚继续由既有保护回归覆盖。超长分段交界和跨请求一致性按用户确认后置。
- [x] T015 [US2] 在 `src/data_ingestion/tushare_market_provider.py` 实现单响应安全窗口和饱和拒绝；股票或 ETF 超过 3650 自然日或 ETF 因子单页达到 2000 行时返回 pending 并保旧。超出范围的多段获取与版本一致性按用户确认后置。
- [x] T016 [US3] 在 `src/data_ingestion/price_projection_store.py` 保持并核实既有逐证券三表锁、覆盖与回滚守卫；完成 `tests/test_price_projection_store.py` 和 `tests/integration/test_c02_mysql.py` 的真实事务反例。
- [x] T017 [US2] 在 `src/data_ingestion/market_update.py` 接入 C01 来源及逐证券安全异常映射，满足 selected 数量守恒、部分失败可重跑与业务幂等；不输出凭据或原始上游异常。
- [x] T018 [US4] 用 `tests/integration/test_c02_sources.py` 显式开关验证有限 TuShare 股票/ETF；再按同范围向正式库写入并 SQL 只读对照，保留已有正式数据；不得自动全市场采集。

## 阶段 B2：权益变化、重刷与安全增量（新增，测试先行）

- [x] T023 [US5] 在 `docs/reports/C02-interface-research.md` 和 `specs/002-update-market-history/research.md` 整理旧版事件链、既有两证券有限样本及来源能力边界，核验 `dividend`、`fund_div`、`adj_factor`、`fund_adj` 请求参数、字段、截断/分页及错误；记录有效日期、时效和历史修订能力的已证实与未知项，不把样本证明为全市场覆盖。
- [x] T024 [US5] 先在 `tests/data_ingestion/test_market_corporate_actions.py` 写股票/ETF 生效、重复、迟到、历史修订、撤回、事件空、失败、页满和因子变化 fixture；验证部分事件快照不能推断撤回，`.SH` 场内 ETF 代码不转换为 `.OF`。
- [x] T025 [US5] 先在 `tests/data_ingestion/test_market_update.py` 写日常增量与对账反例：事件空不得声称完整历史未变、两端相同但中间历史修订须在对账发现、信号失败 pending；测定向重刷覆盖受影响证券、其他证券的请求与写入范围、跨轨缺口及失败后重跑。
- [x] T026 [US5] 先在 `tests/test_price_projection_store.py`、`tests/integration/test_c02_mysql.py` 添加空表首写竞争、不同目标日并发、旧窗口不能覆盖较新、三轨中途失败全部回滚和重试反例；真实 MySQL 仅固定测试库且显式启用。
- [x] T027 [US5] 在 `src/data_ingestion/tushare_transport.py` 按原料卡接入指定事件/因子接口，在 `src/data_ingestion/market_corporate_actions.py` 规范化代码、有效除权日、字段、完整性与错误；缺失、冲突、满页不误判无变化；不自行计算股票复权价格。
- [x] T028 [US5] 在 `src/data_ingestion/market_update.py`、`src/data_ingestion/market_gap.py` 接入事件变化与缺口决策，受影响证券从既有最早日完整覆盖；信号正常无变化时取增量；对账到期读取完整历史比较并修复，信号失败或重刷失败 pending。报告事件、原因、请求/写入范围、未补日及脱敏错误；只写增量不伪称减少历史读取。不自动启动未授权全市场历史回填。
- [x] T029 [US5] 在 `src/data_ingestion/price_projection_store.py` 按 T025/T026 保护事务、并发及覆盖；按用户确认调整增量覆盖条件；并发、事务和较新数据保护须经验证，不能直接关闭守卫。必要时在 `src/data_ingestion/tushare_market_provider.py` 补验证及错误映射；不引入新表列。
- [x] T031 [US5] 在 `src/data_ingestion/market_update.py` 和 `tests/data_ingestion/test_market_update.py` 实现约 20 个交易日分批历史对账、现有报告可恢复进度及丢失重排；验证限额、失败恢复、覆盖记录、实际请求数量；初始周期按有限实测验证，逾期可见，不启动自动定时或未经授权的全市场初始回填。20 日分批覆盖使用 40 证券离线模拟；真实仅两证券三日窗口，未验证全市场耗时或完成率。
- [x] T030 [US5] 在 `tests/data_ingestion/test_tushare_market_provider.py`、`tests/integration/test_c02_sources.py` 添加接口与有限样本回归；在 `docs/reports/C02-market-update-acceptance.md`、`docs/DATA_DICTIONARY.md`、`README.md` 记录实际能力、来源版本限制、范围、可复核命令及未完成项；不把仅有的历史证据当新增验收通过。

## 阶段 C：验收和交付

- [x] T032 [US5] 按 2026-11-20 用户性能反馈，先写股票按日批量 `dividend`/`adj_factor` 信号的完整、缺行、重复、页满、非法值和接口失败反例；再实现仅自动大名单使用的安全批量预取与逐只回退。有限真实接口已验证 11 月 18/19 日事件 5/3 行、17/19 日因子各 5,585 唯一代码；实施后重跑离线和真实每日入口进度核验，未实测前不得称加速。
- [x] T033 [US5] 用户进一步确认有限日常按日批量行情：先写股票/ETF 两日批次、ETF 因子分页与重复/尾页、跨日锚点、上一已入库日三轨价格修订、缺行和批次失败的反例；再在 `market_daily_batch.py` 实现严格来源缓存。正常证券仅复用短窗口行情，修订或权益变化仍逐证券全历史刷新，异常回退原路径；最终真实进度和三轨事务报告验收后关闭，不将此推广为五年历史分段。
- [x] T034 [US5] C04 发现的目标日来源价格修订：先写显式强制重刷同日已齐及拒绝自动/预览范围反例，再实现最多 10 只的 TuShare `--force-full-refresh` 全历史三轨重投影；用真实九只价格差异逐只复刷并复扫 C04，历史缺日须保旧且维持 pending。离线 376 passed、40 deselected；真实九只 8 updated、`002969.SZ` 因 17 个历史缺日 pending，C04 复扫价格异常 9→1，结果见 C04 验收记录。此项限界已实证，C02/C04 全市场验收另由 T033/T011 收口。
- [x] T035 [US5] 按 2026-11-23 用户确认的 ETF 有效行情日口径，先写因子日期超集、有效行情缺因子、零成交占位、异常零价、目标日无有效行情及逐证券审计反例；再限于 C02 白名单修改 `tushare_market_provider.py` 与 `market_update.py`，保留三轨事务、换锚、饱和保护和扫描目标日门禁。真实有限样本和全市场补采报告分别核验，不以零价或因子单独日期补造 K 线。
- [x] T036 [US5] 股票多个历史缺日改为 TuShare `suspend_d(ts_code,start_date,end_date)` 一次有界范围核验，逐行校验身份、日期、全天状态、重复及 5000 行饱和；证据不齐保旧。失败先行测试转绿；`000670.SZ` 的 207 个缺日均经范围接口证实全天停牌，五年三轨真实补采成功，另 7 只原缺日股票及 6 只持续停牌股票截至各自最后有效行情日完成入库；余下失败股票另行归因。
- [x] T037 [US5] 对先前 24 只 `update_failed` 股票及 `920415.BJ` 完成安全失败类别定位、有限重试、逐只报告及正式库三轨集合核对；再重跑 19 日日更，按真实状态关闭或保留缺口。
- [x] T038 [US5] 用户已确认股票按有效行情日入库：25 只 `stk_factor_pro` 各缺 1–15 个交易日、共 165 个证券日期；17 只 `suspend_d` 无记录、8 只记录不完整或冲突。先写历史缺价可入库、目标日缺价待处理、三轨日期不一致拒绝、异常价拒绝及缺口审计反例，再实现并逐只显式补采；不把因子当作价格，不放宽事务与单页保护，最后重跑全市场日报和六项验收。

- [x] T019 更新 `README.md` 和 `docs/DATA_DICTIONARY.md`：预览、有限执行、读报告、三表字段及数据库角色；不得新增表或暗示已有全市场覆盖。
- [x] T020 运行 C02 专项与 C01 全量回归、ruff、格式检查、冻结依赖检查及 `git diff --check`；真实接口与 MySQL 独立列命令、范围、PASS/FAIL/NOT_RUN。
- [x] T021 按 `docs/reports/C02-market-update-acceptance.md` 记录六项证据：适用外层门禁、专属 Harness、文件及真实三表结构、C01 回归、架构与不变量、剩余人工项；用户授权的全市场首轮另留 `docs/reports/C02-gap-triage-2026-11-17.csv` 逐证券安全归因。最终全市场完成性与扫描仍开放。
- [x] T022 对照 `specs/002-update-market-history/tasks.md` 更新 `docs/STATUS.md` 的实际结果、限制和下一步；核对本清单的物理交付路径与 C02 第 11 节一致；不 commit/push/部署。

依赖：已执行的 T001–T003 → T004–T010 且 A 有限实测通过 → T011–T019；本版审查和 analyze 后执行 T023 → T024–T026 → T027–T029 → T031 → T030 → T020–T022。T024–T026 的反例先于对应实现，T027 可在测试骨架完成后与其他实现衔接。测试先于实现；三个用途数据库隔离，禁止访问旧库，未经授权不自动全市场历史下载。

**用户确认的范围调整（2026-11-18）：** T014/T015 仅以上述单响应范围与保旧行为计入本次交付；更长历史分段及跨请求一致性是未实现的后续需求，不能称已实现。上述完成状态依据当前代码和 `-k 'long_window or extended_windows or long_tushare or very_long'`（7 passed、68 deselected），整卡最终门禁 T020–T022 尚未完成。

**2026-11-18 新目标：** 用户确认股票与场内 ETF 初始窗口改为最近 5 个自然年，T005/T014/T015 曾因范围变更重新打开，现按下述五年有限证据恢复勾选；ETF 可请求最多 3650 自然日，但因子页满 2000 行时必须拒绝拆页。相关离线测试及股票、ETF各一只的五年 A/B 入库与逐日回读已通过；先前 120 日预览是历史事实，不证明五年全市场覆盖。

**五年范围核验：** `.venv/bin/pytest -q tests/data_ingestion/test_market_update.py tests/data_ingestion/test_tushare_market_provider.py -k 'five_year or five_calendar or long_window or long_tushare or extended_windows or very_long or longer_than_1999 or saturated_factor'`：14 passed、68 deselected；A/B 两库逐日期读回各 2 passed。跨请求分段仍明确后置；T020–T022 最终验收未完成。

---

## C02-M01：行情日更进度显示降噪（待实施）

**目标：** 交互终端使用单行动态进度，非交互日志使用低频快照，最终 JSON、报告、业务调用和退出码不变。  
**原料卡：** `docs/raw-materials/c02-improve-market-update-progress.md`  
**独立验收：** 合成 1,000 只证券能在 TTY 下单实例完成，在非 TTY 下按 100只/60秒节流；stdout 可直接解析最终 JSON；新旧监控日志均可读。  
**实施纪律：** T040/T043/T046 必须先运行并确认因缺少新行为而 RED，之后才允许执行对应实现任务；禁止修改测试期望迁就实现。

### 阶段 M0：计划与依赖门禁

- [x] T039 复核并冻结 `docs/raw-materials/c02-improve-market-update-progress.md`、`specs/002-update-market-history/spec.md`、`specs/002-update-market-history/plan.md`、`specs/002-update-market-history/research.md`、`specs/002-update-market-history/data-model.md`、`specs/002-update-market-history/contracts/market-update.md`、`specs/002-update-market-history/quickstart.md` 的 C02-M01 决定；执行 `/speckit-analyze` 纵向核验 `TechnicalSolution → 原料卡 → spec → plan → tasks → tests` 为 0 阻断，并再次物理核实 `tqdm==4.70.1` 的 `update/set_postfix/write/close` 签名；不得改 `.specify/feature.json`、切换/清理当前工作区或进入白名单外文件。
- [x] T040 [US8] 先在 `tests/data_ingestion/test_market_update.py` 写真实 `_update_market_history()` 循环的失败测试：混合 updated/unchanged/suspended/pending/failed、`not_yet_listed` 与异常分支时每只恰好完成一次且五类总和等于 total；无观察器的库调用静默；观察器运行与静默运行的 `MarketUpdateResult`、provider 调用次数和报告内容逐字段一致。运行所列测试并确认旧实现因无观察契约或逐条 stdout 行为 RED，保存失败原因。

### 阶段 M1：US6 交互终端单行进度（P1，MVP）

- [x] T041 [US6] 在 `tests/data_ingestion/test_market_update.py` 追加 fake TTY/fake tqdm、1,000 只证券、五状态累计、提前 `continue`、单证券异常、`KeyboardInterrupt` 与幂等关闭的失败测试；断言只创建一个动态实例、`n == total == 1000`、`mininterval >= 0.5`、普通成功/pending 无逐证券行、failed 只含代码和安全原因、合成秘密不出现在输出。运行并确认 RED。
- [x] T042 [US6] 在 `src/data_ingestion/market_update.py` 最小实现私有 `MarketUpdateProgressObserver`、静默路径和 TTY 后端：total 取冻结后的 `processing_codes`，所有结果分支恰好调用一次 `complete_security()`，五状态从 `SecurityUpdateResult` 计数，动态条固定写注入的 stderr，`close()` 幂等；不得修改 `MarketUpdateRequest/Result`、证券顺序、业务分支、provider/存储/限流调用。运行 T040/T041 测试转 GREEN。

**US6 独立检查点：** fake TTY 下只保留单行动态进度，真实业务结果与静默路径相同；尚未要求非 TTY 节流或监控迁移。

### 阶段 M2：US8 stdout、异常与依赖兼容（P1）

- [x] T043 [US8] 在 `tests/data_ingestion/test_market_update.py` 先写 CLI 失败测试：真实循环 fake 数据下 stdout 是单个可解析 JSON，进度和预取摘要只在 stderr；自动名单 JSON 不含 securities；complete/closed、partial、scope rejected、全局异常保持原 0/2/2/1 退出语义；全局异常及 `KeyboardInterrupt` 都关闭观察器且不虚构 finished。运行并确认 RED。
- [x] T044 [US8] 在 `src/data_ingestion/market_update.py` 将 CLI 进度上下文注入 `_update_market_history(..., progress=...)`，把进度及预取摘要分流到 stderr，并以 `try/finally` 清理显示；保持 stdout 最终 JSON/安全码与报告写入时机不变。运行 T040–T043 测试转 GREEN，确认没有新增网络、数据库、重试或并发调用。
- [x] T045 [US8] 在 `pyproject.toml` 直接声明 `tqdm==4.70.1`，使用锁定工具只更新 `uv.lock` 的项目直接依赖关系；运行冻结依赖检查并核对没有无关升级、降级或新增包。

**US8 独立检查点：** stdout 可独立机器解析，异常安全清理，业务退出码与调用次数不变，项目不再依赖 AKShare 间接提供 tqdm。

### 阶段 M3：US7 非交互快照与监控迁移（P2）

- [x] T046 [P] [US7] 在 `tests/data_ingestion/test_market_update.py` 先写 fake non-TTY/fake monotonic clock 失败测试：started/finished 必写，快速 1,000 只不超过每 100 只上界，未满 100 但经过 60 秒产生 running，输出无 `\r`/ANSI，pending 不逐只打印，failed 可立即写脱敏 `daily_failure`；运行并确认 RED。
- [x] T047 [P] [US7] 新建 `tests/data_ingestion/test_c02_daily_monitor.py` 并先写失败测试：优先解析最后一段 `daily_progress` 的 total/completed/五状态/current/批量路径/对账数；没有新格式时兼容旧 `daily_security_start/done`；损坏、缺字段和不同目标日行被跳过且不崩溃；运行并确认 RED。
- [x] T048 [US7] 在 `src/data_ingestion/market_update.py` 最小实现非 TTY 后端与 100只/60秒双阈值；使用注入的 `time.monotonic` 和 stderr 普通文本，字段值无空格，started/running/finished 语义符合契约；全局异常或中断只清理，不输出虚假 finished。运行 T046 及前序进度测试转 GREEN。
- [x] T049 [US7] 在 `scripts/monitor_c02_daily.py` 提取纯日志解析函数并实现新快照优先、旧 start/done 兼容；同一次运行只使用最后一个 started 后的状态，保留现有“数量不等于验收”提示且不增加数据库写入。运行 T047、`tests/data_ingestion/test_c02_backfill_monitor.py` 及脚本 Ruff/格式检查转 GREEN。

**US7 独立检查点：** 重定向日志低噪声且可持续观察，新旧本地日志都可由监控读取，损坏行不会中断查看。

### 阶段 M4：文档、六证据与交付

- [x] T050 [P] 在 `README.md` 更新 C02 人工运行说明：TTY 单行、非 TTY 低频 stderr 快照、stdout 最终 JSON、报告仍是逐证券权威证据、修改只对下次启动生效；不得新增定时、全市场运行命令或宣称进度 100% 等于业务 PASS。
- [x] T051 运行 C02-M01 专属 Inner Harness：`.venv/bin/pytest -q tests/data_ingestion/test_market_update.py tests/data_ingestion/test_c02_daily_monitor.py -k 'progress or stdout or monitor'`，再运行 C02 完整回归 `tests/data_ingestion/test_market_update.py tests/data_ingestion/test_c02_daily_monitor.py tests/data_ingestion/test_c02_backfill_monitor.py`；逐条对号 AC14–AC20，任何失败修实现而非删断言、加 skip 或放宽期望。
- [x] T052 运行外层适用门禁：`.venv/bin/ruff check src tests`、`.venv/bin/ruff format --check src tests`、`.venv/bin/pytest -q`、冻结依赖检查及 `git diff --check`；记录实际通过/失败/跳过数，未配置类型检查如实标记 NOT_CONFIGURED，不运行网络、MySQL 或正式日更。
- [x] T053 在 `docs/reports/C02-market-update-progress-acceptance.md` 写六证据验收：外层门禁、Inner Harness、白名单文件物理核对、C02/全量回归、FLOW/SAFE/DATA/RATE/OFFLINE/OUTPUT/OPS/CURRENT 约束逐项证据、剩余人工真实终端观察；功能完成与真实全市场数据覆盖分开判定。
- [x] T054 对照本清单与原料卡第 11 节核验齐/缺/多，更新 `docs/STATUS.md` 的实际命令、结果、限制和下一步；确认未修改 C03–C06、SQL、行情/复权/事务/限流逻辑，未控制当前同步进程，未 commit/push/部署。

## C02-M01 依赖与执行顺序

```text
T039 → T040
T040 → T041 → T042
T042 → T043 → T044 → T045
T044 → T046 → T048
T044 → T047 → T049
T045 + T048 + T049 → T050/T051 → T052 → T053 → T054
```

- T046 与 T047 可并行编写 RED 测试，因为修改不同测试文件；T048/T049 分别依赖各自 RED。
- T050 在业务和输出契约稳定后可与专项回归准备并行，但最终措辞须以实际实现为准。
- MVP 为 US6（T040–T042），但不得据此宣布切片完成；必须连续完成 US8、US7 和六证据。
- 实施全程沿用当前工作区，不自动 commit；原料卡第 9 节任何不做项一旦被触碰即停机。

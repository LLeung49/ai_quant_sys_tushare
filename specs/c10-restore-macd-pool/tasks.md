# C10 任务清单：恢复 MACD 标的池

**状态：待用户审阅；所有任务未执行。** 使用 `specs/c10-restore-macd-pool`，`SPECIFY_FEATURE_NO_PERSIST=1`；不改共享指针。固定旧算法 + 同输入离线 fixture，不拉取真实 AKShare；只读既有行情，获授权写 C10 正式结果。依赖和独立验收参见 `spec.md`、`plan.md`。

## 阶段一：准备

- [x] T001 核对固定旧提交 `bb0f96d493f6634a08a21750d96bcdd606231926` 的池纯函数、旧页面及 tests 源码并记录文件哈希和最小依赖到 `docs/reports/C10-macd-pool-acceptance.md`；只读源码，不连旧库或获取 AKShare 历史。
- [x] T002 核验 `sql/001_market_daily_tables.mysql.sql`、`sql/002_sw_industry_members.mysql.sql`、`sql/003_sector_daily.mysql.sql`、`sql/004_sector_rotation_medium_term.mysql.sql`、现有 C09 路由及 `web/package.json`；记录真实字段、测试库、来源及无新增前端依赖到 `docs/reports/C10-macd-pool-acceptance.md`。

## 阶段二：基础测试和存储

- [x] T003 在 `tests/morning_conference/test_macd_pool.py` 及同目录 fixture 写固定旧纯函数同输入逐项对照，覆盖 EMA、DIF/DEA、DIF−DEA、金叉 7 根、零轴、ETF 1.5 / 行业 0.8、量比、ADX close 回退、RSI/Hurst/KAMA/MA60、无效输入和边界；先见测试失败。
- [x] T004 在 `tests/integration/test_macd_pool_mysql.py` 写固定测试库事务测试：两表写入与成功日志、有效实体但零命中、全无实体、重跑、故障注入回滚及跨来源拒绝；禁止清理正式库。
- [x] T005 按原料卡第 7 节在 `sql/007_macd_pool.mysql.sql` 建两张旧表：身份 `(as_of_date, sector_level, model_version, entity_type, stock_code)` 唯一，名称 `VARCHAR(128) NULL`、`close DECIMAL(20,6) NULL`，其他列与索引照卡，不增财务数据。
- [x] T006 在 `src/morning_conference/sector_rotation2/macd_pool_schema.py` 和 `macd_pool_store.py` 实现表初始化、按身份写入与旧成功数据保护；两表及成功运行日志同事务，来源冲突拒绝覆盖，失败回滚。

## 阶段三：US1 每日计算（P1）

**独立验收：** T003 与 T004 在离线及固定测试库通过，逐项与固定旧纯函数同输入对照；不依赖 UI。

- [x] T007 [US1] 扩展 `tests/morning_conference/test_macd_pool.py` 验证 220 自然日 / 最近 120 条、目标日缺失、未来行、partial 行业量、待隔离 qfq、多锚、ETF 债券名称和名称缺失的计数及跳过原因。
- [x] T008 [US1] 在 `src/morning_conference/sector_rotation2/macd_pool.py` 适配旧算法和 `trade_stock_daily_qfq`、`trade_stock_status`、`trade_sector_daily`、`trade_sw_industry`；按来源、时间和质量过滤，不联网、不改行情；名称无法确认是否债券时跳过并报告。
- [x] T009 [US1] 在 `src/morning_conference/sector_rotation2/run_macd_daily.py` 串联指定日期/层级计算、覆盖摘要、全实体和触发结果事务；非空实体的空池成功，全无有效实体失败。
- [x] T010 [US1] 在 `tests/scripts/test_daily_local.py` 先验证既有 `macd` 股票/ETF 扫描步骤不变、C10 独立步骤顺序和错误传播；在 `scripts/daily_local.py` 实现该手动步骤，不引入调度或隐式行情请求。

## 阶段四：US2 API 和工作台（P1）

**独立验收：** 测试样例有成功、空池、未运行、质量不足、单点、多日及跨来源数据时，API 和页面均表达正确。

- [x] T011 [US2] 在 `tests/api/test_macd_pool_api.py` 先测试旧 `/macd-pool`、`/macd-pool-dates`、`/macd-pool-trajectory` 的空池与未运行区别、参数校验、来源/层级/实体隔离、真实 2–5 点及不晚于截止日。
- [x] T012 [US2] 在 `src/morning_conference/sector_rotation2/api/macd_router.py` 和现有 `api/router.py` 实现并挂载三条旧路由；关联成功运行和全实体数据，`v1` 映射内部 `macd_pool_v1`，返回覆盖和跳过信息。
- [x] T013 [US2] 在 `web/src/features/legacy-sector-rotation/macdPool.test.ts` 先验证日期、分组、ADX × KAMA 排序、缺值、实体身份、单点与 2–5 日真实轨迹，不用虚构补点。
- [x] T014 [US2] 复用固定旧工作台实现 `web/src/features/legacy-sector-rotation/MacdPoolPage.tsx`、`MacdPoolChart.tsx`、`macdPoolOption.ts`：日期、ETF/一级/二级分组、散点形状/颜色/量比/透明度、排名和真实轨迹；复用现有依赖。
- [x] T015 [US2] 在 `web/src/main.tsx` 增加 MACD 标的池入口并保留现有中期、短期及行情入口；无额外前端依赖，显示空池、未运行、质量缺失和请求错误。

## 阶段五：US3 复用行情抽屉（P1）

**独立验收：** 两种实体调用 C09 时参数、截止日期、来源均正确；现有中短期与股票抽屉行为不回归。

- [x] T016 [US3] 在 `web/src/features/legacy-sector-rotation/macdPool.test.ts` 先覆盖 ETF / 行业选择、同代码不同实体、行业代码无法唯一确认、截止日期和来源传递。
- [x] T017 [US3] 在 `web/src/features/sector-rotation/MarketDrawer.tsx` 与 `web/src/features/legacy-sector-rotation/MacdPoolPage.tsx` 复用 C09 抽屉并支持初始实体；调用现有 `code`、`end_date`、`level`、`source_stage` 参数，不复制行情 API。
- [x] T018 [US3] 在 `tests/api/test_macd_pool_api.py` 和 `web/src/features/legacy-sector-rotation/macdPool.test.ts` 验证行业代码唯一映射、ETF 名称不可判定时保守跳过、抽屉不误匹配或静默隐藏原因。

## 阶段六：有限真实验收与收口

- [x] T019 在 `docs/reports/C10-macd-pool-acceptance.md` 记录离线对照和固定测试库事务结果；运行 C10 专项测试、既有相关测试，不以网络失败充当成功。
- [x] T020 只读盘点正式库 2026-12-01 至 12-03 中 2–3 个交易日的 ETF 和行业输入及来源、质量、可形成轨迹的同一实体，结果记入 `docs/reports/C10-macd-pool-acceptance.md`；不联网补数、不修复 pending 或 partial。
- [x] T021 经 T019/T020 门禁通过后，在正式库按用户授权执行 `sql/007_macd_pool.mysql.sql` 并使用 `src/morning_conference/sector_rotation2/run_macd_daily.py` 计算选定日期与层级，仅写 C10 结果两表和其运行日志；回读数量、来源、覆盖、运行状态并记录 `docs/reports/C10-macd-pool-acceptance.md`。
- [x] T022 查询 `src/morning_conference/sector_rotation2/api/macd_router.py` 对应的正式本地 API，并浏览器检查 `web/src/features/legacy-sector-rotation/MacdPoolPage.tsx` 的散点、排名、2–3 日同实体真实轨迹及 ETF / 行业 C09 抽屉，回归中期、短期、股票抽屉；无法满足轨迹如实标受限。
- [x] T023 运行 `.venv/bin/pytest -q` 与 `VITE_API_BASE_URL='' npm run build --prefix web`，将实际命令、样本、结果、警告和限制写入 `docs/reports/C10-macd-pool-acceptance.md`。
- [x] T024 更新 `README.md` 本地手动使用与数据限制，以及 `docs/STATUS.md` 的实际证据和下一步；不 commit、merge、push。

## 依赖和执行顺序

T001–T002 → T003–T006 → US1（T007–T010）→ US2（T011–T015）→ US3（T016–T018）→ T019–T024。US2 以 US1 结果为依赖，US3 以工作台和现有 C09 为依赖；先完成可独立验证的每日计算，再完成界面。不同测试文件可在依赖满足后并行，但共享数据库写入与 Git 操作串行。

## 任务与原料卡核对

- **齐：** 后端四个模块、两旧表 DDL、旧池 API、旧工作台三文件、现有入口/抽屉、手动日常入口、相应测试、README/状态/验收报告均有任务。名称按需适配，未要求引入第二套抽屉。
- **缺：** 无已承诺但没有负责人的交付物；真实 2–3 日轨迹需正式库输入事实支持，T020/T022 负责记录不可用情形。
- **多：** SpecKit 的 `spec.md`、`plan.md`、`research.md`、`data-model.md`、`contracts/api.md`、`quickstart.md`、`tasks.md` 是用户明确要求的规划产物；无额外业务依赖或表。
- **上游约束：** 固定旧版/旧表 T001/T003/T005；用户调整后的离线基线 T003/T019；本地行情及来源 T007–T009/T020；隔离、事务和空池 T004/T006/T011；保留页面和入口 T010/T014–T017；不补数、不连旧库 T001/T020；正式有限写入与真实验收 T021–T022；离线测试、文档与无新增依赖 T023–T024。

**用户调整已披露：** 相比历史架构中的真实 AKShare 基线，本次按用户明确授权改用固定旧纯函数与同输入离线 fixture；不额外拉取真实 AKShare 历史。正式库行情只读，但用户授权 C10 结果表与运行记录的有限写入。

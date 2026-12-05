# C12 任务清单：只读 ETF 研究候选

**状态：待用户审阅；以下任务均未执行。** 指定 `specs/c12-build-etf-candidates`，`SPECIFY_FEATURE_NO_PERSIST=1`；不建表、不生成映射、不写库、不联网补数。缺 `trade_sector_etf_map` 即 `not_available`，不猜 ETF 行业。

## 阶段一：基线准备

- [x] T001 核验固定提交 `bb0f96d493f6634a08a21750d96bcdd606231926` 的 `selector.py`、`execution_evidence.py` 纯函数和映射读取源，保存最小参考至 `tests/fixtures/c12/legacy_etf_rules.py`，在 `docs/reports/C12-etf-candidates-acceptance.md` 记录 blob 和取样；不连旧库、不拉真实 AKShare。
- [x] T002 核对 `sql/001_market_daily_tables.mysql.sql`、`sql/004_sector_rotation_medium_term.mysql.sql`、`sql/007_macd_pool.mysql.sql` 与 `src/morning_conference/sector_rotation2/api/repository.py`、`sector_opportunities.py`，记录 C02/C10/C11 来源、可用性和当前没有映射 migration 的事实到 `docs/reports/C12-etf-candidates-acceptance.md`。

## 阶段二：US1 旧规则与内存候选（P1）

**独立验收：** 固定旧函数与相同离线输入逐项比较，质量不足不生成可用状态。

- [x] T003 [US1] 先在 `tests/morning_conference/test_etf_candidates.py` 对照固定旧 `selector` 全部分支与优先级，覆盖行业允许/禁止、liquid/extended 的 true/false/None、MACD 触发、stale、low_confidence 和 `blocked|wait_timing|extended|ready`。
- [x] T004 [US1] 先在 `tests/morning_conference/test_etf_candidates.py` 对照固定旧 20 日函数，覆盖均额 10,000,000 元与距离 MA20 0.10 的两侧及等值、零金额、正有效价格；增加不足 20 日、目标日缺行、重复日期、非有限、负金额、非正价格和跨锚反例。
- [x] T005 [US1] 在 `tests/morning_conference/test_etf_candidates.py` 先覆盖 C11 `partial/not_available`、行业 `avoid/risk_reduce`、缺 MACD 运行/实体/NULL 与真实 `is_triggered=0`；缺数据时状态为 NULL 并列原因，不能当 `wait_timing`。
- [x] T006 [US1] 在 `src/morning_conference/sector_rotation2/etf_candidates.py` 实现合并的旧选择器和 20 日证据纯函数，严格保留数值阈值、排序及优先级；先质量校验再调用旧选择器，`candidate_score` 为 NULL。
- [x] T007 [US1] 在 `src/morning_conference/sector_rotation2/etf_candidates.py` 内存组合 C11 行业、有效映射、ETF qfq 和同源 C10 事实，传递 partial、锚点及证据；缺映射时返回行业级 `not_available`，不创造 ETF 身份或持久 ID。

## 阶段三：US2 同视图查询与只读 GET（P1）

**独立验收：** API 测试明确区分映射表缺失、无合格行和数据库错误，不执行写 SQL 或联网。

- [x] T008 [US2] 先在 `tests/api/test_etf_candidates_api.py` 模拟映射表缺失、必要字段缺失、无有效行、数据源未授权、连接/权限错误，断言前两类 `not_available` 且错误不被静默吞没；不以 ETF 名称推断行业。
- [x] T009 [US2] 先在 `tests/morning_conference/test_etf_candidates.py` 和 `tests/api/test_etf_candidates_api.py` 验证有效起止日含末日、未来证据、过期、后续失败事件、来源/质量缺失、冲突与重复记录；回归映射保留 `mapping_method` 和统计关联说明，一级无合格映射不虚构。
- [x] T010 [US2] 在 `tests/api/test_etf_candidates_api.py` 用假连接断言 repeatable-read 只读事务内所有 C11、映射、qfq、C10 查询使用同一视图；任何 INSERT/UPDATE/DELETE/DDL 及外部网络调用均失败。
- [x] T011 [US2] 在 `src/morning_conference/sector_rotation2/api/repository.py` 最小复用现有只读连接与 C11 查询逻辑，允许 C12 在同一 cursor/一致事务中读取，并确保 C11 现有路由、响应和只读行为不变；映射表存在性仅查当前数据库 metadata，不执行 schema 创建或修复。
- [x] T012 [US2] 在 `src/morning_conference/sector_rotation2/api/repository.py` 限定映射表必要字段、可验证身份/质量/来源、有效区间和失败事件，并查询 C02 qfq、C10 `macd_pool_v1` 与同日同层级同源 succeeded run；禁止跨来源、跨日期、混锚或将缺行转为未触发。
- [x] T013 [US2] 先在 `tests/api/test_etf_candidates_api.py` 验证 `/api/v1/sector-rotation/research/etf-candidates` 的日期、层级、来源、行业及 `snapshot_mode` 显式传入 422；无映射与有效空候选/partial/查询失败各自可区分，无伪造持久 ID/模式或写端点。
- [x] T014 [US2] 在 `src/morning_conference/sector_rotation2/api/research_router.py` 增加 ETF 候选 GET，返回 `candidates`、行业级映射可用性、来源和原因；不新增 POST/PUT/PATCH/DELETE，不触碰 C14 页面。
- [x] T015 [US2] 运行 `tests/morning_conference/test_etf_candidates.py`、`tests/api/test_etf_candidates_api.py` 及既有 C11/C10 API 测试，将实际结果写入 `docs/reports/C12-etf-candidates-acceptance.md`；所有失败不按跳过处理。

## 阶段四：US3 正式库只读核验（P1）

**独立验收：** 有真实映射则说明其证据和可用范围；缺表或缺合格映射明确标受限，绝不生成映射补数。

- [x] T016 [US3] 通过只读连接/事务查询正式库 `ai_quant_sys_tushare` 中 C11/C10 现有成功日期，以及 `trade_sector_etf_map` 的存在性与必要结构；优先检查已知 2026-12-01 至 12-03 的现有数据，在 `docs/reports/C12-etf-candidates-acceptance.md` 记录实际日期和权限边界，不输出凭据。
- [x] T017 [US3] 使用只读事务调用 `src/morning_conference/sector_rotation2/api/research_router.py` 的 ETF 候选 GET，对比真实来源、层级、映射证据和候选/受限数量；缺表/不兼容/无合格映射返回 `not_available` 并记录，不联网、不建表、不写任何数据。
- [x] T018 [US3] 若 `trade_sector_etf_map` 不存在或无合格映射，在 `docs/reports/C12-etf-candidates-acceptance.md` 将真实 ETF 候选覆盖标记受限，记录接口缺表行为；固定离线 fixture 成功不得替代真实候选证据。

## 阶段五：离线回归与文档

- [x] T019 运行 `.venv/bin/pytest -q` 全量默认离线回归及对 C12 更改和测试的 `.venv/bin/ruff check`，在 `docs/reports/C12-etf-candidates-acceptance.md` 如实记录命令、结果、警告和限制。
- [x] T020 更新 `README.md` 的只读候选接口、映射依赖和缺表行为，更新 `docs/STATUS.md` 的实际证据及下一步；不自动 commit、merge 或 push。

## 顺序与审阅核对

T001–T002 → T003–T007（US1）→ T008–T015（US2）→ T016–T018（US3）→ T019–T020。固定旧算法与缺失边界先测试，后实现；US2 依赖 US1，US3 依赖接口和离线测试。独立测试文件可在依赖满足后并行编写，真实库读取串行且只读。

- **齐：** 单一候选模块、现有只读 repository/GET、旧纯函数 fixture、规则/API 测试、有限正式库只读盘点、验收记录及文档都有任务。
- **缺：** 无已承诺的业务文件遗漏；正式库是否有可信映射尚未知晓，由 T016–T018 记录，缺失时仅证明安全不可用行为，不能声称真实候选已齐。
- **多：** 此 `specs/c12-build-etf-candidates/` 规划目录为用户明确要求；没有新表、新映射写入、行情采集、额外前端依赖或 C14 工作。
- **约束承接：** 固定旧算法 T001/T003/T004；映射不得猜及缺表 T008/T009/T012/T016–T018；纯只读和同视图 T010–T012/T016–T017；C11/C10/C02 质量隔离 T002/T005/T007/T012；旧模式 422 与不伪造 ID T013/T014；完整回归与报告 T015/T019/T020。

用户已明确接受无快照表、无映射生成、缺表 `not_available`、旧 `snapshot_mode` 返回 422；没有其他拟调整或后置的架构约束。

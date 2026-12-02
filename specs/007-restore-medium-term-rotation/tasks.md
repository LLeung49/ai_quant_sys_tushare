# Tasks：C07 板块轮动中期

**状态：18/18 已完成。** 输入：spec、plan、C07 原料卡与固定旧 blob。

## Phase 1：事实与门禁

- [x] T001 在 docs/reports/C07-medium-term-interface-research.md 固定旧 config/data_loader/features/scoring/lifecycle/run_daily/snapshot/API/Web/DDL 的路径、blob、函数、阈值、字段和最小依赖，记录 current_mapping 与 C05 PIT 的差异。
- [x] T002 在 docs/reports/C07-medium-term-interface-research.md 只读核对正式库 run_log/snapshot 是否存在、SHOW CREATE TABLE/索引/行数和 C06 trade_sector_daily 覆盖；任何冲突停止写入。
- [x] T003 在 docs/raw-materials/c07-restore-medium-term-rotation.md、specs/007-restore-medium-term-rotation 下同步经批准的 v1 字面量和白名单扩展。

## Phase 2：Harness 与物理表

- [x] T004 [P] 在 tests/fixtures/c07/medium_term_rotation.json 固定两来源、至少 20 行业×60 日、23/22 覆盖、成员变化、窗口不足、阶段三日序列和 Lifecycle 边界。
- [x] T005 [P] [US1] 在 tests/morning_conference/test_medium_term_rotation.py 先写失败测试：RS 5/20/60、固定权重/最低截面/最低权重、覆盖 0.80、迟滞与三日两次、Lifecycle、来源隔离、NULL/零分母。
- [x] T006 在 sql/004_sector_rotation_medium_term.mysql.sql 落旧 run_log/snapshot 全列、索引、运行状态、来源审计和跨源不覆盖唯一约束；不创建 forward return/backtest 表。
- [x] T007 [P] [US1] 在 tests/integration/test_sector_rotation_medium_term_mysql.py 写独立测试库真实 DDL、旧 SQL、succeeded/failed、回滚、重跑、跨源隔离和历史早于目标日测试。

## Phase 3：中期计算与持久化

- [x] T008 [US1] 在 src/morning_conference/sector_rotation2/data_loader.py 实现同源 60 日行业面板、交易日窗口、C05 PIT 成员/覆盖读取；拒绝 current_mapping、跨源和 partial 冒充 complete。
- [x] T009 [US1] 在 src/morning_conference/sector_rotation2/medium_term_rotation.py 实现固定 v1 RS、特征、横截面评分、阶段确认、Lifecycle 和配置哈希；保持旧算法字面量，缺失 fail closed。
- [x] T010 [US1] 在 src/morning_conference/sector_rotation2/medium_term_rotation.py 实现运行日志、事务快照、失败保旧、幂等和输入指纹；先有限 AKShare 基线，再 TuShare 对照，不发起全量下载。

## Phase 4：只读 API

- [x] T011 [P] [US2] 在 tests/api/test_sector_rotation_medium_term.py 先写五端点、参数、统一错误信封、succeeded 过滤、来源/覆盖/不可用状态契约测试。
- [x] T012 [US2] 在 src/morning_conference/sector_rotation2/api/repository.py 实现 available dates、calendar、snapshot、最多五行业 history、replay 的参数化只读查询，全部按 level/version/source 过滤。
- [x] T013 [US2] 在 src/morning_conference/sector_rotation2/api/router.py 实现固定 /api/v1/sector-rotation 五端点、响应模型、默认 v1、日期校验和错误信封；不得引入 C08-C10 端点。

## Phase 5：最小中期页面

- [x] T014 [US2] 在 web/src/features/sector-rotation/api.ts 实现五端点类型化客户端、取消信号和稳定错误；在 lifecycle/meta.ts、derive.ts、ranking/SectorRanking.tsx 实现旧 Lifecycle 状态、筛选、数据不足和排序展示。
- [x] T015 [US2] 在 web/src/features/sector-rotation/filters/RotationFilters.tsx 与 SectorRotationPage.tsx 实现日期、层级、来源、排名、阶段、Lifecycle、覆盖和不可用原因；不接短期、回放播放器或抽屉。
- [x] T016 [US2] 经批准恢复最小 web/package.json、package-lock.json、index.html、tsconfig.json、vite.config.ts、src/main.tsx，并在 pyproject.toml/uv.lock 增加 FastAPI/uvicorn；执行前端构建和后端依赖导入检查。

## Final：证据与收口

- [x] T017 运行专项离线、独立 MySQL、全量 pytest、适用 Ruff/格式、git diff、前端 build，修复失败且不放宽断言。
- [x] T018 在 docs/reports/C07-medium-term-acceptance.md 写六项证据并更新 docs/STATUS.md；功能和真实数据覆盖分别判定，不自动进入 C08。

## 三态与约束覆盖

当前经批准的原料卡白名单：核心 Python/SQL/API/Web/测试/两份报告、pyproject.toml、uv.lock 和最小 Web 构建入口均被 T001-T018 覆盖；缺 0，多 0。SpecKit 文档与 STATUS 为流程记录。

约束映射：固定旧源码/AKShare→TuShare由 T001/T009/T010；旧表字段由 T002/T006/T007；直接数据和 PIT 由 T008；缺失/来源可见由 T004/T005/T008-T015；200 次预算由 T010 的有限联调；页面只读和不做项由 T013-T016；六证据由 T017-T018。未触碰 C08-C14、旧库、全量下载、定时、部署、提交或推送。


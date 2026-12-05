# C11 任务清单：只读板块机会

**状态：待用户审阅；以下任务全部未执行。** 目录 `specs/c11-build-sector-opportunities`，设置 `SPECIFY_FEATURE_NO_PERSIST=1`。不建机会表、不写业务库、不联网补数据；业务规则集中于单一轻量模块。

## 阶段一：准备

- [x] T001 核对固定提交 `bb0f96d493f6634a08a21750d96bcdd606231926` 的 `labels.py`、`rules.py`、`confidence.py` 纯函数及其 Git blob，将最小离线参考保存至 `tests/fixtures/c11/legacy_rules.py`，记录来源到 `docs/reports/C11-sector-opportunities-acceptance.md`；不连旧库、不获取 AKShare 行情。
- [x] T002 核对 `sql/004_sector_rotation_medium_term.mysql.sql`、`sql/006_sector_rotation_short_term.mysql.sql` 和 `src/morning_conference/sector_rotation2/api/repository.py` 的字段、成功日志和模型映射，在 `docs/reports/C11-sector-opportunities-acceptance.md` 记录实际依赖及纯只读边界。

## 阶段二：US1 规则和内存组合（P1）

**独立验收：** 只运行 `tests/morning_conference/test_sector_opportunity.py`，相同输入逐项对照固定旧纯函数，质量异常不伪装成机会。

- [x] T003 [US1] 先在 `tests/morning_conference/test_sector_opportunity.py` 写固定旧/新同输入比较，逐项断言正负混合标签、全 lifecycle/phase 规则优先级、建议映射、支持/冲突、置信度、原因和风险，覆盖 `phase_confidence` 0.60 两侧及 `participation_score`、`rank_change_5d` 的零值边界。
- [x] T004 [US1] 在 `tests/morning_conference/test_sector_opportunity.py` 先添加中期 `score_eligible=0`、短期成功空标签、短期无行或不合格、输入非有限值、重复行业身份与 partial 覆盖的反例，断言不可用项不输出可用状态、不能把缺行改成 `none`。
- [x] T005 [US1] 在 `src/morning_conference/sector_rotation2/sector_opportunities.py` 合并实现旧标签分类、风险优先机会规则、建议映射和旧证据计算；保留旧数值语义与原因顺序，不把 NULL 补零、不引入额外依赖。
- [x] T006 [US1] 在 `src/morning_conference/sector_rotation2/sector_opportunities.py` 实现中期主体与短期同名行业的内存组合，校验日期、层级、来源、模型、run_id 及质量；返回逐行业 `available|partial|not_available`、质量原因及截面有效/受限/不可用数，不生成持久 ID。
- [x] T007 [US1] 在 `tests/morning_conference/test_sector_opportunity.py` 验证 `trending + pulse_up` 得 `trend_reinforced`、`exit + pulse_up` 得 `avoid`、成功空标签得 `none`；运行旧/新对照测试，记录结果到 `docs/reports/C11-sector-opportunities-acceptance.md`。

## 阶段三：US2 只读查询接口（P1）

**独立验收：** `tests/api/test_sector_opportunity_api.py` 验证成功、空结果、未运行、来源错配和错误，禁止写 SQL 与写接口。

- [x] T008 [US2] 先在 `tests/api/test_sector_opportunity_api.py` 用假 repository 验证 `GET /api/v1/sector-rotation/research/opportunities` 的日期、层级、来源和精确名称；缺日期/失败、部分缺行、无成功输入及真实空标签必须可区分。
- [x] T009 [US2] 在 `tests/api/test_sector_opportunity_api.py` 添加跨日期、来源、模型、层级和 run_id 的成功日志错配、重复身份及非有限数值反例；验证明确传入旧 `snapshot_mode` 得 422，不返回伪造 ID、执行时间或持久模式。
- [x] T010 [US2] 在 `tests/api/test_sector_opportunity_api.py` 对连接和 SQL 设置写操作拒绝断言，覆盖 INSERT/UPDATE/DELETE/DDL；验证 `/research/opportunities` 只有 GET、没有新增自选/决策 POST。
- [x] T011 [US2] 在 `src/morning_conference/sector_rotation2/api/repository.py` 复用/补充只读查询，对中期 `v1`、TuShare 短期 `v2_short_term_pit_v1` 或基线 `v2_short_term` 与成功日志严格按日期、层级、模型、来源、run_id 一致关联；结果读取提供一致边界，不改写已有公共 API 契约。
- [x] T012 [US2] 在 `src/morning_conference/sector_rotation2/api/research_router.py` 和 `src/morning_conference/sector_rotation2/api/router.py` 挂载机会 GET，返回 `opportunities`、逐行/截面可用性、来源模型、run ID 与质量数量；非法参数和显式旧持久模式返回 422，不增加写路由。
- [x] T013 [US2] 在 `tests/api/test_sector_opportunity_api.py` 验证空成功集合与 `not_available`、读取失败和 partial 的响应差异，运行 `tests/api/test_sector_opportunity_api.py` 及现有 C07/C08/C09 API 回归；记录 `docs/reports/C11-sector-opportunities-acceptance.md`。

## 阶段四：US3 正式库有限只读验收（P1）

**独立验收：** 成功或受限的结论均有明确日期、来源、行数及质量证据；任何数据库写入或外部网络均不允许。

- [x] T014 [US3] 按 `specs/c11-build-sector-opportunities/quickstart.md` 只读检查正式库 2026-12-01、12-02、12-03 的层级 1/2 C07/C08 成功运行、模型及原始可用行，结果记录 `docs/reports/C11-sector-opportunities-acceptance.md`；不写库、不联网或补数。
- [x] T015 [US3] 用只读连接/事务调用 `src/morning_conference/sector_rotation2/api/research_router.py` 对应机会 GET，逐日/层级对账结果数量、partial、缺行与 run ID；代表性样本复核旧规则，不生成持久化记录，缺日如实标记。
- [x] T016 [US3] 在 `docs/reports/C11-sector-opportunities-acceptance.md` 记录正式库连接身份范围、只读保护方式、查询日期、来源、数量及可用性，区分已有数据观察与离线 fixture；不得打印凭据或连接配置。

## 阶段五：交叉验证与收口

- [x] T017 运行 `.venv/bin/pytest -q` 全部默认离线测试，以及 C11 专项与 C07/C08/C09 相关测试，将真实结果、警告和限制记入 `docs/reports/C11-sector-opportunities-acceptance.md`。
- [x] T018 更新 `README.md` 的只读接口及临时结果局限，更新 `docs/STATUS.md` 的实际证据、未完成项和下一步；不自动 commit、merge 或 push。

## 依赖顺序与增量交付

T001–T002 → T003–T007（US1）→ T008–T013（US2）→ T014–T016（US3）→ T017–T018。US1 是可离线验证的最小增量，US2 依赖 US1，US3 依赖两者；独立测试文件可在相应依赖完成后并行编写，但正式库只读验收串行进行。现有驾驶舱客户端要求持久 ID，本切片不修改或宣称兼容该客户端。

## 原料卡与任务三态核对

- **齐：** 固定旧纯函数及 fixture、合并规则/组合模块、成功快照只读 repository、机会 GET、专属单测、API 测试、验收记录、README 和状态均有任务；原料卡的多个小规则文件经用户明确允许合并为 `sector_opportunities.py`。
- **缺：** 无已承诺的业务交付物遗漏；真实数据是否足够取决于只读验收事实，T014–T016 必须记录不足而不是保证覆盖率。
- **多：** `specs/c11-build-sector-opportunities/` 下的规划文件为用户明确要求；业务文件未增加持久表、写入口、前端依赖或不相关功能。
- **约束承接：** 固定旧版/离线对照 T001/T003/T007；C07/C08 及模型源隔离 T002/T004/T006/T009/T011；质量与缺值 T004/T006/T008/T013；不写库、不联网、无财务/Repair T010/T014–T016；正式库有限只读 T014–T016；离线回归与文档 T017–T018。

**已明确的兼容边界：** 旧 GET 路径保留；旧 `snapshot_mode` 与既有 C14 客户端要求持久化 ID，本卡无持久记录，因此显式拒绝旧模式参数且不伪造 ID。C14 的客户端适配不在本切片。无其他拟调整或后置的上游约束。

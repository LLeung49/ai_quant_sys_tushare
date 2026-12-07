# C12-M01 任务清单：ETF 行业统计映射

**状态：T001–T021 已执行，正式写入及回读结果待审阅。** 以 `SPECIFY_FEATURE_DIRECTORY=specs/c12-m01-build-etf-sector-map`、`SPECIFY_FEATURE_NO_PERSIST=1` 隔离规格目录；不改共享指针。不自动 commit/merge/push。

## 基础准备

- [x] T001 核对 `docs/raw-materials/c12-m01-build-etf-sector-map.md`、`src/morning_conference/sector_rotation2/etf_candidates.py` 和 `src/morning_conference/sector_rotation2/api/repository.py` 的约束与固定旧版来源，在 `docs/reports/C12-M01-sector-etf-map-acceptance.md` 记录差异，不访问网络/数据库。
- [x] T002 在 `tests/fixtures/c12_m01/legacy_return_exposure.py` 保存固定旧纯函数及 commit/blob 来源，在 `tests/morning_conference/test_sector_etf_mapping.py` 制作相同输入 fixture。

## US3：旧规则可复核（P1）

独立验收：同输入的计算、排序和低置信行为逐项对照固定旧函数；新增数据质量拒绝单独报告。

- [x] T003 [US3] 在 `tests/morning_conference/test_sector_etf_mapping.py` 先写旧函数对照：60 窗口、49/50 收益边界、corr/beta/R²/年化残差/分数、排序、最多 3 只及低置信。
- [x] T004 [US3] 在 `tests/morning_conference/test_sector_etf_mapping.py` 覆盖连续日缺口、目标日缺失、零方差、重复日、非法/非正价格、非有限值，并记录新增拒绝与旧函数的差异。
- [x] T005 [US3] 在 `src/morning_conference/sector_rotation2/sector_etf_mapping.py` 实现最小旧算法计算与排序，明确统计关联而非持仓归属。

## US1：只读预演（P1）

独立验收：无表和有表情形均只读，输出可复核范围、两种物理来源和实际锚点；不可确认质量的输入不能造映射。

- [x] T006 [US1] 在 `tests/morning_conference/test_sector_etf_mapping.py` 先验证本地 ETF、二级行业、目标日及名单/质量隔离；pending、缺报告、未知来源、混锚与目标日缺失不可静默通过。
- [x] T007 [US1] 在 `tests/morning_conference/test_sector_etf_mapping.py` 验证预演没有 DDL/写 SQL/网络，缺表与表不兼容区分、既有事件影响及范围可复核。
- [x] T008 [US1] 在 `src/morning_conference/sector_rotation2/sector_etf_mapping.py` 实现只读一致事务、输入质量过滤、事件影响和输入/既有事件范围；不修改 `scripts/daily_local.py`。
- [x] T009 [US1] 在 `tests/morning_conference/test_sector_etf_mapping.py` 验证 `source_provider=price_source=tushare_local_sw2_etf_v1`；输出分别披露 ETF `ts_fund_ratio_v1`、行业 `tushare_sw_daily_v1`、ETF逐代码 `adjustment_asof` 与行业不适用/未知状态。
- [x] T010 [US1] 在 `scripts/build_sector_etf_map.py` 实现必填日期、默认 preview、显式 execute 和可读审计输出；在 `src/morning_conference/sector_rotation2/sector_etf_mapping.py` 保证实际来源不匹配即拒绝或跳过，不伪造锚点。

## US2：授权后安全持久化与 C12 消费（P1）

独立验收：固定测试库内事务提交/回滚、幂等和有效期正确；C12 不修改校验即可消费，正式库须另行授权。

- [x] T011 [US2] 在 `tests/integration/test_sector_etf_mapping_mysql.py` 先写精确库名 `ai_quant_sys_tushare_test` 防护及旧表完整结构/索引验证，不允许对正式库运行自动化写测试。
- [x] T012 [US2] 在 `sql/008_sector_etf_map.mysql.sql` 根据 `docs/raw-materials/c12-build-etf-candidates.md` 第 7.1 节完整旧 DDL 建表，现有结构冲突则拒绝，不执行自动 ALTER。
- [x] T013 [US2] 在 `tests/integration/test_sector_etf_mapping_mysql.py` 先覆盖同日重跑、逆序事件、后续失败事件阻断及注入故障回滚，确保各行业已提交范围如实报告。
- [x] T014 [US2] 在 `src/morning_conference/sector_rotation2/sector_etf_mapping.py` 实现每行业锁定、事件原子替换和有效期重建；执行前复核预演范围，实质变化则停止并要求重预演。
- [x] T015 [US2] 在 `tests/integration/test_sector_etf_mapping_mysql.py` 通过现有 `valid_mapping` 与 `EtfCandidateRepository` 回读新行，校验组合标识与低置信 blocked，确认 C12 不被修改；无映射/无行情/C10 缺失仍不可用。
- [x] T016 [US2] 在 `tests/morning_conference/test_sector_etf_mapping.py` 验证预演后正式执行所需标志与数据/既有事件变化拒绝、行业失败/全局数据库故障不伪装成功。

## 回归、真实预演与授权节点

- [x] T017 在 `docs/reports/C12-M01-sector-etf-map-acceptance.md` 记录专项和全量离线 pytest、适用 Ruff、`npm test --prefix web` 与 `npm run build --prefix web` 的真实退出码和警告。
- [x] T018 在用户批准实施后，对已完成且本地数据可用的单一交易日做正式库**只读**预演，并在 `docs/reports/C12-M01-sector-etf-map-acceptance.md` 记录目标日、覆盖/跳过、物理来源、锚点及拟写/有效期影响；不创建表、不写库、不联网。
- [x] T019 用户审阅 T018 预演后，**另行明确授权日期与正式库写入**；在 `docs/reports/C12-M01-sector-etf-map-acceptance.md` 记录授权及范围，未获授权不得执行 T020。
- [x] T020 获 T019 授权后才执行 `sql/008_sector_etf_map.mysql.sql` 和 `scripts/build_sector_etf_map.py` 的正式库写入，回读现有 C12 API 与本机驾驶舱，记录真实统计关联、来源、partial 和不可用；实际无合格映射不能声称点亮成功。
- [x] T021 更新 `README.md`、`docs/STATUS.md` 与 `docs/reports/C12-M01-sector-etf-map-acceptance.md`，记录执行证据、限制、失败和可用性；不自动 commit/merge/push。

## 依赖和交付对照

T001–T002 → US3 T003–T005 → US1 T006–T010 → US2 T011–T016 → T017–T018 → 用户另行授权 T019 → T020–T021。按当前单人单库串行执行；没有可安全共享固定测试库的并行任务。MVP 是 T001–T010 的只读预演，不包括正式库写入。

- **齐**：原料卡第 11 节 SQL、模块、CLI、固定旧 fixture、单测、固定 MySQL 测试和报告/README/STATUS 均有任务。
- **缺**：无已确认交付物遗漏；真实数据覆盖和正式库可写范围须以 T018 预演为准。
- **多**：无业务文件超出原料卡清单；规格目录内 research/data-model/CLI 契约/quickstart 为 SpecKit 文档。
- **约束承接**：旧规则与表 T002–T005、T011–T015；本地来源与非 PIT T006–T010、T018；来源组合标识和双物理来源 T009–T010、T015；只读预演及授权 T007–T008、T018–T020；事务和失败事件 T013–T016；不改 daily_local、C12 及不补缺 T006–T010、T015。

本次真实验收发现页面未展示 C12 接口已有统计关联说明，按用户明确要求补充 `web/src/features/legacy-sector-rotation/research-cockpit/SectorResearchCockpit.tsx` 与 `researchCockpit.test.ts`；此为本轮验收追加的最小前端变更。当天无 extended 真实候选，该状态仅有离线规则验证。

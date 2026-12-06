# C14 任务清单：只读研究驾驶舱

**状态：T001–T019 已实施及完成有限验收；历史偶发图表错误根因未确认。** 使用 `SPECIFY_FEATURE_DIRECTORY=specs/c14-restore-research-cockpit`、`SPECIFY_FEATURE_NO_PERSIST=1`。仅修改原料卡白名单；不修改后端、不新增依赖、不写库、不联网补数、不 commit/merge/push。

## 阶段一：准备与只读契约

- [x] T001 核对 `web/src/features/legacy-sector-rotation/research-cockpit/api.ts`、`src/morning_conference/sector_rotation2/api/research_router.py`、`web/src/features/sector-rotation/MarketDrawer.tsx` 及 `web/src/main.tsx` 的实际入口、参数和响应早退结构，在 `docs/reports/C14-research-cockpit-acceptance.md` 留记录；不访问外部来源或旧库。
- [x] T002 在 `web/src/features/legacy-sector-rotation/research-cockpit/researchCockpit.test.ts` 先建立 C11/C12/C13 固定响应 fixture 和 fetch mock：拒绝非 GET、旧 summary/latest-date/watchlist/decisions、`snapshot_mode` 及 `stock_repair`；同时验证无持久 ID 和可空上游 run ID。

## 阶段二：US1 三块独立只读展示（P1）

**独立验收：** 一块出错、另一块 partial、另一块可用，三者互不遮挡；完整切换及状态可从固定输入验证。

- [x] T003 [US1] 先在 `web/src/features/legacy-sector-rotation/research-cockpit/researchCockpit.test.ts` 以固定响应覆盖 C11 `opportunities`、C12 `candidates/etf_code`、C13 `candidates/stock_code`；`candidate_score` 和状态可 null，`etf_name`/`stock_name` 可空，C13 上游早退可无 `counts`。
- [x] T004 [US1] 先在 `web/src/features/legacy-sector-rotation/research-cockpit/researchCockpit.test.ts` 覆盖各块 loading、HTTP/解析错误、available、partial、not_available、available 空和 partial 空；服务端 `quality_reasons` 缺失不得默认数据完整，保留实际的根/行业/行级原因。
- [x] T005 [US1] 在 `web/src/features/legacy-sector-rotation/research-cockpit/api.ts` 适配三种只读响应和参数：`as_of_date` 为非空 `YYYY-MM-DD`、`level=1|2`、`source_stage=tushare`、可选精确非空 `sector_name`，股票策略省略或 `stock_trend`；移除旧 mode、持久 ID 和四类旧记录端点依赖。
- [x] T006 [US1] 在 `web/src/features/legacy-sector-rotation/research-cockpit/SectorResearchCockpit.tsx` 实现三块各自加载和出错状态，正确呈现 null 分数、行状态和质量原因；仅 available 且空显示可靠“无候选”，partial/不可用及失败保持独立信息。
- [x] T007 [US1] 在 `web/src/features/legacy-sector-rotation/research-cockpit/ResearchStatusBadge.tsx` 和 `web/src/legacy-rotation.css` 展示实际 `available|partial|not_available` 与只读含义，不虚构执行时点或 shadow 身份；counts 如显示则标明 C12 是行业、C13 是候选，不混加。
- [x] T008 [US1] 先在 `web/src/features/legacy-sector-rotation/research-cockpit/researchCockpit.test.ts` 覆盖多于旧 12/20 条候选、日期/级别/行业切换、慢请求乱序及空日期；在 `web/src/features/legacy-sector-rotation/research-cockpit/SectorResearchCockpit.tsx` 保证所有返回行可访问、完整 query key 隔离新旧截面和不发空日期请求。

## 阶段三：US2 行情身份与抽屉（P1）

**独立验收：** 股票、ETF fixture 分别传递正确类型/代码/日期，行业仅在同截面返回可唯一解析的真实代码时可打开。

- [x] T009 [US2] 先在 `web/src/features/legacy-sector-rotation/research-cockpit/researchCockpit.test.ts` 覆盖 `600410.SH` stock 和 `510300.SH` ETF 的抽屉交接、所选日期/层级/来源、无代码以及抽屉出错不影响列表；ETF 正向样本明确为 fixture。
- [x] T010 [US2] 先在 `web/src/features/legacy-sector-rotation/research-cockpit/researchCockpit.test.ts` 覆盖同日、同级、同源快照中行业名唯一非空代码、缺失、重复、失败和切换日期后的旧结果；仅证明响应内可解析，不能声称底层数据库名称唯一。
- [x] T011 [US2] 在 `web/src/features/legacy-sector-rotation/research-cockpit/ResearchCockpitPage.tsx` 和 `web/src/features/legacy-sector-rotation/research-cockpit/SectorResearchCockpit.tsx` 复用 `web/src/features/sector-rotation/MarketDrawer.tsx`；资产类型为 `sector|stock|etf`、代码必须为响应真实非空值，行业仅用对应快照唯一结果，否则提示不可用，不新增映射或后端接口。

## 阶段四：US3 独立入口与诚实边界（P1）

**独立验收：** 独立入口和行业详情均可查看研究区，历史日期说明即时计算，记录与写能力明确不可用。

- [x] T012 [US3] 先在 `web/src/features/legacy-sector-rotation/research-cockpit/researchCockpit.test.ts` 覆盖默认最近日期、无可用日期、层级变更保留/重选日期、精确行业过滤，以及历史即时计算说明和记录/自选/决策不可用。
- [x] T013 [US3] 在 `web/src/features/legacy-sector-rotation/research-cockpit/ResearchCockpitPage.tsx` 复用现有 `fetchAvailableDates(level,"v1","tushare")`，默认级别 2 与最近日期，级别变更时校验日期；无日期禁止候选请求，展示研究记录不可用和禁用或说明的写操作。
- [x] T014 [US3] 在 `web/src/main.tsx` 增加独立“研究驾驶舱”标签且保留中期、短期、MACD 和行情入口；在 `web/src/features/legacy-sector-rotation/detail/SectorDetailDrawer.tsx` 移除 `snapshotMode` 参数并保留行业详情中同一组件。
- [x] T015 [US3] 在 `web/src/features/legacy-sector-rotation/research-cockpit/SectorResearchCockpit.tsx` 和 `web/src/features/legacy-sector-rotation/research-cockpit/ResearchCockpitPage.tsx` 显示历史日期按当前本地数据即时计算、上游运行标识可空和真实性限制；不请求或虚构历史记录、持久 ID、执行时点、财务或 Repair。

## 阶段五：离线、本机只读验收与文档

- [x] T016 运行 `npm test --prefix web`、`npm run build --prefix web` 和 `.venv/bin/pytest -q`，在 `docs/reports/C14-research-cockpit-acceptance.md` 记录实际结果、警告及未运行项，不新增前端依赖。
- [x] T017 只读使用正式库既有 2026-12-01 至 12-03 C11/C12/C13 数据和本机服务，在 `docs/reports/C14-research-cockpit-acceptance.md` 分别记录实际 partial、C12 映射缺失、C13 质量报告限制；不写库、不联网、不补数。
- [x] T018 在浏览器只读检查 `web/src/main.tsx` 独立入口、行业详情、日期/层级切换、可用性隔离及真实股票/有证据的行业行情抽屉；证据写 `docs/reports/C14-research-cockpit-acceptance.md`。真实 ETF 映射缺失时仅用 fixture 验证 ETF 正向抽屉，不冒称真实候选通过；桌面端不可用如实记录 NOT_RUN 并请求人工核验。
- [x] T019 更新 `README.md` 和 `docs/STATUS.md` 的使用方式、已运行证据、真实/fixture 区别、数据限制及下一步；核对 `web/src/legacy-rotation.css` 的必要样式和 `docs/reports/C14-research-cockpit-acceptance.md` 完整性，不提交/合并/推送。

## 依赖顺序与独立交付

T001–T002 → US1 T003–T008（最小可用展示）→ US2 T009–T011 → US3 T012–T015 → T016–T019。各故事均先建立相关测试再实施；由于共享前端组件和测试文件，不标记可并行写任务。US1 可用 mock 独立验证；US2 验证抽屉交接；US3 验证入口与只读边界。所有测试及真实验收目前 NOT_RUN。

## 原料卡交付物三态与约束承接

- **齐**：原料卡第 11 节列出的入口、客户端、三个研究组件/页面、详情、样式、测试、验收报告、README、STATUS 和本规格目录均有明确任务。
- **缺**：无计划遗漏；C09 抽屉、已有日期及快照 API 为复用依赖，不计划修改。
- **多**：无原料卡白名单之外的新增业务文件、API、依赖或数据库对象。
- **承接**：C11/C12/C13 无 ID/mode 与独立状态 T002–T008；行情真实代码及复权 T009–T011/T018；独立入口与历史提示 T012–T015；只读无记录/写入/Repair 与不联网 T002/T013/T015/T017；真实与 fixture 分证 T016–T019。
- **剩余证据**：T009/T010/T012 的剩余边界已通过离线 fixture 和本机浏览器故障注入验证；历史小 K 线偶发初始化失败仍未复现，根因未知。

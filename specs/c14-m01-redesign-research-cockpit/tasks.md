# C14-M01 任务清单

**状态：已实施并完成本轮验证，待用户验收。** 行情交互由离线渲染测试与浏览器实测共同覆盖。

## 准备与数据

- [x] T001 核对原料卡、用户补充口径、C11/C13 与现有行情侧栏/ETF 接口；记录 Excel 源哈希及34行/65提及/64代码核对方法。
- [x] T002 在 `tests/morning_conference/test_etf_references.py` 和 `tests/api/test_etf_references.py` 先写离线 fixture：单行业 unverified 可见、名称冲突隔离、29–32 行不拆、重复代码不丢、缺失/损坏、一级、空结果及精确筛选。
- [x] T003 将 Excel 整理至 `data/research/etf_sector_references.json`，保留原文、来源行及本地身份证据；核对 34/65/64；仅唯一单行业且无名称冲突项可按行业展示“待核验”，561170/561860 冲突及合并行业隔离，不伪造来源或核验日期；核对该路径被现有规则忽略，记录后续仅针对该文件使用 `git add -f` 纳入版本管理，不改 `.gitignore`、不自动暂存。
- [x] T004 实现 `src/morning_conference/sector_rotation2/etf_references.py` 的本地只读加载、字段校验和隔离分类；正常/冲突/未归类、missing/invalid/empty 明确区分。
- [x] T005 在 `src/morning_conference/sector_rotation2/api/research_router.py` 添加只读 ETF references GET，返回版本、源哈希及记录；一级不可用、全局隔离区可查，保留旧接口与表。

## 行业与个股

- [x] T006 在 `web/src/features/legacy-sector-rotation/research-cockpit/researchCockpit.test.ts` 先测 C11 状态/策略、0.208、证据/质量分离、未知码、安全空值与稳定排序。
- [x] T007 在同一测试先测两行业同名次、21条分页、partial/blocked、公共质量去重、个体原因及旧请求乱序。
- [x] T008 编写 `research-cockpit/presentation.ts`：完整中文映射、C11 解释、行业分组、行业内排名、分页与质量摘要；不重算 C11/C13。
- [x] T009 修改 `research-cockpit/api.ts`：三块独立请求改用 C11/C13 与新 ETF 资料 GET；不再请求旧 etf-candidates，保留缓存隔离与错误边界。
- [x] T010 修改 `research-cockpit/ResearchCockpitPage.tsx` 和 `SectorResearchCockpit.tsx`：行业列表、搜索筛选、选中与详情嵌入、趋势个股行业分组和翻页，保留日期层级及失败状态。
- [x] T011 修改 `research-cockpit/ResearchStatusBadge.tsx`、`web/src/legacy-rotation.css`：中文质量与风险摘要、可展开原始证据，避免质量码压住股票列表；研究记录只读边界如实说明。

## ETF 与行情交互

- [x] T012 在 `researchCockpit.test.ts` 先测行业内 unverified 可见、待核验标签及行情入口；冲突和合并项仅在全局隔离区，一级、缺失和合法空结果各有提示，不发送旧 ETF 请求。
- [x] T013 完成 `SectorResearchCockpit.tsx` 和 `api.ts` 的 ETF 本地参考资料区：来源与核验状态、可展开冲突/未归类、历史时点提示、独立错误和身份可靠时的行情交接。
- [x] T014 在 `web/src/features/sector-rotation/MarketDrawer.test.tsx` 测试股票/ETF 名称、代码及无名；换码、放大请求、焦点与故障隔离由浏览器实测覆盖。
- [x] T015 修改 `web/src/features/sector-rotation/MarketDrawer.tsx` 及必要样式，完成具名、可放大行情与资源清理；保持已有其他调用方兼容。

## 回归与交付

- [x] T016 运行 ETF 数据/API、研究页面及行情专项离线测试；验证原表 34/65/64 可追溯，`unverified` 可见与冲突隔离均成立，旧 ETF 代码/表保留。
- [x] T017 运行默认离线 `.venv/bin/pytest -q`、适用 Ruff、`npm test --prefix web`、`npm run build --prefix web`；检查禁改文件及 `.specify/feature.json`。
- [x] T018 只读本机已有数据与浏览器实测：三标签、行业入口、板块说明、股票分组/页码、ETF 待核验/冲突、具名行情放大及返回；记录实际日期、截图、限制与失败；不联网补数、不写库。
- [x] T019 更新 `docs/reports/C14-M01-research-cockpit-redesign-acceptance.md`、`README.md`、`docs/STATUS.md` 和任务勾选；不自动 commit/merge/push。

## 交付物三态与约束覆盖

**齐**：原料卡第11节源码、测试、数据、验收文档及规格目录均有对应任务。**缺**：无。**多**：无。`MarketDrawer.test.tsx` 等新增文件均为原卡白名单。

C11/C13 原规则与三级导航由 T006–T011、T016–T018 守护；ETF 本地、待核验可见与冲突隔离由 T002–T005、T012–T013、T016 守护；独立状态/时点与质量由 T006–T013、T018 守护；行情和焦点由 T014–T015、T018 守护；只读、无网络、旧 C12 保留与无新依赖由 T001、T016–T019 守护。

## 用户确认的 Master–Detail 界面重构（覆盖旧布局）

- [x] R001 测试机会聚焦、空集合回退、排序及状态映射；保留全部真实行业与质量数据。
- [x] R002 测试顶栏、整行行业选择、选中高亮、双页签与嵌入锁定、质量说明和冲突搜索；使用既有测试工具。
- [x] R003 重写顶栏和主从布局，机会聚焦默认，选择行业后独立加载 C13 / ETF 参考；无跨行业个股列表。
- [x] R004 应用暗色控件与响应式、行业详情复用及无障碍状态；MarketDrawer 和 ETF 后端/JSON 不变。
- [x] R005 后端全量离线回归、适用 Ruff、Web 测试与构建；本机12-08分别截图默认、ETF冲突、嵌入详情；更新报告和 STATUS，不提交。

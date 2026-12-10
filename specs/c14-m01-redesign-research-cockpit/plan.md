# C14-M01 实施计划

分支 `codex/c14-m01-redesign-research-cockpit`；目录通过 `SPECIFY_FEATURE_DIRECTORY=specs/c14-m01-redesign-research-cockpit` 和 `SPECIFY_FEATURE_NO_PERSIST=1` 隔离；不改共享指针。状态：待审阅，未实施。

## 技术路线

沿用 Python 3.11、FastAPI、React、React Query、Zod、klinecharts 与已有样式，不新增前端依赖。C11/C13 保持只读接口与计算，展示模型按行业分组、中文解释和分页；独立请求状态和缓存键继续保留。主页面可选择行业；详情嵌入保持行业上下文。严格按中期综合分排序，不把排名提升证据当排名本身。

ETF 将用户 Excel 按原表行/代码提及规范化为 `data/research/etf_sector_references.json`；原始文件不复制、不作为运行时路径。仓库现有忽略规则覆盖 `data/`，该清单需要纳入版本管理时对该文件单独使用 `git add -f`；本卡不改 `.gitignore`，也不自动暂存或提交。使用本地 2026-12-07 名单确认代码及名称，证据明确记录为当时本地身份观察，不证明官方关联。每条存 sheet/行号/原文、标准化行业和 ETF 身份、核验状态及可空来源、日期。正常单一行业且无身份名称冲突的 unverified 记录随行业直接展示、标待核验；冲突行及第29–32行等合并行业项进入全局隔离区；确有待核验数据但行业请求无正常项时须提示隔离区。保留 34/65/64 可追溯对账，不能因重复代码去掉关联。无未经用户授权网络核验；未核实不能伪造 verified、来源或纯度。

`etf_references.py` 仅读取校验 JSON；`research_router.py` 新增 GET，按 level、可选精确 sector_name 过滤并返回 dataset_version/source_file_sha256/references/availability；全局请求返回隔离记录，精确行业请求不猜未归类行业。一级明确不可用；文件缺失、损坏与合法空结果区分。旧 C12 不改，驾驶舱断开旧 ETF 请求。

`MarketDrawer.tsx` 增加可选可信名称并与 entity/code 绑定；换码清除旧名。放大使用同一份已获取的行情、现有图表技术和独立生命周期；清理图表实例、顶层 Escape 和焦点恢复，避免重复请求或旧名称漂移。现有行业专用 `SectorKlineModal` 仅借鉴交互，不将股票伪造为行业响应。

## 文件与任务映射

- 前端：`ResearchCockpitPage.tsx`、`SectorResearchCockpit.tsx`、`ResearchStatusBadge.tsx`、`api.ts`、新增 `presentation.ts`、`researchCockpit.test.ts`、`MarketDrawer.tsx`、新增 `MarketDrawer.test.tsx`、`web/src/legacy-rotation.css`。
- 数据和后端：`data/research/etf_sector_references.json`、`src/morning_conference/sector_rotation2/etf_references.py`、`src/morning_conference/sector_rotation2/api/research_router.py`、`tests/morning_conference/test_etf_references.py`、`tests/api/test_etf_references.py`。
- 收口：`docs/reports/C14-M01-research-cockpit-redesign-acceptance.md`、`README.md`、`docs/STATUS.md`，及本规格目录。所有路径均在原料卡白名单内。

## 主要边界与验证

先使用离线 fixture 验证行业分组、中文解释、重复质量、隔离及 Excel 对账，再实现对应模块；单一行业 unverified 可见和冲突隔离必须同时覆盖。ETF API 假文件测试验证缺失、损坏、一级和过滤；DOM/交互测试验证行情身份、复用数据、关闭焦点及请求隔离。用户当前只授权生成规格，不运行以上实施和验证。

实施后运行专项、`.venv/bin/pytest -q`、适用 Ruff、`npm test --prefix web`、`npm run build --prefix web`；本机正式库仅读取既有数据，浏览器观察三标签和完整研究路径并记录截图与真实结果。无业务或正式库写入、网络、真实补数，不改 `.specify/feature.json`，不自动 commit/merge/push。

## 2026-12-09 产品蓝图调整

用户明确授权直接实施 Master–Detail 前端重构：`ResearchCockpitPage.tsx` 单行顶栏/数据说明；`SectorResearchCockpit.tsx` 行业队列和行业右栏双页签、嵌入式复用；`presentation.ts` 纯展示筛选；`researchCockpit.test.ts` 保留并更新与新界面不兼容的旧展示断言，增加数据和交互测试；`legacy-rotation.css` 用隔离作用域实现桌面 34/66、窄屏纵向布局及暗色控件。精简公用质量提示但保留原始证据和接口错误。保留现有 API、清单数据、MarketDrawer 及后端算法；本轮先测试再实现，最后执行全量离线门禁和 12-08 页面截图。

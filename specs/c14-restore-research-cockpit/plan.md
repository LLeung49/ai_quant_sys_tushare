# 实施计划：C14 只读研究驾驶舱

**分支** `feat/c14-research-cockpit` · **规格** [spec.md](spec.md) · **状态** 规划，待任务审阅。

## 概要与技术背景

复用现有 React + TypeScript 工作台、React Query、Zod、Vitest 和 C09 `MarketDrawer`，新增独立入口并修复现有行业详情内研究区。C11/C12/C13 是不同的只读 GET，不改后端，不添加依赖、持久化或其他前端框架。测试默认离线；本机验收只读已有数据，不访问外部来源。无 `.specify/memory/constitution.md`；遵循项目入口、`TechnicalSolution.md` 和已批准 C14 原料卡。

## 前置核验与约束

C11/C12/C13 路由、旧 research-cockpit 三文件、C09 MarketDrawer、`main.tsx` 均已物理存在。原料卡和用户最新指令一致，无未授权例外。`outputs` 质量报告不是本卡写入对象；不联网、不写库、不连旧库。格式/空状态不得把后端缺项误写为可用。历史不宣称 PIT 或持久记录。无新增前端依赖，亦不修改 lockfile。

## 设计与文件分工

1. `research-cockpit/api.ts`：以三种 schema 分别解析实际响应，C11 `opportunities`、C12 `etf_code`、C13 `stock_code`；保留根/行业/行级 availability 与 quality_reasons，兼容 C13 上游缺失早退无 counts，校验失败为该请求 error。不发送 snapshot_mode、stock_repair 或旧持久化接口。
2. `SectorResearchCockpit.tsx`、`ResearchStatusBadge.tsx`：三个查询和显示分离，用含日期、层级、来源、行业和类别的完整 query key 隔离旧请求；各自处理 loading/error/available/partial/not_available。只在 available + 空数组显示可靠空；partial 空保留状态及原因。分数为 null 显示未评分；不静默截断，保留区块和行级原因、run ID 可空。ETF counts 行业与股票 counts 候选不混算；不将本地渲染 key 当持久 ID。
3. `ResearchCockpitPage.tsx`、`web/src/main.tsx`：增加独立入口，默认使用当前层级的中期 `fetchAvailableDates(level,"v1","tushare")` 返回日期中的最新值；日期无值/失败显示原因，禁止空日期候选查询。切换层级复核可用日期，优先保留仍可选日期，否则使用最新，空集合提示不可用。筛选行业时传精确名称；研究记录及自选/决策明确不可用。维持原有中短期、MACD入口。
4. `SectorDetailDrawer.tsx`：保留原本的行业详情研究区，删除旧 mode 参数；同一复用组件接受详情日期、层级和行业筛选。
5. C09 抽屉：通过候选的 `stock_code` / `etf_code`、当前日期、level、source 交接。C11 仅有行业名，调用现有同日同层同源 `fetchSnapshot`，仅当当前响应中同名记录提供唯一非空代码才启用；重复、空码、无匹配和读取失败都显示行业行情不可用，不新增映射、不推断数据库层面的唯一性。抽屉失败不影响三块。
6. 样式只修改 `web/src/legacy-rotation.css` 所需部分。现有包含 `react-dom`、Vitest；优先以纯状态函数、fetch mock、React DOM server 渲染测试等现有能力覆盖，不增 jsdom/testing-library 等依赖。

## 防护与验证策略

- 错误隔离：三个请求各自解析和呈现；fixture 覆盖一个失败仍有两块显示、partial 空/不可用不误判有效空。
- 日期与来源：慢请求旧响应不能覆盖新选择；无日期不发三请求；C09 显示实际末日及复权锚点，不伪造 PIT。
- 身份及数量：缺真实代码禁用；不假定名称可推导代码；C12/C13 统计单位不同，空计数不造 0。
- 只读：fetch mock 记录并拒绝非 GET、旧 endpoint、`snapshot_mode` 和 `stock_repair`；记录区域和禁用按钮不调用持久 API。
- 专项：`npm test --prefix web`、`npm run build --prefix web`、`.venv/bin/pytest -q`；浏览器只读检查 2026-12-01 至 12-03 现有样本。正式库缺 ETF 映射时，真实页面只验证不可用，ETF 正向交接用 fixture，不能宣称真实候选已验收。

## 交付文件

严格对应原料卡：`web/src/main.tsx`、`web/src/features/legacy-sector-rotation/research-cockpit/{api.ts,SectorResearchCockpit.tsx,ResearchStatusBadge.tsx,ResearchCockpitPage.tsx,researchCockpit.test.ts}`、`web/src/features/legacy-sector-rotation/detail/SectorDetailDrawer.tsx`、`web/src/legacy-rotation.css`、`docs/reports/C14-research-cockpit-acceptance.md`、`README.md`、`docs/STATUS.md`，以及已授权 `specs/c14-restore-research-cockpit/`。实际变更以必要为限，禁止扩展到后端或 package 文件。

## 阶段与停止点

先有 fixture/契约测试，再完成三块适配与状态；接着独立入口、详情复用和抽屉；最后离线回归、本机只读浏览器验收与文档。当前只生成文档；tasks 审阅批准前不执行一致性分析或编码，不 commit/merge/push。

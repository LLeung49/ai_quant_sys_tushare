# C14：恢复只读研究驾驶舱

日期：2026-12-05。状态：**原料卡待审阅，未生成规格或实施**。

## 1. 做什么

研究驾驶舱像一张只读的研究桌：选好日期和行业层级，把已有的板块机会、ETF 和趋势个股候选并排呈现；点击有代码的标的可打开已有行情抽屉。它不保存研究结论，也不代替交易决策。

```mermaid
flowchart LR
  M["C07 / C08 成功快照"] --> O["C11 板块机会"]
  O --> E["C12 ETF 候选"]
  O --> S["C13 趋势个股"]
  O --> UI["C14 研究驾驶舱"]
  E --> UI
  S --> UI
  UI --> D["C09 行业 / 股票 / ETF 行情抽屉"]
  UI -.-> X["研究记录与写操作：不可用"]
```

保留独立研究驾驶舱入口，以及中期行业详情内的研究区域。日期与层级改变后，各区域展示该截面真实结果、部分可用原因或不可用原因。

## 2. 为什么这样设计

已物理读取当前仓库相关代码，未连接旧库或请求行情：

| 文件 | 现状与本卡要处理的事实 |
| --- | --- |
| `web/src/main.tsx` | 顶部只有中期、短期、MACD 和行情入口；没有独立研究驾驶舱标签。中期日期用 `fetchAvailableDates(2,"v1","tushare")`。 |
| `web/src/features/legacy-sector-rotation/research-cockpit/api.ts` | 把 `id`、`snapshot_mode` 和多种持久字段设为必填；三类请求都发送 `snapshot_mode`，同时还引用当前未实现的 `today-summary/latest-date/watchlist/decisions`。 |
| `.../research-cockpit/SectorResearchCockpit.tsx` | 同时请求四个策略，含不支持的 `stock_repair`；任一请求失败就覆盖整个面板。强制截取 12/20 条，并显示旧快照执行时点。 |
| `.../detail/SectorDetailDrawer.tsx` | 已嵌入该面板，并按是否最新日传 `live_shadow/backfill`；这与当前接口显式传 mode 即 422 冲突。 |
| `src/morning_conference/sector_rotation2/api/research_router.py` | C11/C12/C13 为 GET 内存组合，显式 `snapshot_mode` 含空值为 422，stock 仅接受 `stock_trend`；没有这些旧持久化记录接口。 |
| `sector_opportunities.py`、`etf_candidates.py`、`stock_trend_candidates.py` | C11 用 `opportunities`、行业名；C12/C13 用 `candidates`、分别为 `etf_code` / `stock_code`。三者均有 availability / quality 信息，但 counts 的统计对象并不统一。 |
| `web/src/features/sector-rotation/MarketDrawer.tsx` | C09 抽屉支持 `sector/stock/etf`、代码、日期、层级、来源；需要真实代码，展示实际末日和复权锚点。 |

旧面板的布局和样式可复用；其数据契约依赖旧快照和写入体系，不能直接沿用。最小改动为：增加独立入口、将三个 GET 分别适配、保留详情嵌入、复用行情抽屉，并如实呈现不可用区块。无新依赖、无新后端写入。

**三个具体陷阱：**

1. **三个响应不是同一种候选：** C11 行业没有证券代码，C12/C13 使用不同代码字段，C12 的 counts 计行业而 C13 计候选。把它们统一套旧 `entity_code/id` 或直接相加会误标标的和统计；使用分类型解析和展示，分别标明统计口径，React key 由日期、层级、行业和真实代码等当前视图字段组成，仅用于渲染，不作为持久 ID。
2. **历史日期不是历史冻结：** 旧 UI 把过去日期传为 `backfill` 并显示执行时间，当前接口只是在当前证据上按日期重算。移除 mode 参数与伪执行时间，历史日期明确标注“按当前本地数据即时计算”，保留 partial 和锚点/观察时点限制，不能称为历史研究记录或 PIT。
3. **不可用不等于空或全局失败：** ETF 缺映射、股票缺同日 C02 质量报告、某次请求失败都可能出现；旧 `some(isError)` 会遮蔽其他成功数据。三块独立处理 loading/error/available/partial/not_available，保留服务端 quality_reasons；仅在成功且可用时显示“无候选”，不把缺映射或失败显示为零。

## 3. 前提与约束

### 3.1 上游架构约束承接

| 约束 | 本卡处理 |
| --- | --- |
| 用户明确要求纯只读首期 | GET 和本地前端状态；自选、决策等按钮禁用或明确不可用，无写请求、无数据库变更。 |
| 保留三个 Web 功能入口和旧工作台 | 增加独立研究驾驶舱入口，保留中短期、MACD、行业详情中的研究区域与 C09 抽屉；沿用既有 React、React Query、Zod 与样式。 |
| C11/C12/C13 已确认契约 | 不传 snapshot_mode、不伪造 id、执行时间或历史记录；不请求 stock_repair。 |
| 质量和身份不猜 | ETF 映射缺失按 C12 显示不可用；C13 质量报告缺失、partial 和观察时间如实展示；不将证券或行业名称猜成代码。 |
| 旧表优先、独立库、不连旧库 | 本卡无存储新增或旧库访问；只消费已有项目只读 API。 |
| 数据来源、复权与时点 | 使用同一选择日期、层级、source_stage；抽屉显示 C09 返回的实际末日、来源和锚点，历史不是回测承诺。 |
| 财务/Repair Alpha 暂不接入 | 界面显式不可用，不新增 API 请求或算法；此前隔离的 pending 不补不修。 |
| 不默认联网/补行情 | 验证使用 mock 或本机已有数据；不调用 TuShare 或 AKShare 补数。 |

用户本轮已明确批准：纯只读、无真实研究记录源时显示不可用、不接财务/Repair；因此旧版写能力和持久历史不是本卡交付。上游字段不能满足 UI 时停止伪造，标明缺口。

## 4. 依赖与消费者

- C11：同日 `GET /api/v1/sector-rotation/research/opportunities`。
- C12：`GET .../etf-candidates`；当前正式库缺映射表，已有核验为不可用，不假设正式 ETF 候选存在。
- C13：`GET .../stock-candidates`；需同日 C02 本地质量报告，实测候选为 partial。
- C09：已有 `MarketDrawer`；股票/ETF 用候选原始代码。行业只在已有同日期、层级、来源快照可唯一找到 `sector_code` 时启用行业抽屉，否则提示代码不可用，不猜测。可复用中期快照 GET，不增加新映射或写表。
- C15：后续整体验收消费此页面；本卡不接每日写任务。

## 5. 用户操作和数据流

示例为**测试 fixture，非正式库事实**：用户选 2026-12-03、二级、TuShare，C11 返回“IT服务Ⅱ / partial / trend_follow”，C12 返回 `not_available`（无映射），C13 返回 `600410.SH / partial / risk_watch / 0.204`。界面保留板块和股票结果，ETF 显示缺映射，不显示虚构的 0 条有效候选。点击股票打开 C09 抽屉，传入 `stock`、`600410.SH` 和同一日期；抽屉如实显示实际行情日期和锚点。

```mermaid
sequenceDiagram
  actor U as 用户
  participant W as 研究驾驶舱
  participant A as C11 / C12 / C13
  participant K as C09 行情抽屉
  U->>W: 选择日期、层级或行业
  W->>A: 三个独立 GET（不带 snapshot_mode）
  A-->>W: 各自候选、可用性、质量原因
  W-->>U: 分块展示成功、partial、不可用或错误
  U->>W: 点击 600410.SH 行情
  W->>K: stock、600410.SH、同日期/层级/来源
  K-->>U: K线及实际日期、复权锚点
```

切换日期、层级、行业时以完整查询键隔离缓存；旧请求返回不得覆盖新截面。板块、ETF、个股独立加载和报错；按返回数据分页或滚动查看，不在无提示的情况下只展示前 12/20 条。记录区固定提示“当前无可用研究记录源”，自选/决策按钮禁用并解释原因。

## 6. 输入和输出契约

### 输入 A：用户操作

| 字段 | 类型 | 必填 | 示例 | 规则 |
| --- | --- | --- | --- | --- |
| `as_of_date` | 日期字符串 | 是 | `2026-12-03` | 默认使用现有中期可用日期接口返回的最近日期；没有日期时提示不可用，不请求空日期。 |
| `level` | 1 或 2 | 是 | `2` | 默认 2；可切换 1。 |
| `sector_name` | 字符串 | 否 | `IT服务Ⅱ` | 精确筛选；空表示全部行业。 |
| 行情选择 | 标的类型及真实代码 | 否 | stock / `600410.SH` | 点击有证据的行；缺代码时不启用对应行情入口。 |

### 输入 B：系统上下文

| 字段 | 类型 | 来源与约束 |
| --- | --- | --- |
| `source_stage` | 字符串 | 首期使用现有页面 `tushare` 来源，不向用户增加无依据的来源选择。 |
| `medium_run_id` / `short_run_id` | 字符串或 null | C11–C13 返回的上游标识，可供溯源，不作为候选 ID。 |
| `availability` / `quality_reasons` | 枚举及字符串数组 | 原样来自各接口；缺字段按该接口实际早退结构安全处理，不能默认为 available。 |

### 输出 A：用户可见内容

| 内容 | 类型 | 行为 |
| --- | --- | --- |
| 板块机会、ETF、趋势股票 | 三个独立列表 | 显示名称/代码、状态、可用性、分数（若有）和原因；缺分显示“未评分”。 |
| 空结果、不可用、错误 | 状态提示 | 按响应 availability 和请求结果区分；可用空数组才显示无候选。 |
| 研究记录及写操作 | 不可用提示 | 不构造历史记录；自选/决策禁用或解释不可用。 |
| 行情 | 已有抽屉 | 标的代码真实、类型正确，日期和层级与页面一致。 |

### 输出 B：溯源与限制

| 字段 | 规则 |
| --- | --- |
| 数据日期、来源及上游 run id | 展示真实响应，null 标未知；不合成运行时间。 |
| 质量原因与行情基准 | 展示原有 quality / C09 meta，日期切换不误用缓存。 |
| 当前数据重算提示 | 历史日期标明当前本地数据即时计算；不宣称历史冻结或 PIT。 |

推荐的前端边界（仅说明形状，不引入新服务）：

```ts
type ResearchSelection = { asOfDate: string; level: 1 | 2; sectorName?: string };
type ResearchSection<T> = { availability: "available" | "partial" | "not_available"; rows: T[]; qualityReasons: string[] };
function loadResearchSections(selection: ResearchSelection): Promise<void>;
```

一行行看它在干嘛：第一行只保存用户选的日期、层级和可选行业；第二行给每个区块保留自己的可用性、真实数据和原因；第三行代表客户端按选择发三个只读请求，网络错误仍由各请求状态单独表达，`void` 不表示把三个结果揉成同一响应。

## 7. 规则与现有字段

| 数据来源 | 响应与身份 | 展示规则 |
| --- | --- | --- |
| C11 | `opportunities[]`：`sector_name`, `candidate_status`, `candidate_score`, `feature_json.playbook`, availability | 行业名和策略原值可显示；不冒充股票代码。 |
| C12 | `candidates[]`：`etf_code`, `etf_name` 可空、行业、availability | 名称缺失显示代码；映射 unavailable 时显示具体原因。ETF counts 是行业数。 |
| C13 | `candidates[]`：`stock_code`, `stock_name`, `rank_in_sector`, 分数、`quality_reasons` | null 分数显示未评分；partial 和不可用候选不提升为可用。C13 counts 是候选数。 |

三个接口均接受 `as_of_date`、`level`、`source_stage`、可选 `sector_name`；stock 的 `strategy_type` 可省略或 `stock_trend`。不要传 `snapshot_mode`，不要依赖旧 `id/config_hash/model_version/research_status` 必填字段；保留服务端返回的其他字段但不补造。

### 7.1 存储三方对照

| 对象 | 旧客户端假定 | 当前项目 | C14 目标 |
| --- | --- | --- | --- |
| 研究候选与记录 | 旧 schema 假定有持久 ID、mode 和执行时点 | C11–C13 仅内存结果，无研究记录源 | 不创建/写入任何表；展示当前结果及记录不可用，不声称物理兼容。 |
| 自选 / 决策 | 客户端仍有旧 GET 路径 | 当前 router 无对应实现 | 不调用旧路径或任何写接口，明确不可用。 |

## 8. 验收标准

1. 独立入口及行业详情都能显示三块数据；切换日期和层级后筛选与请求一致，非最新日没有 `snapshot_mode`。已有中短期和 MACD 页面不退化。
2. fixture 验证三套真实字段、null 分数、无 ID、早退缺 counts、available 空结果、partial、not_available、HTTP/解析错误和慢请求乱序；任一模块失败不遮住其他模块。
3. ETF 缺映射及股票缺质量报告说明原因；C12/C13 不同 counts 不混算。没有伪造 ID、旧执行时间、研究历史及可执行建议。
4. 股票和 ETF 各从候选行打开正确类型、代码及日期的 C09 抽屉；行业代码能唯一解析才可打开，否则明确不可用。行情失败只影响抽屉。
5. 所有交互只发送只读 GET；自选/决策等禁用或明确不可用，Repair/财务不请求。历史记录区明确无可用源。
6. 本机验证用已有日期（例如 2026-12-01 至 12-03），不补数；分别记录真实 C11/C13 partial 与 C12 缺映射，浏览器实测日期切换、独立错误和行情抽屉，人工参与时区分实际观察与用户反馈。

## 9. 不做什么

不建表、写库、写接口、研究快照、执行时点、自选/决策或历史记录；不接财务、Repair Alpha、实时 TuShare/真实 AKShare、不补行情或映射、不修 pending、不新增依赖；不把当前计算冒充历史冻结或严格 PIT。用户未授权时不提交、合并或推送。

## 10. 专属验证（后续实施时执行）

- 在现有 Vitest 中用固定 C11/C12/C13 响应 fixture 和 fetch mock 验证请求参数、类型解析、三态、部分失败、日期变更及正确标的交接；mock 拒绝非 GET 与旧 endpoint。测试输出不得把 mock 当真实数据。
- 运行 `npm test --prefix web`、`npm run build --prefix web`；现有 Python 测试 `.venv/bin/pytest -q` 作为后端回归。无需新增前端测试依赖。
- 若本机服务可用，浏览器只读打开现有 C07/C08/C11–C13 数据，检查真实显示和行业/股票抽屉；正式库缺 ETF 映射时，ETF 候选抽屉路径使用 fixture 验证，不能冒称真实 ETF 候选验证通过。
- 记录数据日期、可用性、页面截图或人工反馈、命令结果及已知警告；若桌面端不可用，明确标记浏览器验收未执行并由用户人工核验。

## 11. 预计交付文件白名单

- `web/src/main.tsx`：独立入口及现有页面切换。
- `web/src/features/legacy-sector-rotation/research-cockpit/api.ts`：三个只读响应及请求适配。
- `web/src/features/legacy-sector-rotation/research-cockpit/SectorResearchCockpit.tsx`：独立与详情复用的三块内容。
- `web/src/features/legacy-sector-rotation/research-cockpit/ResearchStatusBadge.tsx`：真实状态提示。
- `web/src/features/legacy-sector-rotation/research-cockpit/ResearchCockpitPage.tsx`：日期、层级、记录不可用和抽屉编排。
- `web/src/features/legacy-sector-rotation/research-cockpit/researchCockpit.test.ts`：离线契约及交互状态测试。
- `web/src/features/legacy-sector-rotation/detail/SectorDetailDrawer.tsx`：去除旧 mode 传参并保留嵌入。
- `web/src/legacy-rotation.css`：必要的最小样式。
- `docs/reports/C14-research-cockpit-acceptance.md`、`README.md`、`docs/STATUS.md`：真实验收、使用说明和项目状态。
- `specs/c14-restore-research-cockpit/`：仅在本卡审阅批准后按项目流程生成的规格、计划及任务。

本轮仅编写原料卡供审阅；以上是后续实施的限定范围，不代表文件已经修改或测试已经执行。

# C14-M01：把研究驾驶舱改成按行业研究的工作台

日期：2026-12-09。状态：**原料卡待审阅，未生成规格、未编码**。用户认为当前界面无法支撑使用，要求重新梳理全部驾驶舱界面与功能；已明确选择 ETF 使用“本地清单，按需核验更新”。

## 1. 做什么

让用户先选一个行业，读懂它为什么值得关注，再查看这个行业的外部 ETF 参考清单和趋势股票，最后打开有名称、能放大的行情图。用户无需理解英文枚举和后台质量码才能使用页面。

```mermaid
flowchart LR
  M[C07 / C08 快照] --> O[C11 板块机会]
  O --> W[按行业组织的研究驾驶舱]
  S[C13 趋势股票] --> W
  E[人工核验的本地 ETF 参考清单] --> W
  W --> K[C09 具名侧栏与放大行情]
  W -.-> Q[可展开的数据说明与原始证据]
```

保留顶层三个标签、独立驾驶舱和行业详情内的研究入口。驾驶舱默认不再请求收益回归 ETF 候选；它展示外部资料清单，不把资料自动包装成 ready 买入候选。保持只读、不建表、不接持仓或交易。

## 2. 为什么这么改：物理核对与差异

### 2.1 当前实现和问题根因

| 已读取的源码 / 资料 | 现状及本卡的改变 |
| --- | --- |
| `research-cockpit/SectorResearchCockpit.tsx` | 同一行平铺状态、playbook、score、质量和证据原码；先输出所有行业质量说明，再输出扁平股票列表，股票行没有展示所属行业。本卡分层解释并以行业组织。 |
| `research-cockpit/ResearchCockpitPage.tsx`、`api.ts` | 日期、一级/二级、精确行业文本输入；三个独立 GET、完整查询键；下面固定占位研究记录和禁用按钮。保留独立加载和日期隔离，改为可选择的行业列表与就地说明；不可用写能力收进简短边界提示。 |
| `sector_opportunities.py` | `candidate_status` 是中短期组合状态；`playbook` 是状态的确定映射，不是第二个独立信号；score 直接来自 C07 composite_score，`rank_change_5d>0` 是支持证据条件。UI 需要说明而非重复摆两个英文标签。 |
| `stock_trend_candidates.py` | 股票有 sector_name、行业内 rank_in_sector；`local_metadata_and_historical_observation_limited` 可同时出现在行业和候选质量中。本卡不改打分，把公共限制去重、分组呈现。 |
| `features/sector-rotation/MarketDrawer.tsx` | 标题/aria-label 固定为“行情抽屉”，没有名称入参或放大入口。补充标的名称/代码和放大交互，不改行情计算。 |
| `legacy-sector-rotation/kline/SectorKlineModal.tsx` | 现有行业放大弹窗复用已加载数据、有原生 dialog 和关闭恢复焦点；可借鉴交互，但其响应是行业专用结构，不能把股票数据直接伪装成行业。 |
| `etf_candidates.py`、`sector_etf_mapping.py`、`scripts/build_sector_etf_map.py` | C12 继续消费统计映射，映射工具独立于每日脚本。本卡改驾驶舱的消费来源，不立即删除历史接口/SQL/工具或已有正式数据，避免在重设计中兼做破坏性迁移。 |

固定旧版规则来源仍为 `bb0f96d493f6634a08a21750d96bcdd606231926`（见 C11/C13 已留存旧纯函数对照）；这次基线是 main 上已验收实现，**用户已要求重设计，不再以机械恢复旧 UI 为目标**。不新增一轮 AKShare 对照或改算法。

### 2.2 外部 ETF 表的实际盘点

只读文件：`/Users/liangnuxi/Downloads/投研驾驶舱材料/申万二级行业-指数ETF映射速查表.xlsx`；Sheet1 第 2–35 行，8 列，34 行行业资料、65 次代码出现、64 个去重 ETF 代码。SHA256：`7bd065c87a9cc74fbadfc8922d4796e36898755ef664b7be36cc693ed156fed9`。原文件不修改、不提交，不作为网页运行时的 Downloads 路径依赖。

只读对照本地 `data/market_universe/universe_2026-12-07_*.json`，64 个代码都能唯一找到 ETF 身份，但**身份命中不证明行业归属、指数或纯度正确**。具体证据：第 10 行将 561170 称风电ETF、第 28 行称绿电50ETF，本地名为“富国中证绿色电力ETF”；第 10 行 561860 称风电产业ETF，本地名为“大成中证银行ETF”。第 29–32 行还存在合并行业描述，不能按斜杠盲拆为官方申万行业。

表内没有独立的官方引用链接、资料生效日和核验日。“纯度/拟合度 >95%”等是原资料声明，不能转为代码计算的相关系数、置信概率或已核验百分比。

### 2.3 必要改变和三大坑

1. **状态、策略、分数混淆**：把 trend_continue / trend_follow 当成两个支持信号会重复加强判断。保留规则，仅以中文显示“趋势延续”，把对应策略作为一句解释；score 明确命名为“中期综合分”，单独提示排序规则。证据和数据完整性分开。
2. **资料身份误配**：同代码多名称、合并行业与缺日期容易把银行 ETF 映射到风电。记录原始行号、原文、标准身份、核验状态；仅已明确到单一申万二级行业且证据合格的记录进入“已核验关联”，其余放“待核验资料”，禁止自动回退收益回归补全。下载文件更新时间不冒充关联生效日。
3. **切换和放大漂移**：切行业、日期或手动改代码后旧名称/图形可能沿用；Escape 可能同时关闭两个层。标题随身份同步清空/更新，查询键含日期层级行业；放大复用同份行情数据，不新增请求，关闭优先作用于最上层，恢复焦点，不丢列表筛选。

## 3. 前提、约束和审阅边界

### 3.1 上游约束承接

| 来源 / 约束 | 承接方式 |
| --- | --- |
| PROJECT_BRIEF / TechnicalSolution：三个标签和已有子功能 | 保留 MACD、板块轮动、研究驾驶舱；不改两扫描器、每日入口或轮动算法。 |
| 用户本轮重新设计整个驾驶舱 | 允许改变驾驶舱布局和文案，保留入口与真实数据依赖，不将后端存在等同产品可用。 |
| 用户选择本地清单按需核验更新 | 受版本管理的本地 JSON，按需整理/核验；页面不联网搜索、不计算行业收益回归、不自动更新映射。 |
| 首期只读、不伪造记录 | 仅 GET 与前端状态；无数据库 DDL/DML、持仓、自选、决策或历史冻结记录。 |
| 财务 / Repair Alpha 暂不接入 | 边界提示一次说明，不用大块不可用占位挤占研究界面。 |
| 来源、时点与质量真实 | 中文摘要始终可见，细节可展开，原始码不丢；未知保持未知，历史日期不伪造 PIT。 |
| 现有工具链及隔离 | React / Query / Zod / klinecharts，零新前端依赖；不连旧库、不补行情、不改共享指针。 |

本轮仅原料卡。后续 SpecKit 使用 `specs/c14-m01-redesign-research-cockpit` 和 `SPECIFY_FEATURE_NO_PERSIST=1`；任务审阅后才编码。来源核验如果需要网络，先给出限定的基金/指数官方核验清单及请求范围，再获得授权，不在本卡暗中执行。

## 4. 依赖与最小方案选择

推荐方案：**行业为主线 + 中文解释 + ETF 本地资料**。相比继续给现有扁平列表加提示，它解决“股票属于谁、为什么看它”；相比一次建持仓决策系统，它复用已有只读能力，范围可独立验收。

- C11 仍负责板块状态，C13 仍负责趋势股票；现有算法与质量契约不改。
- 新增只读 `GET /api/v1/sector-rotation/research/etf-references`，消费本地 JSON；不复用 C12 ready / blocked 分类伪装外部研究资料。
- C12 原接口、回归映射工具及存量表留作历史可复核能力，标明驾驶舱已停用。用户提到“相关代码可以删除”不是删除全部 C12 和正式库数据的必要前提：本卡删除驾驶舱对旧 ETF 候选的运行时请求，清理后端代码须另列引用扫描结果和保留范围再审阅，不叠加到本卡。
- 行情继续复用 C09 GET 和现有渲染；本地资料无可确认代码时仅展示资料，不猜交易所。

## 5. 页面设计与具象走查

### 5.1 页面布局

```text
研究驾驶舱     日期 [可用日期]   行业 [一级/二级]   行业搜索
简短数据提示：当前本地数据重算 · 部分输入不完整 [查看说明]

板块机会表：行业 | 机会状态 | 中期综合分 | 核心依据 | 数据情况 | 查看
选中行业：IT服务Ⅱ  [行业行情]
机会说明：中期趋势延续；短期尚未出现正向强化 → 按规则归入趋势跟随观察
[展开中短期依据 / 分数定义 / 数据与原始证据]

[趋势个股] [ETF参考清单]   （两个独立状态，切换不重置行业）
趋势个股：行业标题、可评分/受限数；表：行业内名次 | 名称/代码 | 分类 | 综合分 | 核心依据 | 行情
ETF参考清单：行业标题；已核验关联 / 待核验资料；名称/代码 | 跟踪指数 | 关联说明 | 来源与核验日 | 行情

页尾：只读；持仓、自选与人工决策记录尚未接入
```

行业表保留全部结果，可搜索，默认中期综合分降序、缺分末尾、同分按行业名稳定排序；显式标“按中期综合分排序”，不把顺序叫机会胜率。状态可筛选，风险项不静默隐藏。默认选首个可展示行业；切日期/层级时只在新列表仍有同一身份时保留选择，否则重新选择并提示。行业详情嵌入时锁定所属行业，不再展示全市场行业选择表。

趋势个股默认看所选行业；另有明确“全部行业”视图，必须按行业分组，每组重复标题，行业内排名不得混成全市场排名。每组默认分页 20 条，显示总数及上一页/下一页，禁止无提示截断。block/unavailable 行收在“受限标的 N”内，可展开查看原因；partial 中可评分行正常列出且显示部分可用徽标。

### 5.2 解释层次

- 主标签：“趋势延续 / 趋势增强 / 短期冲突 / 修复观察 / 风险收缩”等，完整覆盖 C11 枚举；未知枚举显示“未知状态”并在细节保留原值。
- 策略说明是状态的规则映射，用一句中文解释，不显示为第二个独立推荐徽标；例如 trend_continue → “中期趋势仍在，按趋势跟随方向观察”。
- score 0.208 → “中期综合分 0.208”，说明来自 C07，数值不是收益率或概率；个股另称“个股综合分”，两者不能跨表比较。
- rank_change_5d>0 → “近 5 个交易日排名提升（满足规则条件）”。若接口只返回布尔条件，不杜撰提升名次数值。
- input_coverage_partial → “中短期输入覆盖不完整”；local_metadata_and_historical_observation_limited → “本地资料与历史观察证据有限”。相同公共原因每区块/行业去重成一条说明，单股特有问题贴在该股上。
- 原始质量、reasons/risk、运行 ID、复权锚点和资料来源在展开说明中完整保留；安全影响仍以简短中文徽标常驻。英文未知码显示“其他数据限制”，可展开原文，不冒充无问题。

### 5.3 ETF 资料规则

规范化资料 JSON 保留原表 34 行、65 次关联提及的来源血缘；一行多个代码拆成关联记录，每条保留 sheet/行号/原文。64 个唯一代码的标准名称从可验证的本地资料匹配；冲突显式标记。原表合并行业项没有人工确认前不自动绑定任何行业，归入独立“待核验资料”列表，可按原文搜索。

记录状态为 `unverified / conflict / verified`：代码身份命中只构成身份核验，**不自动使行业关联 verified**。verified 需标准行业身份、具体 ETF/跟踪指数的可追溯资料、核验日及人工确认；原表没有的 URL、指数名称配对、生效日保持 null。原表声明的纯度仅在来源原文中展示，不用于排名或推荐。一级视图说明该清单只针对二级，不自动聚合为一级官方归属。

清单整体已加载但没有所选行业记录时显示“本地资料未收录此行业”；文件缺失/不合法显示“ETF资料不可用”，不显示 0 个合格候选。清单独立于研究日期，显式标“当前维护资料，非所选历史日冻结映射”，展示核验日，不能杜撰历史有效期。

### 5.4 行情与贯穿样本

以下为离线 fixture，非当前市场结论：2026-12-07 二级 IT服务Ⅱ，中期综合分 0.208、trend_continue、input_coverage_partial、rank_change_5d>0；股票 600410.SH 华胜天成、行业内排名 1、risk_watch。页面显示行业名称、中文机会标签、中期综合分及“输入不完整”徽标；股票位于 IT服务Ⅱ 标题下，显示“风险观察”。点击后右栏标题为“华胜天成”，同时显示 600410.SH 和请求日期；名称未知仅显示代码，不把股票归属猜到其他行业。

点“放大行情”后用同一响应打开顶层图窗，标题、窗口、来源和质量保持一致；关闭放大回到侧栏，关闭侧栏回到原行业/页码。手动查询新代码先清空旧名称，只有新身份有证据才显示名称；网络失败只影响行情。

ETF 样本用原表第 10 行 561860：识别为本地“大成中证银行ETF”，标“名称/方向冲突，待核验”，不能进入风电设备的已核验列表，不自动改绑银行行业。2026-12-07 本地名称不能冒充更早日期的历史名称。

```mermaid
sequenceDiagram
  actor U as 用户
  participant W as 驾驶舱
  participant A as C11 / C13 GET
  participant E as 本地 ETF 参考 GET
  participant K as C09 行情
  U->>W: 日期/层级/行业选择
  W->>A: 只读取得板块和股票
  W->>E: 独立取得资料与核验状态
  W-->>U: 行业上下文、中文摘要、独立状态
  U->>W: 点击股票或 ETF
  W->>K: 类型、真实代码、日期
  K-->>W: 行情响应与元数据
  U->>W: 放大图形
  W-->>U: 复用行情响应，不重请求
```

## 6. 输入、输出与契约

### 输入 A：操作者意图

| 字段 | 类型/必填 | 示例、默认与规则 |
| --- | --- | --- |
| as_of_date | 日期/是 | 选择已有快照日，默认最新可用；无日期不请求 C11/C13。 |
| level | 1或2/是 | 默认二级；一级不冒充有二级 ETF 的直接映射。 |
| sector_name | 字符串/否 | 在已返回行业中选择；全部股票视图必须显式切换。 |
| 股票页码/状态筛选 | 数字/枚举/否 | 默认第一页、每页20；页面可见计数与筛选条件。 |
| 行情选择与放大 | 类型+代码/否 | 名称作为有来源的辅助信息，不作为查询主键。 |

### 输入 B：内部上下文

| 字段 | 来源、示例与约束 |
| --- | --- |
| source_stage / 上游 run id | tushare、C11/C13 原响应；无值保持未知。 |
| 行业身份、个股分数/名次、质量 | 原接口，不改计算、不按 UI 文案反向推导规则。 |
| 清单版本 / 文件 SHA / 原表行号 | 本地清单元数据；不要求用户每次填。 |
| 身份匹配证据/verified_at | 只取真实来源；身份核验与关联核验分别记录。 |

### 输出 A：业务内容

| 内容 | 显示及保证 |
| --- | --- |
| 板块表与解释 | 中文状态、独立命名的中期综合分、明确排序；风险及质量可见。 |
| 行业内股票表 | 行业名、行业内名次、名称代码、中文分类、分数和核心依据；明确分页。 |
| ETF 资料 | 来源、跟踪指数、核验状态、说明和已核验/待核验分区；没有旧 ready 等状态。 |
| 行情侧栏/放大 | 具名、正确代码和同日身份；无名保持代码，错误隔离。 |

### 输出 B：证据

| 内容 | 规则 |
| --- | --- |
| availability 与原因 | 中文摘要+原始字段，公共原因去重展示，不能删除原因。 |
| 元数据 | 运行 ID、日期、来源、复权锚点保留；资料核验日与历史日期分开。 |

只读 ETF 接口：`GET /api/v1/sector-rotation/research/etf-references?level=2&sector_name=风电设备`，不接收 snapshot_mode、写参数或虚构 candidate_id。返回 `availability`、`dataset_version`、`source_file_sha256`、`references[]`；每项有 `sector_name: string|null`、`source_sector_label`、`etf_code: string|null`、`etf_name: string|null`、`source_etf_text`、`tracking_index: string|null`、`relationship_note`、`verification_status`、`verified_at: string|null`、`source_url: string|null`、`source_sheet`、`source_row`、`identity_evidence`。未能标准化的行业只在全部待核验区返回，精确行业筛选不得猜测命中。

```ts
type ResearchSelection = { asOfDate: string; level: 1|2; sectorName?: string };
type MarketIdentity = { entity: "sector"|"stock"|"etf"; code: string; name?: string };
function buildSectorResearchView(selection: ResearchSelection, opportunities: ResearchSection, stocks: ResearchSection): SectorResearchView;
```

逐行说明：选择只表达用户意图；行情身份把名称与查询用代码分开；展示函数只组织与翻译已有结果，不在浏览器重算选股或制造后台分数。既有 ResearchSection 在 api.ts，新增视图类型在 presentation.ts。

## 7. 规则和存储边界

### 7.1 旧/现有/目标三方对照

| 对象 | 旧版/此前假设 | 当前 main | 本卡目标 |
| --- | --- | --- | --- |
| 机会/股票 | 历史有持久研究 ID 假设 | C11/C13 内存组合 | 保持同 GET、无 ID，不建表。 |
| ETF 关联 | 旧收益回归 | trade_sector_etf_map 存统计映射，C12 消费 | 驾驶舱改读静态资料 JSON；保留旧表及数据，不迁移/删除。 |
| 外部表格 | 用户 Downloads Excel | 34 行资料、无官方引用/日期列 | 规范化 JSON 带原文血缘，来源冲突保留，运行时不依赖用户绝对路径。 |
| 观察/决策 | 页面占位 | 无真实记录源 | 简短提示，不新增保存能力。 |

API 原样保留 C11/C13 输出；前端按行业、类型构建视图。ETF 新 GET 不读取或写入数据库，不自动访问网页；不得以统计工具结果填补资料缺口。现有非驾驶舱消费者不被强制迁移到外部资料。

## 8. 验收标准

1. 用户能在主屏直接回答“哪个行业、什么状态、依据是什么、哪个分数决定当前顺序”；英文码仅在展开证据中，中文风险/质量摘要常驻。
2. 每支股票均有明确所属行业；行业内名次不跨行业重排，分页和总数明确；未知、不完整、不适合评分与真实空结果分开。
3. ETF 默认只读本地资料，不请求旧 etf-candidates；原表 34 行/65 次提及可对账，名称冲突、合并行业、缺来源日期不静默修正。
4. 561860 的冲突 fixture 不出现在已核验风电列表；同代码多行业可以记录，但身份名称矛盾必须披露。外部未核验“纯度”不显示为可信数值指标。
5. 股票/ETF 行情标题显示点击名称和代码、可放大；放大无额外行情请求，切换代码名称同步，Escape 只关顶层，关闭恢复列表上下文。
6. 三个标签、板块详情嵌入、独立加载、日期缓存隔离和原 C09 其他使用者无回归；既有 C11/C13 算法输出不变。
7. 零写请求、零数据库变更、零补行情；旧映射历史工具未误删。浏览器实看全市场→行业→股票/ETF→放大→返回全程，截图记录中文解释、行业归属、冲突和空状态。

## 9. 不做清单

不接财务、Repair Alpha、持仓、调仓、自选/决策记录、自动交易或定时；不重做 C07/C08/C11/C13 算法、不调参、不修 pending；不新建表、删除正式数据、不新增前端依赖、不默认联网核验或补行情；不在本卡批量删除 C12 旧接口/回归工具/SQL/测试。暂不生成规格、编码、commit/merge/push。

## 10. 专属验收 Harness

后续实施前先写 fixtures：trend_continue→中文主状态与策略解释、中期分0.208、质量/证据分离；两行业同一排名1、重复公共质量、部分可评分和全受限、分页21行、未知码；日期乱序、独立HTTP失败；原表关联计数、561170/561860 冲突、合并行业不猜归属、缺清单/损坏清单、核验日空值、一级不可用；行情名称切换/未知名、放大复用数据/只关顶层、网络失败保留列表。

- `npm test --prefix web`、`npm run build --prefix web`。
- `.venv/bin/pytest -q` 和适用 Ruff；ETF 资料新模块以文件 fixture 离线测试，C11/C13 原测试继续通过。
- 本机正式库只读抽验已有日期，不补数；ETF 资料采用本地清单，不将 fixture 或本地身份匹配叫作官方关联核验。
- 浏览器验收记录页面截图和具体操作，视觉通过必须有实际观察，不能以 HTTP 200、DOM 字符串或编译成功替代。

## 11. 后续交付文件白名单

- `web/src/features/legacy-sector-rotation/research-cockpit/ResearchCockpitPage.tsx`
- `web/src/features/legacy-sector-rotation/research-cockpit/SectorResearchCockpit.tsx`
- `web/src/features/legacy-sector-rotation/research-cockpit/ResearchStatusBadge.tsx`
- `web/src/features/legacy-sector-rotation/research-cockpit/api.ts`
- `web/src/features/legacy-sector-rotation/research-cockpit/presentation.ts`（中文词典、分组和展示模型）
- `web/src/features/legacy-sector-rotation/research-cockpit/researchCockpit.test.ts`
- `web/src/features/sector-rotation/MarketDrawer.tsx`（原组件内复用图表渲染与放大，不创建图表平台）
- `web/src/features/sector-rotation/MarketDrawer.test.tsx`
- `web/src/legacy-rotation.css`
- `data/research/etf_sector_references.json`（规范化资料与核验元数据，不复制原 xlsx）
- `src/morning_conference/sector_rotation2/etf_references.py`（轻量本地清单读取/校验）
- `src/morning_conference/sector_rotation2/api/research_router.py`（新增只读 GET，保留现有接口）
- `tests/morning_conference/test_etf_references.py`、`tests/api/test_etf_references.py`
- `docs/reports/C14-M01-research-cockpit-redesign-acceptance.md`、`README.md`、`docs/STATUS.md`
- `specs/c14-m01-redesign-research-cockpit/`（仅本卡审阅后生成）

本轮仅创建本卡并更新 STATUS；后续允许修改的白名单不等于本轮已经实施。

# ai_quant_sys_tushare 项目初始化与迁移任务书

日期：2026-10-29。工程名称为建议值，用户可更名。

## 1. 用户意图与交接边界

用户希望建立独立的新 Git 仓库，在本机 Mac 上开发一个由 TuShare 数据驱动的量化研究工程。旧仓库 https://github.com/LLeung49/ai_quant_sys 是只读参考。允许选择性复用已有算法、前端组件、API 契约和测试，避免无必要的功能重写。新仓库独立管理依赖、代码与数据；旧仓库和旧数据库不应被修改。

第一阶段只迁移：

- 前端「MACD 标的池」。
- 前端「板块轮动」。需要先盘点该页面实际包含的中期、短期、回放、研究驾驶舱及其接口，逐项列出保留、延期或依赖，不得默默删去用户已见功能。
- `src/pattern_detection/9-形态选股雷达.py`。
- `src/pattern_detection/10-MACD全市场扫描选股.py`。

第二阶段仅准备未来板块轮动 ETF、指数成分龙头股短线策略研究所需的数据与回测基础。当前不设计新交易策略、不调参寻优、不接实盘。

本文件是交接任务书，不是已实现功能声明。初始化回合完成本文件第 8 节的 M0，并为后续阶段保留计划。

## 2. 已有证据与待验证事项

前一轮通过连接的 GitHub 读取了目录与部分关键文件，未运行旧项目、未连接数据库、未调用带凭据的 TuShare 端点。继续开发时须重新固定旧仓库 commit SHA，并按该版本读取相关文件；此前读取到的 tree SHA 不能当 commit SHA。

已读取的关键代码与发现：

| 参考路径 | 已观察到的行为 | 新工程影响 |
| --- | --- | --- |
| `src/data_ingestion/market_provider.py` | `MarketBatch` 带 `rows_by_mode`、provenance、failures、quarantines、gaps；完整批次要求 `none/front/back` 三种投影 | 优先评估并复用该契约 |
| `src/data_ingestion/akshare_market_provider.py` | AKShare 适配、字段标准化、重试、行情校验；provenance 约定量为手、额为元 | TuShare adapter 统一到这些内部语义 |
| `src/data_ingestion/1-行情数据采集.py` | 顶层导入 xtquant，依赖 MiniQMT；旧表 `trade_stock_daily` | 新工程默认路径不能依赖 QMT |
| `src/data_ingestion/run_daily_market_pipeline.py` | 编排行情、申万一/二级、扫描、短/中期、MACD 池和研究候选 | 应拆出明确的 stage1 pipeline，避免继承范围外任务 |
| 同上 | 用 `date.today()`，部分子脚本调用没有显式传目标日 | 验证上海时区和 as-of 日期逐层传递 |
| `src/pattern_detection/9-形态选股雷达.py` | 从 `trade_stock_daily_qfq` 批量加载；TA-Lib MACD 和 K 线形态，默认约 120 根窗口 | 保留算法，校验预热长度和目标日 |
| `src/pattern_detection/10-MACD全市场扫描选股.py` | 前复权价格、金叉、零轴、量比、CSV；输出股票/基金分类 | 首轮保留参数；证券类型映射需基础信息支持 |
| `src/pattern_detection/data_loader.py` | MySQL qfq 数据加载与 Backtrader 回测/绘图混在同一文件 | 运行扫描不应被迫加载回测绘图库 |
| `web/src/features/sector-rotation/api.ts` | Zod 校验 snapshot/history/replay/calendar API；有模型版本和运行状态 | 保存响应语义，源变化需版本化 |
| `web/src/features/sector-rotation/research-cockpit/api.ts` | 存在 ETF/个股研究候选、availability、watchlist 和 decision 接口 | 盘点保留 UI 的真实依赖，不默认引入财务链路 |
| `pyproject.toml` | 仅声明 fastapi/uvicorn，不能代表运行时完整依赖 | 新工程需要完整的依赖与锁文件 |

目录已观察到：`market_row_validation.py`、`market_volume_contract.py`、`price_projection_store.py`、`market_rebuild_store.py`、`market_rebuild_audit.py`、`sector_rotation/sector_index_builder.py`、`industry_meta.py`、`sector_rotation2/`、多类行情/板块/MACD 测试及 SQL 迁移。其存在不代表已确认行为或测试通过，须读取后再决定复用范围。

必须核验的事项：

- 旧数据库的完整 DDL、约束、索引、表版本、行数和数据来源；无连接时先从 SQL/代码整理推导结构，并标注推导。
- 旧板块指数的编制法和申万官方指数差异。自建聚合指数不能直接与 `sw_daily` 拼成一条连续序列。
- 15000 积分的实际接口权限、历史覆盖、速率限制、数据许可；自定义端点与官方账户权限不能等同。
- `sw_daily`、ETF 及复权因子的字段/单位/历史范围。此前未逐页验证，不能沿用推测。
- 前复权历史会随锚点或公司行动改变，需明确投影版本和刷新规则；不能只补最近十天。
- 初始化时可不提供 token/数据库；用离线样例完成工程验证。真实集成验收另行记录。

## 3. 架构方向与默认选择

建议：Python 后端 + MySQL + FastAPI + React/TypeScript/Vite，选择与 Mac 和旧算法兼容的受支持运行时并锁定依赖。包采用清晰的 src 布局，例如 `src/quant_sys/`；避免模块路径靠临时修改 sys.path 才能运行。

数据流：TuShare transport → 股票/基金/指数 adapter → canonical schema → staging/校验 → 价格投影与板块数据 → 指标/扫描/快照 → API → UI。

业务计算只读取统一的数据访问接口，不直接调用 TuShare。扫描任务共享证券池、历史窗口加载器和目标交易日。保留两个中文脚本名作为兼容入口，核心逻辑放在可测试模块中。

采集优先评估按交易日批量获取日线和因子，并使用明确的日期/代码分片和检查点；避免把全市场逐标的、三种模式的串行请求作为唯一方案。初次回补与每日增量分开。

新建数据库 schema，通过投影层兼容旧字段。旧行情可作为对照，不直接覆盖或混入 canonical 数据。原始响应、批次、隔离记录和发布版本需可追踪。同一批次重跑幂等，只有质量检查通过才更新下游可读版本；失败时保持上一份成功数据并显示其日期。

## 4. TuShare 接入与凭据

参考文档：https://tushare.pro/document/2 。自定义服务基址为 `https://t.xiaodefa.top/`；它是用户提供的第三方端点，不能声称由 TuShare 官方运营或具有同等服务保证。

配置使用环境变量：

```dotenv
TUSHARE_TOKEN=
TUSHARE_API_URL=https://t.xiaodefa.top/
TUSHARE_TIMEOUT=30
TUSHARE_MAX_RETRIES=3
DATABASE_URL=
```

聊天中曾出现的 token 按已泄露处理，用户应在签发方撤销并换新。不得从聊天、旧配置或日志复制旧 token。新 token 仅通过本地被忽略的配置或安全凭据机制提供；不得打印环境变量值、完整请求体、带鉴权 URL 或含凭据的数据库 URL。

优先选普通 HTTP POST 或受控 SDK 接入，以便批处理、超时和重试可测。MCP 可选，不是初始化前提。禁用不受控重定向和隐式切换端点，防止凭据发往其他主机。错误信息、测试样例和原始响应归档均须脱敏。

官方文档说明 `pro_bar` 包含 SDK 计算，不能假定存在可直接 POST 的 `api_name=pro_bar`。若使用 SDK 必须显式传配置后的 api；若采用 raw+adj_factor 自建投影，固定公式、锚点与版本并用样例校验。

## 5. 数据与 schema 映射要求

下表为候选接口清单，接入前逐页核验官方文档，并对新凭据做小样本能力探测；本交接不宣称全部已授权。

| 数据 | 候选接口 | 目标 |
| --- | --- | --- |
| 交易日历 | `trade_cal` | 日历与目标交易日 |
| 股票信息 | `stock_basic`，按需补名称/ST 历史 | 证券主数据及上市区间 |
| 场内基金 | `fund_basic`，核验 ETF 专用基础数据能力 | 明确 ETF/LOF/其他类型 |
| 股票价格、指标、因子 | `daily`、`daily_basic`、`adj_factor` | raw/qfq/hfq 与换手率 |
| 场内基金价格、因子 | `fund_daily`、`fund_adj` | ETF raw/qfq/hfq |
| 申万分类/成员/日行情 | `index_classify`、`index_member_all`、`sw_daily` | 分级行业、成员有效区间、官方指数 |
| 基准与成分 | `index_basic`、`index_daily`、`index_weight` | 第一阶段所需基准与第二阶段数据准备 |
| 停复牌/价格限制 | `suspend_d`、`stk_limit` 等，需核验 | 区分停牌、无行情、接口缺失与涨跌停 |

canonical 对应：`ts_code → stock_code`，`trade_date → DATE`，`open/high/low/close → *_price`，`vol → volume`，`amount → amount`，`pct_chg → pct_change`。代码保留交易所后缀，日期统一上海交易日语义，持久化采集时间带时区。

旧 AKShare provider 的内部量额语义为手/元。TuShare 股票日线应按接口文档转换，常见 amount 千元转元；申万指数和基金必须分别验证单位，不能复制股票转换系数。缺失 turnover_rate 保持 NULL，不能写 0。保留原字段精度，兼容旧整数 volume 列前确认是否会截断有效数据。

已有 `trade_stock_daily_raw/qfq/bfq` 命名需核验 DDL 和读写代码，尤其 `bfq` 在本项目是否代表后复权，不能只按缩写猜测。行业数据使用独立的稳定代码和分类版本；名称用于展示。新旧行业指数使用不同 series/version 标识，数据变化需重算历史快照。

增加或以侧表维护：provider、interface、batch_id、fetched_at、available_at、adjustment_anchor、projection_version、volume_unit、amount_unit、quality_status。成员关系记录有效起止时间与信息可得时间，不能把本日成员覆盖到全部历史。

## 6. 验收原则与测试要求

离线测试和真实集成测试分组。默认测试不得访问生产数据库或需要 token；网络失败不能被报告为测试通过。每个里程碑记录真实运行命令、结果和未覆盖项。

- 结构：主键无重复，schema 漂移阻断发布；raw/qfq/hfq 日期集合按契约一致，因子完整。
- 数值：有限 OHLC、high/low 包络、非负量额、单位转换和精度。对旧项目允许的负前复权价格约束做专门核验，不直接套用 raw 的正价要求。
- 完整性：预期标的 = 当时上市且属于选定范围的证券，剔除有证据的停牌/退出等；接口空响应不能当停牌。每个预期结果有获取、可解释排除或缺失状态。
- 覆盖率：上一轮 99%/98% 只是建议阈值，尚未经用户数据校准。正式发布应无未解释的必需数据缺口，且明确展示 numerator/denominator、缺失清单和跳过原因；不得把部分扫描当全市场结果。
- 分页：模拟超过单页上限、刚好满页、重复页、空页、429/限流业务码、超时、断点恢复，验证无静默截断。
- 日期：周末/节假日/盘后未到齐、Mac 时区不同、部分证券滞后、指定历史日。每个子任务使用同一目标日。
- 复权：除息/送转/ETF 分红；因子变动触发需要的历史投影及下游重算；不将 qfq 直接当成交价格。
- 算法：固定输入下旧新 MACD、量比、形态及排序应一致或在明确浮点容差内；不同源输入下比较差异报告，不要求命中股票完全相同。
- 版本：自建板块和申万指数的排名/生命周期差异属源语义变化，升级版本重建，不能要求无条件相等。
- API/UI：沿用保留功能的响应契约，展示数据日期、失败/无数据/过期状态；实际数据不存在时不得伪装成成功。
- 恢复：半批失败无部分发布；重复运行不新增重复数据；能回退上一发布版本。
- Mac：从干净环境安装、运行 CLI/API/前端构建，核验 TA-Lib；没有 xtquant 或 AkShare 也能运行第一阶段默认链路。

## 7. 后续里程碑顺序

| 里程碑 | 可交付结果 | 退出门槛 |
| --- | --- | --- |
| M0 初始化 | 持久化需求、依赖清单、代码骨架、离线 fixture、健康检查、CLI、测试/CI、README | 无 token/数据库即可安装并跑通基础验证 |
| M1 数据契约 | transport、股票/基金适配、量额归一化、因子投影、小样本能力报告 | 离线边界测试通过；有新凭据时记录真实接口证据 |
| M2 存储与回补 | MySQL migrations、staging、检查点、批次发布、日历/主数据 | 幂等/失败恢复验证；样本三轨完整性通过 |
| M3 扫描与 MACD 池 | 复用原算法与测试，两个 CLI 兼容入口、MACD 池数据和 API | 固定样例回归通过、扫描覆盖可审计 |
| M4 板块轮动 | 申万分类/历史成员/指数，保留页面的快照、回放、指标与 API | 完整依赖核验，源版本变化可解释 |
| M5 第一阶段验收 | 两个前端模块、每日入口、运维说明和端到端证据 | 约定交易日观察期完整；旧源退出与回退可执行 |

可优先复用现有 React 页面，避免先做视觉重设计。完整功能迁移前必须有旧功能/API 清单与对照测试。旧库无法访问时先推进 fixture 和契约，不以此阻断 M0，也不宣称真实数据已验收。

## 8. 当前应执行的 M0：初始化任务

1. 确认当前工作目录为新的目标目录，检查是否已有文件或 Git；空目录才执行 `git init -b main`。避免在上层目录嵌套误建或覆盖已有仓库。
2. 将本任务书存为 `docs/PROJECT_BRIEF.md`；创建简洁 `AGENTS.md`，指向任务书、验证命令与进度文件，写明旧仓库只读、阶段范围和凭据规范。
3. 只读访问旧仓库并固定 commit，读取关键代码/SQL/相关测试，生成 `docs/LEGACY_INVENTORY.md`，每项标注已确认、建议、未验证。许可不明时记录待确认再决定分发方式。
4. 创建 `docs/ARCHITECTURE.md`、`docs/DATA_CONTRACT.md`、`docs/ROADMAP.md`、`docs/STATUS.md`。覆盖架构、表映射、完整性/复权/版本规则、里程碑与下一步。常规文档可合并，避免重复来源。
5. 初始化 Python src 包、依赖管理与锁文件、测试/格式检查，按实际 Mac 架构验证运行时。核心、数据、API、回测依赖按用途管理，M0 不安装 QMT。记录 TA-Lib 可安装性。
6. 实现最小健康检查 `/health`，默认不发起行情请求、不要求数据库连接。实现配置检查 CLI，只输出已配置/缺失状态，退出码可判断，任何输出均不含凭据。
7. 实现带明确单位/价格模式的最小 canonical bar 类型，附少量合成行情 fixture 和有意义的 schema/单位/脱敏测试；不得伪装成完整采集器或已迁移策略。
8. 如盘点确定沿用原 React/Vite 工具链，初始化最小前端与锁文件，使构建通过；保留页面的业务迁移在 M3–M5。不要自行增加新产品功能。
9. 创建 `.gitignore`、空凭据 `.env.example`、README、本地启动/检查命令和匹配这些命令的 CI。忽略 `.env`、数据缓存、日志和大体量行情，保留必要的合成测试样例。
10. 在 `docs/STATUS.md` 写清已完成、验证证据、待决项、下个里程碑。输出变更清单、验证结果与限制后结束 M0。缺 token 不妨碍 M0 完成。

M0 默认允许本地初始化、文件修改和测试，不自动创建 GitHub 仓库、push、部署、连接/修改旧库。远程仓库建议 private，由用户之后提供或授权创建。不要自行配置定时自动化。

## 9. 第二阶段的预留基础

预留 ETF 历史价格/因子/分红、指数成分权重、行业和指数归属有效期、信息可得时间。已有 Backtrader 及研究目录可作为后续评估对象，不预先承诺其已满足要求。

回测将区分信号价格与真实交易价格、历史可见数据与事后修订、当前成员与当时成员；交易成本、滑点、停牌、价格限制、证券级交易结算规则应按实际品种处理。记录数据批次、代码版本、配置与运行结果，支持可重复实验。当前不决定买卖条件、持有期和参数。

## 10. 参考链接

- 旧仓库：https://github.com/LLeung49/ai_quant_sys
- TuShare 文档：https://tushare.pro/document/2
- 股票日线：https://tushare.pro/document/2?doc_id=27
- 通用行情 SDK：https://tushare.pro/document/2?doc_id=109
- 交易日历：https://tushare.pro/document/2?doc_id=26
- Codex 持久化项目指引：https://developers.openai.com/cookbook/examples/codex/iterating-development-workflows-with-codex

此交接包由既有对话与只读检查整理；后续实现以固定版本代码、逐页官方接口说明及实际测试证据为准。

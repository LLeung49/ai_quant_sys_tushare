# C02：自动名单、每日增量与缺口补采

> 状态：2026-11-23 已按用户确认的五年窗口、有效行情日、权益及价格修订重刷要求完成实施与六证据验收；**功能与安全交付 PASS，2026-11-19 来源覆盖 PARTIAL**。实际报告、剩余源端缺口及证据见 [C02 验收报告](../reports/C02-market-update-acceptance.md)；前置：[C01 有限交付验收](../reports/C01-market-bars-acceptance.md)、[路线图](README.md)。下文按日期记录的“尚未实施”等为历史阶段说明。

> **2026-11-18 用户补充：** 初始历史窗口由 120 个交易日调整为最近 5 个自然年，股票和场内 ETF 一致；新上市证券按可证明的上市时间或可获得数据处理。五年按目标日往前推五年，包含起止日；2 月 29 日向前推至非闰年时使用 2 月 28 日。TuShare 股票及 ETF 请求窗口上限均为 3650 自然日；ETF `fund_adj` 单次达到 2000 行上限时拒绝拆页并保旧，不能将 3650 日理解为保证可返回十年行情。全市场实际批量历史下载仍须另行明确授权。

> **2026-11-23 用户确认的 ETF 有效行情日口径：** 五年是请求的自然年窗口，不要求每只 ETF 在全市场每个交易日都有有效成交 K 线。`fund_daily` 无行情的日期、或开高低/量额均为零且正数收盘等于昨收的无成交占位日，不生成价格；逐证券审计这些日期。`fund_adj` 必须覆盖每条实际入库的有效行情，额外的因子日期不生成行情，缺因子、非正数因子、目标日无有效行情或无法辨认的零价仍安全待处理。扫描器继续按目标日及预热质量门禁跳过。三轨事务或复权因子单页保护不变。

> **2026-11-23 用户进一步确认的股票有效行情日口径：** 对 25 只股票 165 个源端缺证券交易日逐只归因后，股票五年自然年窗口也只入库 `stk_factor_pro` 实际有效价格日，并将无价日期和独立停牌证明情况记录在逐证券审计。`daily` 两只样本在缺日也无价格而 `adj_factor` 有因子，不能据因子造价。股票成品原价/前后复权三轨必须对实际入库日期完全一致；目标日缺有效行情仍待处理或经独立证据确认停牌，扫描器保持质量门禁。非法价、源响应不完整、满页、旧新版本及三表事务保护不变。该修订仅调整历史交易日与实际有效价格日的覆盖判定，不增加物理表。

> **2026-11-18 用户确认方案 A：** 本次 C02 以最近 5 个自然年及日常采集为目标；超出单响应安全范围的分段读取与跨请求版本一致性保障，移出本次交付并保留后续需求。已有历史不删除、不缩短；单响应超限或饱和时逐证券标记 pending 并保留旧数据，其他证券继续。此调整不等于授权全市场历史下载，也不证明点时回测可用。

> **2026-11-18 用户补充：** 旧项目会根据分红等权益事件，对受影响标的定向重刷前复权。已只读确认旧代码具备事件比较和刷新任务规划；当前 C02 尚未迁移此事件驱动行为，现有三轨守卫会对进入实际更新的证券保守要求完整覆盖已有窗口。需先验证 TuShare 股票/ETF 事件及因子与现有成品复权价格的对应关系，形成可审查的增量/重刷方案；不得因“事件表为空”就假定复权未变，不得绕过现有事务和失败保护，也不预设新增表。

> **2026-11-20 全市场日更性能校准：** 用户要求消除逐只权益/因子检查造成的过慢执行。中转服务实测 `dividend(ex_date=20261118/19)` 分别返回 5/3 行，`adj_factor(trade_date=20261117/19)` 各返回 5,585 个唯一代码、覆盖当次 5,580 只股票观察名单，单次约 1 秒。自动大名单日更可先按除权日和交易日批量获取股票信号，校验字段、日期、代码、重复、数值和页满；每只证券只有旧新因子均存在且事件批次完整时才复用批量判定，异常或缺行回退原逐证券检查。ETF 与显式有限入口保持既有路径。批量信号仅覆盖本次增量区间，定期全历史对账仍负责发现区间外修订；不新增表、不放宽三轨事务或复权重刷。测试先行，实跑验证前不能宣称速度改善。

> **2026-11-20 用户进一步明确：** 目标日及上一已入库交易日可按交易日批量获取行情，随后批量检查权益事件与复权因子；若旧新因子、重叠日价格、同批锚点或数据完整性发现变化/异常，该证券改走逐证券完整刷新或安全待处理。股票 `stk_factor_pro` 单日 5,573 行未满 10,000；ETF `fund_daily` 单日 2,180 行，`fund_adj` 单日 2,000+221 行须分页并检查页间重复、尾页及重读一致性。此前方案 A 对超出单响应历史长窗口分段仍保留；本次仅对每日有限增量采用跨日批量并在报告中明确无法证明供应商原子快照的剩余风险。任何未通过严格核验的批次和代码回退原逐只安全路径，不把因子/事件相同当作原始价格从未修订。

> **2026-11-20 实跑修订补充：** C04 在同目标日证实 9 只股票来源前复权价格与已入库版本不一致。显式源价格修订重刷应仅允许 TuShare 正式执行、明确列出的至多 10 只证券，覆盖该证券已有最早日期并走原三轨事务与历史完整性门禁；自动名单和预览不得启用强制重刷。重刷结果逐只记录，历史缺日不能通过强制选项绕过；C04 复扫仍要核对来源价格。

## 1. 这一节做什么

C01 像人工指定几本书的采购员；C02 是每天检查书目与缺页的管理员：自动知道股票和场内 ETF 有哪些，检查已有行情缺哪几天，让 C01 补齐，并说明哪些仍未补成。

```mermaid
flowchart LR
  A[AKShare 基线 / TuShare 目标] --> B[C02 名单 日历 缺口计划]
  B --> H[权益变化判定与重刷计划]
  H --> C[C01 单证券三轨采集与事务]
  C --> D[(新项目三张旧名行情表)]
  D --> B
  D --> E[C03/C04 两个扫描器]
  B --> F[结果和缺口报告]
  B --> G[C15 每日入口]
```

```mermaid
flowchart TD
  subgraph 本卡负责
    A[股票与场内 ETF 名单] --> B[目标交易日和有限窗口]
    B --> C[三表差集及权益变化判断]
    C --> H[日常增量或受影响证券重刷]
    H --> D[失败分类与重跑]
  end
  subgraph 后续能力
    E[扫描选股] --- F[申万及 Web]
    G[统一每日编排与自动调度]
  end
  D -.交付数据.-> E
```

默认准备截至目标日最近 **5 个自然年**，这是用户最新确认的初始窗口，不是声称所有证券均有完整五年行情。目标是无权益变化的证券日常增量、有影响的证券定向重刷已有前复权历史；历史更正同样要处理。用户已确认采用 §7.4 的日常增量与定期历史对账，接受历史修订可能在下次对账前尚未发现。日常支持自动全名单；单次实际全市场历史下载、定时执行仍须单独授权。用户可显式指定更短窗口或有限证券范围；更长历史不自动启动。仅按行情表和日历推导缺口，**不新增补采表、名单快照表或发布表**。

## 2. 为什么这样设计：旧实现、改动与三个坑

### 2.1 旧实现是什么

本轮只读固定旧 commit `bb0f96d493f6634a08a21750d96bcdd606231926` 的以下文件（未连接旧库）：

| 固定旧源码 | 实际行为及局限 |
| --- | --- |
| [`8-原始行情与复权数据采集.py`](https://github.com/LLeung49/ai_quant_sys/blob/bb0f96d493f6634a08a21750d96bcdd606231926/src/data_ingestion/8-原始行情与复权数据采集.py) | `get_code_universe()` 取三表代码并集；`run_collection(provider, stock_codes, start_date, end_date, *, dry_run, workers=1, accepted_suspended_codes=None)` 逐证券三轨检验、写入及失败重试；名单依赖已有表，发现不了新证券。 |
| [`market_gap.py`](https://github.com/LLeung49/ai_quant_sys/blob/bb0f96d493f6634a08a21750d96bcdd606231926/src/data_ingestion/market_gap.py) | 最近 60 个自然日已有代码与目标日三表交集比较，输出缺口报告；不是逐交易日内部缺口检查，历史停牌标志不能证明目标日停牌。 |
| [`run_daily_market_pipeline.py`](https://github.com/LLeung49/ai_quant_sys/blob/bb0f96d493f6634a08a21750d96bcdd606231926/src/data_ingestion/run_daily_market_pipeline.py) | 有目标日、`missing_only`、目标日价格检查与报告，也调用多项研究流程；C02 不整段复制整条总编排。 |
| [`price_corporate_actions.py`](https://github.com/LLeung49/ai_quant_sys/blob/bb0f96d493f6634a08a21750d96bcdd606231926/src/data_ingestion/price_corporate_actions.py) | 比较影响复权的事件字段；新增事件从已有数据起点刷新前复权，历史事件修订或撤回还从除权日刷新后复权；仅完整快照可判断撤回，事件与刷新任务同事务持久化并允许失败重试。 |
| [`akshare_corporate_action_collection.py`](https://github.com/LLeung49/ai_quant_sys/blob/bb0f96d493f6634a08a21750d96bcdd606231926/src/data_ingestion/akshare_corporate_action_collection.py) | 通过 `stock_fhps_em` 获取近期报告期并筛选已到除权日的股票事件；初始化事件快照不产生重刷任务。旧日常入口是否实际调用这一链尚未证实。 |
| [`1-行情数据采集.py`](https://github.com/LLeung49/ai_quant_sys/blob/bb0f96d493f6634a08a21750d96bcdd606231926/src/data_ingestion/1-行情数据采集.py) | 旧 QMT `xtdata` 的“沪深A股/沪深ETF”名单与各代码最新日期；该脚本自己的入口已标记旧 `trade_stock_daily` 不再维护。不可把它当当前活动写表链，也不引入 QMT 依赖。 |

本地已物理复核 `market_gap.py`、C01 采集入口、`price_projection_store.py`、`market_provider.py` 和 `tushare_transport.py`。C01 安全入口当前只允许显式最多 10 只、365 自然日，名单不是自动生成。已交付 C01 的当前状态见验收报告；旧文件中原有函数存在不代表已经可以自动日更。

### 2.2 新方案及必要优化

沿旧逐证券处理、权益变化触发前复权刷新、三轨主键和事务边界，先以 AKShare 小样本建立基线，再使用 TuShare 名单、日历、事件/因子信号和 C01 价格接口。新增证券发现与内部缺口检查服务于日常运行；无需照搬旧事件表和任务表。股票直接取成品复权价格；ETF 仍按已确认接口必要适配。事件只负责判断是否需要刷新，不拿事件自行计算股票价格。

### 2.3 三个坑

1. **当前名单不等于历史名单。** 当前在市清单不能证明过去某天全市场成员；历史目标日只标当前名单回看或显式名单，不声称完整历史全集或点时回测可用。
2. **无行情不等于停牌。** 空返回可能是供应未到、未上市、退市、停牌或错误。只以目标日、该证券的独立全天停牌证据标记股票停牌；ETF 没有已核实同等证据时保持待核实。过往 `suspend_flag` 不能证明现在仍停牌。
3. **补一天可能把新旧复权版本混在一起。** 分红后的前复权会影响此前全部历史，历史事件也可能迟到或被修正；仅看当天事件或最新因子不等于历史不变。当前股票写入守卫强制覆盖已有窗口，ETF 换锚也强制覆盖；按用户确认的日常信号检查与定期对账执行；异常和缺口不得伪报成功。允许调整守卫以支持经验证的日常增量，但事务、并发及较新数据保护不得削弱。

## 3. 前置条件、约束承接与停机

### 3.1 上游架构约束承接表

| 上游要求 | 本卡落实 / 证据 |
| --- | --- |
| `PROJECT_BRIEF.md`、`TechnicalSolution.md` 最新重初始化约束 | 固定旧 commit，只读旧库；先 AKShare 基线再 TuShare；优先旧名旧字段和已有三表。旧文中 qs 候选为历史讨论，不是本卡授权新增表。 |
| `DemandAnalysis.md`、`IndustryResearch.md`、`AiProgrammingGuide.md` | 首期股票/ETF、两个扫描器下游；按原子能力交付，先规格计划任务审查，默认离线。 |
| 已确认直接取数 | 股票行情沿用 `stk_factor_pro` 成品三轨；ETF 沿用 C01 `fund_daily` + `fund_adj` 最小适配；名单/日历选择见 §7.3，不用自行推测交易日。 |
| 安全及授权 | 新库正式、测试、临时基线库隔离；不打印凭据、不触碰旧库；不自动全量下载、推送或定时。 |
| 新证券与质量 | 接口响应完整性、异常映射、空名单与截断需检验；部分失败为 partial，保留原三轨。 |
| 用户确认的历史与复权 | 股票和 ETF 默认五个自然年；按权益变化定向刷新已有前复权，日常增量按用户接受的修订延迟风险配合定期对账。已有五年以上数据不删除。 |

**已批准例外：** 用户选择方案 A，将超出单次安全范围的跨请求分段及其一致性保障移出本次；不等于将五年范围或权益刷新移出 C02。未授权全市场历史下载与自动定时。

开工前用独立有限只读探测核对本地实际服务的名单、交易日历和股票停复牌字段、参数、权限及数量上限，并记录脱敏结果；AKShare 所列接口的名称、参数、列及小样本实际可用性也先核实。历史归档成功不代表本轮权限与服务仍然有效。接口不能满足契约时停在涉及环节，修订卡后再实施；网络失败不是成功。不得未经用户授权运行全市场历史采集。

## 4. 依赖与后续消费者

依赖 C01 的证券三轨读取、验证与写入；复用交易库现有表。C03 形态雷达、C04 MACD 扫描使用 C02 产出的行情和缺口状态，但它们各自负责历史数量和扫描门禁；C15 负责统一每日编排和目标日传递。C02 本身不声称下游已跑通。

## 5. 具象走查与处理顺序

假设目标交易日为 2026-09-18，窗口仅为 9 月 16、17、18 三个交易日，以下数据为**合成样本**，并非实际查询：

| 证券 | raw / qfq / bfq 已有日期 | 新名单及来源 | 结果 |
| --- | --- | --- | --- |
| 600519.SH | 三表 16、18 | 股票 | 识别内部缺 17；从 16 至 18 完整取回并逐证券三轨事务重投影 |
| 510300.SH | raw 16、17、18；另两表 16、17 | ETF | 三轨不一致；覆盖已有全部日期，核对因子与目标锚点后一次提交 |
| 159919.SZ | 三表均无 | 新 ETF、上市日未知、简称为空 | 用代码显示；从指定窗口取可获得行情，不能把首根行情伪称上市日；无目标日则 pending |
| 000001.SZ | 三表 16、17；18 空 | 股票 | 只有独立证据证实 18 全天停牌才能 classified suspended；否则 pending |

日历确认 19、20 为休市时不创造行情。再以**合成例子**说明定向重刷：600519.SH 的 2026-09-18 生效事件使前复权基准变化，则从该证券已有最早日（例如 2021-09-22）到 09-18 重取并原子提交三轨；510300.SH 若日常信号正常且未命中定期对账，只补 09-18；这不证明更早历史绝无修订，历史差异由后续对账发现。信号获取失败或缺失须报告待处理。假设 600519.SH 原价 100、旧前复权 80，事件生效后供应商返回前复权 78，则历史行更新为 78；数值仅用于说明，不代表真实行情或计算公式。

三表完整也需考虑复权快照刷新：股票不能仅靠“目标日有行”认定历史静态成品未变化；ETF 锚点改变需按 C01 覆盖规则刷新。重复相同输入不得增加主键或改变业务价格。

```mermaid
sequenceDiagram
  participant U as 操作者
  participant M as C02 协调器
  participant S as 数据源
  participant DB as 新项目 MySQL 三表
  U->>M: 目标日与有限窗口/范围
  M->>S: 名单 + 交易日历
  S-->>M: 有效证券与交易日
  M->>DB: 读取各证券三轨已有日期
  DB-->>M: 已有日期集合及锚点
  M->>S: 查询权益事件与因子变化信号
  S-->>M: 事件/因子或不完整与失败
  M->>M: 变化则重刷；否则日常增量并按计划对账
  M->>S: 请求增量或必要完整覆盖窗口的三轨
  S-->>M: 行情/停牌证据或失败
  M->>DB: 单证券校验后锁定并原子写三轨
  M-->>U: 成功、停牌、待补和失败报告
```

三段伪代码：① 固定目标日和观察时间，取得名单、日历、三表日期与权益/因子信号；② 若已确认变化或轮到定期对账，按完整已有窗口读取三轨；其他信号正常的证券仅补缺口与新日期。对有变化标的确保前复权覆盖已有历史，失败单证券保旧；③ 汇总数量守恒、刷新原因、未补日期和失败原因。单证券完整覆盖超限或响应饱和则 pending、保旧；跨请求分段一致性作为已批准的后续需求。定期对账分批进行并记录已核对范围，延迟发现历史修订的风险已由用户接受；实现与实际性能尚未验证。

## 6. 分层输入、输出与代码契约

### 6.1 输入单 A：业务意图

| 输入 | 含义与规则 |
| --- | --- |
| `target_date: date` | 操作者明确的目标交易日，整次运行冻结；非交易日输出休市，不伪报已采集。 |
| `start_date: date | None` | 明确采集起点；为空从目标日回溯 5 个自然年；不得晚于目标日。 |
| `security_codes: tuple[str, ...] | None` | 空表示自动股票及场内 ETF；非空为显式有限名单，只检查所选证券。 |
| `dry_run: bool` | 默认 true，预览名单/日期/计划，不写数据库；真实执行显式指定。 |

### 6.1.1 已确认的命令行入口

用户于本轮确认：使用 `python -m data_ingestion.market_update`，参数为 `--provider`、`--target-date`、可选 `--start-date`、可重复 `--stock-code`、可重复 `--etf-code`，以及显式写入开关 `--execute`。不传 `--execute` 默认为只读预览；不传证券代码为自动名单。现有 C01 有限入口及其参数不变。全市场长期历史下载仍需单独授权。

### 6.2 输入单 B：自动衍生上下文

有效交易日、证券类型/名称/上市退市日期及其是否未知、名单观察时间、数据源与限额、既有三表日期和来源/锚点、事件/因子信号、增量安全证据、实际请求窗口、源结果与停牌证据。名称和日期未知必须原样标记；不把观察日冒充历史生效日。

### 6.3 输出单 A：业务结果

目标日、实际窗口、证券范围、三表写入结果和每证券状态 `updated` / `unchanged` / `suspended` / `pending` / `failed`；当名单不可判完整、任一证券 pending 或 failed 时总体为 `partial` 或 `failed`，不因任务跑完而报全市场成功。休市为 `closed`。结果含未补日及安全错误代码。

### 6.4 输出单 B：审计信息

接口、观察时间、目标日、自动名单数量、排除 `.OF` 数量、ETF 未知上市日及名称回退数量、证券状态数、重试次数、缺口日期、各证券已有窗口和实际请求窗口、事件日期与刷新原因、选择增量或完整重取的依据、是否存在历史名单与复权基准限制；报告不能包含令牌、连接串或上游原始异常体。按旧习惯输出本地可读 JSON，日志是运行报告，不能冒充可用于证明上游版本一致的持久检查点。

### 6.5 强类型契约与逐行解释

```python
@dataclass(frozen=True)
class MarketUpdateRequest:
    target_date: date
    start_date: date | None = None
    security_codes: tuple[str, ...] | None = None
    dry_run: bool = True

@dataclass(frozen=True)
class SecurityUpdateResult:
    security_code: str
    status: Literal['updated', 'unchanged', 'suspended', 'pending', 'failed']
    missing_dates: tuple[date, ...]
    reason: str | None

@dataclass(frozen=True)
class MarketUpdateResult:
    target_date: date
    start_date: date
    status: Literal['complete', 'partial', 'failed', 'closed']
    securities: tuple[SecurityUpdateResult, ...]
    report_path: str | None

def update_market_history(request: MarketUpdateRequest) -> MarketUpdateResult: ...
```

逐行看：请求里的 `target_date` 固定本次终点；`start_date` 允许覆盖默认 5 个自然年；`security_codes` 区分自动名单与显式样本；`dry_run` 防止预览意外写入。逐证券结果给出真实状态、未补日期和脱敏原因；总体结果携带计算出的起点、整体状态与报告路径。`update_market_history` 是业务边界，具体 provider/连接由运行配置组装，不让操作者填写系统自动衍生字段。结构是下游规格契约，非声称代码已存在。

## 7. 持久化、字段、接口与计算规则

### 7.1 旧项目、当前新项目和目标物理结构

| 对比 | 物理表与处理 |
| --- | --- |
| 固定旧源码 | `trade_stock_daily_raw`、`trade_stock_daily_qfq`、`trade_stock_daily_bfq` 及旧查询；旧 QMT `trade_stock_daily` 已标弃用，不作为本卡目标。旧库未连接，其实际结构/数据不作断言。 |
| 当前新项目 | C01 在三个用途分离的库验证了三张旧名表；结构以当前 SQL 文件为准，真实结构见 C01 报告。正式库存在 C01 有限样本，不能丢弃。 |
| C02 目标 | 完全复用三张表及列、主键和索引，无新增/更名/删除列，无补采表、名单表、日历表。证券名和上市时间为本次运行内存数据，报告只记录必要脱敏摘要；长期证券主数据如后续消费确实需要，另卡论证。 |

旧项目还使用 `trade_corporate_action` 和 `trade_price_refresh_task` 保存事件和重刷任务；当前项目三张行情表**不具有**这两张表的事件历史和任务持久化能力，本卡不声称物理兼容，也不预设复制它们。重新运行须重新识别未完成的覆盖和变化；能否仅用现有三表可靠发现历史修订，必须按 §7.4 验证，做不到就执行完整覆盖或明确 pending，不能借报告声称成功。

三表均按 `(stock_code, trade_date)` 唯一；日期索引服务于目标日查询。字段、类型、NULL、索引完整设计如下，和 [已交付数据字典](../DATA_DICTIONARY.md) 及 [SQL](../../sql/001_market_daily_tables.mysql.sql) 一致；这些 DDL 描述已有结构，不在已有库重复建表：

```sql
-- Select the database explicitly before applying; no USE or CREATE DATABASE here.
-- Business: ai_quant_sys_tushare; tests: ai_quant_sys_tushare_test.
-- Temporary AKShare comparison: ai_quant_sys_tushare_akshare_baseline.
-- Preserve existing tables/data; inspect conflicts before applying, no DROP/ALTER.

CREATE TABLE trade_stock_daily_raw (
  stock_code VARCHAR(16) NOT NULL,
  trade_date DATE NOT NULL,
  open_price DECIMAL(20,6) NOT NULL,
  high_price DECIMAL(20,6) NOT NULL,
  low_price DECIMAL(20,6) NOT NULL,
  close_price DECIMAL(20,6) NOT NULL,
  volume DECIMAL(24,6) NOT NULL,
  amount DECIMAL(24,4) NOT NULL,
  pre_close DECIMAL(20,6) NULL,
  suspend_flag TINYINT NULL,
  data_source VARCHAR(32) NOT NULL,
  ingested_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  rebuild_batch_id VARCHAR(64) NOT NULL,
  rebuild_source VARCHAR(32) NOT NULL,
  rebuild_fetched_at DATETIME(6) NULL,
  rebuild_fingerprint CHAR(64) NOT NULL,
  rebuild_validation_status VARCHAR(16) NOT NULL,
  PRIMARY KEY (stock_code,trade_date),
  KEY idx_raw_trade_date (trade_date)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;


CREATE TABLE trade_stock_daily_qfq (
  stock_code VARCHAR(16) NOT NULL,
  trade_date DATE NOT NULL,
  open_price DECIMAL(20,6) NOT NULL,
  high_price DECIMAL(20,6) NOT NULL,
  low_price DECIMAL(20,6) NOT NULL,
  close_price DECIMAL(20,6) NOT NULL,
  volume DECIMAL(24,6) NOT NULL,
  amount DECIMAL(24,4) NOT NULL,
  turnover_rate DECIMAL(12,4) NULL,
  adjustment_asof DATE NULL,
  refreshed_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  rebuild_batch_id VARCHAR(64) NOT NULL,
  rebuild_source VARCHAR(32) NOT NULL,
  rebuild_fetched_at DATETIME(6) NULL,
  rebuild_fingerprint CHAR(64) NOT NULL,
  rebuild_validation_status VARCHAR(16) NOT NULL,
  PRIMARY KEY (stock_code,trade_date),
  KEY idx_qfq_trade_date (trade_date)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;


CREATE TABLE trade_stock_daily_bfq (
  stock_code VARCHAR(16) NOT NULL,
  trade_date DATE NOT NULL,
  open_price DECIMAL(20,6) NOT NULL,
  high_price DECIMAL(20,6) NOT NULL,
  low_price DECIMAL(20,6) NOT NULL,
  close_price DECIMAL(20,6) NOT NULL,
  volume DECIMAL(24,6) NOT NULL,
  amount DECIMAL(24,4) NOT NULL,
  turnover_rate DECIMAL(12,4) NULL,
  adjustment_asof DATE NULL,
  refreshed_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  rebuild_batch_id VARCHAR(64) NOT NULL,
  rebuild_source VARCHAR(32) NOT NULL,
  rebuild_fetched_at DATETIME(6) NULL,
  rebuild_fingerprint CHAR(64) NOT NULL,
  rebuild_validation_status VARCHAR(16) NOT NULL,
  PRIMARY KEY (stock_code,trade_date),
  KEY idx_bfq_trade_date (trade_date)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

```

字段含义：`stock_code` 交易所代码、`trade_date` 交易日；四个 `*_price` 为对应轨的 OHLC；`volume` 为手、`amount` 为元；`pre_close` 是原始昨收、`suspend_flag` 为来源停牌标志且历史值不能证明目标日；`turnover_rate` 为换手率，可未知；`adjustment_asof` 为已知的复权基准，股票静态来源未知允许 NULL；`ingested_at`、`updated_at`、`refreshed_at` 为写入更新时间；`data_source` 记录行情来源，`rebuild_batch_id`、`rebuild_source`、`rebuild_fetched_at`、`rebuild_fingerprint`、`rebuild_validation_status` 记录该次重建的批次、来源、获取时刻、指纹及校验状态。raw 保留原价，qfq 为前复权，旧名 bfq 是后复权。精度与单位沿用 C01；所有轨三表同证券同日一致且验证通过才可提交。

### 7.2 名单、缺口及交易规则

- 自动股票范围沿既定路线图的 SSE/SZSE/BSE A 股；ETF 为上交所/深交所场内 ETF，不把 LOF 或场外基金混成 ETF。`etf_basic` 的 `.OF` 精确排除，不转换后缀；其他非法代码、重复冲突或非空非法日期导致可见失败。ETF 名称空回退代码，上市日空为未知；不由首根行情推算上市日。
- 名单全量请求必须验证不同市场分区、字段、状态和满页/截断。`stock_basic` 6000、`etf_basic` 5000 为官方文档上限，目标服务可能不同；不可把刚好到上限、空响应或冲突数据当完整名单。处理可分页/分区仍无法证明完整时 overall partial/failed。名单观察时间和历史目标日不同则标注当前快照回看，不假装历史全市场。
- 三表逐证券日集合与日历对比，至少识别尾部、内部缺口、跨表缺轨及新证券。上市日期已知时只要求上市/退市有效区间；未知不推定上市，缺日状态保持未知。独立 `suspend_d` 证据限股票、证券及目标日；`S` 日内停牌时间段非空不自动等于全天停牌。ETF 空返回不能以股票停牌接口代替。
- C01 原独立有限入口限制 ≤365 自然日；当前 C02 单证券股票及 ETF 最多 3650 自然日，ETF 因子达到 2000 行时拒绝拆页；饱和或超限报告 `requires_full_reprojection` / pending 并保旧。更长历史的分段读取和源稳定性校验按方案 A 后置。当前 `_guard_tushare_window` 检查已有日期、来源和 ETF 锚点；按用户确认的延迟修订风险调整全覆盖条件，同时以测试保留事务、并发和新旧数据保护，不能无条件绕过守卫。股票源基准未知，不宣称跨请求原子源快照或点时有效。
- 从“最大日期”推增量仅是优化线索，不能替代内部日期集核对。多证券互不回滚，单证券任何一轨失败三轨回滚；完整重跑业务行及值幂等。源窗口大时记录请求量、限制并发和重试，超预算停止并留下 pending，不悄悄缩短已有覆盖。

### 7.3 开发前锁定接口及证据边界

| 目的 | AKShare 基线候选 | TuShare 目标接口与官方依据 | 本轮证据/实施前门禁 |
| --- | --- | --- | --- |
| 股票名单 | `stock_info_a_code_name()` | [`stock_basic`](https://tushare.pro/document/2?doc_id=25)，SSE/SZSE/BSE，`ts_code,name,list_date,delist_date,list_status` | 旧归档有有限成功；实际分区、全量与权限本轮尚未复测。 |
| ETF 名单 | `fund_etf_category_sina(symbol='ETF基金')`，需验证仅为场内 ETF | [`etf_basic`](https://tushare.pro/document/2?doc_id=385)，`ts_code,csname,extname,exchange,list_date,list_status`；官方输出未列 `delist_date`，不得虚构 | 归档实际存在 `.OF` 与缺上市日，用户已确认降级规则；本轮尚未复测完整性和字段。不得用包含 LOF 的 `fund_basic(market='E')` 无条件替代。 |
| 交易日历 | `calendar_trade_date_hist_sina()` | [`trade_cal`](https://tushare.pro/document/2?doc_id=26)，`exchange,cal_date,is_open,pretrade_date` | 归档有限日期成功；本轮尚未复测。日历必须覆盖窗口及目标日；无法覆盖停止。 |
| 股票停复牌 | 旧链现有显式证据，仅作有限基线；不猜测 | [`suspend_d`](https://tushare.pro/document/2?doc_id=214)，`ts_code,trade_date,suspend_timing,suspend_type` | 旧归档部分股票样本成功；本轮权限及全天识别未复测。它不是 ETF 停牌证明。 |
| 三轨行情 | C01 `AKShareMarketProvider` | C01 股票 [`stk_factor_pro`](https://tushare.pro/document/2?doc_id=328)、ETF [`fund_daily`](https://tushare.pro/document/2?doc_id=127) + [`fund_adj`](https://tushare.pro/document/2?doc_id=199) | C01 两只两日真实字段已验证；更长窗口一致性、时效和满页须另测。 |
| 股票权益事件 | 旧 `stock_fhps_em` | [`dividend`](https://tushare.pro/document/2?doc_id=103)，按 `ts_code` / `ex_date` 核查已实施事件，核验状态与除权日 | 上轮 600519.SH 样本返回 106 行，其中 30 行有除权日；分页完整性、迟到和修订发现能力未证明。公告日不等于除权日。 |
| ETF 权益事件 | 旧 ETF 分红规范化逻辑 | [`fund_div`](https://tushare.pro/document/2?doc_id=120)，按场内 `ts_code` 和 `ex_date` 核查 | 上轮 510300.SH 样本 14 行均有除权日；不得把 `.SH` 转为 `.OF` 请求或假设全市场完整。 |
| 变化辅助信号 | 旧事件比较 | 股票 [`adj_factor`](https://tushare.pro/document/2?doc_id=28)，ETF [`fund_adj`](https://tushare.pro/document/2?doc_id=199) | 上轮各取到两日样本，观察到个别事件前后因子变化；股票成品价格与因子仅在两个样本日相对尺度近似一致，不证明所有事件、全历史及股票成品源版本一致。它们是触发线索，不是股票价格计算接口。 |

本轮检查本地 AKShare 签名发现前三个名单候选存在，`tool_trade_date_hist_sina` 不存在，实际可见名称为 `calendar_trade_date_hist_sina`；**现已完成有限只读网络探测，结果见 [C02 接口研究](../reports/C02-interface-research.md)**。目标接口选型不等于权限及数据覆盖已获证明；C02 实施前必须完成有限脱敏探测，不符时先修订卡，不借此写入生产适配代码。

### 7.4 增量、事件定向刷新与一致性门禁

**业务目标：** 普通交易日优先只处理新交易日及缺口；权益生效、历史事件更正或因子变化时，只对受影响证券刷新前复权已有全部日期及新日期。同证券多项事件合并为一次覆盖；为保持当前三轨一致性，允许同时完整读取并原子写入该证券 raw/qfq/bfq。旧项目历史修订时还重刷部分后复权；这里取完整三轨可覆盖这一需要，但不改变各轨口径。

**现状：** `_coverage_window` 会扩至当前三表所有已有日期；写入时 `_guard_tushare_window` 对股票总要求覆盖全部已有日期，ETF 新目标日改变 `adjustment_asof` 时也要求覆盖。自动名单执行遇到不能证实停牌的历史缺口时目前跳过，报告 `history_backfill_requires_explicit_scope`；不等于已自动补齐或已能高效全市场日更。本卡要求在既有授权边界内设计并验证补采和日更，实际全市场五年下载仍需另行授权。

**信号与证明必须分开：** `dividend`/`fund_div` 的有效除权日及因子变化可触发重刷；事件为空、事件尚未到达、若干对照日因子/价格不变，都无法证明其他日期没有被供应商修订。不能把“没有事件”或两个抽样点一致作为安全增量的充分条件，也不能用历史记录缺失推断事件撤回。

现有 `rebuild_fingerprint` 是**单行**业务内容及锚点的指纹，不是供应商整段历史版本；`rebuild_fetched_at` 是本地获取时间；股票 `adjustment_asof` 为 NULL，ETF 为目标日；ETF `factor_hash` 当前只在运行来源信息中，未写入行情表。它们均不能单独证明股票成品或 ETF 完整历史未发生修订。

**用户确认的执行决策（2026-11-18）：**

1. 每个运行日，按证券已有三轨覆盖和交易日历检查新日与缺口，查询股票/ETF 权益事件及可用因子变化。只对信号正常、来源和三轨一致且不存在未处理重刷的证券增量获取；事件/因子接口报错、截断或关键数据不完整时对应证券 pending 并保旧，不把失败当无事件。
2. 对新增生效权益事件、因子变化或对账发现的历史变更，合并同证券的刷新范围，从三表已有最早日到目标日完整读取并一次事务覆盖三轨；失败、中断或超限时保旧并可重试。股票直接采用 `stk_factor_pro` 成品，不自己重算。
3. **定期历史对账：** 初始计划按最近 20 个交易日为一个对账周期，每次正常手动运行安排约 1/20 的已入库证券，对每只证券读取并比较既有完整范围，差异触发完整重刷；新证券或未有可验证成功对账记录的证券进入待核队列。以现有本地运行报告记录证券、范围及成功时间；报告不存在、损坏或中断时不得视为已核对，重新安排。该频率是待有限样本性能与权限验证的初始工程参数，不承诺 20 日必完成，未完成要在报告中可见；不自动设置定时任务或启动未经授权的全市场历史回填。
4. 每次报告区分增量、事件重刷、对账读取及未核对情况；事件正常或抽样一致不是历史未修订的证明。用户接受两次对账之间可能暂时漏发现历史修订；事件迟到、历史撤回和原始价格修订均由回看及对账补偿，但不能保证供应商未公开变化一定被及时发现。
5. 调整 `_guard_tushare_window` 时，只针对用户确认的增量路径放宽已有全覆盖要求；仍须锁内重新核验、禁止旧目标覆盖新数据、三轨同一事务、失败全回滚，并对空表并发、来源变化、跨轨不一致与重试做测试。无法验证这些保护时保持原守卫或 pending。首次上线或报告丢失不得把未核对历史伪装为已完成。
6. 事件来源返回预案和空除权日是正常形态；只将已实施且有效除权日期不晚于目标日的记录作为生效信号，未知状态或已实施却缺日期须安全报告。部分事件响应不能用于断言撤回。现有三表不保存完整事件或任务历史，不预设新增表；不能恢复待办时应重扫或保持 pending。
**限制：** 逐行比较能发现已取回的历史内容差异，但 ETF 行情与因子来自两个请求，或股票响应在读取期间被修订时，现有证据仍不足以证明供应商跨请求原子快照；要按 C01 验证、记录限制，不宣称点时回测可用。若取证表明任何路径无法满足此前已确认的安全保护，就保旧并呈现 pending。

## 8. 验收标准和必须有的测试

1. 离线合成股票 + ETF 新上市、未知上市日/名称、`.OF`、非 ETF、重复冲突、名单空/满页、节假日、内部缺口、跨轨缺口、停牌和未知分别验证；自动发现数据库中从未出现的新证券。
2. 股票静态覆盖、ETF 换锚、已有长于 365 天、单响应饱和拒绝拆页和超限保旧、历史目标日早于已有最新日均测试；拒绝时旧三表完全不变，不删数据；单证券第二/第三轨故障事务回滚，其他证券仍可成功。
3. `updated + unchanged + suspended + pending + failed = 选中数`；空数据不是停牌；目标日未到齐、接口超限及错误不归 success；日志和报告无敏感值。
4. 两个来源分别在新项目隔离的临时对照库与正式库完成有限股票/ETF 真接口与 MySQL 回读，按固定同日同证券记录来源差异、单位与已知限制；先 A 通过后 B。只做显式有限样本，不凭离线测试声称真实服务成功。
5. 相同样本重复运行主键数及业务价格不变；非交易日不写入；无数据库权限、错误配置、网络失败均安全退出。真实服务/数据库证据与离线分开标记 PASS/FAIL/NOT_RUN。
6. 合成股票和 ETF 的生效、重复、迟到、修订、撤回、事件空/接口失败及因子变化：受影响证券覆盖其全部已有前复权，其他信号正常证券可增量；抽样未变但中间日期被修订应在定期对账中发现，日常报告不得声称历史已全量核验。事件失败或重刷中断后重跑可恢复，结果不能误报 complete。
7. 三表不增加表列；不把单行 fingerprint、NULL 锚点或临时 factor_hash 冒充完整版本。验证正常日实际只取增量、到期对账读取完整历史并发现修订、失败对账保留待处理状态；统计实际请求与写入，不把完整读取包装成网络增量。
8. 补采及重刷与并发旧目标日、空表首写和三轨中途故障交错时，不覆盖较新数据、不混版本，单证券事务回滚；不同证券互不回滚，旧 C01 短窗口拒绝保护必须保留或有等效保护及回归证明。

实施时按项目实际依赖执行 `uv sync --frozen`、`.venv/bin/pytest -q`、`.venv/bin/ruff check src tests`、`.venv/bin/ruff format --check src tests`、`git diff --check`，并在报告列真实命令及退出结果；独立开关运行有限真实接口/MySQL 测试。DoD 六证据及行为逐项可审计，未经运行不得写 PASS。

## 9. 不做清单

不开发扫描器、选股算法、Web、申万、自动定时、回测策略；不迁移旧库数据，不访问旧库；不创建新行情平台、补采表或名单表；不自动下载全市场长期历史；不把供应商静态前复权称为历史点时数据；不把 LOF/场外基金冒充 ETF；不绕过或削弱 C01 事务保护以换取增量。

## 10. 专属 Inner Harness

离线构造三轨跨日不一致、丢中间交易日、ETF 仅 `.OF`、名称/上市日缺失、全天/日内停牌、股票重投影冲突、ETF 因子断缺和超限/饱和不得拆页的 fixture。Mock 外部 provider，模拟分页满额、限流、超时、部分行缺失、目标日未更新、来源异常中含伪造凭据；用固定日期避免依赖机器时间。测试断言数据库连接前拒绝不安全目标、日志不泄露、未完成状态可见。显式开启的真实 MySQL 测试仅在固定测试库隔离数据，不清理正式或临时对照库已有数据；有限 A/B 业务样本按 C01 同样的库角色单独留证。

追加事件 fixture：相同事件重复、晚到、缺失、历史值修订；中间历史价格变化但两端相同；重刷后失败重试；并发先写较新目标日。精确断言请求覆盖范围、三轨数据及报告状态，并用计数区分“网络读取全部历史”和“只更新新增行”。

## 11. 交付物白名单

下列为本卡计划的明确物理产物，不表示已存在；原有路径为必要修改，新增路径仅限本卡。下游任务须逐项核对，若确需调整路径先回写本卡：

| 路径 | 作用 |
| --- | --- |
| `src/data_ingestion/market_universe.py` | 股票/ETF 名单、日历与停牌取数及校验 |
| `src/data_ingestion/market_update.py` | 日常窗口、缺口规划、执行和结果 |
| `src/data_ingestion/market_corporate_actions.py` | 股票/ETF 权益与因子信号规范化、完整性检查和定向重刷决策，不负责计算股票复权价格 |
| `src/data_ingestion/market_gap.py` | 复用旧缺口报告并扩展窗口内缺口 |
| `src/data_ingestion/8-原始行情与复权数据采集.py` | 接入业务入口与单证券调用，保留 C01 显式有限入口 |
| `src/data_ingestion/tushare_transport.py` | 明确扩充允许的 TuShare 名单/日历/停牌接口 |
| `src/data_ingestion/tushare_market_provider.py` | 单次安全窗口与饱和拒绝拆页；分段聚合后置 |
| `src/data_ingestion/market_daily_batch.py` | 本次用户确认的有限日常批量来源校验、逐证券缓存适配与异常回退；不承担五年历史分段 |
| `src/data_ingestion/price_projection_store.py` | 仅为完整快照事务及安全竞争测试所需调整，不绕过原守卫 |
| `tests/data_ingestion/test_market_universe.py` | 名单、日历和停牌离线契约 |
| `tests/data_ingestion/test_market_update.py` | 更新、缺口、重试、报告与幂等 |
| `tests/data_ingestion/test_market_corporate_actions.py` | 事件/因子信号、迟到修订、证据门禁和安全回退 |
| `tests/data_ingestion/test_tushare_market_provider.py` | 单次窗口/饱和拒绝/上游异常回归 |
| `tests/data_ingestion/test_market_daily_batch.py` | 批次覆盖、复权锚点、分页/修订、异常逐只回退的离线反例 |
| `tests/test_price_projection_store.py` | 多轨回滚和既有窗口保护回归 |
| `tests/integration/test_c02_sources.py` | 显式开关的 A/B 有限真实接口测试 |
| `tests/integration/test_c02_mysql.py` | 显式开关的隔离 MySQL 事务测试 |
| `docs/reports/C02-interface-research.md` | 开发前脱敏接口研究及实际探测 |
| `docs/reports/C02-market-update-acceptance.md` | A→B 和六项验收证据 |
| `docs/reports/C02-gap-triage-2026-11-17.csv` | 用户授权全市场首轮后的逐证券目标日缺口归因和证据边界；只含代码及安全分类，不含凭据或原始接口正文 |
| `scripts/monitor_c02_daily.py` | 全市场真实日更期间只读事件日志和正式库三轨进度，不把数量或退出码作为验收结论 |
| `docs/DATA_DICTIONARY.md` | 现有三表 C02 读写说明；若结构无变化，不新增表 |
| `README.md` | 预览、有限执行和结果阅读说明 |
| `docs/STATUS.md` | 每轮实际证据、限制和下一步 |
| `specs/002-update-market-history/spec.md` | 规格 |
| `specs/002-update-market-history/plan.md` | 计划 |
| `specs/002-update-market-history/tasks.md` | 任务及确认记录 |
| `specs/002-update-market-history/research.md` | 接口研究和决策 |
| `specs/002-update-market-history/data-model.md` | 三表物理模型和结果模型 |
| `specs/002-update-market-history/contracts/market-update.md` | 业务契约 |
| `specs/002-update-market-history/quickstart.md` | 本地操作与验收步骤 |
| `specs/002-update-market-history/checklists/requirements.md` | 规格质量清单 |

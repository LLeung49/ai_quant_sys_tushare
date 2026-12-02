# C06-M02：按每日上市有效期校正行业成员统计

这张卡像重新核对每天的点名册：股票在那一天既属于该行业、又仍在上市期间，才计入当天分母。今天已经退市，不能抹掉它以前合法的历史；今天没有行情，也不能把仍有效的成员从分母中删掉。

> 模式：`slice`，单轮单卡。状态：原料卡待审阅，实施与验收 NOT_RUN。上游为 C01/C02、C05、C06/C06-M01；下游为 C07。用户已接受逐日上市区间修订方向并要求开始；本卡先冻结范围，不代表已授权越过后续任务审查门禁。
>
> 业务规则待决项：无。现有数据源的日期边界、完整参考名单和本卡新增路径的有限契约核验属于实施前硬检查；不满足即停止，不猜日期、不绕过验证。

## 1. 这一节做什么

**在 C06 成员统计阶段，把行业成员区间与证券上市区间逐日求交。** 同时覆盖正常 TuShare 行业入口及61日窗口入口，并提供只重算现有正式行业行成员统计的 preview/execute 入口。

```mermaid
flowchart LR
  C05["C05 行业目录与原始成员区间，只读"] --> S["C06-M02 每日有效成员与统计"]
  B["TuShare stock_basic 上市与退市日期"] --> S
  Q["C01/C02 既有 qfq，只读"] --> S
  D[("既有 trade_sector_daily 行情")] --> S
  S -->|"只改成员统计，不改行情"| D
  D --> C07["C07 输入复核，后续单独运行"]
  S --> A["逐行业逐日差异与逐证券排除审计"]
```

```mermaid
flowchart TD
  M["某日行业候选成员"] --> I{"证券上市区间证据完整？"}
  I -->|否| STOP["报告异常，整批不发布"]
  I -->|是| E{"行业区间与上市区间均包含当天？"}
  E -->|否| X["记明确排除原因，不改原始成员"]
  E -->|是| K{"当天有有效qfq收盘？"}
  K -->|否| P["仍计分母，保留真实缺行情"]
  K -->|是| V["计入分母与有行情分子"]
  X --> A["逐日审计及统计预览"]
  P --> A
  V --> A
```

正式修复固定为目标日 **2026-11-19**、qfq最近61个交易日 **2026-08-19至2026-11-19**、SW2021一级31与二级134目录。只更新已有 `tushare_sw_daily_v1` 行，最多10,065个目录日键，不为10个无行业行情目录补假行。上轮物理读到9,455行是执行前比较基线，不能硬编码为必然成功数量。

## 2. 为什么这么设计

### 2.1 基准旧代码与现有实现

本轮物理读取以下存量源码/设计，维护修订基于现有C06，不重新复制旧项目或重做已经留证的AKShare迁移基线：

| 文件与真实入口 | 实际行为 | 本卡关系 |
| --- | --- | --- |
| `src/morning_conference/sector_rotation/sector_index_builder.py::aggregate_sector_one_day`（固定旧导入文件） | 分母 `len(member_codes)`，有行情成员数来自有效当日行情；旧等权OHLC和涨跌统计混在同一函数 | 保留固定blob，只用其分母/历史对照，不恢复正式等权行情 |
| `src/morning_conference/sector_rotation/sector_market_data.py::_members_for_industry`、`_window_members` | 按 C05 `in_date<=day` 且空退出/`out_date>day` 筛选，一级取子行业成员去重；未与上市区间求交 | 加共享上市有效性过滤；C05原始成员查询契约保留 |
| 同文件 `compute_member_statistics` | 有效收盘计入分子，缺前收不计平盘；±0.0001涨跌阈值；partial原因保留 | 继续复用统计公式，不改阈值 |
| 同文件 `_prepare_tushare`、`_collect_sector_window_rows` | 普通入口与窗口入口分别组装成员并写库 | 两条正式链都应用同一过滤规则，避免复发 |
| 同文件 `_persist_rows` | upsert会同时覆盖OHLC、量额、来源观察时间，并置部分可空字段NULL | 修复入口不能调用该整行覆盖函数；必须限定UPDATE列 |
| `src/data_ingestion/market_universe.py::_tushare_universe` | 股票自动采集当前 `stock_basic(list_status=L)` 名单 | 解释C02与历史行业分母的口径差，不改C02 |
| `src/data_ingestion/sw_industry_source.py::_fetch_tushare_scope` | 直接读取Y/N成员，校验日期，保留源区间 | 不改写源out_date，不在C05伪造退市退出记录 |
| `src/morning_conference/sector_rotation2/medium_term_rotation.py` | 目标日 `kline_stock_count/stock_count` 用于0.80门槛 | 不改C07算法，以真实重算结果复核输入 |

### 2.2 为什么要修

[只读核对报告](../reports/C06-member-validity-audit-2026-11-19.md)与[66只证据](../reports/C06-member-validity-audit-2026-11-19.csv)表明：11个低覆盖二级行业中的66只缺行情成员，在当前服务 `stock_basic` 均为目标日前退市，但同一服务仍返回 `index_member_all(is_new=Y,out_date=NULL)`。本地C05与源成员区间一致；只按行业区间计算，会把这些证券继续计入目标日分母。

该证据来自用户服务，未声称已逐只获得交易所交叉确认。修订不靠名称后缀，也不把“没有qfq行”当退市证据。原来113个二级达标是已落盘事实，本卡不能预先保证修复后124个都满足全部质量要求。

### 2.3 仅做的必要优化

- 一份批次内冻结的上市区间证据供一级/二级、每个交易日复用，避免逐证券逐日请求。
- 一个纯函数实现区间求交，正常TuShare入口和本次重算共用；AKShare基线行为不变。
- preview复算并落审计，execute复核输入无漂移后只更新成员统计；不新建业务表或发布平台。
- 把成员数、排除数、真实缺行情和零分母分开，避免降低门槛或只删除缺行情证券。

### 2.4 三个具体工程陷阱

1. **用今天的D状态删除整个61日历史。** 当前退市并不代表窗口内一直未上市，尤其002731.SZ服务返回退市日2026-11-13，窗口前段仍可有效。容易因为“66只全部退市”直接写全局黑名单。防范：纯函数按每个 `day` 比较固定上市/退市日期；fixture覆盖退市前一日、退市当日、之后三点，禁止黑名单。
2. **重复使用旧upsert，修分母顺带改行情。** `_persist_rows`会改量额、OHLC并清空若干字段，容易因已有函数可用而复用。防范：重算只允许第7节8个统计列的显式UPDATE；同事务比较其余18列的前后摘要与逐键值，任何变化rollback。
3. **缺证据或缺行情时缩小分母造出100%。** 参考名单空页、退市缺日期、停牌缺行情都可能被误判为不应计入。防范：未知上市区间使批次在写前失败；有效成员即使缺行情仍留分母；零分母ratio为NULL、coverage为partial，绝不用零除或记100%。

## 3. 执行前置条件、约束承接与停机准则

### 3.1 上游架构约束承接表

| 约束及来源 | 本卡落实 | 必须证据 | 批准例外 |
| --- | --- | --- | --- |
| PROJECT_BRIEF：固定旧源码、最小依赖、原子迁移 | C06维护修订复用已完成AKShare基线和现有统计；固定旧builder只读，不再导入代码 | 旧fixture回归、固定blob校验 | 无新迁移能力，无重新全量AKShare采集 |
| TechnicalSolution §2/§3：旧实际表字段优先，避免多表平台 | 不改DDL，只更新既有26列表的8个成员统计字段 | 独立MySQL真实DDL、SQL读写及保留列对比 | 无 |
| TechnicalSolution §2.1：直接接口、契约先核验 | stock_basic直接上市/退市事实，现有transport；上市日期与行业区间在消费侧求交 | 有限服务字段/日期/页满核验，不能从接口名猜可用 | 无 |
| DemandAnalysis §3.3/TechnicalSolution §4：历史成员与可得时间 | 双区间逐日求交；保留原C05行，上市证据观察于目标日之后仍有事后观察限制 | 上市/退市/成员退出边界、source_observed_at与partial原因 | 无，不宣称历史当时可得 |
| TechnicalSolution §5：缺失不填0、失败保旧与幂等 | 真实缺行情留分母；未知区间不发布；单事务UPDATE、NULL规则保持 | 失败注入、零分母、rollback、幂等 | 无 |
| AGENTS：正式/测试库固定、不连接旧库 | 正式只用ai_quant_sys_tushare；自动清理仅ai_quant_sys_tushare_test；不动临时对照库 | SELECT DATABASE及测试库保护 | 无 |
| AGENTS：200次/分钟共享预算、重试计数 | 复用实际0.4秒文件锁与HTTP/业务429退避；本卡最多9个参考查询、最多27次请求尝试 | 请求/重试计数、异常停止、无逐日逐成员网络调用 | 本地锁不扩大为跨机器保证 |
| PROJECT_BRIEF：股票/ETF、三轨、三个标签保留 | 本卡只修申万股票成员消费口径；不改C01/C02证券范围、ETF/三轨、扫描器和页面 | 全量离线回归、受保护文件不变 | 无功能删除/后置 |
| AGENTS：默认离线、真实失败非成功 | fixture无网络/无凭据；真实参考/独立MySQL/正式统计修复分别留证 | 默认测试IO拒绝与显式外部测试结果 | 无 |
| 用户本轮：逐日有效性、有限重算 | 固定窗口与两层目录；不运行C07、不补行情、不改0.80门槛 | preview差异、正式回读及停止记录 | 无 |
| AGENTS：凭据/工作区保护、无远端或调度 | 本地忽略配置；不输出凭据、重置用户改动或建远端/push/部署/定时 | diff/文件白名单、脱敏日志 | 无 |

### 3.2 进入条件与硬停止

- C01 qfq、C05目录/成员、C06现有服务和既有26列表物理存在；实施前重新核对，历史记录不代替当前事实。
- 正式连接物理断言库名；固定61日、31+134目录、SW2021、同一直接行情来源。已有行业窗缺日、重复、来源冲突、键冲突即停止，不调用sw_daily补齐。
- 上市参考证据必须匹配本轮全部相关历史候选证券，不能只过滤已知66只。代码冲突、证券缺失、非法日期、D状态缺退市日、上市日晚于退市日均停止批次，保留原数据。
- `delist_date`在本卡定义为**停止上市生效日**，日期区间左闭右开。实施前核对真实服务样本与可取得的明确来源说明；若字段实际代表最后交易日或无法证明边界，停止进入正式写入，报告冲突，不默默加减一天。空行情本身不是边界证据。
- preview使用冻结证据、当前SQL快照计算；execute必须读取已经生成的成功preview，并在事务内重新锁定既有目标行、核对目录/成员/qfq/上市证据指纹。输入变化则要求重新preview，不能用旧差异写新数据。
- 未解决上市区间不允许通过partial继续发布；有合法区间但缺个股行情可发布明确partial统计，不能声称完整。事后观察、成员本身不全等既有partial原因保留。
- 不调整旧C06/C07全局lint问题。修复普通缺陷按numi-slice-dev预算，契约/存储越界立即停下。

## 4. 依赖与被依赖

- 上游只读：C05 `trade_sw_industry`、`trade_sw_member_history`；C01 `trade_stock_daily_qfq`；C06 `trade_sector_daily`既有行情；TuShare `stock_basic`上市区间。
- 复用接口：`TushareTransport.request`、`SectorWindowBackfillCommand`固定范围推导、`compute_member_statistics`公式、既有分层readiness函数。
- 下游：C07通过原表及原字段消费校正结果。本卡不创建C07表、排名、phase或Lifecycle。
- 拓扑：C01/C02+C05+C06-M01 → C06-M02 → C07正式生成。不会反写上游行情或原成员，也不增加策略、财务或Repair Alpha依赖。

## 5. 功能与交互

### 5.1 贯穿业务实例

操作者请求 `target_date=2026-11-19`，默认preview，系统读取两层目录、61日日历及既有行业行。以饰品 `801133.SI` 为例：原目标日分母18、有行情14；本次证据识别4只退市证券，包括服务退市日2026-11-13的 `002731.SZ`。

在来源日期满足第3节前提下，目标日这4只不计分母，模拟14/14；在11月12日，002731.SZ仍须先判断行业区间，若有效却没有qfq，就留分母并记缺行情，不能套用目标日14/14。该样例是规则演示，不预设正式执行每个历史日的成员数量。

```mermaid
sequenceDiagram
  actor O as 操作者
  participant C as 修订CLI
  participant B as stock_basic adapter
  participant D as 正式库
  participant A as 本地审计
  O->>C: refresh listing evidence，有限参考核验
  C->>D: 只读候选成员代码与固定窗口
  C->>B: 按交易所读取L/D，必要时P
  B-->>C: 上市区间与观察时间、请求计数
  C->>A: 冻结上市证据与hash
  O->>C: preview（默认，零源请求）
  C->>D: 只读现有行情/成员/qfq快照
  C->>C: 每日双区间求交、旧新统计与缺口
  C->>A: preview、排除理由与输入指纹
  O->>C: execute（独立显式动作）
  C->>D: 锁定目标行，核对输入未漂移
  C->>D: 单事务只更新8列并逐键回读
  alt 一切校验通过
    C->>D: commit
    C->>A: written状态、更新与保留摘要
  else 未知区间或漂移或回读不符
    C->>D: rollback
    C->>A: failed，不冒充成功
  end
```

### 5.2 三段数据流与伪代码

1. **参数升格**：固定目标日、两层与61日，读取全部行业候选成员，提取所需证券；加载冻结上市证据，校验每个证券区间；推导前一交易日以计算涨跌。
2. **逐日处理**：先按行业区间筛选、一级并集去重，再按上市区间筛选；有效成员缺收盘仍留分母，缺前收不补平盘；记录每个证券日排除原因，聚合行业日旧新统计。
3. **发布与审计**：preview输出可审阅差异；execute只更新存在且同源的行业行成员统计，锁定比较、单事务回读；产出分层输入结论和保留数据摘要。

```text
context = derive_member_recalculation_context(command, existing_sector_rows, calendar)
listing_evidence = load_frozen_listing_evidence(context.required_stock_codes)
validate_listing_intervals(listing_evidence)  # 未知/冲突必须停止
for industry, day in context.existing_industry_days:
    raw_members = members_from_industry_intervals(industry, day)
    eligible, exclusions = intersect_listing_intervals(raw_members, day, listing_evidence)
    stats = compute_member_statistics(eligible, existing_qfq_for(day), preserved_reasons)
    collect_difference(industry, day, old_stats, stats, exclusions)
if command.execute:
    verify_preview_and_current_input_fingerprints()
    update_only_member_statistics_in_one_transaction()
    verify_all_26_columns_and_source_table_fingerprints()
return audit_and_readiness_without_running_c07()
```

### 5.3 契约地图

| 契约 | 定义/实现文件 | 消费方 |
| --- | --- | --- |
| `StockListingInterval`、`fetch_stock_listing_intervals`、`is_listed_on` | `src/data_ingestion/stock_listing_source.py` | C06两个正式入口和修复服务 |
| `SectorMemberRecalculationCommand`、`recalculate_sector_member_statistics` | `src/morning_conference/sector_rotation/sector_market_data.py` | 修复CLI与Harness |
| `compute_member_statistics` | 既有C06同文件，参数和算法保持 | 经过有效性过滤的成员集 |
| `trade_sector_daily`既有26列 | `sql/003_sector_daily.mysql.sql`，只读契约 | C07既有SQL，接口不改 |

## 6. 接口与契约

### 6.1 双层输入输出数据字典

**输入A：操作者意图**

| 字段 | 类型 | 必填/默认 | 示例及约束 |
| --- | --- | --- | --- |
| `target_date` | date | 默认2026-11-19 | 其他日期拒绝，不扩展重算范围 |
| `execute` | bool | false | true才允许正式UPDATE |
| `refresh_listing_evidence` | bool | false | true仅有限参考查询并保存审计，与execute互斥；普通preview不联网取源 |

CLI固定两层与61日，不要求用户手填证券列表、hash或内部幂等键。`--refresh-listing-evidence`、默认preview、`--execute`是三个互斥操作；其成功失败均有稳定JSON摘要，失败退出非0。

**输入B：系统衍生上下文**

| 字段 | 类型 | 衍生规则与作用 |
| --- | --- | --- |
| `trade_dates` / `previous_trade_date` | tuple[date,...] / date | qfq最近61日及首日前一日，不是自然日减61 |
| `catalog_by_level` | dict[int,tuple[str,...]] | 全部31+134目录，缺行情目录留审计分母 |
| `required_stock_codes` | tuple[str,...] | 行业成员区间与窗口有交集的全部相关证券，不限66只 |
| `listing_intervals` | dict[str,StockListingInterval] | 冻结stock_basic事实，不从名称或行情存在推断 |
| `listing_observed_at` / `listing_fingerprint` | datetime / str | 参考观察时间与内容hash，区别于行业行情观察时间 |
| `input_fingerprint` | str | 目录、成员批次/区间、所用qfq字段、现有行业行、上市证据及规则版本的内容指纹 |
| `existing_industry_days` | tuple[tuple[int,str,date],...] | 只写当前存在同源行，目录缺行情不新增 |

**输出A：业务结果**

| 字段 | 类型 | 保证 |
| --- | --- | --- |
| `mode` / `status` | literal字符串 | evidence_refresh/preview/execute；previewed/written/failed，互不冒充 |
| `changed_industry_days` / `updated_industry_days` | int / int | preview实际更新数为0；execute仅成功commit后记updated |
| `member_statistics` | tuple[行业日统计,...] | 原/新分母、有效收盘数、涨跌平及缺口 |
| `readiness_by_level` | dict[int,审计结论] | 复用C06门槛，明确完整目录与有行情目录两个分母；不静默修改既有readiness算法 |

**输出B：审计元数据**

| 字段 | 类型 | 内容 |
| --- | --- | --- |
| `member_exclusions` | tuple[证券日记录,...] | 行业、日期、证券、理由、源in/out及上市/退市日；计数按证券日，不把66只当66条排除记录 |
| `missing_member_bars` / `unresolved_listings` | tuple[...] | 有效区间缺行情与上市证据未知分开；后者阻止发布 |
| `request_count` / `retry_count` | int / int | 实际尝试计数，不能把9个请求预算写成实跑次数 |
| `protected_columns_before/after` | 摘要与逐键差异 | 非8列成员统计数据保持原值，NULL不变0 |
| `input_fingerprint` / `listing_observed_at` | str / datetime | 批次可复核，不混写行业source_observed_at |

### 6.2 强类型接口

```python
@dataclass(frozen=True)
class StockListingInterval:
    stock_code: str
    list_date: date
    delist_date: date | None
    observed_at: datetime

def fetch_stock_listing_intervals(
    required_stock_codes: tuple[str, ...],
) -> dict[str, StockListingInterval]: ...

def is_listed_on(interval: StockListingInterval, day: date) -> bool: ...

@dataclass(frozen=True)
class SectorMemberRecalculationCommand:
    target_date: date = date(2026, 11, 19)
    execute: bool = False

def recalculate_sector_member_statistics(
    command: SectorMemberRecalculationCommand,
) -> SectorMemberRecalculationResult: ...
```

一行行看它在干嘛：`StockListingInterval`存证券事实，`observed_at`说明何时看到；空 `delist_date`只在已验证的未退市记录允许。`required_stock_codes`由服务推导，不把人工名单变成日常负担。`is_listed_on`只比较两个日期边界，不检查当前L/D状态。`SectorMemberRecalculationCommand`固定业务目标日，execute默认关闭。`recalculate_sector_member_statistics`内部加载冻结证据和preview，不让操作者自行组装数据库行或输入hash；返回值包含第6.1节全部结果及审计字段。

### 6.3 来源接口替换矩阵与有限预算

| 既有判断 | 本卡来源/参数 | 字段与校验 | 使用位置 |
| --- | --- | --- | --- |
| 行业out_date为空就继续计入 | 保留原C05区间，再与stock_basic上市区间求交 | `ts_code,list_date,delist_date,list_status,exchange`；日期YYYYMMDD，输出统一date | C06成员消费侧，不写C05 |
| 当前L名单不足以描述历史证券 | `stock_basic(exchange=SSE/SZSE/BSE,list_status=L/D)`共6个逻辑请求；若仍有未匹配代码，仅对应交易所补P，各至多1次 | 明确字段、返回范围、唯一代码；每页达到6000行即失败，不拼接未验证offset | 每批一次，禁止按行业日调用 |
| 本地行业名/退市后缀猜状态 | 不使用名称判有效性 | 未匹配即 `listing_reference_incomplete`；源状态D但缺日期即 `delist_date_missing` | 阻止写入 |

最大9次逻辑请求，transport每次最多3次尝试，故请求尝试上限27；重试继续共享预算并退避。不能由本次D清单344行推定所有交易所L/P能力已验证；实施前有限核验全部实际使用请求结构，空参考响应只有在结构明确且不导致相关证券缺失时才能接受。未用到P则不为凑覆盖额外调用。

正常C06正式入口每批提取全部所需证券、获取一次相同adapter证据，应用同一过滤器；现有preview仍保持零源调用。修复CLI使用冻结参考文件，preview/execute不触发sw_daily或个股行情请求。AKShare基线不走该新adapter。

## 7. 字段、表与计算规则

### 7.1 持久化三方比较

| 对象 | 固定旧/既有基线 | 当前正式存量 | 本卡目标 |
| --- | --- | --- | --- |
| trade_sector_daily | 旧21列，当前成员统计与旧等权行情混写 | C06既有26列，来源分开、窗口9,455行快照 | 26列与两组键不变，已有行只UPDATE8个统计列 |
| trade_sw_industry/member_history | C05直接源目录与历史区间 | 31+134目录、源区间及观察时间 | 全部只读，不把退市日写成out_date |
| trade_stock_daily_qfq | C01/C02三轨之一，手/元 | 既有有效行情日，不含本批66只历史 | 只读目标窗口及必要前一日，不补零、不自动下载 |
| 上市有效期 | 未在C06消费链中求交 | 逐证券诊断CSV/JSON，不是生产上市表 | 不建新业务表；批次冻结参考JSON/指纹，正式统计仍落旧表 |

**唯一允许变更的8列**：`stock_count,rise_count,fall_count,flat_count,top_stock,top_stock_pct,kline_stock_count,coverage_status`。`top_stock_name`当前可能为NULL，本卡不引入名称修复，保持原值；若既有名称非NULL且重算会改变领涨代码，则在写前报告 `top_stock_name_would_be_stale` 并停止，避免保留错误名称。其他18列全部不变。只通过完整身份键更新存在行，行数不增不减；不能用当前 `_persist_rows` 代替。

涉及的物理DDL完整沿用如下；它们是读取/更新契约，不是执行建表授权。`trade_stock_status`不参与生产有效性判断，因此不列为本卡依赖表。

```sql
CREATE TABLE IF NOT EXISTS trade_sw_industry (
  classification_version VARCHAR(16) NOT NULL,
  industry_code VARCHAR(16) NOT NULL,
  industry_name VARCHAR(128) NOT NULL,
  industry_level TINYINT NOT NULL,
  parent_code VARCHAR(16) NULL,
  is_published BOOLEAN NULL,
  source_observed_at DATETIME NOT NULL,
  PRIMARY KEY (classification_version, industry_code),
  KEY idx_sw_industry_parent (classification_version, industry_level, parent_code)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
CREATE TABLE IF NOT EXISTS trade_sw_member_history (
  classification_version VARCHAR(16) NOT NULL,
  stock_code VARCHAR(16) NOT NULL,
  l1_code VARCHAR(16) NOT NULL,
  l2_code VARCHAR(16) NOT NULL,
  in_date DATE NOT NULL,
  out_date DATE NULL,
  source_observed_at DATETIME NOT NULL,
  PRIMARY KEY (classification_version, stock_code, l2_code, in_date),
  KEY idx_sw_member_industry_date (classification_version, l2_code, in_date, out_date),
  KEY idx_sw_member_stock_date (classification_version, stock_code, in_date, out_date)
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
CREATE TABLE trade_sector_daily (
  sector_name VARCHAR(128) NOT NULL, sector_level TINYINT NOT NULL,
  trade_date DATE NOT NULL, sector_code VARCHAR(16) NOT NULL,
  classification_version VARCHAR(16) NOT NULL, data_source VARCHAR(32) NOT NULL,
  change_pct DECIMAL(18,6) NULL, stock_count INT NULL,
  rise_count INT NULL, fall_count INT NULL, flat_count INT NULL,
  limit_up INT NULL, limit_down INT NULL, top_stock VARCHAR(16) NULL,
  top_stock_name VARCHAR(128) NULL, top_stock_pct DECIMAL(18,6) NULL,
  open_idx DECIMAL(20,6) NOT NULL, high_idx DECIMAL(20,6) NOT NULL,
  low_idx DECIMAL(20,6) NOT NULL, close_idx DECIMAL(20,6) NOT NULL,
  total_volume DECIMAL(24,6) NULL, total_amount DECIMAL(24,4) NULL,
  avg_turnover DECIMAL(18,6) NULL, kline_stock_count INT NULL,
  coverage_status VARCHAR(16) NOT NULL, source_observed_at DATETIME NOT NULL,
  PRIMARY KEY (sector_name,sector_level,trade_date),
  UNIQUE KEY uq_sector_code_day (classification_version,sector_code,trade_date),
  KEY idx_sector_daily_date (sector_level,trade_date)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
```

**逐列字典**（除8个允许列外均只读；单位沿C01/C06已有契约）：

| 表 | 列 | 语义、单位与本卡读写方 |
| --- | --- | --- |
| industry | classification_version / industry_code / industry_name / industry_level / parent_code | SW2021身份、代码/名称、1或2层级、父级；C06只读，键/可空性见DDL |
| industry | is_published / source_observed_at | 发布标识可空、源观察时间必填；保留未发布目录与事后观察限制 |
| member_history | classification_version / stock_code / l1_code / l2_code | 源身份与证券、父子归属；只读，代码含交易所后缀 |
| member_history | in_date / out_date / source_observed_at | 日期区间左闭右开、空退出无上界；观察时间不冒充历史可得时间 |
| qfq | stock_code / trade_date | 证券日主键；只读窗口及前一日 |
| qfq | open_price / high_price / low_price / close_price | 前复权价格，DECIMAL(20,6)，元；本卡只取close参与收盘和涨跌统计，不改变复权基准 |
| qfq | volume / amount / turnover_rate | 手、元、供应方既有换手口径；前两列必填、换手可空；本卡不更新 |
| qfq | adjustment_asof / refreshed_at | 可空基准日、库刷新时间；不补造基准 |
| qfq | rebuild_batch_id / rebuild_source / rebuild_fetched_at / rebuild_fingerprint / rebuild_validation_status | C01质量元数据，只读；无效质量不能当有效个股输入，列明真实缺口/异常 |
| sector_daily | sector_name / sector_level / trade_date / sector_code / classification_version / data_source | 身份与来源；既有值和键全部保留 |
| sector_daily | change_pct | 官方行业涨跌幅，百分数、可空；不是重算成员涨跌均值 |
| sector_daily | stock_count / kline_stock_count | 有效双区间成员数/其中有效当日收盘数，整数；允许更新 |
| sector_daily | rise_count / fall_count / flat_count | 有有效当日与前日收盘的成员涨跌平数，原阈值不变；允许更新 |
| sector_daily | top_stock / top_stock_pct | 最大可计算日收益证券代码/百分数；无有效前收时NULL；允许更新 |
| sector_daily | coverage_status | complete/partial，允许更新；事后观察等既有原因不能被排除退市成员消掉 |
| sector_daily | limit_up / limit_down / top_stock_name | 原可空涨跌停计数/名称，保持原值，不本轮补能力 |
| sector_daily | open_idx / high_idx / low_idx / close_idx | 官方行业指数点数、非空；18列保护范围 |
| sector_daily | total_volume / total_amount / avg_turnover | 官方行业量额手/元、既有平均换手可空；不以有效成员量额重写官方量额 |
| sector_daily | source_observed_at | 原sw_daily观察时间；上市证据观察时间另放审计文件，不能改此列伪装重新取行情 |

本卡不改变三轨物理结构，不新增外键或索引。MySQL真实测试必须用这些DDL验证旧消费SQL仍可读，不能以对象属性存在代替。

### 7.2 冻结计算规则与原因

- `effective_member(stock,industry,day) = industry_interval_contains(day) AND listing_interval_contains(day)`。
- 当前L/D/P状态只用于组织参考查询和一致性校验，不直接作为历史日期过滤条件；有已知未来退市日时，之前日期仍有效。
- 日常停牌与暂停上市不是同一概念；对有已知合法上市区间但无该日行情的成员保留分母。不得仅因P状态剔除整个历史。
- `coverage_ratio = kline_stock_count / stock_count`；分母为0则NULL，不能称100%；所有有效成员缺行情则分子0、partial。
- `rise+fall+flat = valid_previous_close_count <= kline_stock_count <= stock_count`；缺前收不补平盘；合法上市首日可缺前收，保持partial。
- 排除原因至少区分 `not_yet_listed`、`delisted_before_or_on_day`；原始不在行业区间的证券不混成上市排除。未知区间与日期冲突属于错误，不是排除原因。
- 事后观察、801992部分成员、空子行业等原有partial约束均保留；不因为分母变小就写complete。本批修正是事后历史事实统计，不称点时回测数据已验证。
- 行业候选集合无上市证据时整体不发布；有效成员集合为空时保留既有官方行情，成员计数0、领涨NULL、coverage partial，审计明确是过滤后空集合。

## 8. 验收标准和必须测试

以下均为计划，状态 **NOT_RUN**，不继承前会话464/26等通过数。

```bash
.venv/bin/pytest -q tests/data_ingestion/test_stock_listing_source.py \
  tests/morning_conference/test_sector_member_recalculation.py \
  tests/morning_conference/test_sector_market_data.py \
  tests/morning_conference/test_sector_windows.py
C01_RUN_MYSQL=1 .venv/bin/pytest -q tests/integration/test_sector_member_recalculation_mysql.py
.venv/bin/pytest -q
.venv/bin/ruff check src/data_ingestion/stock_listing_source.py \
  src/morning_conference/sector_rotation/sector_market_data.py \
  scripts/recalculate_c06_sector_members.py \
  tests/data_ingestion/test_stock_listing_source.py \
  tests/morning_conference/test_sector_member_recalculation.py \
  tests/morning_conference/test_sector_market_data.py \
  tests/morning_conference/test_sector_windows.py \
  tests/integration/test_sector_member_recalculation_mysql.py
.venv/bin/ruff format --check src/data_ingestion/stock_listing_source.py \
  src/morning_conference/sector_rotation/sector_market_data.py \
  scripts/recalculate_c06_sector_members.py \
  tests/data_ingestion/test_stock_listing_source.py \
  tests/morning_conference/test_sector_member_recalculation.py \
  tests/morning_conference/test_sector_market_data.py \
  tests/morning_conference/test_sector_windows.py \
  tests/integration/test_sector_member_recalculation_mysql.py
git diff --check
```

必须可判定的情境：

1. 固定fixture证券2026-08-20上市、2026-11-13退市、行业区间覆盖窗口：8月19日排除、8月20日包含、11月12日包含、11月13/19日排除；当前D不能改变此前结果。
2. 行业退出日在上市退市之前时按较早边界失效；一级多子行业同证券日并集只计一次，进出边界不双计。
3. 已退市且源成员out_date为空，保留原成员行，修正目标日分母；上市区间有效却无qfq仍留分母。3有效成员仅2有收盘时coverage=2/3，不能变2/2。
4. stock_basic缺证券、D缺退市日、坏日期、重复冲突、字段缺失、满6000行、错误交易所、网络/429最终失败：零业务更新，错误可审阅；两条正式入口都不能绕过该规则。
5. preview零业务写、零源请求；缺冻结证据直接报告，不能暗中联网。参考刷新仅有限stock_basic请求，不取sw_daily或个股行情。
6. 修复仅UPDATE8列，其他18列、目标行数/键集合、范围外行、C05/C01源表逐键不变。至少插入一条非NULL top_stock_name、limit_up、avg_turnover验证不被旧upsert清空。
7. 同输入重跑统计幂等；输入指纹变化、并发改变目标行、回读不符、中途异常均rollback。不用MySQL受影响行数为0误判幂等写失败。
8. 零分母、缺前收、观察晚于目标日、已知成员partial、10个无行情目录均显式保留；0.80门槛与61日来源约束不变。
9. 真实有限执行前逐证券展示原始区间与上市区间，保留逐日排除/缺口；执行后回读两层统计和原行情摘要。不预设“124全部合格”或“历史全部完整”。

## 9. 边界与停止条件

- 不运行C07、不应用C07 DDL、不生成排名/phase/Lifecycle。
- 不修改C05源记录、源out_date或当前成员接口；不维护66只黑名单。
- 不补采任何个股/ETF行情，不修C02名单，不做全历史或窗口外日期重算；新发现退市前缺行情留审计供另行处理。
- 不重新请求已有行业sw_daily，不修改官方行业OHLC/量额、复权、来源时间、行键或DDL。
- 不改变原0.80门槛、统计阈值、C07权重与评分算法，不顺带修readiness分母算法差异。
- 不把当前观察改写成历史当时可得，不消除既有partial约束。
- 不改固定旧builder、依赖锁、扫描器/前端/驾驶舱，不建通用批次平台或新业务表。
- 不连接旧库、不重置用户改动、不提交/push/部署/定时。
- 本轮原料卡交付后停下；确认卡片后才进numi-slice-dev，任务审查软停点仍保留。

## 10. 专属 Inner Harness

- Fixture：`tests/fixtures/c06/listed_membership_intervals.json`，完整包含61日历、两层目录示例、上市/退市区间、成员区间、当日/前日行情与期望逐日结果；不是只放标题/计数。固定边界样本使用明确构造数据，另保存审计中66只代码/日期对照以防全局删除回归；测试物理加载该fixture。
- Mock：stock_basic计数transport、非法/重复/空字段/满页/失败响应；显式拒绝sw_daily与个股行情；服务入口使用假连接注入rollback、漂移和回读失败。
- 正向/负向调用覆盖：普通TuShare入口、窗口execute、新修复preview/execute使用同一上市过滤；AKShare基线测试维持原算法。
- 独立MySQL：固定测试库按现有DDL建必要fixture表；验证8列UPDATE、18列保护、C05原行不变、范围外保留、并发/失败回滚、NULL与幂等，清理只限该测试建立的对象。
- 受保护基线：固定旧builder/已有fixture断言、全部DDL、C01/C02/C05公共接口和C07实现；允许新增覆盖与mock适配，不删断言、加skip或放宽容差。
- 真实阶段：先有限来源边界验证和冻结证据，再preview，再显式execute；证据文件记录每次尝试/重试和指纹。原料卡本身不算已执行授权或成功报告。
- 六证据报告：外层门禁、Harness、物理表/SQL与交付物、前序回归、不变量/约束、剩余真实/人工项逐一列出，功能和数据覆盖分开判定。

## 11. 交付物白名单

| 路径 | 类型与职责 |
| --- | --- |
| `src/data_ingestion/stock_listing_source.py` | 新增直接参考adapter、上市区间模型/校验与纯日期判定 |
| `src/morning_conference/sector_rotation/sector_market_data.py` | 修改两条正式链统一过滤；新增限定范围的成员统计重算与8列UPDATE |
| `scripts/recalculate_c06_sector_members.py` | 新增互斥refresh/default preview/execute CLI及摘要 |
| `tests/fixtures/c06/listed_membership_intervals.json` | 新增被测试实际加载的完整区间/61日/异常样本 |
| `tests/data_ingestion/test_stock_listing_source.py` | 新增来源契约、区间与请求预算测试 |
| `tests/morning_conference/test_sector_member_recalculation.py` | 新增逐日统计、preview、差异、保护列与失败测试 |
| `tests/morning_conference/test_sector_market_data.py` | 原C06正式入口新增有效性回归、必要mock适配，原断言保留 |
| `tests/morning_conference/test_sector_windows.py` | 原窗口入口新增有效性回归、必要mock适配，原断言保留 |
| `tests/integration/test_sector_member_recalculation_mysql.py` | 新增固定独立库真实SQL/事务/保留列测试 |
| `docs/reports/C06-M02-listed-members-acceptance.md` | 新增六证据及正式修复差异/限制报告 |

SpecKit规格、计划、任务、checklist与项目要求的 `docs/STATUS.md` 为流程记录。本轮只创建本卡并更新STATUS，不创建上述实施文件。

运行审计文件限定在忽略的 `outputs/`：`c06_listing_intervals_2026-11-19.json`（上市证据）、`c06_member_recalculation_2026-11-19_preview.json`、`c06_member_recalculation_2026-11-19_execute.json`（逐行业日与逐证券日审计）。这些是运行输出而非新业务依赖库；preview缺证据即失败，刷新证据自动使旧preview失效。正式报告须保留可审阅结果摘要，不能只链接临时脚本或忽略文件后就宣称证据完整。

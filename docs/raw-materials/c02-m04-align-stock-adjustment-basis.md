# C02-M04：统一股票复权基准，复用原始行情库存（最小修订评审卡）

> 2026-11-27，`numi-atomic-requirements / mode=slice`，仅此一张卡。**REVIEW：方案未批准、未实施。**
> 用户已选择统一目标日基准的连续复权序列，并要求先核验、再评审，不直接切源、改库或重刷历史。本卡交付评审材料，不构成后续真实访问或写入授权。
> 三位小数：用户提出个人参考是否足够；本卡建议展示可取三位，内部保持既有六位。**尚未将该讨论改为存储精度、校验公差或页面改动决定。**

## 1. 这一节做什么

**让同一只股票过去和今天的价格使用同一把尺子。已有五年原始行情继续用，换尺子时只修需要修的复权价格。**

```mermaid
flowchart LR
    R[已有 raw 库存] --> P[按目标日因子统一复权]
    D[TuShare daily 新日期原价] --> P
    F[TuShare adj_factor] --> P
    P --> V[逐轨核对与单证券事务]
    V --> Q[原 qfq / bfq 表]
    Q --> S[形态雷达 / MACD / 行业成员统计]
```

本卡评审沪深股票价格适配、存量衔接与消费兼容。ETF保持现有路线，北交所范围政策单独评估。统一基准保证剔除机械除权影响，不保证真实价格不涨跌，也不提供历史当时可得的数据版本。

## 2. 为什么这样设计：源码、事实与取舍

### 2.1 实际读取的当前实现

| 物理路径 | 已确认行为 | 必要修订方向（未实施） |
| --- | --- | --- |
| `src/data_ingestion/tushare_market_provider.py` | 股票直接映射stk_factor_pro三轨；ETF用fund_daily/fund_adj；Decimal精度50、价格HALF_UP至六位 | 复用ETF换算规则；股票原价、因子改为显式输入 |
| `src/data_ingestion/tushare_transport.py` | HTTP、共享文件限频、重试计次；**当前白名单没有daily** | 评审通过后才扩充daily；不另建请求器或引入SDK |
| `src/data_ingestion/market_daily_batch.py` | 批量股票成品内嵌因子；按qfq/raw/因子反推共同锚，固定1e-6门槛 | 用原价、独立因子生成与直接验证每轨，不从舍入价格反推因子 |
| `src/data_ingestion/market_update.py` | 公共近期窗口、增量重叠比较、60秒软维护预算及ceil(N/20)上限 | 复用编排；有界修复，不逐股重下五年原价 |
| `src/data_ingestion/price_projection_store.py` | 三轨单证券事务；多处要求同来源、股票asof=NULL、两种来源白名单 | 这些是实质兼容改动；按轨来源及已核对旧raw放行，保留锁、漂移和回滚保护 |
| `sql/001_market_daily_tables.mysql.sql`、`docs/DATA_DICTIONARY.md` | 三表18/16/16列，价格20,6，bfq业务含义为hfq；无因子表 | 表结构保持；明确新增来源标签和基准语义 |
| `src/pattern_detection/9-形态选股雷达.py` | 读取qfq，拒绝混合来源 | 单证券迁移窗口须完整标明同一复权来源 |
| `src/pattern_detection/10-MACD全市场扫描选股.py` | 股票要求ts_stk_factor_pro_v1，直接取成品MACD；价格匹配门槛1e-6 | 必须兼容新价格来源；不能静默换成本地MACD |
| `src/morning_conference/sector_rotation/sector_market_data.py::_member_rows` | 从qfq取目标日及前一日收盘计算成员统计 | 防止跨日口径断层；申万sw_daily自身不改源 |

这里比较的是已迁移的本项目实现；固定旧版来源/算法对照继续沿用C01—C04证据，不重新复制源码，不访问旧库。关键源码及SQL的本轮哈希保存在核验目录`source_hashes.json`。

### 2.2 极小真实核验：同一只沪市股票即可复现

华光环能`600475.SH`，[上交所权益分派公告](https://big5.sse.com.cn/site/cht/www.sse.com.cn/disclosure/listedinfo/announcement/c/new/2026-11-18/600475_20261118_Z3SL.pdf)列明登记日11-23、除息日11-24。公告搜索索引可读；PDF直接打开两次失败，未假称完成PDF逐页检查。

先只查23—26日，发现23日已调整，**这个窄窗口本身不能证明接口有断层**。再补入同一股票既有库存衔接日20日，得到以下同一响应中的结果：

| 日期 | 原始close | 成品close_qfq | 成品内嵌因子 | 独立adj_factor | 统一11-26公式的qfq（六位） |
| --- | ---: | ---: | ---: | ---: | ---: |
| 2026-11-20 | 10.93 | 10.93000 | 5.3347 | 5.3347 | 10.829917 |
| 2026-11-23 | 10.93 | 10.82992 | 5.3347 | 5.3347 | 10.829917 |
| 2026-11-24 | 10.70 | 10.70000 | 5.3840 | 5.3840 | 10.700000 |
| 2026-11-25 | 10.07 | 10.07000 | 5.3840 | 5.3840 | 10.070000 |
| 2026-11-26 | 9.95 | 9.95000 | 5.3840 | 5.3840 | 9.950000 |

**20日和23日原价、因子相同，成品qfq不同，因此该响应整段不满足共同目标日基准。** 这里比较的两天都在实际除息日之前；不是把真实除息后市场下跌当作接口错误。反推锚相对跨度约0.00915676，即0.915676%，远大于六位舍入。取三位仍为10.930和10.830，不能消除差异。

只读事务核对正式项目库：该股票三轨仅有20日库存，收盘分别10.930000 / 10.930000 / 58.308270；23—26日尚无入库行。本轮没有修复它。

证据：

- `outputs/c02_exright_600475_20261127/evidence.json`：23—26日初次观察。
- `outputs/c02_exright_600475_20261127_with_overlap/evidence.json`：20—26日，同一响应中的关键反例。
- `outputs/c02_exright_600475_20261127/inventory.json`：数据库只读结果。
- 后一目录`probe.py`、`inventory_probe.py`：脱敏执行器，保留实际参数。
- 合计4个逻辑来源请求、4次尝试、0重试（同一证券两个窗口，各查成品和因子），以及一只证券三表的SELECT；没有数据库测试、行情写入、全市场采集或扫描。

**结论边界：** 一个反例足以否定“直接成品整段必然满足统一基准”的契约，不能说明每只股票都错误，也不能证明专业版所有历史永不重述。独立因子和成品因子这次一致，不抵消此前000012.SZ跨接口版本差异。公式值是当前可取得因子精度下的明确口径，不宣称交易所无限精度真值。

官方[专业版说明](https://tushare.pro/document/2?doc_id=328)列出了三轨与因子，但没有给出可指定统一历史锚点的参数；[adj_factor说明](https://tushare.pro/document/2?doc_id=28)支持单股历史和单日批量。官方页面不是本服务daily端点已通过实测的证据。

### 2.3 方案比较与建议

| 方案 | 对本项目的结果 | 结论 |
| --- | --- | --- |
| 成品直接追加或反复整段下载成品 | 本次同一整段响应已经混基准；重下本身不能保证修好 | 不作为连续序列解法 |
| pro_bar SDK | 仍依赖原价和因子，额外引入SDK及两位格式行为，偏离现有六位契约 | 不采用 |
| **既有HTTP daily + adj_factor，复用raw库存** | 基准和公式明确；多一个日批量因子请求，需一次限定迁移及writer兼容 | **建议评审通过后采用** |

保留三个表、现有事务、批量窗口和维护额度；不新建因子平台或发布体系。来源适配理由是已复现契约缺口，不是成品接口暂时失败或没有权限。

### 2.4 三个具体坑

1. **把因子尺度修订当普通除权。** 若历史因子整体乘k，qfq可能不变但hfq整段变。按每轨公式逐行比较，不能只看最新因子变化就刷新三轨。
2. **拿已舍入qfq再乘比例。** 六位反复换基准会累积误差。每次从raw及本次明确因子重算，一次HALF_UP落六位；不使用二位SDK，不推测隐藏因子精度。
3. **价格修好却混用静态MACD。** C04直接成品指标不是本地qfq计算。保留同基准/同价检查；无法证明时报告跳过，不能改标签、加大容差或自动换算法。

## 3. 前置条件与停止准则

### 3.1 上游约束承接

| 来源强约束 | 本卡落实 | 是否例外 |
| --- | --- | --- |
| 任务书、技术方案：直接成品优先，缺契约才最小适配 | §2真实反例；建议daily+adj_factor，须用户确认 | 最小适配条件已获证，路线尚未批准 |
| 原实际消费表/字段；股票ETF保留 | 三表无DDL变化、ETF原路线；消费接线列入白名单 | 无 |
| 默认离线，网络失败不是成功 | 真实小样本与未来验收分别记账；未执行不标PASS | 无 |
| 200次/分钟共享、重试计次 | 使用既有transport；现有限频只证明本checkout共享文件路径进程，不宣称跨机器互斥 | 无 |
| 不连接旧库、不输出凭据 | 正式/测试物理库名断言，脱敏证据 | 无 |
| 一卡、规格计划任务审查后实施 | 本轮仅评审卡；不改共享SpecKit指针 | 无 |
| 用户：不提高1e-6或删校验绕过；不全市场重下五年 | 替换错误的锚推断为明确公式逐轨校验；保持错误拒绝覆盖 | 无 |
| 用户：北交所独立决策 | .BJ不进入本次试点迁移，既有名单及数据保持；后续单独评估 | 用户明确拆分，未批准整体排除 |
| Web三标签、每日入口、驾驶舱只读 | 不新增UI操作、定时、交易能力；仅消费兼容 | 无 |
| C02全部优化完再统一合主干 | 沿已批准共享分支，审查前不提交或合并 | 用户既有分支例外继续有效 |

### 3.2 尚未通过的进入门禁

- **G1：用户确认这份修订路线及边界。** 本轮止于此，不执行切源。
- G2：随后单独有限核验daily字段、单位、权限、按日批量完整性/页满行为，以及与一只现有raw重叠行的一致性。当前daily尚不在transport白名单，本轮未绕过它探测。
- G3：经numi-slice-dev明确source/asof/事务变化，生成规格、计划、任务并审查；审查通过才实现。
- G4：正式迁移先提供具体代码、日期、轨道、价格和元数据预期差异、回滚材料及预算，得到对应执行授权。

不符合上述门禁不进入实施；原价重叠变动、因子缺失/漂移、日期越界、源满页、存储快照变化均保持pending并保护旧数据。不得自动扩大证券或日期。

## 4. 依赖与被依赖

C01三轨与C02-M02增量/有界维护、M03停牌事实 → 本卡股票复权语义 → C03/C04及C06成员统计兼容验收。共享编排串行推进，不为本卡另建平台或新工具链。

M02 T017继续开放；此前6071只目标日三轨一致及扫描partial证据不失效，但不能替代本卡统一复权验收。1239只被锚门槛拒绝中已离线复数为沪590+深626=1216、北23；**拒绝不等于已证明每只必须重算历史。**

## 5. 功能与交互

### 5.1 贯穿实例

`600475.SH`目标2026-11-26，旧raw中20日close=10.930000。取得24日因子5.384及20日因子5.3347，20日qfq候选为`10.93*5.3347/5.384 → 10.829917`，hfq候选为`10.93*5.3347 → 58.308271`。后者与旧成品58.308270差一个最小存储单位，也必须列为hfq候选差异，不隐瞒为“只动qfq”。

这里只演示close，真正入库必须有四价、量额、日期集合及覆盖；本轮只查close的样本不能作为可写批次。正式修复还须覆盖该股票已有历史起点至目标日，不能只修20日留下更早混基准。

```mermaid
sequenceDiagram
    participant U as 既有日更入口
    participant R as 三轨库存
    participant T as 既有HTTP Transport
    participant P as 复权适配与逐轨差异
    U->>R: 读取批准证券的raw及三轨状态
    U->>T: 仅缺失日期daily、必要因子窗口adj_factor
    T-->>P: 完整有限响应与观察时间
    R-->>P: 原始事实及锁前快照
    P->>P: 从raw重算，分轨列差异
    alt 证据完整且修复范围获准
        P->>R: 锁内复核，只写计划内差异，原子提交
    else 缺证据、超预算或状态漂移
        P-->>U: pending，旧数据不变
    end
```

三段伪代码：① 将用户目标和证券范围提升为库存下界、有效行情日期、目标因子与观察快照；② 用raw算qfq/hfq并核对每轨，对缺因子拒绝，不为因子独有日期造K线；③ 输出可写差异、保护断言、审计及剩余pending，实际提交在获准事务边界内完成。

## 6. 接口与契约

### 6.1 操作者输入（不增加日常使用负担）

| 输入 | 类型/必填 | 示例 | 约束/默认 |
| --- | --- | --- | --- |
| target_date | date / 必填 | 2026-11-26 | 复用MarketUpdateRequest目标日，不自行取今天 |
| security_codes | tuple[str,...] / 日常可省略 | ('600475.SH',) | 正式迁移必须明确有限列表；日常仍沿既有名单 |
| 历史修复授权范围 | 评审的证券、日期、轨道 / 迁移必需 | 一只股票已存起点至目标日的qfq、实际差异hfq | 不因选定日更目标而默认允许全市场迁移 |

### 6.2 系统衍生上下文

| 字段 | 类型/必填 | 示例 | 约束 |
| --- | --- | --- | --- |
| raw_rows | 已验证行序列 / 必需 | 20日close10.930000 | 数据库库存优先；只请求缺失的新日期，历史冲突另审 |
| factors | Mapping[date,Decimal] / 必需 | 20日5.3347、26日5.384 | 每条价格有正有限因子，目标日因子明确；不得填充缺值 |
| stored_start | date / 有库存必需 | 实际MIN(trade_date) | 不固定手填五年前，不超出获准保留区间 |
| stored_snapshot | 三轨状态及规范内容摘要 / 必需 | 锁前读取摘要 | 写前锁内复核，不用时间戳单独判等 |
| normalization_date | date / 必需 | 2026-11-26 | 实际计算基准；旧基准等价复用规则见§7.3 |

### 6.3 输出单

| 层级 | 字段/类型 | 示例 | 契约 |
| --- | --- | --- | --- |
| 业务 | MarketBatch三轨行 | none/front/back | 保持既有字段名、类型与单位 |
| 业务 | changed_dates_by_track / dict[str,tuple[date,...]] | qfq含20日；raw为空 | 精确限定实际写入；数值和仅元数据变更分开 |
| 业务 | pending_reason / str或None | factor_coverage_invalid | 缺证据不能输出可提交完整批次 |
| 审计 | formula、target_factor、factor_hash、观察时间 | 5.384 / SHA256 | 明确当前来源因子版本；本次响应不是历史点时版本 |
| 审计 | source_before/after、逐轨数值/元数据变动数 | raw旧来源保留 | 防止借迁移重写不相关轨道或洗掉来源 |

未来最小内部契约（提案，**当前不存在这些新实现**）：

```python
def _project_stock_from_raw(
    raw_rows: tuple[dict, ...],
    factors: Mapping[date, Decimal],
    target_date: date,
) -> MarketBatch: ...
```

一行行看它在干嘛：函数只负责股票原始事实到三轨的确定性换算；`raw_rows`是已经规范为股价元、成交量手、金额元的库存/新增事实；`factors`按真实日期精确关联；`target_date`决定分母，不取系统当前日；输出复用MarketBatch，不另建一套流水线。日常公开`fetch_batch(stock_code,start_date,end_date)`及`MarketUpdateRequest`继续保留，修复计划与锁内写入留在现有market_update/store中。

## 7. 字段、存储与规则

### 7.1 旧结构、当前存量、拟用目标

| 对照项 | 固定旧版已核对消费 | 本项目当前事实 | 本卡目标 |
| --- | --- | --- | --- |
| raw/qfq/bfq三表与stock_code、trade_date、OHLC、volume | 原扫描/每日SQL依赖这些列，未连接旧库核对DDL | 本项目SQL和既有独立库物理核验为18/16/16列 | 原表原列不改 |
| qfq基准 | 旧功能依赖连续价格，不等于旧物理列全已核对 | 股票adjustment_asof=NULL，来源ts_stk_factor_pro_v1 | 自算目标基准有证据后记录；不能冒充原成品基准 |
| hfq语义 | 旧bfq表示后复权 | 本项目保持该含义 | 仍为后复权，不改名为raw |
| 因子持久化 | 不推断旧库 | 当前三表无factor列/表 | 不新增表；因子证据留运行审计，维护时有限重取 |

目标完整DDL仍为现有`sql/001_market_daily_tables.mysql.sql`三段CREATE TABLE（本卡§7.5内嵌）；**本轮没有应用DDL或重新核验整个正式库结构**。停牌表只读接入既有存取服务，不改其DDL/范围。

### 7.2 完整字段含义与读写方

| 字段（适用表） | 类型 / 空值 | 含义与约束 |
| --- | --- | --- |
| stock_code、trade_date（三表） | varchar16、date / 非空 | 证券日期联合主键；各表trade_date索引，无外键 |
| open/high/low/close_price（三表） | decimal20,6 / 非空 | raw为交易原价；qfq统一分母；bfq为hfq；一次六位HALF_UP |
| volume、amount（三表） | decimal24,6、24,4 / 非空 | 手、元；新HTTP金额千元乘1000，库存已是元不得再乘 |
| pre_close、suspend_flag（raw） | decimal20,6、tinyint / 可空 | 保留库存实际值；新请求未选取则NULL，不伪造事实 |
| data_source（raw） | varchar32 / 非空 | tushare；不覆盖未处理旧行来源 |
| ingested_at、updated_at（raw） | datetime / 非空 | 入库/更新UTC时间，原行为 |
| turnover_rate（qfq/bfq） | decimal12,4 / 可空 | 保留可证值，不因换算置零或清空旧有效值 |
| adjustment_asof（qfq/bfq） | date / 可空 | 新qfq实际归一基准；hfq写本次因子核验截止日，不冒称hfq分母日 |
| refreshed_at（qfq/bfq） | datetime / 非空 | 实际写入时间，不拿来证明价格相同 |
| rebuild_batch_id（三表） | varchar64 / 非空 | 沿现有批次，不建批次表 |
| rebuild_source（三表） | varchar32 / 非空 | 新适配ts_stock_ratio_v1；历史raw保留原接口来源，不强求三轨同标签 |
| rebuild_fetched_at（三表） | datetime(6) / 可空 | 新复权行记录本轮依据观察时间；旧raw保持；无时间不得伪造 |
| rebuild_fingerprint（三表） | char64 / 非空 | 规范内容摘要；运行审计另存因子哈希，不把内容摘要冒充因子快照 |
| rebuild_validation_status（三表） | varchar16 / 非空 | 仅通过完整校验后valid；失败不写价格占位 |

raw由现有采集/store写、库存与维护读；qfq由适配/store写、两扫描及行业统计读；bfq由适配/store写、三轨验收和每日检查读。元数据仅在实际获准迁移范围更新。DDL未增加字段，不能假称每行已有完整因子版本可回放。

### 7.3 计算与验证

- 对四个价格字段：`qfq(d,T)=raw(d)*factor(d)/factor(T)`；`hfq(d)=raw(d)*factor(d)`。Decimal上下文50，最终按20,6 HALF_UP，保持非有限、零价、越界、OHLC次序、量额及日期校验。
- 用明确输入算出的每轨规范六位值与候选/库存**直接比较**。不再用舍入后的qfq/raw倒推未知锚，也不把旧1e-6统一调大。既有消费检查不删除；价格不同必须可解释。
- 新除权只改变qfq分母时，对该证券全部已保留raw价格日投影qfq；raw旧行不改。hfq是否改由实际逐日因子及候选差异决定。
- 若历史因子整体改尺度，qfq可能完全相同而hfq变化；只安排真正变化轨道。因子未覆盖全部价格日则不发布整段已统一结论。
- `T`每天变化不代表价格每天变化。旧归一基准A在本次因子版本下满足`factor(A)=factor(T)`且已有窗口验证通过时，价格等价，可保留A，不为更新asof每天全历史写元数据；新行也使用已证等价基准。真实分母/历史因子变动时才重算受影响窗口。报告同时列目标T与实际归一基准A。
- 不持久化因子表的代价：近期因子相同不能证明所有更早因子永未修订。沿用有界例行维护，有限读取某证券已存窗口因子并从raw核对；未轮到记维护积压。发现旧修订且未修好记必要pending，不报全历史已最新。
- HTTP多次请求没有原子版本保证。因子完整性、重复/冲突及目标因子前后复查必须一致；检测到漂移拒绝。审计不能宣称这样消除了所有上游并发修订风险。

### 7.4 库存复用与有界迁移

1. 日常按既有公共窗口批量取新原价、因子，复用缓存和实际限频；daily批量上限及分页能力先经过G2，不能把官方可用当服务实测通过。
2. 首次只对**明确列入计划的沪深证券**读取其已有raw窗口及对应因子，生成逐轨数值和元数据差异。首选600475.SH除权正例及既有000012.SZ小差异样本；其全历史日期范围要在授权前只读列明，本卡不编造行数。
3. raw无缺口、不变就零历史写入；缺失的新日期才取daily。旧raw若与daily重叠不一致，暂停该证券并单独评审，不自动覆盖五年事实。
4. qfq迁为新来源时，同证券保留窗口必须整体验证，避免旧/新来源混杂被扫描拒绝。**即便部分价格不变，也可能需要窗口内来源/asof元数据迁移**；预演必须单列这些行，不能包装成仅几条价格修复。hfq按实际内容及来源兼容计划处理。
5. 改造store对“raw旧接口事实 + 新复权轨”的逐轨允许规则；不通过把raw旧来源批量洗成新标签来绕过同源保护。锁内验证完整日期与内容摘要，单证券事务失败全回滚、无删除历史。
6. 仍受既有60秒软维护额度与ceil(N/20)上限约束，发现必要修复超额则pending续办。少数证券可能要本地遍历其五年raw，**这与全市场重新下载五年原价不同**，也不授权一次迁移所有证券。
7. 成功迁移、相同目标重跑应无额外数值/元数据改动。未迁移股票不能把新公式行直接拼到旧qfq；不以1239只拒绝名单自动推定修复名单，更不把已更新6071只默认为新契约已验收。

### 7.5 三表完整DDL（仅设计引用，不执行）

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

## 8. 验收标准和必须测试（均为未来计划，NOT_RUN）

| 场景 | 可判定断言 | 状态 |
| --- | --- | --- |
| SC-01 真实除权反例冻结 | 20/23日相同raw和因子映射为同一qfq=10.829917，静态10.930000不得混入；四价完整合成扩展另标合成 | NOT_RUN |
| SC-02 普通增量 | 因子/重叠无变、已迁移同基准时只写新日，旧行全列和元数据不变 | NOT_RUN |
| SC-03 因子整体尺度修订 | 合成factor全段×2，qfq完全不变，hfq×2，raw历史零写；不以事件一律刷新三轨 | NOT_RUN |
| SC-04 旧raw复用 | 合成五年raw已有时，HTTP原价请求仅缺失新日期；核对日重叠值不同则pending，不覆盖旧raw | NOT_RUN |
| SC-05 来源迁移 | 逐轨允许旧raw事实来源与新qfq，单证券qfq全窗口口径一致；元数据变更单列；拒绝未经核验混接 | NOT_RUN |
| SC-06 缺失、页满和漂移 | 因子缺一日、为0、非有限、重复、日期越界、满页未证完整、前后因子变或DB锁前后漂移，均零提交 | NOT_RUN |
| SC-07 原子和幂等 | 中途异常三轨回滚，保留原始旧行；同输入重跑数值和元数据零改动 | NOT_RUN |
| SC-08 消费兼容 | 形态及行业成员跨日输入使用统一价格；MACD未知/异基准指标仍跳过，不静默本地算或放宽1e-6 | NOT_RUN |
| SC-09 隔离和预算 | 不改变ETF/BJ名单、既有停牌事实与空响应语义；例行预算超限不新开任务，必要修复未完保持pending | NOT_RUN |

这里只是本卡内置验收设计，不生成或宣称独立实测报告。当前单股只读证据只验证§2的接口事实，不等于以上实施测试已经跑通。

## 9. 边界与停止条件

**不做**：全市场五年原价重下/重刷；未审查切源或迁移；放宽1e-6、删除数据断言；三位存储改造；新因子表、消息队列或服务平台；自动定时/部署；擅自改MACD算法；把当前因子当历史当时可得；改申万官方指数或行业成员名单；提交、push或合主干。

北交所独立决策材料先留边界，不在本卡创建第二张原料卡：

| 后续选项 | 必须评估的后果 | 本轮动作 |
| --- | --- | --- |
| 日批量顺带取到BJ，作为非阻断隔离组 | 沪深与BJ的覆盖分母、失败原因、隔离展示要分开；非阻断不等于伪报数据成功 | 无名单/阻断逻辑变更 |
| 两扫描默认排除.BJ | 扫描名单与采集名单分离，报告明确排除数；原有历史保留 | 不修改扫描默认值 |
| 名单彻底排除.BJ | 核查申万成员的有效日期、分母、上涨占比/领涨及行业覆盖，不能简单删后缀 | 不删除成员或行情 |

用户不参考、不交易BJ是业务前提；政策选择等股票复权方案收敛后单独拍板。当前拒绝主要来自沪深，不能靠排除23只BJ解释或解决另外1216只。

**MACD兼容的决策边界**：先保持直接成品指标及原匹配检查，识别新价格后给出同基准证据。若成品指标仍不满足连续价格契约，另列其必要适配理由、旧算法回归及行为差异供确认；本卡不授权默许本地MACD替换。因而“价格迁移通过”和“C04全量扫描通过”必须分别报告。

## 10. 专属Harness与实施前证据要求

未来冻结600475.SH实测收盘/因子JSON（不得夹带凭据），并明确其只有close；四价、异常及五年库存测试另用标明合成的fixture。记录接口/日期/调用数、输入摘要和逐轨价格/元数据差异；不能仅用数据库行数作为旧行情未变的证据。

**以下命令是实施后计划，当前未执行：**

```sh
.venv/bin/python -m pytest -q tests/data_ingestion/test_tushare_market_provider.py tests/data_ingestion/test_market_daily_batch.py tests/data_ingestion/test_market_update.py tests/test_price_projection_store.py
.venv/bin/python -m pytest -q tests/pattern_detection/test_macd_scanner_io.py tests/pattern_detection/test_pattern_radar_io.py tests/morning_conference/test_sector_market_data.py
.venv/bin/python -m pytest -q -m 'not mysql and not akshare and not tushare'
```

固定MySQL测试库、正式迁移、真实批量性能和全市场扫描各自明确范围后才执行，不因旧授权或本卡自动重启。实际命令、退出码、前后内容摘要、失败保护、未完成覆盖及可复现证据由后续实施验收记录；本轮不借用此前622通过数声称新路线验收通过。

G2有限源契约检查还须覆盖[官方daily](https://tushare.pro/document/2?doc_id=27)的6000条上限、停牌无行、量额单位及**不含盘后量额**的口径，核对与既有库存接口是否一致；不把不同统计范围混接。单日批次饱和即拒绝或采用经有限验证的有界拆分，不盲信小于上限就覆盖全名单。共享200/min预算继续优先，不使用官方页面的500/min估算本服务吞吐。

## 11. 交付物与未来修改白名单

**本轮产物**：本评审卡；`docs/STATUS.md`及`docs/reports/C02-M02-market-increments-acceptance.md`追加本轮选择、实测事实与未完成边界；`outputs/c02_exright_600475_20261127/`及`outputs/c02_exright_600475_20261127_with_overlap/`脱敏证据。未创建新SpecKit目录、未改业务源码/测试/SQL或共享指针。

**后续进入规格/计划/任务审查时的预定业务路径**（白名单不是修改或执行授权）：

- `src/data_ingestion/tushare_transport.py`
- `src/data_ingestion/tushare_market_provider.py`
- `src/data_ingestion/market_daily_batch.py`
- `src/data_ingestion/market_update.py`
- `src/data_ingestion/market_corporate_actions.py`
- `src/data_ingestion/price_projection_store.py`
- `src/pattern_detection/9-形态选股雷达.py`
- `src/pattern_detection/10-MACD全市场扫描选股.py`
- `tests/data_ingestion/test_tushare_market_provider.py`
- `tests/data_ingestion/test_market_daily_batch.py`
- `tests/data_ingestion/test_market_update.py`
- `tests/test_price_projection_store.py`
- `tests/integration/test_c02_mysql.py`
- `tests/pattern_detection/test_pattern_radar_io.py`
- `tests/pattern_detection/test_macd_scanner_io.py`
- `tests/morning_conference/test_sector_market_data.py`
- `tests/fixtures/c02/stock_adjustment_basis.json`（未来冻结，当前不存在）
- `docs/DATA_DICTIONARY.md`
- `docs/TechnicalSolution.md`
- `docs/raw-materials/c02-m04-align-stock-adjustment-basis.md`
- `docs/reports/C02-M02-market-increments-acceptance.md`
- `docs/reports/C02-M04-stock-adjustment-acceptance.md`（未来实际验收，当前不存在）
- `docs/STATUS.md`

SQL三表及停牌表无变更，不纳入可修改白名单；C06业务读取字段不变，只用已有测试核对成员统计输入。若其证据显示需改接口或库结构，先扩大评审，不能顺手越界。

**卡片自检**：单卡、物理读源码、四步比较、三坑、两张必要图、双层输入输出、三方结构对比、完整DDL和字段字典、具象数值、精确路径与未执行验收均已具备。**这只表示评审材料完成；G1—G4未关闭，未达到实施准入或功能完成。**

### 2026-11-27 后续契约核验：金额与单日批量（补充评审）

对同一只600475.SH的11-20、23、24、25、26，`daily`与`stk_factor_pro`四价、量逐日相等；5日的daily金额（单位千元）经HALF_UP到0.01千元后恰与成品金额相等。这个样本支持精度差异解释，**不能证明全市场均按相同规则舍入，也不授权放宽比较或覆盖库存**。已有11-20库存99808960元与成品对应金额一致，而daily为99808956元。优先建议修复复权价格时保留同日raw原始金额及其来源；需要对照时同时报告两个接口的原值及差值，不能把四舍五入一致直接当成来源数据完全相同或清除冲突。新日使用daily金额并保留实际来源；涉及价格、成交量或显著无法解释的金额差异仍pending。涉及旧qfq/bfq量额列时从相应已验证raw行复制，任何数值变化须单列预演，不得静默改写。实施规则必须对金额精度差异、真实金额修订和停牌/盘后口径不一致分别测试，具体放行条件经任务审查落实。

单次按交易日`daily(20261126)`只读返回5578条，代码唯一、日期一致，含沪2317、深2904、北357；600475.SH行与此前单股请求一致。官方单次上限6000，本次距离上限422；**少于上限、代码唯一不证明名单完整**，此样本也没有验证offset/limit分页或未来触顶时的可靠拆分。接口不存在的证券不能凭本次响应推断停牌。若触顶或集合对不上来源证券/交易状态，安全阻断并使用经实证的有界方案；不可假设偏移分页有效。BJ仅作为返回统计，业务范围与策略未变化。

证据：`outputs/c02_daily_contract_600475_20261127/amount_window.json`、`day_batch_summary.json`。五日成品比较一次尝试无重试；单日批量一次尝试无重试。无写库或历史重刷。G2仍为PARTIAL，分页、全覆盖以及正式迁移条件仍未通过。

进一步有限分页试查：同日 `limit=10`、`offset=0/10` 两页各10条、代码不重叠、日期正确，2尝试0重试，证据 `outputs/c02_daily_contract_600475_20261127/pagination.json`。这证明小页偏移本次生效，不能推断完整末页或跨页来源稳定。拟沿既有分页保护：限制页数、校验唯一代码与日期、读取末页并复核首页、缺证据报pending；边界情况先用离线夹具验证，未来正式使用前按明确范围做相应真实契约验收。

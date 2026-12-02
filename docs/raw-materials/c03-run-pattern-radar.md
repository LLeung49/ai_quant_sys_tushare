# C03：运行股票与 ETF 形态选股雷达

> 状态：2026-11-24 已完成六证据验收，**功能与安全交付 PASS，2026-11-19 目标日扫描覆盖 PARTIAL**；实际结果及剩余来源/预热缺口见 [C03 验收报告](../reports/C03-pattern-radar-acceptance.md)。依据：[路线图](README.md)、[C01 验收](../reports/C01-market-bars-acceptance.md)、[C02 状态](../STATUS.md)。下文“待审阅”“尚未复制”等按日期记录的内容为历史阶段说明。
>
> 有限样本先行：不干扰进行中的回填；不连接旧库；不在共享 `.venv` 安装/变更依赖。样本和测试使用隔离副本及测试库；此卡不授权公开分发旧源码。

## 1. 这一节做什么

C03 像收盘后的筛子：拿已入库的前复权日线，按照旧雷达识别 MACD 底背离和看涨 K 线形态，分别给股票和场内 ETF 输出次日候选；数据不够时明确告诉你哪些没扫描。

```mermaid
flowchart LR
 A[AKShare 基线 / TuShare 行情采集] --> B[(新项目旧名 qfq 表)]
 B --> C[C03 旧版形态雷达]
 M[当前可证明的证券名称和类别] --> C
 C --> D[股票候选 CSV]
 C --> E[ETF 候选 CSV]
 C --> F[已扫描 / 未就绪 / 失败统计]
 D --> G[C15 每日入口]
 E --> G
```

**负责：** 旧雷达最小源码迁移、原算法及 CSV、证券范围/目标日、数据不足与有限 A/B 对照。**不负责：** 采集和回填行情、MACD 全市场扫描器、自动调度、板块和 Web。

```mermaid
flowchart TD
  A[读取已有 qfq 与名称类别] --> B[旧形态算法及候选导出]
  B --> C[有限样本质量和对照]
  D[C02 回填及每日采集] -.提供行情.-> A
  B -.交给后续集成.-> E[C15 每日编排]
  F[C04 MACD 全市场扫描] -.独立能力.-> E
```

## 2. 为什么这样设计

### 2.1 固定旧代码实际做什么

以下是实际读取的固定 commit `bb0f96d493f6634a08a21750d96bcdd606231926`，不是根据文件名猜测：

| 文件及 Git blob | 实际依赖与行为 |
| --- | --- |
| [9-形态选股雷达.py](https://github.com/LLeung49/ai_quant_sys/blob/bb0f96d493f6634a08a21750d96bcdd606231926/src/pattern_detection/9-形态选股雷达.py)，`f1fd00b1086a10fac0b5d61c430a04979b79fde9` | 脚本**自己**执行 qfq SQL，并不导入 `data_loader.py`。`batch_load_recent(days_back=120,end_date=None)` 默认以数据库最大日期为目标，向前查 `int(days_back*1.8)` 自然日，代码/日期升序，至少 60 根且最后一根等于目标日才纳入。`run_radar(end_date=None,lookback=60)` → `scan_one` → `export_candidate_pool`。 |
| [instrument_names.py](https://github.com/LLeung49/ai_quant_sys/blob/bb0f96d493f6634a08a21750d96bcdd606231926/src/pattern_detection/instrument_names.py)，`ed067b83a9c8a9a96e477184f187c9e74292f7bb` | 命中代码优先查询旧 `trade_stock_status(stock_code,stock_name)`，每批 500；异常或缺名再走 `utils.get_instrument_names`。 |
| [utils.py](https://github.com/LLeung49/ai_quant_sys/blob/bb0f96d493f6634a08a21750d96bcdd606231926/src/data_ingestion/utils.py)，`d1f79d6d2cf0bb75e26d8de8c630004a7991b334` | 名称回退用 AKShare 股票/场内基金名单及本地 7 日 JSON 缓存，失败时过期缓存或代码；它包含其他通用函数，不整文件恢复为扫描必需。 |
| [data_loader.py](https://github.com/LLeung49/ai_quant_sys/blob/bb0f96d493f6634a08a21750d96bcdd606231926/src/pattern_detection/data_loader.py)，`658dd3771feb59afb83b4ad27ed52b0a9c3ef755` | 是另一个加载/回测模块，导入 Backtrader；雷达并未调用，不因文件相邻就迁入 Backtrader/回测。 |

旧源码固定路径只读；2026-11-18 已实际读取上述文件。旧 daily wrapper 只有标签而非可靠目标日参数，不能把旧标签当参数传递证据。

### 2.2 改造原因与仅必要优化

原项目从 AKShare 建立行情及名称；本项目先用已有 AKShare 对照库跑旧雷达，再从当前独立库的 TuShare qfq 读取同一旧表列。**股票/ETF 复权在 C01/C02 采集层完成，C03 不重新拉行情或自行复权。** 将目标日、有限证券范围、范围来源和不合格原因显式化；名称和类别复用 C02 已观察名单/报告，避免新名称表。旧表不存在时不能伪称已经迁移。旧 `batch_load_recent` 在 SQL 有行但全部不满足准入时仍索引 `result[None]`；适配时应安全报告空结果，不改变选股算法。

算法、默认参数、过滤、CSV 字面量和已知取整先照旧；任何规则变化必须有对照和用户确认。有限样本用于开发，C02 的全市场采齐和日常实跑仍是**全市场验收**前置，不因为本卡可并行而降低。

### 2.3 三个具体坑

1. **时间窗与预热。** `120*1.8=216` 是自然日预算，不保证 120 个有效 K 线；新上市、停牌可能低于 60 根。不得补零或把不足当无信号；保留旧 60 根准入，逐证券说明不足或目标日缺失，样本覆盖 59/60/120 根及长假。
2. **前复权口径和未来数据。** SQL 必须 `trade_date <= end_date`，目标日固定；TuShare 股票静态前复权基准未知，ETF 因子目标锚可能变化。不能把 AKShare 与 TuShare 混成一条价格序列或断言历史点时可得；比较算法时使用**同一份冻结输入**，比较两源时单列价格及结果差异。
3. **名称、类别与数值边界。** 旧 `_is_tradable` 依中文名排除 ST、绝对涨跌幅 ≥9.9%、量比 <0.3；名称缺失回退代码不证明非 ST。保留已确认的缺名展示回退，同时报告股票 ST 状态未核实；不可把 LOF/`.OF` 推成 ETF。旧底背离分母 `abs(prev_dif)<=1e-8`、非有限值返回 false，SMA 为零时量比为 0；测试这些边界，禁止 NaN 被误判为信号。

## 3. 前置条件与停机

### 3.1 上游架构约束承接表

| 约束来源 | 必须落实及验证 | 例外 |
| --- | --- | --- |
| 任务书、`TechnicalSolution.md` | 只迁移 9 号雷达；固定旧 commit、先 AKShare 基线再 TuShare；不连接旧库 | 无 |
| 旧物理表与字段优先 | 查询真实 `trade_stock_daily_qfq` 的七列；沿用主键和日期索引，不建新行情表或扫描结果表；见 §7.1 | 无 |
| 股票 + 场内 ETF | 分类优先使用 C02 `stock_basic` / `etf_basic` 已校验结果；严格排除 `.OF` 与非 ETF；未知类别不得自动归类 | 无 |
| 直接取数 | 股价来自 C01/C02 已选 `stk_factor_pro` 及 ETF `fund_daily`+`fund_adj` 的落库成品；名称采用 C02 名单对应 `stock_basic`/`etf_basic`；不在雷达复刻复权 | 无 |
| 目标日与质量 | 输出目标日/实际范围、扫描/不足/失败数量；当前名单不冒充历史时点名单；不把部分样本称全市场 | 无 |
| 200 次/分钟 | C03 日常优先读本地行情和已保存名单；不得在已有回填旁额外启动大量实时名单请求；已知统一限频未实现，实时访问在落实共享限频前不作为并行验收前提 | 无 |
| 项目安全与现存数据 | 测试用 `ai_quant_sys_tushare_test`，不清理正式库/AKShare 对照库；不输出凭据，不改运行中的采集进程或其共享环境；无需新表 | 无 |
| C02 用户新标准 | C03 只以有限样本并行开发；全市场验收必须有 C02 全市场回填、每日入口实跑及质量报告 | 无；有限开发不是全市场交付 |

**开发前检查：** 当前机器 `.venv` 有 NumPy/Pandas，但 `talib` 未安装；Python 3.11 的 TA-Lib 可安装版本、C 库/wheel 与隔离环境先实测并锁定，不能替换为未经对照的近似算法。当前 `trade_stock_status` 在新项目库的 information_schema 查询中未发现；名称源必须按 §7.3 明确，失败脱敏。外部接口及权限未证明时报告未就绪，不暗换数据源或绕开 C02 的 200 次/分钟要求。

## 4. 依赖与被依赖

上游：C01 的 qfq 实表、字段及来源；C02 已校验证券类别、名单观察时间和已有回填报告。旧 `9-形态选股雷达.py` 是直接源码基准，`instrument_names.py` 是名称行为基准。C15 将来消费雷达输出并串起每日流程；C04 是另一扫描器，本卡不覆盖。

## 5. 功能与交互

**合成样本，不代表真实推荐：** 目标日 `2026-09-18`，明确两证券 `600519.SH` / `510300.SH`，各有 120 根到目标日的前复权 OHLCV。股票前段低点价 100、DIF -2，近期低点价 98、DIF -1.8；改善 `(−1.8−(−2))/2=0.10>0.05`，近期 DIF 小于 0，若当日看涨吞没强度 100 且量比 1.2，则为 A 双重共振。ETF 若仅形态、量比 1.6 则为 C；若某证券只有 59 根或最后一根是 09-17，则标未就绪，不能算扫描成功。上述指标与形态为**手工构造的逻辑示意**，不是 TA-Lib 实测输出。

```mermaid
sequenceDiagram
  actor U as 操作者
  participant R as C03 雷达
  participant DB as 独立库 qfq
  participant N as 名单/名称上下文
  participant CSV as 本地 CSV
  U->>R: 目标日 + 有限股票/ETF范围
  R->>DB: 只读目标日前 216 自然日
  DB-->>R: OHLCV 按证券、日期升序
  R->>N: 类别和名称，记录观察时间
  R->>R: 核验目标日/根数，运行原 MACD+10 形态
  R->>CSV: 过滤并输出非空股票/ETF候选
  R-->>U: 各状态统计、范围、输出路径和限制
```

三步：① 固定日期与范围，自动算查询起点、名称/类别和数据来源；② 每证券检查日期和有效值，运行旧 `scan_one`；③ 用旧规则生成 A/B/C 和两类 CSV，记录成功、无信号、不足及失败；重复运行数据和输出业务内容可对比。名单不全、质量缺口、源错误或名称缺失时显式报告，不将选中数当全市场已完成。

## 6. 分层输入、输出及接口

### 6.1 输入 A：操作者意图

| 字段 | 类型/必填 | 示例 | 规则/默认 |
| --- | --- | --- | --- |
| `target_date` | `date | None`，选填 | `2026-09-18` | None 使用目标库 qfq 最大日期；空库明确无数据，不虚造日期。生产每日入口显式传日。 |
| `security_codes` | `tuple[str,...] | None`，选填 | `('600519.SH','510300.SH')` | 非空是有限样本；None 使用已证明的当前股票+ETF名单，并明确观察时间。 |
| `lookback` | `int`，选填 | `60` | 默认 60，需大于近期窗口 10；载入上限 `max(lookback+60,120)`；保留默认逻辑。 |

### 6.2 输入 B：系统自动衍生

| 字段 | 类型 | 示例 | 约束 |
| --- | --- | --- | --- |
| `query_start` | `date` | 目标日前 216 自然日 | 根据加载根数乘 1.8 计算，不是用户必填。 |
| `asset_type`、`name` | 证券类型/字符串 | 股票、贵州茅台 | 来自 C02 可复核名单/报告；名称缺失显示代码并标风险，类别未知不猜。 |
| `data_source`、`adjustment_asof` | 字符串/可空日期 | `tushare`/NULL | 数据来自同一项目库与范围，股票 NULL 不等于目标日锚点。 |
| `sessions`、`quality` | 日期集/状态 | 120 根、目标日存在 | 不把缺口、未上市和停牌当成 0 成交。 |

### 6.3 输出 A：可用结果

| 字段 | 类型 | 示例 | 规则 |
| --- | --- | --- | --- |
| `target_date` | `date` | 2026-09-18 | 实际扫描目标日；不能从其他证券最近日猜测为完整市场。 |
| `stock_csv`、`etf_csv` | `Path | None` | `outputs/候选池_股票_2026-09-18.csv` | 每个非空类别分别生成 UTF-8 BOM 文件；无候选不新建，旧文件不声称本次生成。 |
| `selected_count` / `scanned_count` / `skipped_count` / `failed_count` | 非负整数 | 2/1/1/0 | `selected=scanned+skipped+failed`；已扫描但无信号仍算 scanned。 |

### 6.4 输出 B：内部审计

| 字段 | 类型 | 示例 | 规则 |
| --- | --- | --- | --- |
| `scope` | `explicit` / `observed_universe` | `explicit` | 当前名单回看历史时标明当前观察，并非历史全集。 |
| `skip_reasons` | 代码到原因 | `warmup_insufficient` | 至少区分目标日缺失、预热不足、类别未知、数据无效。 |
| `name_status`、`data_sources` | 按证券 | `code_fallback` | 披露无法判断 ST、复权口径和混源，不泄露密钥。 |
| `status` | `complete`/`partial`/`failed`/`closed` | `partial` | 有限范围 complete 只表示选中样本完成；名单/数据不完整不可声称全市场完成。 |

### 6.5 强类型业务边界

```python
@dataclass(frozen=True)
class PatternRadarRequest:
    target_date: date | None = None
    security_codes: tuple[str, ...] | None = None
    lookback: int = 60

@dataclass(frozen=True)
class PatternRadarResult:
    target_date: date | None
    status: Literal['complete', 'partial', 'failed', 'closed']
    selected_count: int
    scanned_count: int
    skipped_count: int
    failed_count: int
    stock_csv: Path | None
    etf_csv: Path | None
    scope: Literal['explicit', 'observed_universe']
    skip_reasons: Mapping[str, str]
    name_status: Mapping[str, str]
    data_sources: tuple[str, ...]

def scan_pattern_radar(request: PatternRadarRequest) -> PatternRadarResult: ...
```

一行行看：请求固定目标日、范围和旧回看参数；结果给出日期、完成状态、数量守恒、实际输出文件，以及范围、跳过原因、名称状态和来源。`scan_pattern_radar` 是拟定业务入口；旧 `run_radar`、`scan_one` 与导出算法保留并做兼容适配。来源、SQL 与名单观察时间由内部依赖组装；调用者不用填写复权锚或查询窗口。

## 7. 表设计、接口与业务规则

### 7.1 旧结构、当前结构和目标结构

| 对照 | 真实物理结构 | 处理 |
| --- | --- | --- |
| 旧源码 | 雷达直接读取 `trade_stock_daily_qfq` 七列；名称辅助读 `trade_stock_status(stock_code,stock_name)`；旧库未访问，旧实际 DDL 不臆测。 | 保留实际 SQL/输出含义；不因为旧名称查询存在就断言旧表已迁移。 |
| 当前项目 | `sql/001_market_daily_tables.mysql.sql` 含三张旧名表；2026-11-18 对独立正式库 information_schema 只读核验发现三表，无 `trade_stock_status`。`600519.SH`、`510300.SH` 各 1247 条 qfq，2021-09-22 至 2026-11-17；只证明两个样本。 | C02 回填仍在运行，行数会变化；不修改正式库数据。 |
| C03 目标 | 只读现有 `trade_stock_daily_qfq`；不新建行情、名称或候选结果表。名称/类别来自可信的运行期 C02 名单/本地脱敏报告；缺失明确标识。 | 股票/ETF 候选仍是 CSV。无 `trade_stock_status` 不是物理兼容，名称回退与 ST 未核实单独报告。 |

以下为**当前实际 qfq 表完整设计**，摘自现有 SQL；这是已有结构说明，不在已有库重复建表：

```sql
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
```

| 列 | 类型/NULL | 含义及 C03 使用 |
| --- | --- | --- |
| `stock_code` | VARCHAR(16) NOT NULL | 交易所证券代码；联合主键第一列、分组/连接名称。 |
| `trade_date` | DATE NOT NULL | 交易日；联合主键第二列，按日升序及截至目标日；有 `idx_qfq_trade_date`。 |
| `open_price` / `high_price` / `low_price` / `close_price` | DECIMAL(20,6) NOT NULL | 前复权 OHLC；转数值数组参与旧形态和 MACD，不与其他来源混接。 |
| `volume` | DECIMAL(24,6) NOT NULL | 成交量，手；计算旧 20 日均量与量比。 |
| `amount` | DECIMAL(24,4) NOT NULL | 成交金额，元；旧雷达 SQL 不消费，保留供已有消费者。 |
| `turnover_rate` | DECIMAL(12,4) NULL | 换手率；本雷达不依赖。 |
| `adjustment_asof` | DATE NULL | 有证据时的前复权基准；股票静态源未知可 NULL，不编造锚点。 |
| `refreshed_at` | DATETIME NOT NULL | 最近更新时刻；不当作行情生效日。 |
| `rebuild_batch_id` / `rebuild_source` | VARCHAR(64) / VARCHAR(32) NOT NULL | 行级批次与来源；读取核查来源，不能拿它们证明供应商同一全历史快照。 |
| `rebuild_fetched_at` | DATETIME(6) NULL | 上游获取时间；不等于供应商版本。 |
| `rebuild_fingerprint` | CHAR(64) NOT NULL | 单行内容指纹；不是整段行情版本。 |
| `rebuild_validation_status` | VARCHAR(16) NOT NULL | 行级校验状态；无效行不得被当正常输入。 |

### 7.2 旧算法和输出契约

- `LOAD_BACK=120`、`LOOKBACK=60`、`RECENT_WINDOW=10`、`MIN_MACD_DIFF=0.05`、`REQUIRE_MACD_BELOW_ZERO=True`、`REQUIRE_PREV_DOWNTREND=False`、`MIN_PREV_DECLINE_PCT=0.05`、`MIN_PATTERN_SIGNAL=100`。注意旧 `detect_bottom_divergence` 函数本身的 `require_prev_downtrend` 默认值为 True，而 `scan_one` 显式传 False；测试以实际调用为准。
- MACD 使用 TA-Lib `MACD(12,26,9)` 的 DIF；前段与近段最低价各取第一次 `argmin`，近价 ≤ 前价、近 DIF > 前 DIF、改善率 **严格 > 0.05**，且默认近 DIF < 0；前 DIF 非有限或绝对值 ≤ `1e-8` 返回无背离。收盘、涨跌幅、量比等旧代码取整顺序须保留。
- 十种：`CDLENGULFING` 看涨吞没、`CDLHAMMER` 锤子线、`CDLMORNINGSTAR` 早晨之星、`CDLPIERCING` 曙光初现、`CDL3WHITESOLDIERS` 三白兵、`CDLINVERTEDHAMMER` 倒锤子线、`CDL3INSIDE` 三内部上涨、`CDL3OUTSIDE` 三外部上涨、`CDLHARAMI` 看涨孕线、`CDLDRAGONFLYDOJI` 蜻蜓十字；最后一根值 ≥100 命中，≥200 为强形态。
- 量比 = 当日量 / TA-Lib SMA(20) 当日值（包括当日），均量为 0 或 NaN 时旧实现回退 0。A = 底背离 + 至少一种形态 +（量比 ≥1.0 或强形态）；B = 非 A 的底背离且量比 ≥1.0；C = 非 A 的形态且量比 ≥1.5。先排除名称含 `ST`/`st`、绝对涨跌幅 ≥9.9、量比 <0.3；过滤基于旧 `scan_one` 已四舍五入结果。
- **保持旧分支语义：** 旧代码没有显式去重，但按当前阈值，同一证券若同时有背离和形态且量比达到 B/C 门槛，就已满足 A；若未满足 A，其量比又不足以进入 B/C。因此不能凭“没有去重”推断正常输入会产生 B、C 双行；固定输入对照须验证。分组前按 `信号等级` 升序、`量比` 降序，等值沿原实现排序语义，不自造第三排序键；控制台分组和仅信号前 30 的展示不限制 CSV 候选行。
- CSV 文件 `outputs/候选池_股票_YYYY-MM-DD.csv` 和 `outputs/候选池_ETF基金_YYYY-MM-DD.csv`，`utf-8-sig`；非空才写，旧逻辑无候选返回且不删除现存文件。列序固定：`信号等级,代码,名称,类型,收盘价,涨跌幅%,量比,K线形态,MACD,背离前价,背离近价,背离前MACD,背离近MACD,背离间距日`。无背离的字段空字符串；原版 B 的形态列为空。

### 7.3 数据源和名称选型（开发前调查结论与证据）

| 数据 | 原来源 | C03 目标及替换理由 | 证据与限制 |
| --- | --- | --- | --- |
| qfq OHLCV | AKShare 入旧名行情表 | 原样读独立库 `trade_stock_daily_qfq`；股票采集上游直接 [`stk_factor_pro`](https://tushare.pro/document/2?doc_id=328)，ETF `fund_daily`+`fund_adj` 是 C01 已确认必要适配。 | 本卡不调用行情接口，不重复复权。2026-11-18 只读 SQL 证实两证券各 1247 行；时间范围不同不等于算法已对照。 |
| 股票名称/类别 | `trade_stock_status` → `stock_info_a_code_name`/7日缓存 | C02 已观察的 [`stock_basic`](https://tushare.pro/document/2?doc_id=25) 名称与类型；优先读取本地运行上下文/报告并标观察时间；有限样本可提供固定名单 fixture。 | 正式库未发现旧名称表；不得伪称有 `stock_name` 列或临时创建持久名称表。缺名保留代码，标 ST 未验证。 |
| ETF 名称/类别 | `trade_stock_status` → `fund_etf_spot_em` | C02 已观察的 [`etf_basic`](https://tushare.pro/document/2?doc_id=385) 场内 ETF 名单；`.OF` 不转换、LOF 不算 ETF。 | 现有 C02 报告按证券 `audit.asset_type/name` 记录观察信息，批次可能不覆盖当前全集。没有可靠类别时跳过并报告；缺名用代码。 |

正常有限开发不主动请求 TuShare；若将来要实时刷新名单，复用 C02 的 `market_universe` 和服务端现有接口，必须先解决 200 次/分钟共享限频，且不得在 C02 回填中并发无控制调用。旧基线允许隔离环境的 AKShare 名称小样本，不把实时外网作为默认测试依赖。缺少完整当前名单时，仅可声明有界/已观察范围，不能声称全市场扫描。

**2026-11-18 用户确认的名单文件方向：** 每日采集取得股票和 ETF 名单后，保存一份本地名单文件，随后的雷达和当天重复扫描复用这份文件，不为每次扫描另请求 TuShare。文件须包含观察时间、目标日、来源、代码、名称、类别及上市日期，区分完整性校验结果；仅在全部接口返回并通过校验后原子发布，失败不得覆盖上一份有效文件，也不得把过期名单静默称为当天完整名单。当前 C02 尚未实现完整名单文件；分批报告不能代替它。ETF 与非 ETF 的可靠分类依据仍须在实施前核实。

**文件清理：** 建议以 30 天作为默认保留期，运行时只清理该名单专用目录内超过期限的名单文件，保留最近一份有效文件和当前运行正在使用的文件；不得清理行情、扫描结果、采集报告及其他目录。30 天是设计建议而非已确认的用户偏好；清理规则与具体目录将在实施方案中明确并验证，当前不执行清理。文件落盘及清理由采集与每日流程衔接，不要求雷达自行重复取名单；原子写入、并发读取、过期与失败提示都须覆盖验收。

## 8. 验收标准和必须测试

1. A/B 两阶段：从固定 commit 复制雷达源码和最小名称依赖，脱敏留 hash；隔离 AKShare 基线库用有限股票/ETF 数据运行并读回 CSV；相同冻结 OHLCV 输入下旧/新 `scan_one` 数值、形态、A/B/C、输出列序和行顺序一致；再接 TuShare 行情。两源价格差异另列，不以候选相同为前提。
2. 实际 qfq 表 `stock_code,trade_date,open_price,high_price,low_price,close_price,volume` 可由旧语义 SQL 查询；数据按代码/日期升序，目标日后数据即使存在也不进入计算；回填并发时单次读取保持数据库一致性，不把交易中未完成数据混入。
3. 59 根跳过、60 根进入原算法但指标 NaN 必须按旧逻辑安全处理；120 根及长假、上市日期未知、无目标日、目标日后数据、空库、数据库失败均断言；状态数量守恒，不足不等于无信号。
4. 十种真实 TA-Lib 函数与 MACD(12/26/9)、前段/近段最低点、DIF 零分母及严格阈值、SMA20 为零、强形态及 9.9/0.3/1.0/1.5 边界各有可判定 fixture。区分合成示意与实际函数输出。
5. 股票和场内 ETF 均有正反例，`.OF` / LOF 不混入；名称缺失回退编码但标注 ST 未核实；名单未知、上游失败、敏感异常均可见且脱敏。
6. 非空类别的 CSV 文件名、UTF-8 BOM、14 列顺序、A/B/C、排序、数值精度及分支排他行为与旧逻辑一致；空类别不把旧文件当本次生成，失败不得误报成功；重复同输入一致。
7. 并行期间仅有限范围交付：隔离库的 A/B 验证可先完成；**全市场验收**须 C02 对目标日完成全市场数据质量核对和每日实跑，并记录名单基数、证券类型、已扫描/未扫描/失败；缺口不得声称全市场通过。

实际命令：`uv sync --frozen`（隔离环境）、`.venv/bin/pytest -q`、`.venv/bin/ruff check src tests`、`.venv/bin/ruff format --check src tests`、`git diff --check`；真实网络与 MySQL 按项目 marker 分开报告 PASS/FAIL/NOT_RUN。回填进行中不得修改其正在使用的 `.venv`；实际离线测试命令替换为隔离环境对应 Python 路径并记录。

## 9. 不做清单

不改选股算法和旧阈值、不引入 Backtrader/QMT/完整回测、不新建行情/名称/候选表、不访问旧库或泄露凭据、不覆盖/清理回填库、不调用真实服务做大范围行情下载、不自动定时、不将 C04 与 C03 合并、不把当前名单说成历史时点名单、不依据已有一两个证券宣称全市场完成。

## 10. 专属 Inner Harness

固定 OHLCV fixture（含低点等值、59/60/120 根、无目标日/有未来日、零均量、DIF 零/NaN）；单元测试调用真实 TA-Lib 对比冻结旧源码计算，外部 DB 和名称服务 mock。以临时目录检查两类 CSV 编码、列序和无候选旧文件；以独立 `ai_quant_sys_tushare_test` 核验物理 SQL；以独立 AKShare 对照库只读有限数据先 A，再以正式库已存在的有限 TuShare 数据只读 B，不清理二者。正式库正在回填，跨多语句比较应冻结输入副本，保证同一测试输入；来源差异另列。测试异常字符串应使用假凭据以检查脱敏。

## 11. 交付物白名单

| 路径 | 作用 |
| --- | --- |
| `src/pattern_detection/9-形态选股雷达.py` | 固定旧版扫描与最小数据读取、目标日/范围适配 |
| `src/pattern_detection/instrument_names.py` | 旧名称解析最小适配，复用 C02 数据而不建立名称表 |
| `src/data_ingestion/market_update.py`、`src/data_ingestion/market_universe.py` | 按用户确认增加 C02 名单文件发布、读取及清理所需的最小衔接；保持已有公开入口兼容 |
| `tests/data_ingestion/test_market_universe_snapshot.py` | 名单文件完整发布、复用、失败保护与清理验证 |
| `tests/conftest.py` | 将离线测试的名单文件限制在临时目录，避免模拟数据写入真实名单目录 |
| `tests/pattern_detection/test_pattern_radar.py` | 旧算法与阈值、边界和旧行为回归 |
| `tests/pattern_detection/test_pattern_radar_io.py` | qfq读取、分类、名称、CSV及缺失行为 |
| `tests/integration/test_c03_sources.py` | 显式开关的有限 A/B 和隔离 MySQL 核验 |
| `tests/fixtures/c03/pattern_radar_cases.json` | 固定合成 OHLCV 与可核验预期 |
| `pyproject.toml` | TA-Lib 及扫描器最低必要依赖 |
| `uv.lock` | 依赖锁文件 |
| `README.md` | 有限运行、输出、数据质量与注意事项 |
| `docs/DATA_DICTIONARY.md` | qfq 读取和名称/类别使用说明 |
| `docs/reports/C03-pattern-radar-acceptance.md` | 固定源码、A/B、真实/离线及六证据 |
| `docs/STATUS.md` | 实际状态、限制和下一步 |
| `specs/003-run-pattern-radar/spec.md` | 规格 |
| `specs/003-run-pattern-radar/plan.md` | 计划 |
| `specs/003-run-pattern-radar/tasks.md` | 任务及审查 |
| `specs/003-run-pattern-radar/research.md` | TA-Lib 和数据源研究 |
| `specs/003-run-pattern-radar/data-model.md` | 输入与物理表模型 |
| `specs/003-run-pattern-radar/contracts/pattern-radar.md` | 业务输入输出与 CSV 契约 |
| `specs/003-run-pattern-radar/quickstart.md` | 使用与验证步骤 |
| `specs/003-run-pattern-radar/checklists/requirements.md` | 规格质量清单 |

旧输出是动态日期文件，不要求空候选生成文件；有限验证采用各自临时输出目录。以上是计划，不声称路径已创建或已验证。若实现发现需要增加任何公开参数或文件，先回写原料卡并按 numi-slice-dev 审查。

## 2026-11-19：用户确认的每日运行标准

每日完成状态与历史时点完整性分开：采集名单分别检查沪、深、北股票及沪、深场内 ETF 五组非空，与最近 30 天内更早的有效观察比较；某组数量增减超过 20% 或原有代码留存低于 80% 标为 `anomalous`。首次无基线或基线过期标为 `baseline_unavailable`，无法通过本次基础检查；可正常生成报告并等待下一次有效观察。异常报告记录分组数量、基线数量、保留数量和异常原因。此检查用于发现明显变化，无法证明数据源未静默遗漏，也不证明历史时点成员完整；名单继续标记 `unverified`。

雷达在同日观察名单基础检查通过、每个可扫描证券均已处理且无阻断性跳过或失败时可报 `complete`；明确待上市证券按 `not_yet_listed` 记录，不阻断完成。缺行情、质量无效、数据不足、名单异常、扫描失败等标为 `partial` 或 `failed`。默认入口另写入 `outputs/pattern_radar_<日期>_<标识>.json`，保存观察时间、质量详情及逐证券跳过和失败原因。显式有限证券范围不代表全市场。原文中旧的“默认名单无条件 partial”以此规则为准；全市场及历史时点验收仍需独立证据。

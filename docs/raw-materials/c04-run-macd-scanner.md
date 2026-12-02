# C04｜运行股票与 ETF 的 MACD 全市场扫描

> **状态：2026-11-24 六证据验收已完成；功能与安全交付 PASS，2026-11-19 目标日扫描覆盖 PARTIAL。** 本卡遵循“一个原子能力：固定旧源码 → AKShare 有限基线 → TuShare 数据对照”的迁移顺序。最新真实扫描、来源及剩余数据缺口见 [C04 验收报告](../reports/C04-macd-scanner-acceptance.md)；下文按日期记录的“仍在进行”等为历史阶段说明。
>
> **已确认原则与待核验：** 优先直接使用经验证的 TuShare 前复权 MACD、DIF、DEA 成品指标。§2.3 中股票及 ETF 已有有限样本，完整覆盖、复权基准及时效和最小获取方案仍待核验；用户已接受经质量核验的股票成品指标可能带来的旧版候选差异；其他超出已确认范围的重大变更（如新增表）仍需先说明。
>
> 上游：[任务书](../PROJECT_BRIEF.md)、[需求](../DemandAnalysis.md)、[技术方案](../TechnicalSolution.md)、[AI 编程指引](../AiProgrammingGuide.md)、[路线图](README.md)；前序实现与证据：[C01](../reports/C01-market-bars-acceptance.md)、[C02](../reports/C02-market-update-acceptance.md)、[C03](../reports/C03-pattern-radar-acceptance.md)。

## 1. 这一节做什么

**C04 是第二个筛子：从已经准备好的股票和场内 ETF 前复权行情里，找出近期 MACD 金叉且放量的证券，分别输出两份候选名单。** 它与 Web 页面使用的“MACD 标的池”不是同一个产物。

```mermaid
flowchart LR
    A[旧 AKShare 有限基线] --> Q[独立库 trade_stock_daily_qfq]
    B[TuShare 经 C01/C02 准备的行情] --> Q
    U[C02 当日证券观察名单] --> S[C04 旧 10 号扫描器]
    Q --> S
    F[核验后的 TuShare 前复权指标] --> S
    S --> CS[股票候选 CSV]
    S --> CE[ETF 候选 CSV]
    S --> R[扫描结果与逐证券原因]
    CS --> P[C15 每日入口]
    CE --> P
```

```mermaid
flowchart TD
    I[C04 内] --> I1[旧算法、参数和 CSV 对照]
    I --> I2[目标日、股票与 ETF 名单、缺数可见]
    O[C04 外] --> O1[行情采集、复权计算与补采 C01/C02]
    O --> O2[形态雷达 C03、Web MACD 池]
    O --> O3[历史名单重建、回测、调度与 C15]
```

- 日常优先复用项目独立库的 qfq 行情与 C02 当日名单；成品指标的获取时机与最小存储方案待 §2.3 核验，不预设要新建表。
- 先完成 AKShare 旧算法有限基线，再验证并接入 TuShare 数据；两来源价格不同，不要求信号强行一致。股票成品 MACD 可用时优先直接取得，ETF 先核实是否有可用成品；具体取舍见 §2.3。
- 对同一证券和日期，冻结行情与来源指标并和旧算法、CSV 对照；直接指标不要求与本地 TA-Lib 数值强行一致，须解释差异及其对信号的影响。正式全市场完成另依赖 C02 真实覆盖和实跑。

## 2. 为什么这样设计

### 2.1 物理读取的旧源码与实际情况

2026-11-19 通过 GitHub 只读固定 commit `bb0f96d493f6634a08a21750d96bcdd606231926`，未连接旧库、未导入旧配置：

| 旧文件 | Git blob | 本次确认的行为 |
| --- | --- | --- |
| [10-MACD全市场扫描选股.py](https://github.com/LLeung49/ai_quant_sys/blob/bb0f96d493f6634a08a21750d96bcdd606231926/src/pattern_detection/10-MACD全市场扫描选股.py) | `a242c0561bfc7c867c69aaf090f2d8f9d01fe4b1` | 自行从 `trade_stock_daily_qfq` 批量读取；120 根上限、55 根准入；TA-Lib MACD 12/26/9、SMA20、近两日金叉、默认零轴以上、量比 1.5；两类 CSV。 |
| [instrument_names.py](https://github.com/LLeung49/ai_quant_sys/blob/bb0f96d493f6634a08a21750d96bcdd606231926/src/pattern_detection/instrument_names.py) | `ed067b83a9c8a9a96e477184f187c9e74292f7bb` | 命中后先查 `trade_stock_status(stock_code,stock_name)`，分批 500，再调用 AKShare 名称缓存；缺名回退代码。旧表不因源码被引用就被假定存在。 |
| [run_daily_market_pipeline.py](https://github.com/LLeung49/ai_quant_sys/blob/bb0f96d493f6634a08a21750d96bcdd606231926/src/data_ingestion/run_daily_market_pipeline.py) | `648b26e3b42ca881ee075e84e20643f7727bbf2f` | 下游把扫描器作为脚本执行，只将目标日期写在任务标签，未给扫描脚本传日期；不能把标签当成实际日期约束。C15 后续解决编排。 |

编卡时固定旧版脚本尚未导入；实施时已按原样导入并核对上述 blob，完成 AKShare 有限基线后加入新入口及格式化，当前文件不再与原始 blob 逐字相同。`.restart-backups` 的同名恢复文件 blob 是 `7b7ca21617c6aeb797fc5d50eb65b061cf90c612`，与固定旧版不同，不作为业务依赖。GitHub 上尝试读取 `tests/test_macd_market_scanner.py` 返回 404，不能假设有这份旧测试。

### 2.2 迁移理由和必要改动

1. **旧代码怎么做：**从本地前复权表取当天有效行情，运行 MACD 和量比，按代码前缀分两组、查名称并导出；没有逐证券缺行情报告。
2. **为什么调整：**数据源已迁往 TuShare，需要沿用现有独立库和实际股票/ETF 名单，避免未来行、未取到的数据或基金代码被误报成完成。
3. **仅作必要优化：**保留旧算法作为基线和对照；生产优先使用经验证可满足要求的 TuShare 现成指标，按明确目标日读取，复用 C02 文件中的类别/名称及已有 C03 质量处理方式，缺失、异常与跳过单独报告；旧代码按前缀把 LOF 也归基金，目标范围限定股票和场内 ETF，分类以 C02 的 `asset_type` 为准。CSV 仍保留原文件名、字段和排序。实际接口名称及少量异常语义在本卡审阅后由规格/任务细化。
4. **三个具体陷阱：**
   - **窗口与日期：**旧读取按 `int(120*1.8)=216` 个自然日取数，至少 55 根且末日等于目标日；停牌、新上市或假日可能取不够。不能把无数据算无信号，也不能读入目标日之后行情。
   - **前复权和单位：**MACD 与百分比依赖同一前复权窗口；历史数据可能因后续除权重新投影，不能据当前前复权假称历史点时价格。量比由同一证券的成交量除以其 SMA20；股票与 ETF 单位转换由采集层完成，扫描器不再自行转换或拉取另一来源。
   - **边界和分类：**金叉使用前日 `DIF<=DEA`、当日 `DIF>DEA`，最新日或金叉日量比 `>=1.5`；均线非正或 NaN 时旧代码量比为 0。价格分母为零、无效数值、无名称/类别必须可见，不能吞掉异常冒充全市场。`abs(涨跌幅)>=9.9` 是旧 CSV 的粗略标签，不能宣称等同实际涨跌停规则。


### 2.3 必须先验证的 TuShare 现成指标

**2026-11-19 有限实测：** 两只股票各 399 个目标日的近两日金叉及零轴子条件，与基于相同请求前复权收盘价的 TA-Lib 分别有 6 日、4 日不同；尚未纳入量比和完整旧程序，不能断言最终候选不同。两只 ETF 请求的前复权指标字段均为空。用户已接受股票选用经核验的 TuShare 成品指标可能造成旧版候选差异。随后一次单日股票批量返回 5573 个唯一代码及非空指标，完整覆盖和分页仍未证明。详见 [接口调查](../reports/C04-macd-interface-research.md)。

官方 [`stk_factor_pro`](https://tushare.pro/document/2?doc_id=328) 列出股票前复权 `macd_qfq`、`macd_dif_qfq`、`macd_dea_qfq`，参数标注 12/26/9。此前 C01 只验证并保存三轨价格/量额，**没有验证或存储这些 MACD 字段**；C01 接口报告当时排除指标的取舍不构成本卡已经核实过的结论。官方 [ETF 技术因子 `fund_factor_pro`](https://tushare.pro/document/2?doc_id=359) 列出 `macd_bfq`、`macd_dif_bfq`、`macd_dea_bfq`，标注为未复权；当前文档未列出对应前复权 MACD。其不复权字段、中转服务权限及能否满足前复权旧策略需实测，不得把未复权字段当成前复权。

**按用户确认的“有现成接口优先直接取数”原则，在确定 C04 正式指标链和编写业务实现前必须完成：**

1. 只读核对股票和 ETF 可用接口、字段、复权类型、参数、精度、历史/退市覆盖、更新时效及中转服务权限；明确成交量 MA20 是否有直接成品。有限请求走已有共享限频，不干扰 C02。
2. 基于同一股票和 ETF 的冻结 OHLCV，比较提供方指标与旧 TA-Lib：最近两日 DIF/DEA、金叉方向、零轴判定、柱值尺度（常见 `2*(DIF-DEA)` 与 TA-Lib 柱值不一定同口径）、量比和阈值两侧；记录预热长度、空值、数值误差及信号差异，不预设相等。ETF 若经调查确认无可用前复权成品，使用既有前复权行情和旧 TA-Lib 计算作为必要后备；若发现可用成品则按直接取数原则重新核验。
3. **优先直接使用真实可用、覆盖并符合已确认业务语义的前复权成品 MACD、DIF、DEA**，并明确如何避免扫描时重复请求及与现有价格日期/复权版本混用。已知股票旧算法差异由用户接受；若覆盖、权限或时效不满足，记录并安全标记不完整，其他未确认的重大业务差异先说明并确认；不得未经证据直接选旧计算，也不能在成品接口失败时静默切换算法并报告成功。任何列/表、公开接口或采集链变更均先核对旧消费和本卡白名单，不自动新增表。
4. 校验证券代码、交易日、前复权标识及参数口径、必要日期覆盖、重复记录、空值和非有限数值；结合目标日及前两条有效行情验证金叉与零轴判断。记录字段来源、实际口径和缺失原因；复权基准或跨请求一致性无法证明时必须标注限制，不能假定一致。数值容差与柱值倍率以实测和接口定义确定，不预设与 TA-Lib 相同。

因此 §6 接口、§7 旧规则和 §10 测试描述的是**待验证基线与候选形状，不代表已选定本地计算为生产方案**。股票与 ETF 可以因现成接口能力不同采用不同来源，但来源和差异必须在报告中说明。该项属于本原料卡待核验前置，当前不能声称接口选型已完成。

## 3. 前置条件与停止条件

### 3.1 上游约束穿透与物理证据

| 约束及依据 | C04 具体执行 |
| --- | --- |
| 优先旧表字段；不加平台表（技术方案、任务书） | 只读当前 `trade_stock_daily_qfq`；完整结构见 §7。新库已有相应 SQL 和 C01/C03 物理测试，实施时重新核验目标库；不连接旧库。 |
| 每次一个能力，旧版先行 | 固定旧 blob 复制到本地且比对 hash；在独立 AKShare 基线库用有限股票和 ETF 先跑旧链，再对照 TuShare。 |
| TuShare 直接接口优先 | 行情沿用 C01/C02 现有成品；股票 `stk_factor_pro` 已有 MACD 成品字段，须先核验股票/ETF 直接技术因子是否可用及适配旧行为，按 §2.3 择优直接获取；名单复用 `stock_basic` / `etf_basic` 已观察文件。扫描时额外请求与存储方式必须先设计验证，不照搬自行计算链。见 [C01 接口研究](../reports/C01-tushare-interface-research.md)、[C02 接口研究](../reports/C02-interface-research.md)。 |
| 股票及场内 ETF 均保留 | 显式验证两类和分类，不把 `.OF`、LOF 或未知类别当 ETF；少量上市日期未知由报告和人工核查，不据此永久排除。 |
| 200 次/分钟共享预算 | 若成品指标需请求接口，必须论证与 C02 复用或最小调用方案；有限探测须复用同一工作区限频并计入重试。跨工作区/其他机器共享预算未证明。 |
| 当前 C02 回填不干扰 | 不修改其运行中 `.venv`、不启动第二个全量下载、不清理业务库；隔离环境跑测试。 |
| C03 实现可参考但未全市场验收 | 阅读 `src/pattern_detection/9-形态选股雷达.py`、`instrument_names.py` 与 `src/data_ingestion/market_universe.py`，不把其有限验证升级成全市场证明。 |

### 3.2 必须停止或标未就绪

- 固定旧版源码 hash 不符、未获得有限 AKShare 基线、实际库表/字段与 §7 不符：禁止宣称迁移完成。
- 源名单缺失、过期或质量异常，数据不足、分类未知、DB 出错：返回可区分的失败/部分完成及逐证券原因；不得把异常当空候选成功。
- 旧接口与拟议接口发生不兼容、超出 §11 交付物、需要新表/配置/外部依赖：在任务审查时明确，不擅自引入。
- **全市场验收门槛：**C02 完成目标交易日回填覆盖、pending/failed 处置和每日实跑，C04 用真实名单及数据核对范围、扫描数量、异常和 CSV 后才能判定。补数进行中仅做有限范围基线和离线/隔离测试。

## 4. 依赖与被依赖

| 关系 | 资产 | 当前状态与用途 |
| --- | --- | --- |
| 硬前置 | C01 `trade_stock_daily_qfq`、独立配置和有限 A/B 数据 | C01 已有限验收；本卡不重新采集。 |
| 日常扫描 | C02 `market_universe` 观察文件、名单基础检查和行情 | 已实现部分能力，全市场数据和每日实跑尚未验收；旧进程不会自动加载新代码。 |
| 可复用 | C03 名单、名称和报告行为 | 已有实现与离线验证，不把其函数私有细节误称稳定公共 API。 |
| 下游 | C15 每日入口 | 接受 C04 显式目标日和结果；C15 不在本卡实施。 |
| 独立能力 | Web MACD 标的池 | 是另一条功能链，不由本卡替代。 |

## 5. 功能与交互

### 5.1 示例

以 `2026-09-18` 为目标，用隔离数据中的 `600519.SH`、`510300.SH` 验证；代码仅作真实样本身份，不预设其在该日一定出现金叉。假设某证券最近两日有一次金叉、两个时间点 DIF/DEA 均大于零、最新量比 1.2 而金叉日量比 1.5，则符合**信号门槛**；是否显示旧“交易过滤”标签另算。任一必要指标无效或历史不足应明确跳过，不能编造命中。

```mermaid
sequenceDiagram
    participant U as 使用者
    participant S as C04 扫描
    participant M as 本地名单
    participant D as 独立库 qfq
    participant F as 经核验的指标来源
    participant O as 输出目录
    U->>S: 目标日及可选有限证券
    S->>M: 读取目标日观察名单和质量
    S->>D: 按目标日和证券读取前复权历史
    D-->>S: 价格、成交量、来源和校验状态
    S->>F: 按已验证方案读取前复权指标
    F-->>S: 指标、日期和质量状态
    S->>S: 逐证券检查预热、MACD、量比和交易标签
    S->>O: 股票/ETF CSV 与本轮结果报告
    S-->>U: 扫描、跳过、失败和文件位置
```

```text
输入：目标日 + 默认当日股票/ETF观察名单，或显式有限代码
准备：读取名单、分类和名称；读取截至目标日的 qfq，拒绝错误/未来数据
逐证券：不足或数据无效 → 跳过并记录；优先使用经验证的前复权成品指标，按已确认筛选规则判断，命中才列候选
交付：按资产类型分组及原排序导出；无命中不把旧 CSV 当作本次结果；返回数量与来源
```

## 6. 接口与契约

以下接口现已完成有限实现，真实数据验收仍待补齐；旧 `run_macd_pool_scanner(end_date=None)` 与 `step1_filter_macd_momentum_trend(...)` 已保留供基线对照，新入口不得据离线测试宣称全市场通过。

```python
@dataclass(frozen=True)
class MacdScannerRequest:
    target_date: date | None = None
    security_codes: tuple[str, ...] | None = None

@dataclass(frozen=True)
class MacdScannerResult:
    target_date: date | None
    status: Literal["complete", "partial", "failed"]
    scope: Literal["observed_universe", "explicit"]
    selected_count: int
    scanned_count: int
    skipped_count: int
    failed_count: int
    skip_reasons: Mapping[str, str]
    failure_reasons: Mapping[str, str]
    stock_csv: Path | None
    etf_csv: Path | None
    universe_observed_at_utc: str | None
    data_sources: tuple[str, ...]
    report_path: Path | None


def scan_macd_market(request: MacdScannerRequest) -> MacdScannerResult:
    ...
```

**逐段解释：**请求只给交易日和可选代码；不指定代码则复用目标日观察名单。`None` 日期延续旧最大 qfq 日期惯例，但 C15 应显式给日期。结果区分实际扫描范围及处理数量；每个选中证券恰归扫描、跳过或失败一类，`selected_count = scanned_count + skipped_count + failed_count`。CSV 路径仅表示本次实际生成；`report_path` 指向 `outputs/macd_scanner_<目标日>_<唯一标识>.json`，记录本轮范围、质量和逐证券原因；名单观察时间和行情来源属于审计信息。无有效目标日或数据库整体失败时返回 `failed`；部分缺失或名单检查未通过时 `partial`；正常无候选仍可 `complete`。显式范围的 complete 不表示全市场。

| 层级 | 内容 | 谁提供 |
| --- | --- | --- |
| 业务意图 | `target_date`、可选 `security_codes` | 用户或调用方；代码必须唯一且格式合法 |
| 执行上下文 | 当日名单、名称、类别、观察时间、质量、读库配置、120 根上限、55 根门槛 | 系统读取/计算；不要求用户传数据库密码或接口密钥 |
| 业务输出 | 股票、ETF 各自候选 CSV 或明确无候选 | 系统生成 |
| 审计输出 | 范围、基数、逐证券状态、原因、目标日及来源 | 系统记录；不得输出凭据或内部异常详情 |

默认范围沿用 C03 已确认的基础检查：五市场分组非空，与 30 天内基线比较；无基线或异常为 `partial`，明确待上市可跳过不阻断；少量未知上市日期可人工核查，不凭空推断。该检查不能证明历史时点及源头绝对完整。仅通过行情表生成历史范围可作为将来降级设计，本卡不实现。

## 7. 字段、规则与表设计

### 7.1 已有物理表，不新增表

以下完整 DDL 逐字对应当前 [SQL](../../sql/001_market_daily_tables.mysql.sql) 的 qfq 表；用于说明已有设计，**不对已存在的库重复执行建表**：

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

`stock_code/trade_date` 为身份与截止；旧脚本读 OHLC 和 `volume`，实际指标使用 close 与 volume；新的读取须按需检查 `rebuild_source`、`rebuild_validation_status`，不把非法行当成功。`amount`、`turnover_rate` 本扫描器不消费；`adjustment_asof` 和重建字段仅作口径/质量说明，不等于历史点时数据保证。`trade_stock_status` 仅为旧名称读取，不新增或假称当前已存在；使用观察名单名称，缺名显示代码并报告 ST 未核实。

### 7.2 旧计算与输出的精确规则

| 项 | 固定旧版行为 |
| --- | --- |
| 数据窗口 | 默认最多 120 根；批量加载准入至少 55 根，最后一日等于目标日；过滤函数自身少于 35 根返回 False。 |
| 金叉 | 依次检查最新日、前一日；`prev DIF <= prev DEA` 且 `DIF > DEA`，遇 NaN 跳过该候选时点。 |
| 零轴 | 默认最新日及金叉日的 DIF 和 DEA **均严格大于 0**。 |
| 量比 | 成交量除以包含当日的 SMA20；均线 NaN 或非正时量比为 0；最新日或金叉日任一 `>=1.5` 即通过。 |
| 涨跌幅 | `(最新收盘 / 前一收盘 - 1)*100`，旧代码先保留两位；零值等非法输入必须安全跳过并记录。 |
| 交易过滤 | 命中项仅作 CSV 标记，名称含 `ST` 或 `st`、绝对涨跌幅 `>=9.9`、最新量比 `<0.3` 标记 `ST/涨跌停/流动性不足`；不删除候选。缺名的代码回退不能证明非 ST；标签只复刻旧逻辑，不是实际可交易性保证。 |
| 分类差异 | 旧 `_is_stock` 根据 `51/56/58/15/16/18` 前缀将其余证券归基金；新日常范围复用已观察 `a_share` / `exchange_etf`，不将 LOF 当 ETF。固定股票/ETF 样本旧新一致；类别边界差异单列。 |
| 导出 | `outputs/MACD动能趋势股票池_股票_<日期>.csv`、`outputs/MACD动能趋势股票池_ETF基金_<日期>.csv`，UTF-8 BOM；以最新量比降序；该类别没有命中则不生成该类文件。 |

CSV 14 列及顺序：`代码, 名称, 标的类型, 交易过滤, 收盘价, 涨跌幅%, DIF, DEA, MACD柱, 最新量比(MA20), 金叉日量比, 金叉时点, 金叉日DIF, 金叉日DEA`。旧代码在生成详情时对价格、涨跌幅、量比保留两位，DIF/DEA/柱及金叉日 DIF/DEA 保留四位；排序使用已经保留两位的最新量比。相等时保持旧实现实际行为，不能额外设计新排序而不验证。

## 8. 验收标准与必须测试

1. **固定源码与先后顺序：**复制旧脚本并核对 blob；先用隔离 AKShare 库已有有限股票、ETF 行情运行旧逻辑，再用 TuShare 项目库已有有限数据对照；记录实际日期、行数和来源，不假定命中。
2. **同输入旧新对照：**冻结两类 OHLCV；逐项比较 TuShare 现成指标与旧 TA-Lib、是否命中、详细值、排序、14 列、UTF-8 BOM、两类文件及无命中文件行为；如成品存在口径差异，记录差异并按已确认的股票成品口径验收，不以旧算法数值完全一致作为通过条件。两个数据源不同价格不强求结果相同。
3. **边界：**54/55/120 根；最后一日非目标日、目标日后存在未来行；金叉 T-0/T-1/窗口外，前日相等、当日相等；零轴等于 0；量比恰好/低于 1.5、最新日或金叉日单独达标；零均量、NaN、零价格。每种结果明确为未命中或带原因跳过，不得伪造成功。
4. **范围与质量：**股票、ETF、LOF/`.OF`、类别未知、名称缺失、已知待上市、数据库异常、校验状态无效、无本日名单或基础检查异常，逐证券数量守恒；少量上市日期未知作为人工核查，不永久列黑名单。
5. **输出与安全：**无命中不把历史 CSV 当新文件；CSV 标签原行为不被误解为实际涨跌停或 ST 证实；内部异常脱敏；默认离线测试不请求外部接口，不连接旧库，不擅自写行情表。
6. **全市场另验：**C02 数据回填、待处理/失败处置和每日实跑后，记录目标日股票/ETF 分组名单、扫描/跳过/失败、具体原因、候选及文件；覆盖未证明时不得宣称通过。

## 9. 不做清单

不擅自改 MACD 参数、交易门槛和量比定义；记录已获用户接受的股票成品指标与旧版差异；不实现 Web MACD 标的池、形态雷达、申万、自动交易、回测、历史证券池自动重建或行情表历史名单降级；不建行情/名称/候选结果表；不复用旧项目数据库或旧凭据；不下载全市场历史、不改 C02 运行环境、不设置定时、不提交或推送。

## 10. 专属 Inner Harness

- `tests/fixtures/c04/macd_scanner_cases.json`：固定合成 OHLCV，覆盖上述正反例和预期；比较旧源与新实现的指标口径及筛选输出，必须实际包含股票和 ETF 正样本，不能只测全不命中。
- `tests/pattern_detection/test_macd_scanner.py`：真实 TA-Lib `MACD/SMA` 和独立人工可核验例子、等值边界、非有限输入及安全状态；外部接口、DB 用受控替身，不依赖现网。
- `tests/pattern_detection/test_macd_scanner_io.py`：冻结 qfq 行、目标日/范围、名单质量、来源、逐证券数量、名称回退、两种 CSV、排序/编码、空结果与旧文件、错误脱敏。
- `tests/integration/test_c04_sources.py`：显式开关运行独立空测试库实际 qfq SQL；只读已有 AKShare 对照库和项目 TuShare 有限样本，不访问旧库或清理未知数据。真实测试未运行必须标 NOT_RUN。
- 默认验证在不影响回填的隔离环境运行 `pytest -q`、`ruff check src tests`、`ruff format --check src tests`、`git diff --check`；提供实际隔离环境路径和输出，网络/MySQL 单独报告。受限环境不能把 deselected 算通过。

## 11. 交付物白名单

| 确切路径 | 用途 |
| --- | --- |
| `src/pattern_detection/10-MACD全市场扫描选股.py` | 从固定 blob 复制旧源码，再做已确认的最小扫描适配 |
| `src/pattern_detection/instrument_names.py` | 复用既有名称行为，若需要修改仅限兼容并保留 C03 回归 |
| `tests/fixtures/c04/macd_scanner_cases.json` | 固定测试输入和预期 |
| `tests/pattern_detection/test_macd_scanner.py` | 旧算法及边界对照 |
| `tests/pattern_detection/test_macd_scanner_io.py` | 数据、名单、CSV 和报告 |
| `tests/integration/test_c04_sources.py` | 明确开关的物理 SQL 和有限 A/B 验证 |
| `README.md` | 运行、输出和限制 |
| `docs/DATA_DICTIONARY.md` | qfq 字段消费与名称类别口径 |
| `docs/reports/C04-macd-scanner-acceptance.md` | 源码来源、有限 A/B、六项证据与限制 |
| `docs/STATUS.md` | 本轮实际状态和后续 |
| `specs/004-run-macd-scanner/spec.md` | 规格 |
| `specs/004-run-macd-scanner/plan.md` | 计划 |
| `specs/004-run-macd-scanner/tasks.md` | 任务和人工审查 |
| `specs/004-run-macd-scanner/research.md` | 源码、依赖与接口研究 |
| `specs/004-run-macd-scanner/data-model.md` | 数据和物理表约束 |
| `specs/004-run-macd-scanner/contracts/macd-scanner.md` | 请求、结果和 CSV 契约 |
| `specs/004-run-macd-scanner/quickstart.md` | 验证操作 |
| `specs/004-run-macd-scanner/checklists/requirements.md` | 规格质量清单 |

运行时动态生成的 CSV/报告仅是输出数据，不提交固定样本；报告路径以 §6 的 `outputs/macd_scanner_<目标日>_<唯一标识>.json` 为本卡提案；任何新增公开 CLI 须在规格与任务审查时明确，不能绕过白名单。需要触及其他前序代码时须先将具体路径回写本卡再实施。

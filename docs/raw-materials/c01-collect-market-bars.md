# C01｜股票与ETF有限行情采集、校验和旧表落库

> **模式：slice；日期：2026-11-17；状态：C01已通过有限范围DoD；A→B及六证据详见验收报告。** 用户已确认[C01–C15路线图](README.md)。本卡编制时只交原料；当前实施进度及证据以STATUS为准，库名约定已按用户本轮要求同步。
>
> **目标：** 固定旧源码 → AKShare有限基线 → TuShare替换 → 三张旧命名行情表实际回读。上游为[任务书](../PROJECT_BRIEF.md)、[技术方案](../TechnicalSolution.md)、[需求](../DemandAnalysis.md)的11月17日最新约束；旧M02/qs实现不作为前置。

## 1. 这一节做什么

### 1.1 一句话目标

**先把旧采集器这台机器搬过来运转，再换它的数据进水管。** 给定少量股票/ETF和明确起止日期，原AKShare链路取得三轨并写入独立新库；留下可核对基线后，用TuShare实现同一旧provider契约和SQL输出。

```mermaid
flowchart LR
    U[操作者：代码、类别、起止日] --> C[旧8号采集入口与run_collection]
    A[先运行AKShareMarketProvider] --> C
    T[后接TushareMarketProvider] --> C
    C --> V[MarketBatch / 原三轨校验]
    V --> S[原price_projection_store\n单证券三轨事务]
    S --> D[新库raw / qfq / bfq旧命名基表]
    D --> Q[实际SQL回读与基线对照]
    D -.后续.-> N[C02日常更新 / C03与C04扫描]
```

### 1.2 交付边界

```mermaid
flowchart TD
    In[C01范围] --> A[显式股票和ETF、有限日期]
    In --> B[最小环境与安全新库连接]
    In --> C[三轨获取、校验、事务写入及回读]
    In --> D[AKShare基线 / TuShare对照]
    Out[其他能力] --> E[C02自动名单、日历、日增量、补缺]
    Out --> F[C03/C04算法与CSV]
    Out --> G[C05以后申万和页面]
```

首轮真实样本固定一只股票 `600519.SH` 和一只ETF `510300.SH`，分别运行；新请求最多10只、每次区间不超过365自然日。验收常用 `2026-09-17` 至 `2026-09-18` 两日；该日期是否对样本实际有数据由接口结果证明，不因示例写了日期就算成功。

沪深/北交所股票和沪深ETF的代码格式均不排除，分别离线验证；两只真实样本不证明全市场覆盖。有限历史不是全市场历史下载授权，也不要求本卡获得扫描所需120根。

## 2. 为什么这样设计：旧实现、改动与陷阱

### 2.1 本轮读取的固定旧版

固定commit `bb0f96d493f6634a08a21750d96bcdd606231926`。本轮通过GitHub连接读取下列文件；不使用浮动分支，不从旧配置复制连接值。下列路径均相对[固定旧仓库](https://github.com/LLeung49/ai_quant_sys/tree/bb0f96d493f6634a08a21750d96bcdd606231926)。

| 原路径 | 事实与复制用途 | blob SHA |
| --- | --- | --- |
| `src/data_ingestion/8-原始行情与复权数据采集.py` | run_collection接provider、代码、日期；完整三轨含目标日才写；CollectionResult含succeeded/failed/written_rows/failures/pending | e8b06d69fcee4f6760d237729be41825dd1ed468 |
| `src/data_ingestion/market_provider.py` | MarketProvider.fetch_batch→MarketBatch；模式none/front/back | cb03c3f12431c13b16ae35b3fb5496eb606b71bb |
| `src/data_ingestion/akshare_market_provider.py` | 股票stock_zh_a_hist、ETF fund_etf_hist_em；包含Sina/Tencent回退、单位转换及校验 | 44410ff87db46e838d73e5441a8b3784c9b08f8e |
| `src/data_ingestion/price_projection_store.py` | 固定三表UPSERT；write_projection_batch同证券三轨事务、异常rollback；写入rebuild元数据 | 769409c66c9cf0183da4ac079275120f5778ac39 |
| `src/data_ingestion/db_config.py` | 配置在模块层加载；get_connection才实际连接；保留查询/连接函数签名，必须先安全适配 | 961f5a0f0a843056f637578d0ac30a445adf5d24 |
| `src/data_ingestion/market_row_validation.py` | 日期集合/量额一致性、OHLC/有限值、价格存储六位、负qfq隔离 | a4e900e707036079f5a6971de198b9b5a23db818 |
| `src/data_ingestion/market_gap.py` | 旧入口导入依赖，只查询旧三表并生成缺口文件；本卡不开放自动补缺 | 0817151e11f36197af6d3155c11766e278de6fce |
| `src/data_ingestion/akshare_market_fallback.py` | 原行校验测试的传递依赖，不能以删测试规避 | af878396b50c975f78530d9096b0b586f93e3123 |
| `src/data_ingestion/price_projection_integrity.py` | 原存储测试的传递依赖，含raw/qfq仿射一致性检查 | a54485530f577d25e46e49e2ce845beb49bbdcae |
| `sql/2026-07-25-dual-track-market-data.sql` | qfq/bfq代码+日期主键；价格20,6、量BIGINT、额24,4；其他任务表不需要复制执行 | aaf9183d3001965f6ef20ae56da08e819cc57b2a |
| `sql/20261014_create_market_rebuild_staging.sql` | raw参考结构及三轨rebuild列；只参考必要结构，不搬整套重建平台 | b2c9f6ddccd9cfe6eeffed6c6373bc5d4b3fbff1 |

还读取了原provider、采集CLI、行校验、存储、fallback、gap测试；SHA/用途由第11节导入清单记录。旧生产raw完整DDL/实际部署未证明；本卡给出独立新库结构，不能宣称复制了旧库实况。

### 2.2 旧行为中需要先理解的细节

- `--dry-run`仍发真实行情请求，只是不写库；它不是离线测试。原CLI还会查库取得停牌信息。
- 原默认并发8、默认从三表取名单、起止日可能来自机器当天；本卡显式代码/日期、验收workers=1，不直接运行旧默认参数。
- provider把量四舍五入成整数；A阶段保留原行为并记录，不能冒充新数据源的精确量额处理。
- 缺目标日归pending，但原main可能仍退出0；原异常details含内部异常文本，不能直接打印。A阶段安全包装保留结果分类，报告pending不等于完整成功；B阶段输出必须是安全摘要。
- 事务是**单证券三轨**，不是全请求。某证券失败不改其旧数据，其他证券可成功；最终必须报告partial/失败，不宣称整轮原子性。

旧“最后一行是停牌”不能证明目标日停牌。本卡不额外接入停牌服务：显式样本采集不采用这种历史标记提前接受空响应，accepted_suspended_codes传空集，空响应仍失败/待补。旧内部停牌分支测试保留，这项入口保护单列安全适配，不宣称C02停牌识别已完成。

### 2.3 仅做必要改动

1. 先逐文件复制和校验hash，再应用最小环境/安全差异；保留provider、MarketBatch、采集入口、存储函数及旧列名，不复活quant_sys抽象层。
2. 新库连接使用明确DATABASE_URL，无旧数据库默认值；禁止隐式读取旧项目.env。导入模块/--help不得连库或请求网络。
3. A/B使用相同三表类型；volume扩大为Decimal以容纳TuShare小数手数，A的整数行为仍可原样运行。价格/金额保持旧明确精度，不新造高精度JSON存储系统。
4. B仅增加TuShare provider及受控HTTP传输，复用run_collection和事务；股票三轨从stk_factor_pro直接映射，只有ETF在当前没有已核实成品三轨的边界内做必要因子适配，不新增平台。
5. 自动名单、每日窗口与缺口推导属于已确认C02，不在首卡假装已经支持；旧导入依赖可保留，但C01 CLI明确拒绝非显式范围。

### 2.4 三个具体工程陷阱

| 陷阱：机理与危害 | 为什么易踩 | 必须防范 |
| --- | --- | --- |
| 整数量截断或重复金额换算 | 旧provider int(round)，AKShare金额为元；TuShare量额不能照搬旧转换 | A记原行为，B全程Decimal，量不取整、千元只乘1000一次；真MySQL回读 |
| 目标日有行却混了不同快照/日期集合 | 静态成品与动态目标基准不同；is_complete不证明一致 | 日期/来源基准/快照分列；股票完整窗口直取，未知基准不造值，ETF基准变化完整覆盖，见§7.4 |
| 三表半写、错误文本泄密或旧库误连 | 原逐证券异常里拼str(exc)，旧连接可能有默认配置 | 连接白名单先验证；单证券三轨事务故障注入；只输出安全错误码，原详情不出日志/报告 |

## 3. 上游约束承接与开工条件

### 3.1 承接表

| ID | 来源原文/定位 | 强度 | C01落实 | 验收证据 | 批准例外 |
| --- | --- | --- | --- | --- | --- |
| FLOW-01 | 任务书实施顺序：先旧源码、AKShare跑通，再TuShare | MUST | A基线实测通过才进入B真实替换；源码hash与安全差异分列 | 两阶段命令/结果，不以Fake替代真实 | 无 |
| MIG-01 | TechnicalSolution表字段原则及§3.1：优先旧实际用表/字段 | 必须优先，必要差异说明 | raw/qfq/bfq物理基表、原UPSERT/旧SELECT，只有volume精度必要扩展 | MySQL结构/旧SQL/Decimal回读 | 无qs前提 |
| MIG-02 | 任务书最小依赖、不接平台；保护存量 | MUST | 源码/测试依赖闭包明确，既有qs/行情不动 | 导入清单、SQL只访问目标三表 | 无 |
| ASSET-01 | 路线C01：股票与ETF均须采集 | MUST | 两类正向及失败；B显式类别选择自己的接口，不猜前缀 | stock/fund请求断言及真样本 | 无 |
| DATA-01 | TechnicalSolution§4/5：单位、复权、来源可解释 | MUST | 手/元、raw/qfq/hfq，hfq写bfq；精度/锚点/来源见§7 | 算术fixture、三表集合/hash和来源摘要 | 无 |
| DATE-01 | 任务书/方案：同一目标日、历史可见性 | MUST | 请求截止与源复权基准分开；股票静态基准未知保持NULL且不称点时历史，ETF目标基准明确 | 来源基准/快照标记及日期边界 | 无 |
| SAFE-01 | TechnicalSolution§5：失败保旧、幂等 | MUST | 单证券三轨事务；混合请求报告逐证券结果 | 第2/3轨故障、重跑、失败证券旧hash不变 | 沿旧事务边界，不假称全请求 |
| SEC-01 | 任务书安全：不连旧库、凭据不输出、默认离线 | MUST | 独立验收schema白名单、无旧.env、HTTP重试/时间有界，脱敏 | import/--help零IO、拒绝旧库、离线禁网 | 无 |
| LIMIT-01 | 路线首卡有限样本、C02后续 | MUST | 显式代码、≤10只/365自然日；真实首次2只/2日 | 参数拒绝及请求范围测试 | 无全市场/长期历史 |
| META-01 | 已确认ETF规则 | MUST（适用部分） | 不接.OF，不改后缀；本卡不要求上市日/中文名才能取数；不伪造缺值 | 代码拒绝/两类取数无名称依赖 | 自动名单/名称展示按既定后续 |
| DIRECT-01 | TechnicalSolution§2.1及用户本轮三项要求 | MUST | 股票stk_factor_pro直接三轨；ETF成品能力经调查不满足时才最小适配；业务开发前接口矩阵/样本核验、三表完整DDL必需 | 本卡§7及接口调查报告；实际字段/单位/基准探测 | 申万按既定C05/C06，不豁免调查 |

没有批准将C01物理落库后置；“源码已复制”“AKShare已过”“离线已绿”都不等于整卡完成。历史qs数据无写入/迁移授权需求，本卡完全绕开其运行依赖，不删除它。

### 3.2 进入条件与未决边界

路线已获用户确认，无前置切片。新工程目前无业务代码、依赖/SQL；本卡的目标文件不是已有接口。下游先specify/clarify/plan/tasks审查，再导入，不先复制后补任务。

文档层选型已锁定，见[接口调查](../reports/C01-tushare-interface-research.md)：股票stk_factor_pro直接三轨，ETF fund_daily/fund_adj必要适配。本轮三接口有限样本已返回所选两日必需字段，详见报告；不证明完整价格质量/分页或静态基准。股票基准未知明确保持NULL、不宣称点时历史；样本结果及限制须进入规格/任务，不凭文档或HTTP200宣布业务验收通过。经numi-slice-dev任务审查后才开始源码复制/开发。AKShare失败不能暗换TuShare声称A通过。

### 3.3 停止条件

新增业务表、变更本卡接口/表列字面量、扩大范围、需要连旧库或与技术方案冲突时停止受影响工作并陈述具体差异。普通故障按项目规则定位修复，不加skip或放宽黄金预期。

## 4. 依赖和后续消费者

| 部分 | 最小依赖与处理 |
| --- | --- |
| Python运行 | 首卡新增pyproject/uv.lock；Python3.11，akshare/pandas/pymysql/python-dotenv/httpx及pytest/ruff；不引入API、TA-Lib、Backtrader或前端 |
| 原CLI调用闭包 | 8号脚本→provider、MarketBatch、行校验、price_projection_store、db_config、market_gap；不复制旧配置值 |
| 原测试闭包 | 原存储测试需price_projection_integrity，行校验测试需akshare_market_fallback；只为保留原测试带入，不能借机接入新业务 |
| B新增 | TushareMarketProvider仍实现fetch_batch；独立受控HTTP模块负责请求、超时/重试和脱敏 |
| C02 | 复用显式采集能力/三表，之后才开放自动名单、日历、增量与补采 |
| C03/C04 | 读取qfq旧列、匹配asof日期；中文名/类别资料由相关卡补充，不由C01硬造证券主表 |

旧源码/测试原hash在复制后先记录；必要安全修改单列diff。原测试中自动补缺的内部函数场景可保持回归，不将其当C02业务已交付；C01 CLI拒绝自动模式的新增断言另写，不改原预期掩盖缺失。

## 5. 具象走查与处理顺序

### 5.1 合成样本（不冒充真实行情）

范围 `2026-09-17` 至 `2026-09-18`，股票600519.SH、ETF510300.SH；两只各两天，均有目标日。A fixture按旧AKShare表头与整数量，B股票fixture直接给出供应商三轨字段，ETFfixture给出日线及因子。

| B输入 | 中间处理 | 物理回读 |
| --- | --- | --- |
| 股票返回close=10、close_qfq=5、close_hfq=20 | 直接映射三表close_price，不计算股票复权 | raw/qfq/bfq为10/5/20；源静态基准未知保持NULL |
| 股票vol=123.45、amount=6.789 | 123.45手、6789元 | volume=123.450000、amount=6789.0000，不截为123 |
| ETF前日close=4、factor=1.2；目标factor=1.5 | qfq=3.2，hfq=4.8，使用fund接口 | ETF三轨前日close为4/3.2/4.8 |
| ETF vol=100.25、amount=1.234 | 100.25手、1234元 | ETF量额独立断言 |
| 任一证券缺back或缺目标日 | 不写该证券三表，记录失败/pending | 已有三轨值保持，另一证券可成功 |

成功两只时业务行数为每表4、合计12；MySQL UPSERT影响行数可能因重跑/驱动不同变化，不能用written_rows证明逻辑新增行数。重跑三表主键数不变。

### 5.2 调用时序

```mermaid
sequenceDiagram
    actor U as 操作者
    participant C as 旧采集CLI
    participant P as A:AKShare / B:TuShare provider
    participant V as 原批次校验
    participant DB as 独立库三表
    U->>C: 明确代码、类别、起止日
    C->>P: fetch_batch(code,start,end)
    P-->>C: MarketBatch三轨、来源、失败
    C->>V: 三轨/目标日/日期集合/数值检查
    alt 任一必需输入不合格
        V-->>C: 安全错误/待补；不写该证券
    else 校验通过且非dry-run
        C->>DB: 单证券事务UPSERT raw/qfq/bfq
        alt SQL失败
            DB-->>C: rollback三轨，旧数据保持
        else 成功
            DB-->>C: commit；实际SQL回读
        end
    end
    C-->>U: 逐证券结果、真实/合成来源及范围
```

### 5.3 三段伪代码与A/B顺序

```text
意图：核对显式代码/类别/起止/数量，加载安全新库配置；不隐式扩名单或改目标日。
处理：A先运行旧AKShare provider并验证旧表回读，保存基线证据；A通过后，
      B股票直接映射成品三轨，ETF必要因子适配；校验单位/三轨/日期及来源基准，每证券原事务写三表。
结果：SQL回读与规范hash、逐证券成功/失败/pending和来源；重跑/故障对照。
```

按用户最新校准，A真实链只写迁移期临时对照库`ai_quant_sys_tushare_akshare_baseline`，B写跨切片复用的正式业务库`ai_quant_sys_tushare`；自动化MySQL测试只用固定`ai_quant_sys_tushare_test`。正式/测试库不含切片编号或执行日期，后续切片不再另建库；已有正式库及数据保留，同名三表不混源。有限真实A/B可比较差异，不要求两个供应商价格逐值相等。

## 6. 分层输入、输出与代码契约

### 6.1 输入A：操作者业务意图

| 字段/CLI | 类型/必填 | 示例 | 规则 |
| --- | --- | --- | --- |
| --provider | akshare/tushare，必填 | akshare | A先选akshare，B再tushare；保留基线显式调用，不自动失败回退 |
| --stock-code | 可重复str | 600519.SH | 原参数保留，B表示明确股票类别；A旧前缀识别的行为单列记录 |
| --etf-code | 可重复str | 510300.SH | B新增显式ETF类别，和股票重复/冲突拒绝；A使用旧stock-code参数传入同一ETF代码，不改其分类算法 |
| --start-date / --end-date | date，均必填 | 2026-09-17/18 | 不取机器当日；start≤end，≤365自然日，未来结束日拒绝；目标日无行情pending不改日 |
| --dry-run | bool，默认false | true | 会真实取数但零写入；离线另用Fake/pytest；显式代码时不为dry-run额外查询停牌 |
| --workers | int，默认1，最大2 | 1 | 原函数允许并发，首轮真实统一1；不得把数量/重试放大为全市场任务 |

总代码数1–10，带SH/SZ/BJ后缀；ETF仅SH/SZ，.OF拒绝且不转换。A原有--missing-only及省略代码行为在C01外层范围校验拒绝，内部旧函数仍可保留测试；C02才开放业务入口。

### 6.2 输入B：自动衍生与执行上下文

| 字段 | 类型 | 来源及规则 |
| --- | --- | --- |
| asset_types | Mapping[code,a_share/exchange_etf] | B由两个明确CLI参数构造；不推断前缀，不要求本卡自动取全名单 |
| 请求日期格式 | YYYYMMDD/ISO日期 | 从业务起止日转换，供应商参数不得越界 |
| price_acquisition、source_adjustment_reference_date | direct/factor_adaptation、date或None | 股票direct，源静态基准未证为None，不写成end_date；ETF factor_adaptation，基准=end_date |
| run_id、接口/抓取时间/指纹 | str/UTC时间 | 系统产生，不让用户填写rebuild字段或版本键 |
| DATABASE_URL、token、服务基址 | 安全配置/注入对象 | 不属于业务参数，不输出值；A无需token；仅固定三种用途库可连接，按来源校验写入目标 |
| max_attempts/request_timeout | 配置，默认3/30秒 | A保留旧重试上限，B同上；不因网络失败无限等待 |

### 6.3 输出A：业务结果

| 字段/结果 | 类型 | 语义 |
| --- | --- | --- |
| CollectionResult.succeeded/failed/pending | int/int/tuple | 沿旧分类；pending不是成功采集，空响应不等于停牌 |
| written_rows | int | 沿旧驱动影响行数，不能当新增行数；dry-run为0 |
| 三表物理数据 | MySQL行 | raw/qfq/bfq同证券日期集合一致；可由旧SQL直接读 |
| 整轮状态/退出码 | success/partial/failed | 0仅全部所选证券真实完成；1有失败、2参数/范围错误或存在pending。A原main的退出差异保留在基线记录，安全包装按此摘要判定 |

### 6.4 输出B：范围与审计

| 字段 | 类型 | 语义 |
| --- | --- | --- |
| provider、interfaces、代码/日期范围 | JSON兼容对象 | MarketBatch.provenance保留实际接口、单位、参数，不能把回退说成主接口 |
| source_interface、price_acquisition、source_reference、snapshot_observed_at | str/str/可空date/UTC时间 | 股票成品基准未知明确标记，不称历史当时可得；ETF另记录factor_hash及公式/目标基准 |
| safe_error_code | str | provider_failed/missing_target_date/batch_validation_failed/persistence_failed等；不输出原异常details |
| 基线/对照记录 | 输出摘要及验收报告 | 明确合成/真实、A/B、读取数量及SQL/hash。仅普通运行摘要，不新增发布、快照或任务状态系统 |

### 6.5 复用接口与拟新增provider

```python
from datetime import date
from typing import Literal, Mapping
from data_ingestion.market_provider import MarketBatch, MarketProvider

class TushareTransport:
    def request(
        self, api_name: Literal['stk_factor_pro', 'fund_daily', 'fund_adj'],
        parameters: Mapping[str, str], fields: tuple[str, ...],
    ) -> Mapping[str, object]: ...

class TushareMarketProvider(MarketProvider):
    def __init__(
        self, transport: TushareTransport,
        asset_types: Mapping[str, Literal['a_share', 'exchange_etf']],
    ) -> None: ...

    def fetch_batch(
        self, stock_code: str, start_date: date, end_date: date,
    ) -> MarketBatch: ...
```

**一行行看它在干嘛：** 继承旧MarketProvider，不新造一套批次对象；transport接受可注入真实HTTP或Fake；asset_types由明确意图构造；fetch_batch保持原签名，使run_collection和旧存储继续消费；返回旧MarketBatch的none/front/back，不向下游泄漏TuShare字段。

TushareTransport在tushare_transport.py实现，request只允许已选三个API，返回已解包的fields/items对象；provider负责逐字段/长度/日期/重复校验。Fake采用同一方法签名。传输失败只抛安全码RuntimeError，不将鉴权请求或原响应拼进异常。

旧 `run_collection(provider,stock_codes,start_date,end_date,*,dry_run,workers=1,accepted_suspended_codes=None)` 的参数顺序保留。`write_projection_batch(rows_by_mode,adjustment_asof)`保持调用形状，日期参数显式扩展为date或None：股票成品源基准未知时为None，ETF传目标日；不能统一把请求end_date冒充源锚点。B provider与transport现已实现；固定源及实际导入差异见源码清单，验收见STATUS。

## 7. 持久化三方对比、字段与计算规则

### 7.1 旧、当前与目标

| 维度 | 固定旧版代码/DDL | 当前工程存量 | C01目标 |
| --- | --- | --- | --- |
| 表 | raw/qfq/bfq，旧脚本直接SQL | 重初始化曾清空源码/SQL；既有正式库可能仍有qs，命名调整不查询或删除它们 | 仅三张旧名BASE TABLE，AKShare临时对照库与TuShare正式库隔离 |
| 键/查询 | qfq/bfq代码+日期主键、日期索引，raw有参考重建结构 | 不继承旧qs发布键 | 每表代码+日期主键、日期索引；直接七列SELECT |
| 值 | 价格20,6、量整数、额24,4；实际writer还写rebuild列 | 不假设当前真实库已具备这些列 | 保留旧列/元数据；volume必要扩大为DECIMAL(24,6)，无JSON行情列 |
| 存取 | 单证券三轨事务UPSERT | 不恢复release/current | 原事务函数、旧物理列；无批次/发布/缺口新表 |

目标新DDL路径 `sql/001_market_daily_tables.mysql.sql`。不执行旧SQL里要求旧库先决表的过程或额外任务表，也不从备份恢复原001–003。同名表已存在则先核对结构/数据，冲突停止，不自动ALTER/DROP/TRUNCATE。

### 7.2 目标DDL与字段字典

以下独立新库DDL按已读旧列定义，A/B都用同一版本。raw完整旧部署未知；不能把该新库定义说成旧库实测。

```sql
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
```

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

```sql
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

三表均无外键/代理ID，不另建证券/发布/补采表。全部逐列类型、可空性、主键/索引以以上三段完整DDL为准；不是只给raw让实施再推导。

| 字段 | 含义及取值 | 复用或差异理由 |
| --- | --- | --- |
| stock_code / trade_date | 后缀代码/交易日 | 原字段、股票ETF共表，不能靠重复mode列替代三表 |
| 四个*_price | 对应表口径OHLC | 保留旧20,6；B在写前显式ROUND_HALF_UP至六位，误差≤0.0000005，量化后零值仍拒绝 |
| volume | 成交量，手，非负 | 原名，改24,6容纳小数；B超过六位非零小数/溢出拒绝，不能取整 |
| amount | 成交额，元，非负 | 原24,4；B千元×1000；超过四位非零小数/溢出拒绝，不隐式截断 |
| pre_close / suspend_flag | 昨收/停牌事实，可空 | 本卡基础请求不要求这些字段；无证据写NULL，不能填0假装事实 |
| data_source | raw实际来源 | A保留真实AKShare来源，B=tushare；不复制qmt默认值 |
| ingested_at / updated_at / refreshed_at | 入库/更新时刻 | UTC写入，沿旧时间字段，不当交易日 |
| turnover_rate | 换手率，可空 | 本卡未取daily_basic，保持NULL不写0 |
| adjustment_asof | 可证实的源复权基准，允许NULL | A沿原实际传参留证；B股票静态基准未证写NULL，ETF必要适配写目标日。不得把请求截止日伪装为成品源基准或权益事件日 |
| rebuild_batch_id | 有限采集批次标识 | 沿旧writer列，不新增批次表；业务幂等依主键/内容，不依随机ID |
| rebuild_source | 来源及口径标签 | A沿旧源；B股票ts_stk_factor_pro_v1，ETF ts_fund_ratio_v1；足以识别直接取数/必要适配，不把两类混成一个投影公式 |
| rebuild_fetched_at | 抓取UTC时间 | 沿旧字段，无凭据 |
| rebuild_fingerprint | 本行规范内容SHA256 | 沿旧字段，Decimal统一序列化；三表对账不以更新时间作相等标准 |
| rebuild_validation_status | valid | 仅有效数据写入；隔离/失败在结果报告，不写0行情占位 |

逐字段说明在实施时落到 `docs/DATA_DICTIONARY.md`，标记“目标/实际已验证”，不新建第二份同名词典。这里没有持久化精确价格JSON、因子表或文件快照；物理精度明确为旧存储契约，不声称无限精度或任意历史版本恢复。

### 7.2.1 每张表为何存在、谁读谁写

| 表 | 必要性 | 写入/读取 |
| --- | --- | --- |
| trade_stock_daily_raw | 原始事实及两类复权对照；沿旧采集事务 | C01 provider→原writer；C02更新事实核对及三轨验收 |
| trade_stock_daily_qfq | 原两个扫描器、ETF/股票K线及相关计算实际消费 | C01直接价格或必要ETF适配写；C03/C04及后续旧SQL读 |
| trade_stock_daily_bfq | 用户要求后复权，旧采集/每日检查三轨之一 | C01写供应商hfq语义；三轨验收/旧每日检查读，不把bfq缩写当raw |

### 7.2.2 逐列物理字典

R/Q/B分别指raw/qfq/bfq，✓为本表实际列，—为不建该列。类型/NULL是目标设计，不是声称已在数据库部署。三表各自使用代码+日期主键，trade_date索引；不设外键/额外唯一键。

| 列名 | MySQL类型 | 可空 | R/Q/B | 字段含义 |
| --- | --- | --- | --- | --- |
| stock_code | VARCHAR(16) | 否 | ✓/✓/✓ | 带交易所后缀证券代码，主键第一列 |
| trade_date | DATE | 否 | ✓/✓/✓ | 交易日，主键第二列；不是抓取时刻 |
| open_price | DECIMAL(20,6) | 否 | ✓/✓/✓ | 本表价格口径的开盘价 |
| high_price | DECIMAL(20,6) | 否 | ✓/✓/✓ | 本表口径的最高价，参与包络校验 |
| low_price | DECIMAL(20,6) | 否 | ✓/✓/✓ | 本表口径的最低价，参与包络校验 |
| close_price | DECIMAL(20,6) | 否 | ✓/✓/✓ | 本表口径的收盘价 |
| volume | DECIMAL(24,6) | 否 | ✓/✓/✓ | 成交量（手），非负，三轨不随价格复权 |
| amount | DECIMAL(24,4) | 否 | ✓/✓/✓ | 成交额（元），仅在输入千元时乘1000 |
| pre_close | DECIMAL(20,6) | 是 | ✓/—/— | 未复权昨收；不能把技术因子接口的不同口径pre_close直接塞入；本卡未取则NULL |
| suspend_flag | TINYINT | 是 | ✓/—/— | 有证据的停牌标记；空响应不能自动记停牌，未取NULL |
| data_source | VARCHAR(32) | 否 | ✓/—/— | 原始行真实来源，不沿用qmt默认值 |
| ingested_at | DATETIME | 否 | ✓/—/— | 首次入库UTC时间，默认CURRENT_TIMESTAMP |
| updated_at | DATETIME | 否 | ✓/—/— | raw更新时间，默认/ON UPDATE CURRENT_TIMESTAMP |
| turnover_rate | DECIMAL(12,4) | 是 | —/✓/✓ | 换手率；本卡最小字段未消费则NULL，不用0代替缺失 |
| adjustment_asof | DATE | 是 | —/✓/✓ | 可证明的源基准；股票成品未证NULL，ETF必要适配为目标日 |
| refreshed_at | DATETIME | 否 | —/✓/✓ | 投影表刷新UTC时间，默认/ON UPDATE CURRENT_TIMESTAMP |
| rebuild_batch_id | VARCHAR(64) | 否 | ✓/✓/✓ | 沿旧有限采集标识，无批次表依赖，不承担主键去重 |
| rebuild_source | VARCHAR(32) | 否 | ✓/✓/✓ | 来源/口径标签，区分股票直接三轨与ETF因子适配 |
| rebuild_fetched_at | DATETIME(6) | 是 | ✓/✓/✓ | 实际抓取UTC时刻；不是历史信息可得时间的证明 |
| rebuild_fingerprint | CHAR(64) | 否 | ✓/✓/✓ | 规范内容SHA256，供回读和幂等对账 |
| rebuild_validation_status | VARCHAR(16) | 否 | ✓/✓/✓ | 仅写valid行；无效数据不造价格占位 |

列数核对：raw18列、qfq16列、bfq16列。价格/量额精度、来源基准、未知值和时间统一遵守本节规则。完整DDL和逐列字典已在卡内，后续DATA_DICTIONARY只同步已落地版本，不能把本卡缺的设计留待实施才猜。

### 7.3 开发前接口替换矩阵（按归档和当前官方契约校准）

详见[接口调查](../reports/C01-tushare-interface-research.md)，本节选型不代表样本实测已过。

| 原来源/计算 | 选定TuShare接口 | 字段/参数及转换 | 决策/核验状态 |
| --- | --- | --- | --- |
| 股票AKShare三次请求 | [stk_factor_pro](https://tushare.pro/document/2?doc_id=328) | ts_code、start_date/end_date；普通OHLC→raw、*_qfq→qfq、*_hfq→旧bfq；量手、额千元×1000；10000行上限 | 必须直接映射，不再daily+adj_factor自算；文档确认且本轮2行字段样本取得，非完整业务验收 |
| ETF原始日线 | [fund_daily](https://tushare.pro/document/2?doc_id=127) | 同代码/日期；OHLC、vol/amount→原列，量手/额千元；5000行 | 文档确认且本轮2行字段样本取得，非完整业务验收 |
| ETF复权 | [fund_adj](https://tushare.pro/document/2?doc_id=199)配fund_daily | 同日匹配因子，2000行；qfq=raw×factor(day)/factor(target)，hfq=raw×factor(day) | 仅限已调查没有可验证成品三轨的能力缺口；不是股票也自算的理由 |
| stock/fund SDK备选 | pro_bar / fund_factor_pro | 不加入本卡默认路线 | pro_bar不是HTTP接口，当前官方源码未对FD执行复权；fund_factor_pro文档仅raw。不得误报ETF直取已成立 |

股票字段映射只转换代码、日期、单位、Decimal及物理精度；必须消费供应商给出的价格，不重算、不重锚。请求只要三轨价格/量额必需字段，不消费接口附带的MACD/其他技术指标替换旧算法。缺任一股票三轨字段或目标日，明确失败/待补，不回退daily+adj_factor。

股票示例直接读close=10、close_qfq=5、close_hfq=20；**实现中不得再计算出5或20**。ETF必要适配才执行本节比值公式，因子缺失/重复/非正拒绝，不填1。工作Decimal精度50位，最后按旧列显式量化；三轨日期与量额一致。

静态股票价格不证明以请求end_date为复权锚点。source_adjustment_reference_date未证时为None、adjustment_asof为NULL，price_acquisition=direct；记录snapshot_observed_at。历史日期查询得到的是当前取得的静态快照，不能称历史当时可得；本卡不以它直接通过点时回测。后续若必须动态目标日复权，先研究现成SDK能力/来源契约，不自行重锚。

归档11月8日曾选股票直接三轨，11月10日因基础行情时效改为因子主路线；本轮按用户最新强制直接原则更新，不继承“只作对照”的旧选择。原归档不修改，决策差异留证。

### 7.4 开发前门禁、事务与快照边界

业务复制/编码前必须完成接口调查/有限只读探测。本轮600519.SH的stk_factor_pro与510300.SH的fund_daily/fund_adj各取得所选两日2行，必需字段齐；字段/可调用性证据及静态基准未知等限制已回填调查报告。完整质量/分页由实现验收继续证明，不以该样本代替。若实际服务出现已验证完整ETF成品接口，必须先更新卡片直接取，不在实现中临时决定。下一步先规格/计划/任务审查，不由字段探测成功自动开工。

HTTP只允许选定三个API；无重定向/暗切源，超时30秒、最多3次。10000/5000/2000分别判饱和并验证翻页或有界拆日期；重复页、单日仍饱和则失败。SDK能力与HTTP成品不能混称。

每证券三轨同事务，失败rollback该证券，其他证券成功单列；dry-run零写入。相同数据重跑业务主键/值不变，允许来源时间刷新，不新造版本对象。

股票静态快照每次更新必须覆盖该证券全部现存qfq日期窗口，避免未知基准的快照拼接；ETF目标基准改变时同样覆盖全部受影响窗口，否则requires_full_reprojection、三轨不写。历史请求不得覆盖更新目标日的最新数据。C02继承此保护，股票仍须直取完整必要窗口，不能又用因子自算代替。

三表是最新可用快照，不是任意历史版本库；股票源基准未知与ETF已知目标基准分开说明。失败保护通过原事务实现，无release/current/不可变档案平台。

## 8. 验收标准与命令

### 8.1 必须通过的行为

| AC | Given / When | Then |
| --- | --- | --- |
| AC-01 / FLOW-01 | 复制固定源码、最小安全适配后跑A | 每文件blob/hash及适配diff可查；原provider/校验/存储测试保留；真实股票/ETF三轨到新库回读，A不通过不能标B完成 |
| AC-02 / MIG-01 | 隔离MySQL按DDL建三表并运行采集 | information_schema核对BASE TABLE/列类型/NULL/主键/索引；旧七列SELECT实际成功，不以对象属性替代 |
| AC-03 / ASSET-01,DIRECT-01 | 股票返回刻意不符合因子公式的三轨值、ETF日线/因子 | 股票逐值等于成品字段且没有daily/adj_factor请求/自算；ETF独立适配；第5节量额正确，类别/OF保护 |
| AC-04 / DATA-01 | 六位量、四位额、循环小数投影、边界溢出 | MySQL Decimal回读符合明确精度，量不截整数，零量化/非法/溢出失败；不放宽原测试 |
| AC-05 / SAFE-01 | 第2/3表故障或批次缺一轨/目标日 | 失败证券三表旧hash保持；另一成功证券可以提交但整轮不是success |
| AC-06 / DATE-01 | 股票源基准未知、部分快照更新、ETF双锚点 | 股票基准NULL不伪造、标非点时历史；部分覆盖拒绝；ETF完整重投影/缺因子保护；不混快照 |
| AC-07 / SEC-01 | import、--help、默认测试、旧库URL、含凭据异常 | 零外部IO；旧库/未知schema在连接前拒绝；日志/摘要/样例中无配置值；异常只安全码 |
| AC-08 / LIMIT-01 | 缺代码/缺起止、>10只/>365日/未来日/自动补缺 | 取数前拒绝，不落库；dry-run会取数但不写，不能叫离线 |
| AC-09 / DATA-01 | 10000/5000/2000上限、重复页、超时/限流 | 拆分/翻页有界，重复或截断失败；最多3次，缺因子不补1，不默认回AKShare |
| AC-10 / SAFE-01 | 同输入两次执行、pending但旧main退出0 | 三表主键/业务值不变；摘要识别pending且不报完整成功；驱动影响行数不作逻辑新增数 |
| AC-11 / MIG-02 | AKShare临时对照库与TuShare正式库隔离；固定测试库；不依赖、不写现存qs | A/B各自跑通；业务SQL只访问三目标表，无新增任务表；原qs与行情不变 |
| AC-12 / DIRECT-01 | 业务开工审查接口调查及三表定义 | 样本契约证据、选定/不选理由、三表完整DDL和逐列字典齐备，未满足不开工，不先写adapter补调查 |

实际回读至少执行：`SELECT stock_code,trade_date,open_price,high_price,low_price,close_price,volume FROM trade_stock_daily_qfq WHERE stock_code=%s AND trade_date>=%s AND trade_date<=%s ORDER BY trade_date ASC`；三表日期集合和第5节数值都要检查。

### 8.2 A、B与离线验证顺序

实施阶段新工具链：`uv sync --frozen`、`uv run pytest -q`、`uv run ruff check src tests`、`uv run ruff format --check src tests`、`git diff --check`。旧源风格差异单列处理，不能为了格式重写算法。首轮生成锁后再以frozen安装验证；编卡阶段不生成锁。

专项离线命令（A/B文件现均已交付）：

```bash
uv run pytest -q tests/data_ingestion/test_akshare_market_provider.py tests/data_ingestion/test_market_collection_cli.py tests/data_ingestion/test_market_row_validation.py tests/test_price_projection_store.py
uv run pytest -q tests/data_ingestion/test_tushare_market_provider.py tests/data_ingestion/test_c01_collection.py tests/data_ingestion/test_db_config.py
```

独立新库/真实网络测试及真实命令分别显式开关 `C01_RUN_MYSQL=1`、`C01_RUN_AKSHARE=1`、`C01_RUN_TUSHARE=1`，默认全关；未配置记NOT_RUN，不当作通过。MySQL测试只接受 `ai_quant_sys_tushare_test`；A真实采集只接受AKShare临时对照库，B真实采集只接受TuShare正式库，测试清理只允许固定测试库，其他库连接前拒绝。配置值不写到命令/报告。

A有限真实入口（安全适配后）：

```bash
C01_RUN_MYSQL=1 C01_RUN_AKSHARE=1 uv run python 'src/data_ingestion/8-原始行情与复权数据采集.py' --provider akshare --stock-code 600519.SH --start-date 2026-09-17 --end-date 2026-09-18 --workers 1
C01_RUN_MYSQL=1 C01_RUN_AKSHARE=1 uv run python 'src/data_ingestion/8-原始行情与复权数据采集.py' --provider akshare --stock-code 510300.SH --start-date 2026-09-17 --end-date 2026-09-18 --workers 1
```

A回读和报告通过后，B将provider改tushare、网络开关改C01_RUN_TUSHARE=1，ETF使用--etf-code 510300.SH；切换到正式业务库`ai_quant_sys_tushare`。报告必须包含实际命令、代码/日期、逐表回读/差异、来源/单位/口径及未覆盖范围。真实服务失败如实记录，不能跳过A改声称迁移通过。

### 8.3 整卡完成条件

A基线、B真实替换及AC相关证据分别落实；六证据记录外层门禁、专属Harness、文件与实际行为、保留旧回归、约束映射、真实/人工剩余项。真实MySQL或任一真实数据源未通过时，整卡未完整交付；可以报告已完成离线部分，不能继承历史339等计数。

## 9. 不做清单

不做自动名单/日历/全市场日更/内部缺口补采（C02），不执行扫描/CSV（C03/C04），不接申万/页面/研究/回测/财务/交易。旧market_gap只作为导入/测试依赖，不承诺业务已可用。

不连接旧库、不复制旧.env/凭据、不写现存qs、不迁移/删除已取行情、不新建发布/补采/审计业务表或不可变文件快照平台；不引入QMT/MiniQMT，不push/部署/定时。任何额外公开类型/配置/表或路径先按技能明确说明，不静默扩展。

## 10. 专属Harness与保护

默认conftest禁socket/HTTP/真实DB；旧provider通过可注入fetcher运行，B通过Fake transport。测试数据仅合成，不提交真实响应、token或数据库配置。

保留原测试：provider、CLI、行校验、price_projection_store及其传递依赖；不删除原失败/事务/负qfq/现金仿射样本。阶段A原行为先留证，安全包装/新范围与B新行为另写针对性测试，不篡改旧fixture来显示通过。MySQL参数化测试查列类型及真实Decimal，不用SQLite模拟类型精度。

源码复制清单须记录旧commit/blob及本地内容hash、原样复制或安全适配、理由；A后B修改分别可审查。四初始文档、任务书、备份只读；STATUS/路线状态按项目纪律同步，旧源码仓库始终只读。

## 11. 交付物白名单

本表是后续实施路径，不代表本轮复制。只创建本卡原料；来源索引可引用§2，不把备份当源码来源。

| 路径 | 动作/必要性 |
| --- | --- |
| `src/data_ingestion/__init__.py` | 原样复制空包；blob e69de29bb2d1d6434b8b29ae775ad8c2e48c5391 |
| `src/data_ingestion/8-原始行情与复权数据采集.py` | 复制后最小安全/范围包装，B接provider；不新增平行采集框架 |
| `src/data_ingestion/market_provider.py` | 原样复制MarketBatch/MarketProvider契约 |
| `src/data_ingestion/akshare_market_provider.py` | 原样复制基线，禁止先改其算法 |
| `src/data_ingestion/market_row_validation.py` | 原样复制校验，B必要Decimal边界补充不得削弱原规则 |
| `src/data_ingestion/price_projection_store.py` | 复制事务/UPSERT；仅Decimal绑定、来源/口径及锚点冲突必要调整 |
| `src/data_ingestion/db_config.py` | 源码结构参考，保留函数签名；安全配置/连接白名单替换，无旧默认值 |
| `src/data_ingestion/market_gap.py` | 原CLI导入依赖，本卡不开放自动模式 |
| `src/data_ingestion/akshare_market_fallback.py` | 原行校验测试依赖 |
| `src/data_ingestion/price_projection_integrity.py` | 原存储测试依赖 |
| `src/data_ingestion/tushare_market_provider.py` | B新增，实现旧provider、股票直接映射及ETF必要适配 |
| `src/data_ingestion/tushare_transport.py` | B新增受控HTTP，requests形态/重试/脱敏可测 |
| `sql/001_market_daily_tables.mysql.sql` | 新库目标三表；仅必要DDL，无旧库先决/任务表 |
| `tests/data_ingestion/test_akshare_market_provider.py` | 复制原测试；blob 6940f64e807e4e13914f5f90ef221bef47058a0c |
| `tests/data_ingestion/test_market_collection_cli.py` | 复制原测试；blob 8b119af1f1b0972b1ffd08d06f2b530536fe80e5 |
| `tests/data_ingestion/test_market_row_validation.py` | 复制原测试；blob 757ef7f754fb06d8723948aa70a87703c768e5dc |
| `tests/test_price_projection_store.py` | 复制原测试；blob 13af086af55f022c991f833fa1d65559085cb6e9 |
| `tests/conftest.py` | 默认离线、src导入及显式真实测试开关 |
| `tests/data_ingestion/test_tushare_market_provider.py` | 新增股票直接映射/禁止自算、ETF适配/满页/非法值/两类隔离 |
| `tests/data_ingestion/test_c01_collection.py` | 新增范围、pending安全摘要、三轨/混合结果、锚点保护 |
| `tests/data_ingestion/test_db_config.py` | 新增旧库拒绝、import零IO、配置脱敏 |
| `tests/integration/test_c01_mysql.py` | 新增真实结构/旧SQL/Decimal/事务/幂等，无网络行情 |
| `tests/integration/test_c01_sources.py` | 新增有限真实AKShare/TuShare探测，分别开关与日期/数量限制 |
| `pyproject.toml`、`uv.lock`、`.env.example`、`.gitignore` | 首卡最小环境/锁和空配置示例，输出/本地凭据忽略 |
| `docs/DATA_DICTIONARY.md` | 新增三表字段/类型/可空/键/索引/来源与必要差异；不附加平台表 |
| `docs/reports/C01-tushare-interface-research.md` | 开发前接口选型/归档依据/有限样本证据，未闭环不实施 |
| `docs/reports/C01-source-import-manifest.md` | 源码/测试逐文件hash与A安全适配、B业务改造差异 |
| `docs/reports/C01-market-bars-acceptance.md` | A/B/对照及六证据，逐条关联约束/AC |
| `README.md`、`docs/STATUS.md`、`docs/raw-materials/README.md` | 真实操作/状态，C01未过不标完成 |
| `specs/001-collect-market-bars/spec.md`、`specs/001-collect-market-bars/plan.md`、`specs/001-collect-market-bars/tasks.md` | 下游规格/计划/任务，不在本轮生成 |
| `specs/001-collect-market-bars/research.md`、`specs/001-collect-market-bars/data-model.md`、`specs/001-collect-market-bars/quickstart.md` | 下游差异、模型和验证设计 |
| `specs/001-collect-market-bars/contracts/market-collection.md`、`specs/001-collect-market-bars/checklists/requirements.md` | 契约及要求检查 |

本卡不要求原market_volume_contract独立量推断模块，也不导入对应独立测试：当前provider使用自己的明确接口单位；不因旧文件存在就复制。本轮核读该文件及测试仅用于确认这一取舍。

**DoR自检：** 一张具象卡、11节、三图、真实源码与签名、混合数值样例、分层字典、约束承接、三表完整DDL、接口文档选型、验收及路径齐备，有限字段探测已留证，股票源静态基准未知按明确NULL/非点时限制处理。可进入规格/计划输入审查，不能越过任务审查直接开工，也不是功能交付或完整真实验收。

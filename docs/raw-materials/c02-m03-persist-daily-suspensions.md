# C02-M03：按日持久化已确认停牌事实（原料卡）

> 模式：slice；日期：2026-11-26；状态：原料卡已获用户确认，规格/计划/任务已生成待审查；实施与实测 NOT_RUN。
> 一张卡完成一个闭环：正向确认全天停牌 → 在行情保留范围内入库 → 按证券、日期查询 → 日更与补缺复用。
> 上游：[任务书](../PROJECT_BRIEF.md)、[技术方案](../TechnicalSolution.md)、[C02-M02](c02-m02-verify-market-increments.md)。下游使用 numi-slice-dev：规格、澄清、计划、任务审查、实施、验收。
> 用户已确认：数据库管理每日状态；只对已确认停牌写记录；起始范围与行情历史一致；接受本卡并推进规格/计划/任务。本卡的表名、字段和恢复细则是已确认设计，尚非已实施事实。用户另批准在当前工作区编制本轮文档，等C02全市场优化收口后统一审查合主干，不自动提交或合并。

## 1. 这一节做什么

**给行情账本加一本薄薄的“停牌登记簿”：只有当天确实全天停牌才登记，普通交易日不占一行。** 价格仍在原有三表中，停牌日不伪造K线。

```mermaid
flowchart LR
    S[TuShare suspend_d 正向证据] --> C[日期、资产和范围校验]
    P[现有三轨行情与保留起点] --> C
    C --> T[trade_security_daily_suspension]
    T --> U[C02 日更与历史缺日判断]
    T --> G[有限采集入口与补缺查询]
    T --> Q[按证券、日期的只读SQL管理]
    U --> R[运行报告：摘要与错误]
```

数据库回答“哪只证券哪天有何停牌证据”；报告回答“这次执行做了什么”。状态表不保存请求失败、待补队列或每日全市场正常状态。不存在记录表示没有已持久化的有效停牌证明，不表示正常交易。

## 2. 为什么这么设计

### 2.1 已物理读取的基准

本卡以当前已迁移代码为直接维护基准，不重新复制固定旧仓库，也不连接旧库。固定旧版本及已有AKShare来源证据沿C01清单保留，本轮没有重新运行AKShare。

| 文件/真实接口 | 当前行为 | 本卡必要改动 |
| --- | --- | --- |
| `market_update.py::_stored_dates/_stored_dates_batch` | 读取三轨实际价格日期；停牌分支返回suspended和审计字段 | 保留价格日期语义，额外读取准确日期停牌事实；确认后成功落库才报持久化完成 |
| `market_universe.py::_suspended_codes` | 按日取股票停牌，拒绝5000行饱和和重复代码 | 复用验证规则及同日响应，不新增逐证券扇出 |
| `market_universe.py::_full_day_suspension/_full_day_suspensions_in_range` | 单证券单日/有界区间正向确认；空不算停牌 | 接入统一确认记录，保留既有请求与区间预算 |
| `market_daily_batch.py::DailyMarketCache.batch_for` | 确认停牌日期可解释缺行情，不补价格 | 继续携带证据，但报告不能替代入库 |
| `market_gap.py::find_missing_market_codes(target)` | 可能用较早raw末行suspend_flag排除目标日缺口 | 改为准确target日期的数据库证据，不沿用旧日标记 |
| `8-原始行情与复权数据采集.py::get_latest_suspended_codes(stock_codes)` | 仅按最新raw行取标记；main传给有限采集 | 内部调用改用准确end_date；旧无日期调用不得作为停牌证明 |
| `sql/001_market_daily_tables.mysql.sql` | raw有suspend_flag，三表OHLC/量额NOT NULL，qfq/bfq无停牌列 | 三张价格表DDL和列语义不变 |
| `sql/002_sw_industry_members.mysql.sql` | trade_stock_status按stock_code存名称/行业，无日期 | 不复用为日状态表 |

路径均相对于仓库；上述Python文件在 `src/data_ingestion/`。另读取两中文扫描器qfq SQL及`sector_market_data.py::compute_member_statistics`，确认它们依赖有效价格；本卡不向其插入空价格行。

### 2.2 两种方案与选择原因

价格表状态行需要改变NULL约束、日期覆盖、三轨和所有价格消费者；独立稀疏表只增加每日事实存取与补缺接入。用户已接受后者方向。本卡仅新增一张事实表和一个最小存取模块，不引入状态平台、队列、后台任务或新行情库。

### 2.3 三个具体工程陷阱

1. **日期错位**：最新raw的停牌标志很容易被误当成今天仍停牌，静默漏补复牌日。所有有效读取必须匹配完整`stock_code + trade_date`，前一天证据不得解释后一天。
2. **稀疏起点误判**：第一条停牌记录通常晚于第一条行情，强行让两表MIN日期相等会造假。比较的是允许保留的历史下界；只在同证券行情起点及以后登记，不补正常日或为对齐MIN而造记录。
3. **空响应和更正混淆**：超时、限流或空结果若清掉旧事实，会把不可用来源误当复牌。只允许正向确认新建记录；撤销或冲突只能更新既有记录，且要有明确新证据。实际价格存在与停牌冲突时，读服务返回冲突，不排除缺口或宣称行情可用。

## 3. 执行前置条件与停机准则

### 3.1 上游架构约束承接表

| 来源/要求 | 落地内容 | 验收证据 |
| --- | --- | --- |
| 任务书：一次一个能力，原料卡后走切片流程 | 本卡仅每日停牌事实，不继续M02重构 | 白名单与任务审查 |
| 任务书/技术方案：旧表字段优先，避免多表平台 | 原三表及trade_stock_status不改；确因无日期且价格非空新增一张稀疏事实表 | 旧SQL回归、DDL差异 |
| 用户本轮：只确认停牌才写，历史起点与行情一致 | §7范围和仅正向新建规则 | 边界与行数测试 |
| 技术方案：股票和ETF保留，来源直接数据优先 | 股票复用suspend_d；ETF仍采集/扫描，但没有已验证ETF停牌证据时不生成停牌记录 | 股票正例、ETF未知反例 |
| 技术方案：不伪造零价/昨收，单位复权不变 | 状态独立于三轨价格和扫描可用性 | 三表内容不变、旧算法回归 |
| 任务书：独立正式/测试库，不访问旧库 | 新DDL仅显式应用；物理断言库名；测试只清自身新建对象 | MySQL身份及清理保护 |
| 技术方案：共享200次/分钟、重试计次 | 复用现有transport限流，不新增独立请求器；优先用已取得证据 | 离线请求计数及真实未运行说明 |
| 任务书：默认离线、凭据不输出、真实执行有限单独授权 | 无新配置和依赖；来源/数据库实测各自留证 | 脱敏、零IO测试 |
| 保留Web、两个扫描器、每日入口，驾驶舱只读 | 本卡不改算法、页面、CLI参数；只接线既有采集和补缺 | 现有回归、白名单 |

**范围变化说明**：M02规格的“不增表字段”继续适用于M02。本卡是用户提出新持久化需求后的独立维护卡，不回写M02为已验收，也不借新表修复M02计数失败。新表具体结构须随本卡审阅。

### 3.2 进入与停止

开发前审阅本卡，通过numi-slice-dev生成并审查任务。M02现有T016结果为11 passed、1 failed；本卡不消除该失败。正式迁移、真实来源、历史补录分别授权，不因文档或离线测试成功自动执行。

同名已有表结构不符、三轨非空起点不一致、首次行情基线未完成、来源冲突或无法证明日期/资产时，对应证券返回pending或conflict，保留数据，不自动建替代表、不任取起点、不自动清库。

## 4. 依赖与被依赖

串行维护：C01三轨与连接边界、C02已迁移的停牌证据 → C02-M03 → 日更/补缺读取。本卡没有新全局平台依赖；与M02共享编排文件，不安排并行修改。

股票证据来自现有TuShare链；AKShare有限采集可读取同日已持久化证据，但不把AKShare空行情当停牌，不自动切源。官方[每日停复牌说明](https://tushare.pro/document/2?doc_id=214)列出S/R及日内时间字段；本卡沿现有实现仅将S且时间段为空视为全天停牌，要求完整字段与有效日期。官方说明不是用户中转服务已通过实测的证明。ETF不套用股票接口资格。

## 5. 功能与交互

### 5.1 贯穿实例（全部为合成测试数据）

证券`600519.SH`三轨最早有效行情均为`2021-11-26`，本次目标`2026-11-26`。验证后的suspend_d包含该代码在`2026-11-25`和`2026-11-26`的S记录、时间段为空；三轨这两日都没有价格。

| 输入事实 | 结果 |
| --- | --- |
| 11-25、11-26两条正向证据 | 新表恰好2行；价格表新增0行 |
| 同一证据重试 | 主键仍2行，首次确认时间保留 |
| 2021-11-25停牌证据 | 早于行情下界，不写入 |
| 11-27缺行情但只有11-26证据 | 不排除11-27缺口 |
| `510300.SH`只有基金空行情 | 不新增状态，仍待核查 |

```mermaid
sequenceDiagram
    participant U as 既有日更
    participant S as 停牌存取服务
    participant D as 同一个项目数据库
    U->>D: 分组读取三轨起点与准确日期行情
    U->>S: 本轮已验证的股票停牌证据和目标范围
    S->>D: 断言库名，核对范围、既有状态和价格冲突
    alt 正向证据且无行情冲突
        S->>D: 单证券事务UPSERT稀疏事实
        D-->>S: commit
        S-->>U: 已持久化，可按同日解释缺行情
    else 范围/基线/冲突不满足
        S-->>U: pending或conflict，不伪造价格
    end
    U->>S: 下次按准确证券、日期查询
    S->>D: 读取事实并排除实际行情冲突
    S-->>U: confirmed / absent / revoked / conflict
```

### 5.2 三段处理

1. **推导范围**：用户仍只操作现有日更目标、代码和执行开关。系统读取同证券三轨历史下界，结合原请求上界及已验证证据日期截取；不额外扫全历史停牌。
2. **核验与写入**：按日复用市场证据；先读已有状态，正向确认才新建；新建前查询该日三轨是否已有任一有效行情，有则返回冲突不新建。数据库失败不得只在报告写suspended冒充落库成功。
3. **统一读取**：日更、历史缺日和补缺按准确日期批读。确认停牌解释的是无价原因，不增加价格日期集合，不推进价格cursor。目标停牌且持久化成功可报suspended；还有其他未解释缺日则仍pending。

伪代码：

```text
context = 从既有请求、交易日历、同证券三轨起点衍生范围
stored = 按代码分组批读范围内有效事实
for 每只证券已有正向证据:
    若无已完成行情基线或起点不一致: pending，不登记
    evidence = 限定在行情下界到本次目标日之间
    检查准确日期价格与证据冲突
    单证券事务保存证据；失败保留旧记录并报告pending
merge 已持久化证据到缺日解释，不改变价格库存日期
return 数据库提交结果及未完成原因；报告仅作摘要
```

## 6. 接口与契约

### 6.1 分层数据字典

**输入A：操作者/调用方业务意图，复用既有请求，不增加CLI选项。**

| 字段 | 类型/必填 | 示例 | 规则 |
| --- | --- | --- | --- |
| target_date | date/是 | 2026-11-26 | 同现有日更，不用运行当天替代 |
| securities | tuple[str,...]/是 | 600519.SH | 既有名单范围，不扩大到来源响应全部代码 |
| dry_run | bool/是 | true | 预览不写库，不额外查停牌来源 |

**输入B：系统衍生上下文，无需用户填写。**

| 字段 | 类型 | 示例与约束 |
| --- | --- | --- |
| history_start | date或None | 同证券三轨非空且一致的MIN日期；None禁止写 |
| observed_at | UTC datetime | 取得这次正向证据的时间，不是源端修订序号 |
| source | str | ts_suspend_d_v1，固定白名单 |
| confirmed_days | tuple[date,...] | 验证后的准确交易日，不跨日延续 |
| asset_type | str | a_share；ETF没有证据不确认 |

**输出A：可用业务结果。**

| 字段 | 类型 | 意义 |
| --- | --- | --- |
| confirmed_days | tuple[date,...] | 已落库且无价格冲突，可解释这些日子的无价 |
| unresolved_days | tuple[date,...] | 无证据/基线或范围问题，不能排除缺口 |
| conflict_days | tuple[date,...] | 已有价格与停牌冲突，不宣称正常或停牌 |

**输出B：运行证据。**

| 字段 | 类型 | 意义 |
| --- | --- | --- |
| inserted_count / updated_count | int | 新增/更新记录数，不是行情数 |
| unchanged_count | int | 幂等重放数 |
| reason | str或None | history_baseline_unavailable、history_start_mismatch、suspension_store_failed等脱敏原因 |

### 6.2 拟定最小内部接口

```python
@dataclass(frozen=True)
class ConfirmedSuspension:
    stock_code: str
    trade_date: date
    source: str
    observed_at: datetime

@dataclass(frozen=True)
class SuspensionWriteResult:
    confirmed_days: tuple[date, ...]
    unresolved_days: tuple[date, ...]
    conflict_days: tuple[date, ...]
    inserted_count: int
    updated_count: int
    unchanged_count: int
    reason: str | None

def persist_confirmed_suspensions(
    facts: tuple[ConfirmedSuspension, ...], *, target_date: date
) -> SuspensionWriteResult: ...

def read_confirmed_suspension_dates(
    codes: tuple[str, ...], start_date: date, end_date: date
) -> dict[str, frozenset[date]]: ...
```

**一行行看它在干嘛**：`ConfirmedSuspension`把证券、发生日、证据来源和取得时间绑定；日期不由写库时钟代填。`SuspensionWriteResult`分开落库成功、未知和冲突，不用一个布尔值掩盖部分失败。保存接口内部查询行情下界，不信任外部传入更早起点；单批可含多证券但每证券独立事务。读取接口要求日期范围，返回只包含有效且无价格冲突的确认日；缺表/读取失败显式报错，不返回假空集合。用本模块内部小函数处理既有行撤销/冲突，不提供无证据的任意状态写入口。

## 7. 字段与规则

### 7.1 三方物理结构对比

| 对象 | 已知旧/当前结构 | 本卡目标 |
| --- | --- | --- |
| 三轨价格表 | 当前DDL raw18列、qfq16列、bfq16列；(stock_code,trade_date)主键，价格/量额非空 | 原DDL及写入契约全部保留；不新增停牌占位行 |
| trade_stock_status | 当前DDL仅stock_code、stock_name、sector_1、sector_2，stock_code主键 | 保留，不借名称充当日状态 |
| 每日停牌事实 | 本轮未连接数据库；不能声称正式库不存在同名表。旧版是否另有日表未在本卡重新证明 | 拟新增trade_security_daily_suspension，应用前查同名对象物理结构，冲突即停 |

完整未修改价格DDL引用`sql/001_market_daily_tables.mysql.sql`，证券维表DDL引用`sql/002_sw_industry_members.mysql.sql`；本卡不另抄一份可能漂移的价格结构。新表拟DDL如下：

```sql
CREATE TABLE trade_security_daily_suspension (
  stock_code VARCHAR(16) NOT NULL,
  trade_date DATE NOT NULL,
  evidence_status ENUM('confirmed','revoked','conflict') NOT NULL,
  evidence_source VARCHAR(32) NOT NULL,
  first_confirmed_at DATETIME(6) NOT NULL,
  last_observed_at DATETIME(6) NOT NULL,
  resolution_reason VARCHAR(64) NULL,
  PRIMARY KEY (stock_code, trade_date),
  KEY idx_suspension_date_status (trade_date, evidence_status)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
```

| 列 | 业务约束 |
| --- | --- |
| stock_code | 带交易所后缀，代码/资产身份校验，不新增名称冗余 |
| trade_date | 精确有效交易日；无跨日推断 |
| evidence_status | 新建仅confirmed；revoked/conflict只更新先前确认生成的行，不批量创建其他状态 |
| evidence_source | 固定适配器标签，不存URL、token或整份API响应 |
| first_confirmed_at | 首次正向确认的UTC时间，重放保留 |
| last_observed_at | 最近接受证据的UTC观察时间；不冒充源端版本或历史时点真相 |
| resolution_reason | confirmed为空；撤销/冲突保存稳定原因码，不含敏感原文 |

没有外键依赖三张价格表，因为停牌日本来没有对应价格行；没有正常日行、资产×日期笛卡尔积或单独查询视图DDL。

### 7.2 起点、上界与规模

- 对每证券，三轨非空MIN日期相等时记为`history_start`；不相等返回history_start_mismatch，不取min/max掩盖差异。
- 允许写入范围为`[history_start, target_date]`中的已确认交易日。目标可能晚于最后一根K线，这是日更停牌登记的正常情况；不能用MAX价格日挡住当天停牌。
- 首次尚无历史行情的证券不登记、不倒追；首轮基线成功后，在同一明确请求范围内已有证据可再登记。没有基线时不新建起点控制表。
- 每证券最早停牌记录可以晚于history_start；这不违反范围一致。规模上界是该范围内被确认过停牌的证券日键数（含极少更正记录），不随普通交易日填满。
- 不启动一次性全市场五年停牌补录；仅消费本次日更/有界缺日核验实际取得的证据。历史覆盖尚未核验就明确不完整，不能因新表存在宣称历史停牌已齐。
- 不自动删除旧行情或新状态；本项目目前无批准的历史裁剪操作。若未来变更行情保留范围，须在同一受审维护中处理范围外状态，不能由每日任务偷偷清理。

### 7.3 幂等、更正、冲突和失败

同主键确认重试只更新更晚的观察时间，首次时间不变；相同时间/证据零变化。较旧观察不得覆盖较新更正；同一观察时间出现矛盾拒绝。观察时间只防本地乱序，不保证供应商跨请求原子快照。

当日R或明确非全天停牌记录只有在响应身份/日期完整验证后才可撤销该日既有确认；别日复牌不撤销历史停牌。空、超时、重复、饱和响应都不能撤销。日内停牌不新建全天停牌记录。

三轨任一有效价格存在且该日有停牌证据：新确认不入库并返回conflict；既有确认改为conflict保留证据。读取有效停牌时同时检查准确日期价格，不能仅凭状态字段排除缺口。独立行情writer并发提交可能晚于停牌事务，因此不宣称两类写入已经全局串行；读取侧冲突检查必须兜底，测试用双连接构造该情况。原三轨writer与扫描质量门禁不因此放宽。

每证券事务失败回滚该证券的状态变更，不改价格。正常日更价格提交后若状态写入失败，保留已提交价格事实并报告状态持久化未完成；不假装跨两事务全回滚。没有新停牌且没有存储读取需要时不强制空写。状态表缺失/不可读时，受影响的停牌解释路径pending，不回退到旧raw末日标记。

### 7.4 管理查询与接入

按日期查询：`SELECT stock_code,trade_date,evidence_status,evidence_source,last_observed_at FROM trade_security_daily_suspension WHERE trade_date=%s ORDER BY stock_code`。按证券历史查询使用主键范围。

代码中只允许统一读服务提供“已确认且无冲突”的集合。C02在股票无价路径读取准确日期缓存；新增正向证据先写后报告。`market_gap`以target日期读集合，删除较早raw标志排除逻辑。有限采集内部调用同日读服务，旧`get_latest_suspended_codes`保留可调用签名但未提供目标日时返回空集合，不能继续凭旧日标志确认停牌；内部main传入end_date。保留旧函数名只为兼容导入，不保留错误的跨日推断。

历史缺日逐日核对，不因一个目标日停牌就解释整个区间。SQL按至多100证券一组并带日期范围，禁止每证券重复读取同一天的市场停牌源。数据库保存不引入额外来源请求；读取缓存减少请求的幅度尚无实测结论。

## 8. 验收标准和必须测试

所有项目状态均为 **NOT_RUN**，以下是验收设计，不是通过证据。

| 场景 | 必须断言 |
| --- | --- |
| 合成两停牌日+20正常交易日 | 状态恰好2行，价格0条新增，正常日不占位 |
| 起点边界 | 前一日拒绝、起点当日接受；三轨起点不一致和全空各自pending |
| 目标日晚于最后行情日 | 目标日正向停牌允许登记，不被价格MAX截掉 |
| 幂等与乱序 | 相同键重试不增行，首次时间不变，旧观察不能覆盖新更正 |
| 源边界 | S全天正例；R、日内、未知、错误代码/日期、ETF空行情不新建确认 |
| 精确日期 | 11-26确认不能解释11-27；旧raw suspend_flag=1不能排除新日缺口 |
| 失败恢复 | 状态写失败不报已持久化；报告删除后可从数据库恢复停牌解释 |
| 更正 | 空/失败保留确认；准确当日明确复牌或日内证据撤销原确认，无新键 |
| 价格冲突 | 新冲突零新增；已有确认失效；读侧发现并发价格后不返回confirmed |
| 下游兼容 | 三轨旧SQL/Decimal/行数不变，扫描不新增K线、不宣称可扫描 |
| 分组复用 | 100只同日复用一次市场证据，不额外发100次单证券请求 |
| 真实MySQL隔离 | 物理库名断言、PK/索引/UTC、幂等、回滚、第二连接冲突，已有无关表保留 |

真实来源有限契约验证须另经明确范围授权：只读一个指定交易日、最多2只股票对应记录及基金负例，不启动全市场采集；如果该日没有适合证据，就如实记未覆盖，不伪造真实正例。来源错误/业务429立即遵循共享退避和预算，不能判PASS。

## 9. 边界与停止条件

不改变复权、行情单位或计算算法；不造状态K线；不扩展ETF来源；不更改扫描/行业统计算法或页面；不建通用同步状态平台、队列或定时器；不新增CLI和配置键；不自动追溯五年停牌、建正式表、裁剪历史或执行扫描。

本卡只保护准确日期的停牌事实，不保证覆盖所有历史修订，也不构建过去“当时知道什么”的时点回测库。M02计数失败保持独立开放。进入实施仍须完成规格、计划、任务审查；文档审阅不代表外部执行授权。

## 10. 专属 Harness

拟用合成fixture：`tests/fixtures/c02/daily_suspensions.json`，含§5实例、范围外、重复/乱序、ETF、价格冲突和来源失败。默认禁网络/数据库，复用`tests/conftest.py`开关隔离。

实现后计划命令（当前不运行）：

```bash
.venv/bin/python -m pytest -q tests/data_ingestion/test_market_suspension_store.py tests/data_ingestion/test_market_update.py tests/data_ingestion/test_market_gap.py tests/data_ingestion/test_c01_collection.py tests/data_ingestion/test_market_collection_cli.py
.venv/bin/python -m pytest -q
.venv/bin/ruff check src/data_ingestion/market_suspension_store.py src/data_ingestion/market_update.py src/data_ingestion/market_gap.py 'src/data_ingestion/8-原始行情与复权数据采集.py' tests/data_ingestion/test_market_suspension_store.py tests/data_ingestion/test_market_gap.py tests/data_ingestion/test_market_update.py tests/data_ingestion/test_c01_collection.py tests/data_ingestion/test_market_collection_cli.py tests/integration/test_market_suspension_mysql.py
git diff --check
```

相同白名单再执行`ruff format --check`。真实MySQL计划命令为`C01_RUN_MYSQL=1 .venv/bin/python -m pytest -q tests/integration/test_market_suspension_mysql.py`；fixture必须在连接前使用测试配置、连接后断言`ai_quant_sys_tushare_test`，并拒绝占用已有同名测试对象。仅清理本次创建的对象，不能要求或清空整个测试库。真实来源与正式迁移不属于上述离线命令。

## 11. 交付物清单

以下是未来tasks的确切白名单，本轮仅新增本卡及更新STATUS；不据清单宣称文件已实现。

| 路径 | 交付内容 |
| --- | --- |
| `docs/raw-materials/c02-m03-persist-daily-suspensions.md` | 唯一原料卡 |
| `src/data_ingestion/market_suspension_store.py` | 最小事实写入/准确日期读取/冲突处理 |
| `sql/005_security_daily_suspension.mysql.sql` | 新表完整DDL，显式应用，无DROP/ALTER旧表 |
| `src/data_ingestion/market_update.py` | 已确认证据先持久化，日更/历史缺日复用 |
| `src/data_ingestion/market_gap.py` | 准确target日期查询替代旧日标记 |
| `src/data_ingestion/8-原始行情与复权数据采集.py` | 有限入口按end_date使用持久化事实 |
| `tests/data_ingestion/test_market_suspension_store.py` | 事实、范围、幂等和失败测试 |
| `tests/data_ingestion/test_market_update.py` | 编排持久化/恢复/无请求放大 |
| `tests/data_ingestion/test_market_gap.py` | 停牌日期与缺口区分 |
| `tests/data_ingestion/test_c01_collection.py` | 有限采集兼容保护 |
| `tests/data_ingestion/test_market_collection_cli.py` | end_date接线及参数兼容 |
| `tests/fixtures/c02/daily_suspensions.json` | 合成证据实例 |
| `tests/integration/test_market_suspension_mysql.py` | 隔离MySQL及双连接冲突 |
| `docs/DATA_DICTIONARY.md` | 新表物理字典及真实验证状态 |
| `docs/reports/C02-M03-daily-suspensions-acceptance.md` | 分开离线/真实结果与未完成项 |
| `docs/raw-materials/README.md` | 后续登记C02维护卡依赖，非本轮重规划 |
| `docs/STATUS.md` | 当轮证据、限制和下一步 |

SpecKit目录固定为`specs/012-persist-daily-suspensions/`，包含`spec.md`、`plan.md`、`tasks.md`、`research.md`、`data-model.md`、`quickstart.md`、`contracts/daily-suspensions.md`、`checklists/requirements.md`；生成前核对路径占用，存在异任务则停下，不覆盖。2026-11-26用户确认后该目录已生成，后续已实施但未提交。SpecKit脚本显式指定该目录并使用NO_PERSIST；2026-11-27只读核对共享feature指针为`specs/008-backfill-sector-windows`，本卡不修改该指针。

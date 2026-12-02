# C05｜同步申万一二级分类与成员（原料卡）

> **模式：** `numi-atomic-requirements` / `slice`；本轮只编卡，尚未实施或验收。  
> **固定旧版：** `ai_quant_sys@bb0f96d493f6634a08a21750d96bcdd606231926`；仅本机选择性复用，不推定公开分发许可。  
> **前置：** C01 功能交付已验收；C02–C04 功能与安全交付已验收，目标日覆盖仍为 `partial`。  
> **待证契约：** 用户中转服务对 `index_classify`、`index_member_all` 的权限、分页、历史覆盖、字段和分类版本尚未实测；本卡不把官方文档当成运行证据。

## 1. 这一节做什么

C05 像一份有日期的行业通讯录：先确认行业叫什么、上下级是谁，再记录每只股票何时进入或退出，供后面的板块计算按日期找成员。

```mermaid
flowchart LR
    A["C01 股票代码与名称"] --> C["C05 分类与成员"]
    B["AKShare 基线 / TuShare 申万接口"] --> C
    C --> D["旧 trade_stock_status 当前分类读取"]
    C --> E["有日期的成员读取"]
    E --> F["C06 行业行情与成员统计"]
    E --> G["C12/C13 研究候选"]
    F --> H["C07/C08 板块轮动"]
```

本卡只交付**申万 2021 一级、二级目录及股票成员身份**。C06 负责行业日线和涨跌家数等统计；这里不计算行业指数、不生成页面快照。ETF 不当作申万股票成分，ETF 与行业映射由 C12 核实。

## 2. 为什么这样设计

### 2.1 旧系统真实做法

已物理读取固定旧版 [industry_meta.py](https://github.com/LLeung49/ai_quant_sys/blob/bb0f96d493f6634a08a21750d96bcdd606231926/src/morning_conference/sector_rotation/industry_meta.py)（blob `441e794bd33308aae90c5e5c7e742ba3aec0e9db`）、[旧单测](https://github.com/LLeung49/ai_quant_sys/blob/bb0f96d493f6634a08a21750d96bcdd606231926/tests/test_industry_meta_akshare.py)（`1dbec775f93b01048ee5b05185b0d2d5ca6ea1d7`）、[行业构造消费者](https://github.com/LLeung49/ai_quant_sys/blob/bb0f96d493f6634a08a21750d96bcdd606231926/src/morning_conference/sector_rotation/sector_index_builder.py)（`af99be89ead49930cacf3b42e9d5ce45326f958f`）及[每日脚本](https://github.com/LLeung49/ai_quant_sys/blob/bb0f96d493f6634a08a21750d96bcdd606231926/src/morning_conference/sector_rotation/2-run_data_daily.py)（`ba0202ab47c7f6e385db776d7d851754c9ed998f`）。

旧 `fetch_sw_classification_from_akshare()` 调 `sw_index_second_info()`，要求 `行业代码/行业名称/上级行业`，然后对每个二级代码调用 `index_component_sw(symbol=...)`，要求 `证券代码/证券名称`。代码将六位证券号推断成 `.SH/.SZ/.BJ`，遇一只股票被映射到两个不同二级行业即报错。`upsert_stock_status()` 只写 `trade_stock_status(stock_code, stock_name, sector_1, sector_2)`；`list_sectors_from_db()`、`get_sector_member_codes()`、`get_industry_map()` 和 `list_all_stocks_with_sector()` 均按**名称和当前列**读取。旧每日脚本仅在 `--refresh-meta` 时刷新分类；行业构造脚本使用当前成员重算历史日线，这存在历史成员穿越风险。旧测试的 `000998.SZ→农林牧渔/种植业` 等是固定 fixture，不能当作当前真实归属。

### 2.2 迁移原因与必要改动

先用固定旧代码和有限 AKShare 样本跑通基线，再以 TuShare [申万分类](https://tushare.pro/document/2?doc_id=181) `index_classify(level=L1/L2, src=SW2021)` 和[分级成员](https://tushare.pro/document/2?doc_id=335) `index_member_all` 直接取得已有事实，避免迁移后继续逐行业抓取并自行猜层级。官方文档说明成员接口默认 `is_new=Y`、单次最多 2000 行；因此当前成员和历史成员必须分别请求、校验和标识。第三方中转是否支持这些参数仍须有限实证。

必要改动只有三项：保留旧表当前列供旧 SQL 读取；以指数代码稳定标识一级/二级行业而不只靠名称；为 `in_date/out_date` 增加最小历史成员存储和时点读取。**旧 AKShare 当前快照没有有效期**，不能补造历史日期；也不把申万 2014 与 2021 归属拼接。

**已确认的环境适配（2026-11-24）：** 本地 `akshare==1.20.45` 不含旧调用 `sw_index_second_info()`，但有返回同名三列的 `index_second_info_sw()`。用户确认在本卡 `src/data_ingestion/sw_industry_source.py` 提供旧方法名的最小兼容包装，旧算法和 SQL 不变；真实 AKShare 基线仍须单独跑通。

### 2.3 三个容易出错的点

1. **默认只取最新成员。** 不显式核验 `is_new` 就会把今天成员用于旧日回放，候选与广度静默漂移。接口适配必须显式请求当前及历史范围，审计每个成员的纳入/剔除日期；历史不完整时按日期拒绝返回“已覆盖”。
2. **名称不是稳定主键。** 旧表按行业名称查询，改名或 2014/2021 同名异码会误合并。持久化用 `SW2021 + index_code` 和父代码做身份，旧 `sector_1/sector_2` 仅作当前读取投影；同日多归属、父子不一致必须失败保旧。
3. **页满及空响应被当作完整。** `index_member_all` 文档单次上限 2000；满页或中转返回空字段可能让大量成员被清空。按明确行业代码分片并验证页数/唯一键/覆盖，无法证明完整时不覆盖既有有效数据；共享限流预算按全部接口和进程每分钟 200 次保守设计，重试计入、429 退避。

## 3. 前置条件、约束承接与停止准则

### 3.1 上游架构约束承接表

| 来源 | 强约束 | C05 承接与验收证据 | 例外 |
| --- | --- | --- | --- |
| `PROJECT_BRIEF.md` 实施顺序 | 固定旧源→AKShare 基线→TuShare 对照；单卡后才进入 `numi-slice-dev` | 固定 blob、有限基线报告、对照报告分阶段留证 | 无 |
| `TechnicalSolution.md` §2、§5 | 现成申万分类/成员直接取数 | `index_classify`/`index_member_all` 真实有限调用的字段、权限、分页报告 | 无 |
| `TechnicalSolution.md` §2 | 旧实际表名和字段优先，不以对象属性冒充 SQL 兼容 | `trade_stock_status` DDL、旧四个读取 SQL 在独立测试库通过 | 无 |
| `PROJECT_BRIEF.md` 数据与安全 | 只用独立项目库；不连旧库；凭据不回显；默认离线 | 配置与连接目标核验、脱敏报告；真实网络单列 | 无 |
| `TechnicalSolution.md` §5 与路线图 | 层级、版本、有效期和来源可解释；当前不冒充历史 | 有效区间查询、冲突/缺口测试、来源和分类版本审计 | 无 |
| 用户中转限制 | 全接口、跨并发保守共享 200 次/分钟；限流重试计数 | 有界请求测试、共享节流及业务码 429 退避验证 | 无 |

### 3.2 进入及停止

进入实施前核实当前正式库 `trade_stock_status` 的真实 `SHOW CREATE TABLE`、索引、已有行和下游读取 SQL；本卡仅据固定旧源码确认**消费列**，没有声称旧库物理 DDL 已验证。核实中转对两个 TuShare 接口的返回模式、`SW2021` 参数、`is_new=N` 历史范围、满页行为及授权，再确定真实采集批次。任何一项权限/结构/历史完整性未证，只能保留旧数据并将相应能力标为不可用或 `partial`；不可静默用当前成员代替历史，也不可降级回 AKShare 作为正式来源。

## 4. 依赖与被依赖

- **上游：** C01 股票代码及可读日线；C02 名单可帮助覆盖对账，但 C05 有限样本不以全名单已齐为前提。旧 `data_ingestion.db_config` 仅以最小读写能力复用，不引入旧库配置。
- **下游：** C06 按目标日取行业成员以计算必要统计；C07/C08 使用行业身份和成员事实；C13 读取个股行业；C12 的 ETF 映射独立核实。旧 `sector_index_builder.py` 的当前名称查询是 AKShare 基线消费者，不能充当历史时点 API。
- **方向：** 申万目录→有效成员→当前旧表投影与时点读取；C05 不依赖行业行情或页面。

## 5. 功能与交互

### 5.1 贯穿样例（合成 fixture，非真实 2026 年归属）

操作者限定 `2026-11-19`、`SW2021`、一级 `801010.SI` 和二级 `801016.SI`，以 `000998.SZ` 作有限样本。fixture 的目录记录为 `801010.SI/农林牧渔/L1` 和 `801016.SI/种植业/L2/父级 801010.SI`；成员记录为 `000998.SZ`、`in_date=2024-01-01`、`out_date=NULL`。校验后，当前投影为 `trade_stock_status: 000998.SZ, 隆平高科, 农林牧渔, 种植业`；时点查询 `2026-11-19` 返回该成员，查询 `2023-12-29` 不返回。若源端另给同一股票同日属于 `801783.SI`，整批失败、原投影不变。

```mermaid
sequenceDiagram
    actor U as 操作者
    participant S as C05 同步服务
    participant P as AKShare 基线或 TuShare 适配
    participant DB as 独立项目库
    U->>S: 目标日 2026-11-19 + 有限行业代码
    S->>P: 取 L1/L2 目录及该范围成员
    P-->>S: 代码、名称、父级、纳入/剔除日期
    S->>S: 核对层级、日期、唯一归属和覆盖
    alt 全部可信
        S->>DB: 事务写目录/有效成员/当前投影
        DB-->>S: 回读旧 SQL 与时点查询
        S-->>U: 已更新 + 逐行业计数/来源
    else 不完整或冲突
        S-->>U: partial/failed + 原数据保留
    end
```

三段处理：① 把目标日和限定行业代码升格为明确分类版本、请求分片和对账分母；② 先完成来源响应验证，再对成员有效期及父子代码做交叉校验；③ 事务写入且回读，输出成功范围、缺口和源版本。伪代码：`scope = resolve_industry_scope(command)` → `catalog, memberships = fetch_and_validate(scope)` → `persist_atomically(catalog, memberships, current_projection)` → `audit_result(scope, stored_rows)`。**AKShare 基线没有有效期，只写临时基线库的当前投影、验证旧 SQL；不写历史成员表，也不覆盖正式 TuShare 行业目录。** 历史时点能力到 TuShare 阶段才验收。

## 6. 接口与契约

### 输入单 A：操作者业务意图

| 字段 | 类型/必填 | 示例 | 规则 |
| --- | --- | --- | --- |
| `as_of_date` | `date`/是 | `2026-11-19` | 本次当前归属观察日；不得晚于可验证源快照 |
| `industry_codes` | `tuple[str,...]`/是 | `('801016.SI',)` | 仅显式有限 L2 子集；一级由目录父链自动取得 |
| `source_stage` | `Literal['akshare_baseline','tushare']`/是 | `akshare_baseline` | 阶段分明；正式使用 TuShare，不混接两源 |

### 输入单 B：系统衍生执行上下文

| 字段 | 类型 | 衍生规则 | 用途 |
| --- | --- | --- | --- |
| `classification_version` | `str` | TuShare 固定 `SW2021`；AKShare 基线仅在报告中记录实际可证版本，未知则标未知 | 不跨版本混用；未知版本不写正式目录 |
| `requested_l1_codes` | `tuple[str,...]` | 由 L2 目录父码推得 | 父子校验 |
| `audit_industry_codes` | `tuple[str,...]` | 对操作者范围去重排序 | 完整性分母 |
| `request_budget` | `int` | 项目共享限流器取得，含重试 | 防超额调用 |

### 输出单 A：业务交付

| 字段 | 类型 | 示例 | 保证 |
| --- | --- | --- | --- |
| `industries` | `tuple[IndustryIdentity,...]` | `801016.SI/种植业/L2/801010.SI` | 代码、名称、父级和版本成组 |
| `current_members` | `tuple[IndustryMember,...]` | `000998.SZ→801016.SI` | 仅有证据的当前归属 |
| `members_as_of` | `tuple[IndustryMember,...]` | `2026-11-19` 的有效成员 | 仅在历史覆盖已证时可读；AKShare 基线不可提供 |

### 输出单 B：审计与来源

| 字段 | 类型 | 示例 | 保证 |
| --- | --- | --- | --- |
| `coverage_status` | `complete/partial/failed` | `partial` | 不以 HTTP 200 或非空单页宣称完整 |
| `coverage_counts` | `dict[str,int]` | `801016.SI: 20` | 每个行业的去重成员计数与分母 |
| `source_provenance` | `str` | `TuShare index_member_all SW2021` | 附观察时点、接口及脱敏失败原因 |

建议强类型入口：

```python
@dataclass(frozen=True)
class IndustrySyncCommand:
    as_of_date: date
    industry_codes: tuple[str, ...]
    source_stage: Literal["akshare_baseline", "tushare"]

def sync_sw_industry_members(command: IndustrySyncCommand) -> IndustrySyncResult:
    ...

def list_sw_members_as_of(industry_code: str, as_of_date: date) -> tuple[str, ...]:
    ...
```

**一行行看它在干嘛：** `IndustrySyncCommand` 只装操作者给定的观察日、行业子集和阶段；`sync_sw_industry_members` 在内部推导版本及请求分片，验证后写入并返回业务与审计两层结果；`list_sw_members_as_of` 使用持久化有效期读取指定行业的历史成员，覆盖未知时抛出明确的不可用错误，绝不改查当前列。

## 7. 字段、规则与完整表设计

### 7.1 旧结构、当前存量、目标结构

| 结构 | 固定旧版已证事实 | 当前新仓库 | C05 目标物理结构 |
| --- | --- | --- | --- |
| `trade_stock_status` | 旧同步 UPSERT 和四个读取函数用 `stock_code, stock_name, sector_1, sector_2`；旧物理类型/索引未核验 | 当前 `sql/001_market_daily_tables.mysql.sql` 不创建此表；正式库实况须只读核验 | 保留四列和旧名称 SQL；以 `stock_code` 为唯一身份；当前分类投影不表示历史 |
| `trade_sw_industry` | 无已证实旧目录表；旧目录来自 AKShare | 本仓库无 C05 DDL | `classification_version VARCHAR(16) NOT NULL, industry_code VARCHAR(16) NOT NULL, industry_name VARCHAR(128) NOT NULL, industry_level TINYINT NOT NULL, parent_code VARCHAR(16) NULL, is_published BOOLEAN NULL, source_observed_at DATETIME NOT NULL`；主键 `(classification_version,industry_code)`，索引 `(classification_version,industry_level,parent_code)` |
| `trade_sw_member_history` | 旧表仅保存当前 `sector_1/sector_2`，无有效期 | 本仓库无 C05 DDL | `classification_version VARCHAR(16) NOT NULL, stock_code VARCHAR(16) NOT NULL, l1_code VARCHAR(16) NOT NULL, l2_code VARCHAR(16) NOT NULL, in_date DATE NOT NULL, out_date DATE NULL, source_observed_at DATETIME NOT NULL`；主键 `(classification_version,stock_code,l2_code,in_date)`，索引 `(classification_version,l2_code,in_date,out_date)` 与 `(classification_version,stock_code,in_date,out_date)` |

`trade_stock_status` 必须在实施时先读取正式库物理 DDL；若不存在，拟建的**最小兼容定义**为 `stock_code VARCHAR(16) PRIMARY KEY, stock_name VARCHAR(128) NULL, sector_1 VARCHAR(128) NULL, sector_2 VARCHAR(128) NULL`，并为 `sector_1`、`sector_2` 建读取索引。若已存在，保留原有其他列和数据，仅在已证必要时做兼容迁移。不得仅凭本卡的拟议类型覆盖现表。行业目录存独立表是为了保留**零成员行业**的身份；历史表是为了按日期读取。这两张是已证明业务用途的最小增量，不扩成通用平台。C01 的三轨行情表只读，不做 C05 字段变更。

### 7.2 映射与有效期

TuShare `index_classify` 的 `index_code, industry_name, parent_code, level, industry_code, is_pub, src` 分别映射行业身份、名称、父子级、发布状态与版本；`industry_code` 不可误当指数代码。`index_member_all` 的 `l1_code/l1_name/l2_code/l2_name/l3_code/l3_name/ts_code/name/in_date/out_date/is_new` 用于成员及层级交叉校验。目录与成员名称若不同，保留冲突审计并停止该范围写入。官方文档只有接口契约，第三方返回字段、空值和日期格式仍须实测。[分类字段](https://tushare.pro/document/2?doc_id=181)、[成员字段](https://tushare.pro/document/2?doc_id=335)。

有效区间按 `in_date <= as_of_date` 且 `out_date IS NULL OR as_of_date < out_date` 的**拟议半开规则**；必须用有限真实变更样本核对 `out_date` 是否表示最后有效日。未证之前，边界日期查询标不可用，不擅自定为真。若同股同日存在两个不同 L2 且源未说明合法多归属，则拒绝当前投影。旧 AKShare 六位码推断只用于基线复现；TuShare `ts_code` 必须已带合法交易所后缀，不能再按首位猜。

当前投影只在目录、成员和覆盖均可信时更新；不属于本次显式范围的股票保持原值。对本次范围的旧成员消失，只有在已证明全量覆盖和有效退出事实后才清理其旧分类；单次空响应绝不可清空。历史修订需替换受影响范围并回读验证，同一范围重复运行无重复记录。

## 8. 验收标准与必须测试

**计划中的实施验证命令**（尚未执行，不是本卡验收结果）：

```bash
.venv/bin/pytest -q tests/morning_conference/test_industry_meta.py tests/data_ingestion/test_sw_industry_source.py
.venv/bin/pytest -q -m mysql tests/integration/test_sw_industry_mysql.py
.venv/bin/pytest -q
.venv/bin/ruff check src tests
.venv/bin/ruff format --check src tests
git diff --check
```

必须断言：旧 fixture 的四只股票及一/二级名称读取与固定旧函数一致；同股双二级、父码不符、非法日期、缺字段、空响应、单次 2000 行饱和、业务码 429 均失败保旧；历史 `in_date/out_date` 两侧查询、改名、版本冲突不穿越；正式库兼容 DDL 在**隔离空测试库**中执行，旧 SQL 真正可读；有限 AKShare 与 TuShare 分阶段实跑且对照同一股票/行业/日期，差异按来源或版本解释，绝不强求完全相等。真实请求限于已批准的有限样本，共享 200 次/分钟限制及重试计数有运行证据；网络失败是失败。

## 9. 不做清单

- 不实施 C06 的 `sw_daily`、等权指数、涨跌家数、领涨股或量额换算。
- 不迁移 ETF 行业映射、C07/C08 页面、C15 每日总入口；不自动全量历史抓取或运行定时。
- 不连接旧库，不新增远端/提交/push/部署，不输出凭据；不把 `SW2014` 与 `SW2021` 或当前成员与历史成员混成一条来源。

## 10. 专属 Inner Harness

`tests/fixtures/c05/sw_industry.json` 固定两级目录、两只正常股票、一只退出后改归属股票、一个零成员行业、一个父码冲突及 2000 行饱和场景。AKShare fake 复用旧字段名；TuShare fake 严格模拟官方字段、`is_new=Y/N`、空响应和业务码 429。测试库只准使用 `ai_quant_sys_tushare_test`，测试前验证数据库名；对正式库只有显式有限实跑可写。受保护路径为 C01/C02 行情读写和已验收扫描器；改动须说明影响并跑相应回归。

## 11. 交付物白名单

下列为**后续 `numi-slice-dev` 任务拆解的拟议物理文件**，本轮未创建；规格阶段若证据要求变更，须先回写本卡并审阅。

- `src/morning_conference/sector_rotation/industry_meta.py`：固定旧版函数与当前查询兼容。
- `src/data_ingestion/sw_industry_source.py`：AKShare 基线和 TuShare 直接接口的分阶段适配、校验与限流复用。
- `src/data_ingestion/tushare_transport.py`：经用户本轮确认，仅在类型及运行白名单中加入 `index_classify`、`index_member_all`；保持既有 HTTP、节流、退避和脱敏语义。
- `sql/002_sw_industry_members.mysql.sql`：最小兼容状态表、行业目录及成员历史表 DDL。
- `tests/morning_conference/test_industry_meta.py`、`tests/data_ingestion/test_sw_industry_source.py`、`tests/integration/test_sw_industry_mysql.py`、`tests/fixtures/c05/sw_industry.json`：离线与独立测试库证据。
- `tests/data_ingestion/test_tushare_market_provider.py`：对新增两个接口名的传输白名单与既有拒绝行为做回归。
- `docs/reports/C05-industry-interface-research.md`、`docs/reports/C05-industry-members-acceptance.md`：有限真实接口契约与六项验收记录。

本卡完成即停在审阅节点；未授权规格、复制源码、真实接口请求或实施。

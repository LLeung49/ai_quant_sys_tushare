# C06-M01：补齐 C07 所需的一、二级行业正式窗口

C06-M01 像给 C07 中期模型备齐两叠连续体检单：一叠是 31 个申万一级行业，另一叠是目录里的 134 个二级行业；两层都按同一组 61 个交易日逐格对账。少一页、混入别的来源或成员证据不够，都必须明说，不能把“有行情”包装成“成员统计完整”，也不能静默删掉未发布或空成员的二级目录。

## 1. 这一节做什么

```mermaid
flowchart LR
  C01["C01/C02 个股 qfq 事实"] --> M["C06-M01 一、二级行业 61 日窗口"]
  C05["C05 SW2021 目录与成员历史"] --> M
  TS["TuShare sw_daily"] --> M
  M --> DB[("trade_sector_daily")]
  DB --> G["C07 一级/二级独立输入门禁"]
  G -->|各层级至少20行业合格| C07["C07 正式计算，后续动作"]
```

本卡只负责 **TuShare 正式来源、申万一级和二级、目标日 2026-11-19、向前 61 个有效交易日** 的审计、有限回填和 C07 分层输入就绪判定。范围包含 31 个一级目录和全部 134 个二级目录；未发布或无成员历史的二级行业也进入审计分母，有官方行情才写入，没有则显式不可用。它不运行 C07 模型，不追到个股行情尚未完成的 2026-11-23/24，也不扩成全历史任务。

职责边界如下：

```mermaid
flowchart TD
  A["31个一级 + 134个二级目录 × 61日"] --> B{"逐层级直接行情是否可对账"}
  B -->|单行业缺失| GAP["记录不可用，不伪造行"]
  B -->|有行情| C["按日读取 C05 PIT 成员与 C01 qfq"]
  C --> D["写行情、成员统计、partial原因"]
  D --> E{"一级/二级各自至少20行业满足门槛"}
  GAP --> E
  E -->|该层级满足| READY["该层级 C07_INPUT_READY"]
  E -->|该层级不足| PARTIAL["该层级 PARTIAL，列出缺口"]
```

## 2. 为什么这么设计

### 2.1 固定旧实现原来怎么做

固定旧提交 `bb0f96d493f6634a08a21750d96bcdd606231926` 的 `sector_rotation/2-run_data_daily.py` 默认重算最近 60 日，`sector_index_builder.py` 用当前成员和个股 qfq 自算 1000 点等权指数；中期 `sector_rotation2/data_loader.py` 实际读取 `trade_sector_daily.close_idx`、`total_amount` 和成员统计，要求至少 60 行。固定 blob 与函数已记录在 C06/C07 接口研究报告。

当前新实现已经把官方 `sw_daily` 作为行业 OHLC/量额来源；`SectorMarketCommand` 支持显式日期范围和行业元组，`fetch_sw_daily` 按行业逐个请求并校验代码、日期、字段、OHLC、重复和 4000 行上限；`_prepare_tushare` 再按每个行业日计算成员统计并事务写 `trade_sector_daily`。

### 2.2 为什么做这次补齐

正式库当前只有二级行业 `801016.SI / 2026-11-19` 一行且为 partial。C07 要计算 RS60，物理上需要 61 个收盘观察点；横截面评分还要求至少 20 个行业。直接运行 C07 只能得到 `not_available`，所以必须先补 C06 的真实窗口。

只读审计确认：一级目录 31/31 已发布；二级目录 134 个，其中 124 个发布、10 个未发布，131 个有成员历史。`801217.SI`、`801768.SI`、`801786.SI` 无成员历史；`801992.SI` 为排除异常代码后的部分成员记录。截至 2026-11-19 的最近 61 个 qfq 交易日是 2026-08-19 至 2026-11-19，每日证券数 7,162–7,292。11 月 23/24 仅约 3,553/3,557 只，不能作为本卡锚点。

### 2.3 仅做的必要优化

- **交易日升格**：操作者只给目标日和窗口长度，服务从正式 qfq 日历推导精确 61 日，避免按自然日少取。
- **有界分层批处理与预检**：冻结 31 个一级和全部 134 个二级目录，共 165 个行业、最多 10,065 个行业日键；一级/二级分别核对和判定，不静默过滤未发布目录。
- **批量复用成员与个股事实**：按交易日/成员集合批量读取，避免当前实现对每个行业日重复查询；不改变成员半开规则和统计公式。
- **双层覆盖结论**：行业官方日线完整度与成员统计可信度分别报告；C07 就绪只按已冻结门槛判断，不把所有 partial 粗暴等同于无行情。

### 2.4 三大工程陷阱

1. **61 日被误写成 60 行**：RS60 需要当前点和 60 日前锚点，共 61 个有效观察点。极易照旧脚本“最近60日”字面取数，导致 `rs_60=NULL`。代码必须从目标日倒序取 61 个数据库交易日，并逐行业核对 61 个唯一日期。
2. **事后成员观察造成未来信息**：C05 目录/成员在 2026-11-25 才观察，而窗口最晚为 11 月 19 日。历史有效期可按用户确认的半开规则计算，但当时可得性未证明。每一行必须保留 `membership_observed_after_target` 并标 partial，不得回写 complete。
3. **扩大到 165 个行业后局部失败被吞掉**：最多 165 次 `sw_daily` 请求、10,065 个目录日键，未发布行业可能无日线。如果把空响应当整批异常，会让可用层级无法交付；如果直接跳过，又会虚增覆盖。代码必须逐行业记录 `source_unavailable`，仅对取得且完整的 61 日序列进入同一发布事务，并以目录分母分别计算一级/二级 readiness；事务失败 rollback，原有行和范围外数据不变。

## 3. 执行前置条件、约束承接与停机准则

### 3.1 上游架构约束承接表

| 约束 | 来源 | 本卡落实 | 验收证据 | 批准例外 |
| --- | --- | --- | --- | --- |
| 固定旧源码与最小改造 | PROJECT_BRIEF、TechnicalSolution | 保留 `trade_sector_daily` 和旧消费字段，仅补有界回填/审计入口 | 固定 blob 记录、旧 SQL 回读 | 无 |
| TuShare 直接数据优先 | PROJECT_BRIEF | 一、二级 OHLC/量额只取 `sw_daily`，不在正式库写旧等权指数 | 所有发布行均为 `tushare_sw_daily_v1` | 无 |
| 历史成员不能用当前成员冒充 | DemandAnalysis | 使用 C05 `in_date <= d < out_date`；观察时间晚于目标日仍 partial | 原因分布与抽样回读 | 无 |
| 缺失不填 0、来源可见 | TechnicalSolution | 缺量额/收盘/前收保持 NULL 或阻断；保存 data_source、coverage、observed_at | SQL NULL/来源断言 | 无 |
| 正式库保留、测试库固定 | AGENTS.md | 正式执行最多 upsert目标 165×61；自动清理仅测试库 | 事务前后范围审计 | 无 |
| 共享 200 次/分钟 | AGENTS.md | 最多165次请求经统一 transport 串行；重试计数且429退避 | 调用计数与日志 | 无 |
| 默认离线、真实失败非成功 | PROJECT_BRIEF | fixture 测试离线；真实回填单列，失败即 failed/rollback | 两类证据分开 | 无 |
| 一次一个原子能力 | AGENTS.md | 同一 C06 数据能力内补齐一、二级61日窗口；C07正式运行不在本卡 | 白名单与不做清单 | 用户本轮明确要求加入二级 |

### 3.2 前置条件和停机准则

- 正式连接必须物理断言为 `ai_quant_sys_tushare`。
- 目录必须仍为 SW2021 一级31个、二级134个；一级31个发布，二级124个发布/10个未发布，代码集合与本轮审计一致。
- qfq 必须包含截至 2026-11-19 的 61 个唯一交易日；推导范围必须仍为 2026-08-19 至 2026-11-19。
- C05 的 `801217.SI`、`801768.SI`、`801786.SI` 无成员历史，`801992.SI` 为部分记录；其自身二级行及父级 `801210.SI`、`801760.SI`、`801780.SI` 必须保留 partial/不可用，不得人工补零。
- 表结构或唯一键不兼容、源页饱和、已返回序列内部缺日、代码/名称冲突、正式连接错误时停止发布；单个未发布目录源空响应则记 `source_unavailable`，不能当零行情或悄悄删除。
- 普通实现缺陷按项目门禁修复；同一故障连续失败时按 `numi-slice-dev` 停点记录，不反复请求真实接口。

## 4. 依赖与被依赖

- 上游：C01/C02 `trade_stock_daily_qfq`；C05 `trade_sw_industry`、`trade_sw_member_history`；C06 `fetch_sw_daily`、成员统计与持久化。
- 下游：C07 的 `load_sector_panel(level=1, ...)` 与 `load_sector_panel(level=2, ...)`。
- 单向关系：C01/C05/C06 → C06-M01 → C07 输入门禁；本卡不反向修改 C01/C05，也不调用 C07 持久化。

## 5. 功能与交互

### 5.1 贯穿实例

操作者提交目标日 `2026-11-19`、层级 `(1,2)`、窗口61、来源 `tushare`。系统推导同一交易日窗口并冻结31个一级、134个二级目录，最大审计分母 `165 × 61 = 10,065`。`801010.SI` 农林牧渔用所有有效二级成员去重统计；`801016.SI` 种植业直接用自身 PIT 成员统计。若 `801217.SI` 无官方日线，则其61个目录日键记不可用且不写假行；若有日线但无成员历史，则写官方行情、成员字段 NULL/partial。

```mermaid
sequenceDiagram
  actor O as 操作者
  participant S as C06-M01 服务
  participant T as TuShare transport
  participant D as 正式库
  participant G as C07 输入审计
  O->>S: target=2026-11-19, levels=(1,2), window=61
  S->>D: 冻结31+134代码和61交易日
  loop 每个目录行业，最多165次
    S->>T: sw_daily(code, 20260819, 20261119)
    T-->>S: 61个行业日或显式失败
  end
  S->>D: 批量读取PIT成员与qfq事实
  S->>S: 分层对账最多10,065键、覆盖和原因
  alt 直接行情齐全
    S->>D: 单事务upsert并回读
    S->>G: 分层计算61日与coverage>=0.80的行业数
  else 单行业源不可用
    S-->>O: 记录目录缺口，不写该行业假行
  end
```

### 5.2 三段式数据流

1. **参数升格**：从 qfq 日历取61日；从 C05 冻结31个一级和全部134个二级目录；形成分层审计分母。
2. **获取与统计**：最多165次有限 `sw_daily` 请求；按日批量读取 PIT 成员和 qfq，计算统计；空源保留目录缺口。
3. **发布与就绪审计**：只发布取得完整61日序列的行业，回读逐键；一级/二级分别统计 C07 合格行业数。

```text
context = derive_sector_windows(target_date=2026-11-19, levels=(1, 2), observations=61)
bars, source_gaps = fetch_and_validate_165_catalog_series(context)
member_facts = batch_load_pit_members_and_qfq(context)
rows = assemble_sector_rows(bars, member_facts, keep_missing_as_null=True)
publish_atomically(rows)
return audit_c07_readiness_by_level(rows, source_gaps, minimum_sectors=20, minimum_ratio=0.80)
```

### 5.3 契约地图

| 契约 | 定义/实现 | 消费方 |
| --- | --- | --- |
| `SectorWindowBackfillCommand` | 本卡服务层 | 人工有限入口 |
| `fetch_sw_daily` / `SectorDailyBar` | C06 | 本卡 |
| C05 PIT 成员半开规则 | C05/C06 | 本卡成员统计 |
| `trade_sector_daily` | C06 DDL | C07 loader |
| `SectorWindowAudit` | 本卡 | 验收报告与 C07 开工门禁 |

## 6. 接口与契约

### 6.1 双层输入输出字典

#### 输入 A：操作者意图

| 字段 | 类型 | 必填 | 示例 | 约束 |
| --- | --- | :---: | --- | --- |
| `target_date` | date | 是 | 2026-11-19 | 显式目标日 |
| `sector_levels` | tuple[Literal[1,2], ...] | 是 | (1,2) | 本卡固定同时包含两级 |
| `observations` | Literal[61] | 是 | 61 | 固定满足 RS60 |
| `source_stage` | Literal[`tushare`] | 是 | tushare | 禁止回退 AKShare |
| `execute` | bool | 是 | false/true | 先 preview，明确执行才写库 |

#### 输入 B：系统衍生上下文

| 字段 | 类型 | 衍生规则 | 作用 |
| --- | --- | --- | --- |
| `trade_dates` | tuple[date,...] | qfq 截至目标日最近61日 | 精确审计日历 |
| `industry_codes_by_level` | dict[int,tuple[str,...]] | SW2021 全目录 | 冻结31+134范围 |
| `expected_sector_days` | tuple[(level,code,date),...] | 165×61 | 最大完整性分母 |
| `request_budget` | int | 目录行业数，正常为165 | 共享限流审计 |
| `input_fingerprint` | str | 代码、日期、来源哈希 | 重跑对账 |

#### 输出 A：业务交付

| 字段 | 类型 | 示例/保证 |
| --- | --- | --- |
| `published_rows` | int | 上限10,065；按实际源可用目录计 |
| `industry_date_counts` | dict[(level,code),int] | 已发布行业均为61 |
| `c07_eligible_sectors_by_level` | dict[int,tuple[str,...]] | 分层61日齐且目标日比例>=0.80 |
| `readiness_by_level` | dict[int,READY/PARTIAL/FAILED] | 每层READY要求合格行业不少于20 |
| `coverage_gaps` | tuple[gap,...] | 行业、日期、稳定原因 |

#### 输出 B：审计元数据

| 字段 | 类型 | 作用 |
| --- | --- | --- |
| `source_stage/data_source` | str | 固定 tushare / tushare_sw_daily_v1 |
| `window_start/window_end` | date | 2026-08-19 / 2026-11-19 |
| `request_count/retry_count` | int | 共享预算证据 |
| `coverage_reason_counts` | dict[str,int] | partial 原因分布 |
| `input_fingerprint` | str | 幂等审计 |

### 6.2 强类型接口

```python
@dataclass(frozen=True)
class SectorWindowBackfillCommand:
    target_date: date
    sector_levels: tuple[Literal[1, 2], ...] = (1, 2)
    observations: Literal[61] = 61
    source_stage: Literal["tushare"] = "tushare"
    execute: bool = False

def backfill_sector_windows(
    command: SectorWindowBackfillCommand,
) -> SectorWindowAudit: ...
```

一行行看：`target_date` 固定模型站在哪一天；`sector_levels=(1,2)` 锁定两级同时审计；`observations=61` 保证60日收益有两个端点；`source_stage` 防止混入旧等权序列；`execute` 让 preview 与真实写入使用同一审计路径。返回值按层级给出落盘数量、日期数、C07 合格行业和缺口。

### 6.3 与现有实现的差距

现有 `SectorMarketCommand` 接受显式自然日期区间和行业元组，缺少“从交易日历推导61日、preview、按层级目录分母、单行业源不可用、批量成员/qfq读取、C07分层就绪审计”。实施应复用其字段校验、统计、事务和回读，不另建平台。

## 7. 字段与规则

### 7.1 持久化三方对比

| 维度 | 固定旧系统 | 当前正式存量 | 本卡目标 |
| --- | --- | --- | --- |
| 表 | `trade_sector_daily` 旧21列 | 同名26列，仅二级1行 | 同一26列表，不新建表 |
| 身份 | sector_name+level+date | 主键同旧，另有 code/version/date 唯一键 | 保持两组键，最多upsert165×61 |
| 行情 | 1000点等权自算 | `sw_daily` 一行 | 所有可用目录直接 `sw_daily` |
| 成员统计 | 当前成员回算 | C05半开成员，partial可见 | 继续半开规则，观察晚于目标日不升 complete |
| 消费 | 旧中期 loader | C07 同名表 loader | level=1/2、同源、每行业61行 |

目标 DDL 继续引用 `sql/003_sector_daily.mysql.sql`，本卡不得改表或新建运行平台表。执行审计落本地报告，不把过程状态伪装成行情字段。

### 7.2 核心规则

- `catalog_keys = 165 × 61 = 10,065`；实际发布数等于取得完整61日序列的目录数×61，每个 `(sector_code, trade_date)` 唯一。
- 单个行业的61日完整是该行业发布硬条件；少行、重复、超范围或饱和使该行业不可发布。结构/身份冲突或事务失败仍整批 rollback。
- `coverage_ratio = kline_stock_count / stock_count`；分母为零时 NULL。
- `rise_count + fall_count + flat_count = valid_previous_close_count`，不能用缺前收成员补平。
- C07 合格候选按层级分别满足：61个唯一行业日、来源一致、目标日coverage_ratio>=0.80。每层至少20个才READY。
- 本轮事实显示 `801210.SI`、`801760.SI`、`801780.SI` 各缺一个有成员历史的二级子行业；这些一级行业不能标 complete。
- `source_observed_at` 表示本次源响应观察时间；成员目录观察时间另作为 partial 原因，不得混为一列的同一含义。

## 8. 验收标准和必须测试

```bash
.venv/bin/pytest -q tests/data_ingestion/test_sw_daily_source.py \
  tests/morning_conference/test_sector_market_data.py \
  tests/morning_conference/test_sector_windows.py
C01_RUN_MYSQL=1 .venv/bin/pytest -q \
  tests/integration/test_sector_windows_mysql.py
.venv/bin/pytest -q
.venv/bin/ruff check src/morning_conference/sector_rotation/sector_market_data.py \
  scripts/backfill_c06_sector_windows.py \
  tests/morning_conference/test_sector_windows.py \
  tests/integration/test_sector_windows_mysql.py
.venv/bin/ruff format --check src/morning_conference/sector_rotation/sector_market_data.py \
  scripts/backfill_c06_sector_windows.py \
  tests/morning_conference/test_sector_windows.py \
  tests/integration/test_sector_windows_mysql.py
git diff --check
```

必须断言：

1. Preview 推导出同一61日、一级31与二级134目录、最大10,065键，且零写库、零网络。
2. fixture 覆盖两层完整行业、无源未发布行业、缺一日、重复、错误来源和第4000行；仅完整行业可发布。
3. 历史成员观察日晚于目标日时写 partial；三个无成员二级、801992部分成员及其父级不能变complete。
4. 独立测试库验证事务失败原数据不变、重跑幂等、范围外行保留、NULL 不变0、旧 SQL 仍可读。
5. 真实执行后每个已发布行业必须恰有61个唯一键；目录缺源明确列出，不能要求用假行补到10,065。
6. C07 输入审计对一级、二级分别至少得到20个候选才标该层READY；一层失败不伪装成另一层失败。

人工复核：真实请求次数/重试、正式库事务前后计数、partial 原因前十项和至少三个行业首尾日回读。

## 9. 边界与停止条件

- 不运行或持久化 C07 排名、phase、Lifecycle。
- 不补 2026-11-20 之后，不做全历史或三级分类。
- 不修复 C01/C02 的 11月23/24 个股缺口。
- 不改 C05 源记录，不人工补三个缺成员子行业。
- 不接 AKShare 正式数据，不拼接旧等权序列。
- 不改 DDL，不建通用调度/批次平台，不设置定时。
- 不连接旧库，不提交、push、部署。

## 10. 专属 Inner Harness

- Fixture：`tests/fixtures/c06/sector_windows.json`，保存两级目录计数、61日历、完整/空源/缺日/成员partial样例。
- Mock：最多165次 `sw_daily` 的可计数 transport；失败注入覆盖两层、空源、成员读取和提交前回读。
- 受保护路径：固定旧 `sector_index_builder.py` 保持 blob 不变；`sql/003_sector_daily.mysql.sql` 只读；C07 计算/API/Web 不修改。
- 外层门禁：离线全套、独立测试库、适用 Ruff/格式、diff；真实回填证据单独列出，网络失败不能算成功。

## 11. 交付物白名单

- 代码：`src/morning_conference/sector_rotation/sector_market_data.py`、`scripts/backfill_c06_sector_windows.py`。
- 测试：`tests/fixtures/c06/sector_windows.json`、`tests/morning_conference/test_sector_windows.py`、`tests/integration/test_sector_windows_mysql.py`。
- 报告：`docs/reports/C06-M01-sector-windows-acceptance.md`。

SpecKit 规格/计划/任务和项目要求的 `docs/STATUS.md` 属流程记录；除此以外不得修改。原料卡确认后，下一轮才允许调用 `numi-slice-dev` 生成规格、计划和任务，并在任务审查软停点再次等待。

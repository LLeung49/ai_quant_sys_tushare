# C05+C06-M01：申万目录同步与行业行情回填进度维护卡

> **切片标识：** C05+C06-M01 | **类型：** 已交付能力的单卡维护切片
> **上游：** `docs/PROJECT_BRIEF.md`、`docs/TechnicalSolution.md`、C05/C06 原料卡及 C06-M01 验收记录
> **状态：** 原料卡已获确认；规格/计划/任务已形成待审阅草案；代码和验收未开始。
> **范围决定：** 本卡仅为 C05 TuShare 成员同步新增一个有限 CLI，并为该入口和现有 C06-M01 窗口回填增加进度显示。C06 普通准备服务没有当前 CLI 调用方，本卡不为其新造入口；旧 AKShare `--show` 与本次 TuShare 同步无关，不纳入范围。

## 1. 这一节做什么

**把行业数据流水线变成一块看板：看清正在处理多少个行业或行业日格子，同时不把“跑完循环”误说成“数据完整”。**

```mermaid
flowchart LR
  C05S["TuShare SW2021 目录/成员同步"] --> C05D[("trade_sw_industry / trade_sw_member_history")]
  C05D --> C06S["C06 行业行情与成员统计"]
  TS["TuShare sw_daily"] --> C06S
  C06S --> C06D[("trade_sector_daily")]
  C06M["C06-M01 有限行业窗口回填"] --> C06D
  C05S --> P["本卡：TTY 单行 / 非TTY低频快照"]
  C06S --> P
  C06M --> P
  C06D --> C07["C07 只读消费"]
```

本卡覆盖两个可运行入口：新增 `scripts/sync_c05_industry_members.py` 调用 `sync_sw_industry_members`，以及既有 `scripts/backfill_c06_sector_windows.py`。C05 CLI 要求操作者显式提供 `--as-of-date` 和一个或多个 `--industry-code`，固定 TuShare 来源，不提供隐式全量范围。C05 进度仅表示每个行业的源数据校验/收集完成；最终 JSON 的同步状态仍以整个事务提交结果为准。C06-M01 进度按冻结的行业日审计键计数。阶段性网络请求不是业务完成量。

## 2. 为什么这么设计：四步对比

### 2.1 当前代码如何工作

已物理读取 `src/data_ingestion/sw_industry_source.py::_fetch_tushare_scope`、`sync_sw_industry_members`、`src/data_ingestion/sw_daily_source.py::fetch_sw_daily`、`src/morning_conference/sector_rotation/sector_market_data.py::_prepare_tushare`、`_prepare_baseline`、`fetch_sector_window_bars`、`backfill_sector_windows` 及 `scripts/backfill_c06_sector_windows.py::main`。

- C05 `sync_sw_industry_members` 对每个二级行业读取目录和 `index_member_all` 当前/历史成员，再执行范围校验和事务写入；目前没有调用该 TuShare 服务的 CLI。
- C06 普通 `prepare_sector_market_data` 是库服务且当前没有 CLI 调用方；不为它新增入口。C06-M01 现有窗口 CLI 逐行业获取 `sw_daily`，再处理行业日线和成员统计。
- C06-M01 窗口最高 165 个行业、10,065 个行业日审计键；入口当前结尾输出 JSON，没有实时窗口进度。
- 已锁定 `tqdm==4.70.1`，C02/C03/C04 维护卡已有 TTY 单行和非 TTY 快照先例。

### 2.2 改动原因

长循环运行期间缺少稳定反馈；逐行业明细会在大范围运行中刷屏。显示必须让人分辨“范围进度”与“源请求/数据库工作”，并继续把完整原因留在既有结构化结果中。

### 2.3 仅做的必要调整

1. 复用 `tqdm==4.70.1`：stderr 为 TTY 时一个进度条；非 TTY 输出 `industry_progress` 的 started、每 100 项或 60 秒、finished 快照。
2. C05 每个冻结行业代码仅在该行业目录和当前/历史成员源数据校验完成后推进一次；C06-M01 按冻结行业日审计键计数，空源/不完整窗口按既有缺口语义计为不可用，不生成假行。
3. C05 新 CLI 输出有限范围的 JSON 业务摘要；进度只写 stderr。C06-M01 原 JSON stdout 保持可解析。
4. 库调用默认静默；两个 CLI 创建显示器。进度异常关闭，不接管数据处理异常。

### 2.4 三个具体工程陷阱

1. **重试被当成额外进度或成功。** 429 及重试会增加请求尝试，却不增加行业数/行业日数。防范：只在业务工作项终态推进；请求计数若展示必须独立字段，且复用 transport 已有证据，不新增请求。
2. **空源或成员缺失被显示成成功覆盖。** 窗口条到 100% 可能仍有 `source_unavailable`、成员不完整或 partial。防范：状态/原因分栏累计，结束状态直接沿用结果对象；100% 仅表示所有冻结项均有处理终态。
3. **显示器异常影响正式事务或泄露内容。** 日志输出失败、KeyboardInterrupt 或源异常可能发生在事务边界附近。防范：显示器异常不得吞掉业务异常或改变 commit/rollback；只输出代码、稳定安全原因和计数，不输出原始响应、SQL、凭据。

## 3. 前置条件、约束承接与停止准则

### 3.1 上游架构约束承接表

| 约束 | 来源 | 本卡落实 | 验收证据 | 例外 |
|---|---|---|---|---|
| 一次一张原料卡，先审卡再开发 | AGENTS / atomic-requirements | 只建本卡，后续待确认 | 本轮 diff 白名单 | 无 |
| 旧实际表字段、算法和消费语义优先 | PROJECT_BRIEF / TechnicalSolution | 不改三张既有业务表、SQL、统计、单位和来源 | SQL/返回对象 A/B | 无 |
| 申万直接接口优先 | TechnicalSolution | `index_classify`、`index_member_all`、`sw_daily` 调用与参数顺序不变 | transport 调用参数/次数比对 | 无 |
| 全接口共享 200 次/分钟，重试计数、限流退避 | AGENTS / TechnicalSolution | 不新增请求、不改变重试和并发 | FakeTransport 记录相同 | 无 |
| 正式库保留、不得连接旧库 | AGENTS | 不改连接和写入目标；本卡验收默认离线 | 配置/连接白名单 | 无 |
| 默认离线，真实失败不算成功 | AGENTS | 只用 fixture、fake stream/clock/transport | 离线测试记录 | 无 |
| 保留数据覆盖及 partial 语义 | C05/C06/M01 卡 | 进度不更改数据状态、缺口分母或 C07 READY 判定 | 结果对象及审计 A/B | 无 |
| 不扰动 C06-M02、C07、当前 008 功能指针 | STATUS / 当前工作区 | 这些文件为禁止修改路径 | diff 与 feature 指针核对 | 无 |

### 3.2 进入与停机条件

- C05/C06 当前实现、专项测试与入口在实施时重新物理核验；本卡记录的现状不是测试通过证明。
- `tqdm==4.70.1` 已直接锁定，不新增依赖或公共 progress 包。
- 如果需要更改请求数、顺序、并发、退避、SQL、DDL、事务、成员统计、覆盖/partial 规则、结果 schema 或退出码，立即停止并重新审卡。
- 本卡不授权运行真实 TuShare、MySQL、正式同步或全量窗口回填，不控制正在运行的进程。

## 4. 依赖与被依赖

| 方向 | 组件 | 契约 |
|---|---|---|
| 上游 | C05 SW2021 目录和成员服务 | 输入范围与返回数据原样保持 |
| 上游 | C06-M01 `fetch_sw_daily`、qfq/成员读取 | 请求和查询顺序不变 |
| 本卡 | C05 有限同步 CLI、C06-M01 CLI 的私有进度观察器 | 默认静默；只读安全状态 |
| 下游 | `trade_sw_industry`、`trade_sw_member_history`、`trade_sector_daily` | 表结构和写入结果不变 |
| 下游 | C07 | 只消费既有数据与状态，本卡不运行 C07 |

不创建共享跨切片模块；只在新增 C05 有限 CLI 与现有 C06-M01 窗口入口注入观察器。

## 5. 功能与交互

### 5.1 贯穿实例

以 C06-M01 的 2026-11-19 窗口为例，冻结 31 个一级、134 个二级目录，共 165 个行业；窗口日历为 61 日，最大分母 `165 × 61 = 10,065` 个行业日键。TTY 显示单行，例如 `C06行业窗口 4,200/10,065 available=3,980 unavailable=220`。非 TTY 输出：

```text
industry_progress scope=c06_window completed=0 total=10065 available=0 unavailable=0 failed=0 phase=started
industry_progress scope=c06_window completed=10065 total=10065 available=9455 unavailable=610 failed=0 phase=finished
```

这个例子中的 9,455/610 是既有有限窗口记录事实的示例；计数显示并不判定 READY。空源 10 个行业的 610 个日键可以形成明确不可用终态，不能写假行。C05 命令示例为 `--as-of-date 2026-11-19 --industry-code 801016.SI --industry-code 801017.SI`；进度表示两行业的源收集已完成，若后续单事务失败，CLI 仍以非零退出和安全错误摘要报告失败，不把已收集当作已提交。

```mermaid
sequenceDiagram
  actor O as 操作者
  participant CLI as C05/C06命令入口
  participant P as 进度观察器
  participant S as 既有服务
  participant T as 既有TuShare transport
  participant D as 既有数据库
  O->>CLI: 有限行业范围/窗口
  CLI->>P: 根据 stderr TTY 建立显示器
  CLI->>S: 原参数 + 私有观察器
  loop 每个冻结行业或行业日键
    S->>T: 原有请求（仅原流程需要时）
    T-->>S: 原有响应/稳定错误
    S->>D: 原有读取/事务写入
    S->>P: 工作项最终状态一次
  end
  S-->>CLI: 原有业务结果
  CLI->>P: finish；异常时 close
  CLI-->>O: 原有摘要/JSON/退出码 + 低频stderr进度
```

### 5.2 三段式伪代码

```text
scope = freeze_existing_business_scope(command)
progress.start(total=scope.industry_count or scope.industry_day_count)
result = run_existing_c05_or_c06_flow(scope, progress=progress)
assert progress.completed == progress.total
progress.finish(status_from_existing_result(result))
return result  # 进度不构造、不覆盖业务结论
```

1. 冻结原有业务范围及分母，不为统计进度额外查询目录。
2. 执行原源请求、SQL、事务与结果校验；工作项在确定成功、不可用或失败后仅记一次。
3. 业务结果原样返回；进度完成与 READY/PARTIAL/FAILED 分开呈现。

## 6. 接口与契约

### 6.1 输入 A：操作者/业务意图

| 字段 | 类型 | 必填 | 示例 | 约束 |
|---|---|---:|---|---|
| C05 行业范围 | `tuple[str, ...]` | 新CLI必填 `--industry-code` | `('801016.SI',)` | 至少一个、无重复，遵循原服务校验 |
| C05 成员观察日 | `date` | 新CLI必填 `--as-of-date` | `2026-11-19` | ISO 日期；传给既有 `IndustrySyncCommand` |
| 窗口行业范围 | `tuple[IndustryKey, ...]` | 按原入口 | 31+134目录 | 不扩展范围 |

### 6.2 输入 B：系统衍生上下文

| 字段 | 类型 | 来源 | 用途 |
|---|---|---|---|
| `progress_mode` | `tty/text/silent` | CLI stderr `isatty()`；库调用默认 silent | 后端选择 |
| `work_item_total` | `int` | 冻结的行业数或行业日键数 | 进度分母 |
| `work_item_status` | `available/unavailable/skipped/failed` | 既有结果语义映射 | 终态计数；不得新造业务状态 |
| `snapshot_clock` | monotonic float | 注入时钟 | 60 秒节流测试 |

### 6.3 输出 A：既有业务交付

| 产物 | 类型/约束 | 示例 |
|---|---|---|
| C05 同步结果 | `IndustrySyncResult` 字段和事务不变 | JSON 摘要包含状态、行业数、成员覆盖计数与来源 |
| C06-M01 JSON | 原 JSON schema、缺口和写入数不变 | 既有 9,455 行及 610 个缺口键审计 |

### 6.4 输出 B：显示/审计

| 输出 | 通道 | 合同 |
|---|---|---|
| `tqdm` | stderr TTY | 单个实例，动态单行 |
| `industry_progress` | stderr 非 TTY | started/finished；running 每 100 项或 60 秒 |
| 原业务摘要/JSON | 原通道 | 字节/结构化语义兼容；不混入进度行 |
| 原 SQL/表 | 正式既有连接 | 不改变任何读写范围 |

### 6.5 强类型观察器

```python
class IndustryProgressObserver(Protocol):
    def start(self, *, scope: Literal["c05", "c06", "c06_window"], total: int) -> None: ...
    def complete_work_item(
        self,
        item_label: str,
        status: Literal["available", "unavailable", "skipped", "failed"],
        safe_reason: str | None = None,
    ) -> None: ...
    def finish(self, *, business_status: str) -> None: ...
    def close(self) -> None: ...
```

**一行行看它在干嘛：** `scope` 标明当前是哪条既有工作流；`total` 是冻结后的业务项数；`complete_work_item` 只记录一项的最终安全分类，不接收请求体或异常对象；`finish` 携带原结果状态，进度满格不覆盖 PARTIAL；`close` 只收起显示器，不提交或回滚事务。

## 7. 字段与规则

### 7.1 物理存储三方边界

本卡不涉及物理存储变更；核对现表和实际 DDL 仅为保护边界。

| 维度 | 固定旧实现 | 当前物理/代码现状 | 本卡目标 |
|---|---|---|---|
| 分类 | 旧申万分类消费 | `trade_sw_industry`，C05 直取 `index_classify` | 无变化 |
| 成员 | 旧行业成员统计 | `trade_sw_member_history`，C05 直取 `index_member_all` | 无变化 |
| 行业日线 | 旧等权自算 | `trade_sector_daily`，C06 使用 `sw_daily` | 无变化 |
| 主键、索引、列、DDL | 固定旧 SQL/消费者 | 现有 C05/C06 SQL 和正式实现 | 不增删改 |
| 请求与事务 | 旧来源链 | TuShare transport + 既有事务 | 调用顺序及事务不变 |

涉及表的固定结构依据为 `sql/002_sw_industry.mysql.sql`、`sql/003_sector_daily.mysql.sql` 及对应 SQLite DDL；不得把进度日志写入业务表。

### 7.2 守恒和状态规则

`completed = available + unavailable + skipped + failed`，完成时 `completed == total`。C05 总数为冻结行业数，完成数仅代表该行业的源记录校验/收集完成；事务结果另由最终同步 JSON 和退出码表达。C06-M01 以冻结的 `(level, industry_code, trade_date)` 唯一键计。请求尝试、响应行数、数据库行数都不是进度分母。TTY/文本后端异常只关闭显示并保留业务异常。100% 仅表示对应阶段所有工作项已处理；不代表全目录/全历史覆盖、成员完整、事务成功或 C07 可用。

## 8. 验收标准与必须测试

适用命令由实施阶段在当前工具链复核后执行，建议范围：

```bash
.venv/bin/pytest -q <C05同步专项测试> <C06行业数据专项测试> <C06窗口专项测试>
.venv/bin/ruff check <本卡白名单中的Python文件>
.venv/bin/ruff format --check <本卡白名单中的Python文件>
git diff --check
```

可判定断言：

1. C05 3 个行业源读取成功时每行业恰推进一次；源 fail-fast 时不发出虚构 finished，事务失败仍由最终摘要/退出码表达。
2. C06-M01 2 行业×3 日的窄 fixture 中，响应重试不推进；行业日终态守恒为 6，空源进入既有缺口分类。
3. 165 行业×61日 fixture 分母固定 10,065；9,455 可用、610 不可用时显示 100% 处理完成但原审计仍为 PARTIAL。
4. 静默与带观察器运行的请求参数/顺序/次数、SQL、事务边界、业务对象、JSON 和退出码完全相同。
5. TTY 只有一个 tqdm；非 TTY 仅 started、100项/60秒快照、finished，无 ANSI/回车；异常和中断均关闭显示。
6. 原始异常、响应正文、SQL、连接信息及 token 不出现在两路输出。

## 9. 边界与停止条件

- 不改 C05/C06 数据合同、源接口、日期口径、成员统计、单位换算、SQL/DDL、事务、覆盖门槛、结果/JSON schema、退出码。
- 除本卡明确新增的有限 C05 CLI 外，不新增调用入口；不为 C06 普通库服务另建 CLI。
- 不新增请求、重试、并发、限流锁、依赖、业务表、通用进度框架、Web 页面或自动调度。
- 不改 C06-M02、C07、C01/C02/C03/C04、`.specify/feature.json` 或 `specs/008-backfill-sector-windows/`。
- 不运行真实 TuShare、MySQL、完整回填或正式同步；不控制进程，不提交、推送、部署或定时。

## 10. 专属 Inner Harness

- 使用 C05 fake transport、C06 源/数据库 fixture、C06-M01 窗口 fixture；不需要凭据和真实数据库。
- 新增 FakeTqdm、FakeTextStream、FakeClock；同一业务 fixture 分别以 silent/TTY/text 执行并比较 transport 记录、SQL记录与结果对象。
- 对显示异常注入 `OSError`，对业务异常注入安全错误并检查异常优先级；对 429 重试使用 fake transport 验证只推进一个工作项且尝试次数不变。
- 测试不触及正式库，不启动任何真实同步进程。

## 11. 交付物白名单

仅允许后续实施任务修改：

- `docs/raw-materials/c05-c06-improve-industry-progress.md`
- `specs/010-improve-c05-c06-industry-progress/checklists/requirements.md`
- `specs/010-improve-c05-c06-industry-progress/spec.md`
- `specs/010-improve-c05-c06-industry-progress/plan.md`
- `specs/010-improve-c05-c06-industry-progress/research.md`
- `specs/010-improve-c05-c06-industry-progress/tasks.md`
- `src/data_ingestion/sw_industry_source.py`
- `src/morning_conference/sector_rotation/industry_meta.py`
- `src/morning_conference/sector_rotation/sector_market_data.py`
- `scripts/backfill_c06_sector_windows.py`
- `scripts/sync_c05_industry_members.py`
- `tests/data_ingestion/test_sw_industry_source.py`
- `tests/morning_conference/test_industry_meta.py`
- `tests/morning_conference/test_sector_windows.py`
- `tests/scripts/test_sync_c05_industry_members.py`
- `README.md`
- `docs/reports/C05-C06-industry-progress-acceptance.md`
- `docs/STATUS.md`

明确禁止修改 `pyproject.toml`、`uv.lock`、任一 SQL/DDL、C05/C06 业务原料卡、C06-M01/M02、C07 文件、`.specify/feature.json`、`specs/008-backfill-sector-windows/` 及任何输出/正式数据库数据。

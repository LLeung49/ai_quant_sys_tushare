# C03-M01：形态雷达扫描进度与日志降噪（模块原料卡）

> **切片标识：** C03-M01 | **所属阶段：** C03 已交付能力维护  
> **工程粒度：** 原子维护切片  
> **上游依据：** `docs/PROJECT_BRIEF.md`、`docs/TechnicalSolution.md`、`docs/raw-materials/c03-run-pattern-radar.md`、`docs/reports/C03-pattern-radar-acceptance.md`  
> **下游消费：** `numi-slice-dev C03-M01`：规格 → 消歧 → 计划 → 任务审查 → TDD 实施 → 六证据验收  
> **待决事项：** 无。复用项目已直接锁定的 `tqdm==4.70.1`；交互终端单行显示，非交互 stderr 使用低频快照；最终摘要、JSON 报告、候选 CSV 和退出码保持兼容。

---

## 1. 这一节做什么

### 1.1 一句话目标与通俗比喻

一句话：**C03-M01 像给全市场安检队换一块电子叫号屏——扫描时只更新一行“查到第几只”，结束后只报各类数量，不再把几百只未通过证券逐个喊一遍。**

```mermaid
flowchart LR
    C02["C02 qfq 行情 + 同日观察名单"] --> C03["C03 形态雷达：逐证券扫描 + 进度观察"]
    C03 --> CSV["股票/ETF 候选 CSV"]
    C03 --> Report["pattern_radar_*.json：逐证券权威审计"]
    C03 --> Console["TTY 单行 / 非 TTY 低频快照"]
    C03 --> C15["后续每日编排 C15"]
```

### 1.2 职责红线

```mermaid
flowchart TD
    subgraph InScope["本卡负责"]
        A["冻结 selected 总数"] --> B["每只证券恰好完成一次"]
        B --> C["scanned / skipped / failed 累计"]
        C --> D["TTY 单行或非 TTY 低频快照"]
        D --> E["最终按原因聚合摘要"]
    end
    subgraph OutScope["本卡不负责"]
        X["不改 MACD / K 线形态算法"]
        Y["不改名单、qfq SQL、候选 CSV"]
        Z["不改 C02、C04、C05、C06 或 C15"]
    end
    InScope -.->|"严禁越界"| OutScope
```

- **本卡负责：** 正式入口的逐证券进度、异常清理、stderr/stdout 分流、最终跳过/失败原因聚合，以及离线可判定的观察器测试。
- **本卡不负责：** 算法优化、扫描提速、并发、数据补齐、名单完整性、真实全市场业务重跑或统一每日编排。

---

## 2. 为什么这么设计（四步对比法）

### 2.1 旧实现怎么做

物理读取当前 `src/pattern_detection/9-形态选股雷达.py`：

- 固定旧版核心算法来自旧仓库 commit `bb0f96d493f6634a08a21750d96bcdd606231926`，旧雷达 blob 为 `f1fd00b1086a10fac0b5d61c430a04979b79fde9`；当前业务入口是 `scan_pattern_radar(PatternRadarRequest) -> PatternRadarResult`。
- 正式流程先遍历 `codes` 做分类/上市状态预筛，再遍历 `codes` 执行行情校验和 `scan_one()`；循环没有进度回调。
- 脚本结束后将 `skip_reasons` 与 `failure_reasons` 按代码逐行打印。2026-11-19 验收运行有 7,324 只、跳过 159 只；其他历史运行曾跳过 569/572 只。
- `pattern_radar_*.json` 已保存完整逐证券原因，因此控制台逐只重复不是唯一审计证据。

### 2.2 为什么改

扫描时间较长时，当前终端在循环中看不到完成比例；结束后又集中输出大量逐证券原因，形成“中间沉默、最后刷屏”。C02-M01 已验证 TTY/非 TTY 双后端，本卡复用设计原则，但不抽公共框架，也不把 C03 强改为 JSON CLI。

### 2.3 仅做的必要优化

1. **私有观察器注入：** `scan_pattern_radar()` 不传观察器时继续静默；只有脚本入口根据 stderr 是否 TTY 创建后端。
2. **一个证券一个终态：** 分类未知、待上市、目标日缺失、预热不足、数据无效、成功扫描和异常失败都发出一次完成事件，直接从真实分支计数。
3. **控制台只保留聚合：** 脚本入口以 `reason=count` 汇总跳过和失败原因；逐代码明细继续由 JSON 报告承担。候选业务展示与 CSV 契约不删除。
4. **非 TTY 可持续观察：** started/每 100 只或 60 秒/finished 写普通换行快照，避免 `tqdm` 的回车污染日志。

### 2.4 三大工程陷阱

- **双循环重复推进：** 同一证券可能在预筛循环被跳过，也可能进入正式扫描；两个循环都无条件推进会让完成数超过 selected。预筛只推进已产生终态的证券，eligible 证券只在扫描循环推进，并断言代码集合无重无漏。
- **扫描异常被显示层改变：** 当前单证券异常映射为 `scan_failed` 并继续，数据库整体失败直接返回 failed。观察器只消费已确定的安全终态；CLI 用 `finally` 清理，`KeyboardInterrupt` 继续传播。
- **100% 被误读为完整全市场：** C03 可在大量 skipped 时返回 partial。finished 必须同时显示 scanned/skipped/failed；README 与验收明确“完成比例不是业务 PASS”，JSON 报告仍是权威证据。

---

## 3. 执行前置条件、约束承接与停机准则

### 3.1 上游架构约束承接表

| 约束 ID | 来源要求 | 强度 | 本卡落实 | 验收证据 | 批准例外 |
| --- | --- | :---: | --- | --- | --- |
| FLOW-01 | 项目任务书：一次一个原子能力，先卡片再 `numi-slice-dev` | MUST | 本轮只有 C03-M01；C04–C06 不修改 | 白名单 diff | 无 |
| LEGACY-01 | 保留旧扫描算法、参数、股票与场内 ETF | MUST | 观察器包裹循环，不改 `scan_one`、TA-Lib 参数或分类规则 | 冻结 fixture 与 C03 回归 | 无 |
| DATA-01 | 继续消费 C02 同日名单与旧 qfq 表 | MUST | 不改 SQL、表、字段、目标日截断 | SQL/调用对照 | 无 |
| SAFE-01 | 凭据和原始异常不得输出 | MUST | 进度仅含代码、安全状态与计数 | 合成秘密测试 | 无 |
| OFFLINE-01 | 默认验证离线 | MUST | fake 数据、TTY、clock；不访问 TuShare/MySQL | pytest 记录 | 无 |
| OUTPUT-01 | 候选 CSV、报告及退出码兼容 | MUST | 不改 `PatternRadarResult` 和报告字段 | runpy/报告回归 | 无 |
| OPS-01 | 无授权不部署、不定时、不全量下载 | MUST | 只改本地源码/测试/文档 | STATUS 与 diff | 无 |
| CURRENT-01 | 不控制用户现有进程 | MUST | 修改只对下次启动生效 | 交付说明 | 无 |

### 3.2 进入条件

- C03 功能和安全已有验收证据；真实全名单结果可能为 partial，本卡不把数据缺口纳入显示改造。
- `tqdm==4.70.1` 已由 C02-M01 成为项目直接依赖，必须复用，不能再引入另一套进度库。
- `scan_pattern_radar()`、`PatternRadarResult`、报告写入器及 C03 fixture 保持可达。

### 3.3 停机准则

- 需要修改 C02、C04–C06、SQL、算法、候选 CSV 字段或 `PatternRadarResult` 公共字段：立即停止并重新审卡。
- 观察器使扫描顺序、结果、报告、调用次数或退出码漂移：不得以放宽测试解决。
- 实施不得运行真实全市场、外部网络或正式数据库；若确需真实环境，另行取得授权。

---

## 4. 依赖与被依赖

| 方向 | 组件 | 契约 |
| --- | --- | --- |
| 上游 | `data_ingestion.market_universe` | 目标日观察名单、资产类型和质量状态 |
| 上游 | `trade_stock_daily_qfq` | 本卡不改 SQL；提供目标日前有效 qfq 行 |
| 本卡 | `scan_pattern_radar` 私有 progress 参数 | 可选观察器；默认 None 静默 |
| 本卡 | TTY/Text 私有显示后端 | 只依赖安全完成事件 |
| 下游 | 脚本入口、未来 C15 | 人类摘要与稳定非 TTY 快照 |
| 审计 | `pattern_radar_*.json` | 保存逐证券跳过/失败原因 |

依赖保持单向：算法和数据访问不知道 `tqdm`；CLI 创建显示后端并注入服务。C04–C06 后续各自编卡，不预建公共 progress 包。

---

## 5. 功能与交互

### 5.1 具象业务实例

目标日 `2026-11-19` 选择 7,324 只，示例三只：

| 代码 | 业务分支 | 完成事件 |
| --- | --- | --- |
| `600519.SH` | 120 根有效 qfq，执行 `scan_one` | `scanned` |
| `562710.SH` | 目标日前确认未上市 | `skipped:not_yet_listed` |
| `510300.SH` | 扫描内部安全异常 | `failed:scan_failed` |

TTY 只维护一条：`C03 形态雷达 3/7324 scanned=1 skipped=1 failed=1 current=510300.SH`。非 TTY 示例：

```text
radar_progress completed=0 total=7324 scanned=0 skipped=0 failed=0 current=none phase=started
radar_progress completed=100 total=7324 scanned=92 skipped=7 failed=1 current=000100.SZ phase=running
radar_progress completed=7324 total=7324 scanned=7165 skipped=159 failed=0 current=159999.SZ phase=finished
```

结束时 stdout 只输出现有总摘要、原因聚合和报告路径，例如 `跳过原因: target_date_missing=35, warmup_insufficient=124`，不再打印 159 个代码。

```mermaid
sequenceDiagram
    autonumber
    actor CLI as C03 脚本入口
    participant P as Progress 后端
    participant R as scan_pattern_radar
    participant DB as qfq/名单读取
    participant A as 旧扫描算法
    participant J as JSON 报告
    CLI->>P: 根据 stderr.isatty() 创建后端
    CLI->>R: request + progress
    R->>DB: 读取目标日名单与批量 qfq
    R->>P: start(selected_count)
    loop 每个 selected code
        R->>A: 合格证券执行 scan_one
        R->>P: complete(code, scanned/skipped/failed)
    end
    R-->>CLI: PatternRadarResult
    CLI->>J: 写逐证券权威报告
    CLI->>P: finish 后 close
    CLI-->>CLI: 打印聚合摘要并保持原退出码
```

### 5.2 三段式处理

1. **参数与总数冻结：** 校验请求、确定目标日与 `codes`；total 使用冻结后的 `len(codes)`。没有代码时沿用现有结果，不伪造扫描进度。
2. **真实分支推进：** 预筛产生的跳过立即完成；eligible 证券在正式扫描的所有 continue、成功和异常分支恰好完成一次。
3. **结果与显示收尾：** 业务结果和 JSON 报告成功形成后才 finished；全局异常/中断只 close，不虚构 finished。脚本用原因计数器打印摘要。

### 5.3 伪代码

```text
codes = freeze_selected_codes(request, snapshot)
progress.start(total=len(codes))
for code in codes:
    prefilter = classify_or_listing_skip(code)
    if prefilter:
        progress.complete(code, skipped, prefilter)
        continue
    eligible.add(code)
rows = read_qfq_once(eligible)
for code in codes where code in eligible:
    terminal = validate_and_scan(code)
    progress.complete(code, terminal.status, terminal.safe_reason)
business_result = assemble_existing_pattern_radar_result()
write_existing_report(business_result)
progress.finish()
```

---

## 6. 接口与契约

### 6.1 输入单 A：业务意图

| 字段 | 类型 | 必填 | 示例 | 规则 |
| --- | --- | :---: | --- | --- |
| `target_date` | `date | None` | 否 | `2026-11-19` | None 时取 qfq 最大日 |
| `security_codes` | `tuple[str, ...] | None` | 否 | `('600519.SH','510300.SH')` | None 表示观察名单；不改校验 |
| `lookback` | `int` | 否 | `60` | 必须大于 RECENT_WINDOW |

### 6.2 输入单 B：系统执行上下文

| 字段 | 类型 | 衍生方式 | 用途 |
| --- | --- | --- | --- |
| `progress_mode` | `tty | text | silent` | CLI stderr 与是否注入观察器决定 | 选择显示后端 |
| `selected_total` | `int` | 冻结后的 `len(codes)` | 进度分母 |
| `snapshot_quality` | `Mapping` | 目标日名单快照 | 沿用业务状态，不由进度推断 |
| `monotonic_now` | `float` | 注入 `time.monotonic` | 非 TTY 60 秒节流 |

### 6.3 输出单 A：业务交付物

| 字段/产物 | 保证 |
| --- | --- |
| `PatternRadarResult` | 字段、状态和数量守恒不变 |
| 股票/ETF 候选 CSV | 路径、14 列契约、内容和生成条件不变 |
| CLI 退出码 | complete=0；其他状态继续现有非零语义 |

### 6.4 输出单 B：显示与审计

| 输出 | 通道 | 契约 |
| --- | --- | --- |
| TTY bar | stderr | 单实例，`mininterval >= 0.5`，无普通逐证券行 |
| `radar_progress` | 非 TTY stderr | started/finished 必写；running 每 100 只或 60 秒 |
| 最终摘要 | stdout | 总数和按原因聚合，不列全量代码 |
| `pattern_radar_*.json` | 文件 | 逐证券明细权威来源，字段不删改 |

### 6.5 强类型接口

```python
class PatternRadarProgressObserver(Protocol):
    def start(self, total: int) -> None: ...
    def complete_security(
        self,
        security_code: str,
        status: Literal["scanned", "skipped", "failed"],
        reason: str | None,
    ) -> None: ...
    def finish(self) -> None: ...
    def close(self) -> None: ...

def scan_pattern_radar(
    request: PatternRadarRequest,
    *,
    progress: PatternRadarProgressObserver | None = None,
) -> PatternRadarResult: ...
```

一行行看它在干嘛：

- `progress=None` 保证 Python 库调用继续静默，不强迫测试、Web 或未来 C15 接管终端。
- `start(total)` 只接收冻结分母，不接触名单或数据库。
- `complete_security` 只接收稳定安全状态；reason 来自现有业务码，不传原始异常。
- `finish` 表示业务循环和报告收尾成功，不等于 `PatternRadarResult.status == complete`。
- `close` 幂等释放动态行；异常和人工中断也必须调用。

---

## 7. 字段与规则

### 7.1 持久化三方对比

本卡不新增数据库表或业务文件格式。

| 比较维度 | 固定旧版 | 当前存量 | 本卡目标 |
| --- | --- | --- | --- |
| 行情读取 | `trade_stock_daily_qfq` | 同名表，含来源/验证字段 | 完全不改 |
| 候选输出 | 两类 14 列 CSV | `候选池_股票/ETF基金_<date>.csv` | 完全不改 |
| 运行审计 | 旧版主要靠控制台 | `pattern_radar_*.json` 已含逐证券原因 | 继续作为权威明细，不改 schema |
| 进度 | 无稳定格式 | 循环沉默、结束逐只打印 | stderr 动态/低频显示，不持久化新表 |

### 7.2 守恒公式

```text
completed = scanned + skipped + failed
finished 时 completed = selected_total = result.selected_count
result.skipped_count = skipped
result.failed_count = failed
```

- `current` 只显示证券代码，不显示名称、凭据、SQL 或原始异常。
- text 字段以空格分隔 `key=value`，值不得含空格或控制符。
- 同时达到 100 只与 60 秒只写一条 running 并重置两个阈值基准。
- 批量数据库读取失败时，剩余 eligible 映射为现有 `database_read_failed` 结果并补齐完成事件，最终守恒。
- 候选业务打印不是扫描进度；本卡不删候选输出，但逐证券 skip/failure 清单改为聚合。

---

## 8. 验收标准和必须测试

### 8.1 自动化命令

```bash
.venv/bin/pytest -q tests/pattern_detection/test_pattern_radar_io.py -k 'progress or output or main'
.venv/bin/pytest -q tests/pattern_detection/test_pattern_radar_io.py
.venv/bin/ruff check src/pattern_detection/'9-形态选股雷达.py' tests/pattern_detection/test_pattern_radar_io.py
.venv/bin/ruff format --check src/pattern_detection/'9-形态选股雷达.py' tests/pattern_detection/test_pattern_radar_io.py
.venv/bin/pytest -q
git diff --check
```

### 8.2 核心断言

1. 合成 1,000 只混合 scanned/skipped/failed：一个 tqdm 实例，最终 `n=total=1000`，三类累计守恒。
2. category_unknown、not_yet_listed、target_date_missing、warmup_insufficient、data_invalid、正常扫描、scan_failed、database_read_failed 每只恰好完成一次。
3. 带观察器与静默运行的结果、报告 payload、候选 CSV、SQL 和 `scan_one` 调用次数一致。
4. 非 TTY 快速 1,000 只仅 started、每 100 只上界内 running、finished；不足 100 但 fake clock 跨 60 秒会写 running；无回车/ANSI。
5. CLI 不再输出逐证券 skip/failure 清单，只输出各 reason 的确定性排序聚合；JSON 报告仍包含完整映射。
6. complete/partial/failed、报告写入失败和 `KeyboardInterrupt` 保持既有语义，显示均关闭；异常不虚构 finished。
7. 进度 100% 但结果 partial 的用例通过，证明进度不偷换业务状态。

### 8.3 人工复核

- 下一次新启动的真实终端 C03 运行，肉眼确认单行刷新、不抖动、不覆盖最终摘要。
- 本卡不授权正式全市场重跑；人工观察结合后续正常业务运行。

---

## 9. 边界与停止条件

- 不修改 C02、C04、C05、C06、C07 或未来 C15。
- 不修改 `scan_one`、形态常量、TA-Lib 参数、名单规则、qfq SQL、CSV 字段和报告 schema。
- 不引入公共进度包、新 CLI 参数、数据库表、并发线程或额外网络请求。
- 不打印每只 skipped 的独立行；原始异常、SQL、连接串、token 不得进入进度。
- 不运行真实 TuShare、MySQL 或全市场扫描，不启动/停止现有进程，不 commit/push/部署/定时。
- C04–C06 必须在本卡交付并由用户确认后分别编制维护卡，不批量套模板。

---

## 10. 需求内专属 Harness

- **测试文件：** 复用 `tests/pattern_detection/test_pattern_radar_io.py` 的 runpy/模块装载工具。
- **FakeTqdm：** 记录构造参数、update、set_postfix、close，验证单实例和幂等清理。
- **FakeTextStream/FakeClock：** 模拟非 TTY stderr 与 monotonic，不真实等待。
- **混合 fixture：** 复用现有 60/120 根行情构造及名单桩，覆盖预筛、扫描、异常和数据库整体失败。
- **报告断言：** 实际调用 `_write_pattern_radar_report` 写临时目录并读取 JSON，不能只断言 mock。
- **受保护路径：** C03 原算法、`tests/fixtures/c03/`、SQL DDL、C02 名单代码均只读。
- **TDD：** progress/CLI/non-TTY 测试必须先在旧实现上因缺少契约或逐只输出而 RED，再写生产代码。

---

## 11. 交付物清单

后续 `numi-slice-dev` 与实施只允许修改：

- `docs/raw-materials/c03-improve-pattern-radar-progress.md`
- `specs/003-run-pattern-radar/spec.md`
- `specs/003-run-pattern-radar/plan.md`
- `specs/003-run-pattern-radar/research.md`
- `specs/003-run-pattern-radar/tasks.md`
- `src/pattern_detection/9-形态选股雷达.py`
- `tests/pattern_detection/test_pattern_radar_io.py`
- `README.md`
- `docs/reports/C03-pattern-radar-progress-acceptance.md`
- `docs/STATUS.md`

明确不修改 `pyproject.toml` / `uv.lock`：C02-M01 已直接锁定 `tqdm==4.70.1`，C03 只复用。也不修改 data-model、contracts、quickstart、checklist、fixtures、SQL 或 C02/C04–C06 文件。

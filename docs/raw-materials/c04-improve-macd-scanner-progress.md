# C04-M01：MACD 全市场扫描进度与日志降噪（模块原料卡）

> **切片标识：** C04-M01 | **所属阶段：** C04 已交付能力维护
> **工程粒度：** 原子维护切片
> **上游依据：** `docs/PROJECT_BRIEF.md`、`docs/TechnicalSolution.md`、`docs/raw-materials/c04-run-macd-scanner.md`、`docs/reports/C04-macd-scanner-acceptance.md`
> **下游消费：** `numi-slice-dev C04-M01`：规格 → 消歧 → 计划 → 任务审查 → TDD 实施 → 六证据验收
> **待决事项：** 无。复用 `tqdm==4.70.1`；TTY 单行显示，非 TTY stderr 低频快照；扫描算法、指标来源、网络请求次数、CSV、JSON 报告和退出码保持兼容。

---

## 1. 这一节做什么

### 1.1 一句话目标与通俗比喻

一句话：**C04-M01 像给 MACD 全市场筛选流水线装一块单行电子看板——不再让终端被成千上万只证券的处理消息淹没，同时能看到已完成、扫描、跳过和失败的实时数量。**

```mermaid
flowchart LR
    C02["C02 qfq 行情 + 同日名单"] --> C04["C04 MACD 扫描 + 进度观察"]
    Factor["股票 TuShare 成品指标 / ETF qfq TA-Lib"] --> C04
    C04 --> CSV["股票/ETF 14 列候选 CSV"]
    C04 --> JSON["macd_scanner_*.json 逐证券审计"]
    C04 --> Console["TTY 单行 / 非 TTY 低频快照"]
    C04 --> C15["未来每日编排 C15"]
```

### 1.2 职责红线

```mermaid
flowchart TD
    subgraph InScope["本卡负责"]
        A["冻结 selected 总数"] --> B["每只证券恰好一个终态"]
        B --> C["scanned / skipped / failed 累计"]
        C --> D["TTY 或非 TTY 进度"]
        D --> E["最终原因聚合摘要"]
    end
    subgraph OutScope["本卡不负责"]
        X["不改 MACD / 量比 / 分类算法"]
        Y["不改 TuShare 请求与限流"]
        Z["不改 C02/C03/C05/C06/C07"]
    end
    InScope -.->|"严禁越界"| OutScope
```

- **本卡负责：** 正式 `scan_macd_market` 入口的逐证券进度、TTY/非 TTY 分流、异常关闭、最终原因聚合，以及离线可判定的观察器测试。
- **本卡不负责：** 性能优化、并发、指标批量策略改变、请求重试/限频、数据补齐、算法阈值、真实全市场重跑或统一每日编排。

---

## 2. 为什么这么设计（四步对比法）

### 2.1 当前实现怎么做

已物理读取 `src/pattern_detection/10-MACD全市场扫描选股.py`：

- 固定旧算法来自 commit `bb0f96d493f6634a08a21750d96bcdd606231926` 的 blob `a242c0561bfc7c867c69aaf090f2d8f9d01fe4b1`；当前正式入口是 `scan_macd_market(MacdScannerRequest) -> MacdScannerResult`。
- 业务分为名单预筛、qfq 整批读取、逐证券行情校验、股票三日成品指标获取、逐证券信号判断、CSV 和 JSON 报告。
- 当前入口最终只打印一行总摘要，服务内部没有稳定进度观察器；旧 `run_macd_pool_scanner` 仍有普通分阶段日志，仅用于旧逻辑对照。
- `MacdScannerResult` 和 `macd_scanner_*.json` 已保存 selected/scanned/skipped/failed 与逐证券原因，因此进度显示不需要改变公共结果模型。

### 2.2 为什么改

全市场运行包含 qfq 校验、股票指标请求和逐证券筛选，等待时间长；当前终端无法判断是否仍在推进。若简单在多个阶段逐行打印代码，会迅速刷屏，也会把网络阶段和证券终态混为一谈。需要将观察点绑定到**最终业务归类**，并保持 stderr 可观察、stdout 摘要稳定。

### 2.3 仅做的必要优化

1. **私有观察器注入：** `scan_macd_market()` 增加关键字可选 `progress=None`；库调用默认静默，正式脚本入口才创建显示后端。
2. **一个证券一个终态：** category/listing 跳过、qfq 跳过、指标失败、扫描成功/失败、输出失败和目标日不可用最终都恰好完成一次。
3. **双显示后端：** TTY 使用单个 `tqdm`；非 TTY 使用 started、每 100 只或 60 秒、finished 的 `macd_progress` 普通行。
4. **控制台只聚合原因：** stdout 维持总摘要并增加按 reason 排序计数；完整代码映射继续由 JSON 报告承担。

### 2.4 三大工程陷阱

- **多阶段重复归类：** 同一股票可能先通过名单和 qfq，再因指标缺失失败；若每阶段都推进会超过 selected。防范：只在证券已确定最终进入 result 的 scanned/skipped/failed 类别时发送终态，并用集合断言无重无漏。
- **网络批量失败扭曲终态：** 股票指标按三个交易日整批请求；一次失败会将多只股票记为 `indicator_fetch_failed`，ETF 仍可继续。防范：观察器消费最终 `failed` 映射，不按 HTTP 请求次数推进，也不改变现有请求/限流/重试逻辑。
- **输出失败导致前序计数失真：** 当前 CSV 输出异常会把未 skipped 的 eligible 全部改为 `output_failed` 并将 scanned 归零。防范：进度终态必须在最终 result 定型后统一发出，不能在信号循环中提前把证券永久记为 scanned；报告失败则关闭显示但不得虚构 finished。

---

## 3. 执行前置条件、约束承接与停机准则

### 3.1 上游架构约束承接表

| 约束 ID | 来源要求 | 强度 | 本卡落实 | 验收证据 | 批准例外 |
| --- | --- | :---: | --- | --- | --- |
| FLOW-01 | 一次一个原子能力，先卡片再开发 | MUST | 本卡仅 C04-M01 | 白名单 diff | 无 |
| LEGACY-01 | 保留旧 MACD/量比/CSV 行为 | MUST | 观察器包裹正式入口，不改算法与 14 列 | 冻结 C04 回归 | 无 |
| DATA-01 | 股票成品指标优先、ETF 既有后备 | MUST | 不改 `_stock_factor_rows`、`_stock_signal` 或 ETF TA-Lib 路线 | 调用与结果 A/B | 无 |
| RATE-01 | TuShare 全接口共享 200 次/分钟保守预算 | MUST | 不新增请求、不改请求顺序/重试/并发 | transport 调用次数测试 | 无 |
| SAFE-01 | 凭据和原始异常不得输出 | MUST | 进度仅代码、安全状态与计数 | 合成秘密测试 | 无 |
| OFFLINE-01 | 默认测试离线 | MUST | FakeTqdm/clock/stream/transport | pytest 记录 | 无 |
| OUTPUT-01 | CSV、JSON 报告、退出码兼容 | MUST | 不改结果/报告 schema | runpy/报告回归 | 无 |
| ISOLATE-01 | 不扰动 C06-M01/C07 | MUST | 不改 `.specify/feature.json` 和 008/C07 文件 | 指针及白名单核验 | 无 |

### 3.2 进入条件

- C04 功能与安全已交付；目标日覆盖仍可为 PARTIAL，本卡不把数据缺口伪装为显示问题。
- `tqdm==4.70.1` 已直接锁定，禁止增加另一套进度依赖。
- `scan_macd_market`、报告写入、两类 CSV 和 C04 fixture 可达。

### 3.3 停机准则

- 需要改变指标字段、请求次数、限流、MACD/量比阈值、分类、SQL、CSV 或报告 schema：立即停止并重新审卡。
- 观察器使 transport 调用、扫描结果、报告、候选文件或退出码漂移：不得放宽测试。
- 不运行真实 TuShare、MySQL 或全市场扫描；需要真实环境必须另行明确授权。

---

## 4. 依赖与被依赖

| 方向 | 组件 | 契约 |
| --- | --- | --- |
| 上游 | C02 名单与 `trade_stock_daily_qfq` | 本卡不改读取范围与质量门禁 |
| 上游 | `stk_factor_pro` / ETF qfq TA-Lib | 不改变接口、调用次数和来源语义 |
| 本卡 | 私有 progress 参数 | 默认 None 静默 |
| 本卡 | TTY/Text 私有后端 | 只消费最终安全终态 |
| 下游 | 脚本入口、未来 C15 | 人类摘要与稳定非 TTY 快照 |
| 审计 | `macd_scanner_*.json` | 逐证券原因和来源的权威明细 |

依赖保持单向；不复用 C03 私有类、不建立跨切片公共 progress 模块。

---

## 5. 功能与交互

### 5.1 具象业务实例

目标日 `2026-11-19` 选择 3 只：

| 代码 | 最终业务分支 | 完成事件 |
| --- | --- | --- |
| `600519.SH` | qfq 有效、成品指标有效、完成扫描 | `scanned` |
| `510300.SH` | qfq 预热不足 | `skipped:warmup_insufficient` |
| `000001.SZ` | 股票指标整批请求失败 | `failed:indicator_fetch_failed` |

TTY 仅更新一条：`C04 MACD扫描 3/3 scanned=1 skipped=1 failed=1 current=000001.SZ`。非 TTY：

```text
macd_progress completed=0 total=3 scanned=0 skipped=0 failed=0 current=none phase=started
macd_progress completed=3 total=3 scanned=1 skipped=1 failed=1 current=none phase=finished
```

```mermaid
sequenceDiagram
    actor CLI as C04 脚本入口
    participant P as Progress 后端
    participant S as scan_macd_market
    participant D as 名单/qfq/指标
    participant O as CSV + JSON
    CLI->>P: 根据 stderr.isatty 选择后端
    CLI->>S: request + progress
    S->>D: 读取并完成现有业务处理
    S->>O: 生成现有 CSV 与 JSON 报告
    S->>P: 按最终 result 的每只证券归类一次
    S-->>CLI: MacdScannerResult
    CLI->>P: finish 或异常 close
    CLI-->>CLI: 总摘要 + 原因聚合 + 原退出码
```

### 5.2 三段式处理

1. **冻结范围：** 目标日与 codes 确定后 `start(total)`；空范围沿用既有结果语义。
2. **现有业务完整执行：** 名单、qfq、指标、筛选、CSV、JSON 均按现有顺序运行；不在中间阶段宣布证券完成。
3. **最终统一归类：** result 定型后按原始 codes 顺序从 failure/skip/scanned 集合发出一次终态；报告成功后 CLI `finish`，异常只 `close`。

### 5.3 伪代码

```text
codes = freeze_selected_codes(request, snapshot)
progress.start(len(codes))
result = run_existing_macd_scan_unchanged(codes)
for code in codes:
    if code in result.failure_reasons: complete(code, failed, reason)
    else if code in result.skip_reasons: complete(code, skipped, reason)
    else: complete(code, scanned, none)
assert completed_codes == selected_codes
return existing_result
```

---

## 6. 接口与契约

### 6.1 输入单 A：业务意图

| 字段 | 类型 | 必填 | 示例 | 规则 |
| --- | --- | :---: | --- | --- |
| `target_date` | `date | None` | 否 | `2026-11-19` | None 沿用 qfq 最大日期 |
| `security_codes` | `tuple[str,...] | None` | 否 | `('600519.SH','510300.SH')` | None 表示观察名单，保持现有校验 |

### 6.2 输入单 B：系统执行上下文

| 字段 | 类型 | 衍生方式 | 用途 |
| --- | --- | --- | --- |
| `progress_mode` | `tty | text | silent` | stderr 与是否注入观察器 | 显示后端 |
| `selected_total` | int | 冻结 codes 长度 | 进度分母 |
| `monotonic_now` | float | 注入单调时钟 | 60 秒节流 |
| `final_classification` | mapping | 现有 result 最终映射 | 单终态事件 |

### 6.3 输出单 A：业务交付物

| 产物 | 保证 |
| --- | --- |
| `MacdScannerResult` | 字段、状态、来源和数量守恒不变 |
| 股票/ETF CSV | 文件名、14 列、编码、排序和生成条件不变 |
| 脚本退出码 | complete=0；其他状态继续 1 |

### 6.4 输出单 B：显示与审计

| 输出 | 通道 | 契约 |
| --- | --- | --- |
| TTY bar | stderr | 单实例，`mininterval >= 0.5` |
| `macd_progress` | 非 TTY stderr | started/finished；running 每 100 只或 60 秒 |
| 最终摘要 | stdout | 总计数与 reason 聚合，不列全量代码 |
| `macd_scanner_*.json` | 文件 | 完整逐证券原因与来源不删改 |

### 6.5 强类型接口

```python
class MacdScannerProgressObserver(Protocol):
    def start(self, total: int) -> None: ...
    def complete_security(
        self,
        security_code: str,
        status: Literal["scanned", "skipped", "failed"],
        reason: str | None,
    ) -> None: ...
    def finish(self) -> None: ...
    def close(self) -> None: ...

def scan_macd_market(
    request: MacdScannerRequest,
    *,
    progress: MacdScannerProgressObserver | None = None,
) -> MacdScannerResult: ...
```

一行行看它在干嘛：

- `progress=None` 让库调用和既有测试默认静默。
- `start(total)` 只接收冻结分母，不接触数据库和网络。
- `complete_security` 只接收最终安全归类，绝不携带原始异常。
- `finish` 表示循环、CSV 与 JSON 报告已完成，不代表 result.status 必为 complete。
- `close` 幂等释放动态行，人工中断与失败路径同样调用。

---

## 7. 字段与规则

### 7.1 持久化三方对比

本卡不新增表或业务文件格式。

| 维度 | 固定旧版 | 当前存量 | 本卡目标 |
| --- | --- | --- | --- |
| qfq 行情 | `trade_stock_daily_qfq` | 同名表及质量字段 | 不改 |
| 指标 | 本地 TA-Lib | 股票成品、ETF TA-Lib | 不改 |
| CSV | 两类 14 列 | 同名两类 CSV | 不改 |
| 审计 | 旧控制台为主 | JSON 已含逐证券原因 | JSON 继续权威 |
| 进度 | 无稳定格式 | 最终一行摘要 | stderr 单行/低频 |

### 7.2 守恒与节流规则

```text
completed = scanned + skipped + failed
finished 时 completed = selected_total = result.selected_count
```

- 最终归类优先级：failure > skip > scanned；同一代码不能同时出现于两个映射，若出现则测试失败。
- `current` 只写证券代码；text 值不得含空格、控制符、SQL 或原始异常。
- 每 100 只和 60 秒同时触发只写一条 running；最后一只不额外写 running，直接由 finished 给最终计数。
- 进度 100% 只说明循环终态齐全，不证明名单、行情或指标覆盖完整。

---

## 8. 验收标准和必须测试

```bash
.venv/bin/pytest -q tests/pattern_detection/test_macd_scanner_io.py -k 'progress or output or entry'
.venv/bin/pytest -q tests/pattern_detection/test_macd_scanner.py tests/pattern_detection/test_macd_scanner_io.py
.venv/bin/ruff check src/pattern_detection/'10-MACD全市场扫描选股.py' tests/pattern_detection/test_macd_scanner_io.py
.venv/bin/ruff format --check src/pattern_detection/'10-MACD全市场扫描选股.py' tests/pattern_detection/test_macd_scanner_io.py
.venv/bin/pytest -q
git diff --check
```

核心断言：

1. 1,000 只混合终态仅一个 tqdm，最终 n=total，三类守恒。
2. category_unknown、not_yet_listed、data_invalid、target_date_missing、warmup_insufficient、source_mismatch、indicator_missing/invalid/mismatch、indicator_fetch_failed、database_read_failed、scan_failed、output_failed 每只恰一次。
3. 静默与观察器运行的 result、transport 请求、SQL、CSV、JSON payload 相同。
4. 非 TTY 快照满足 100 只/60 秒、无回车 ANSI；TTY 关闭幂等。
5. 完成进度但 result partial 的场景保持 partial；原因只聚合显示，JSON 明细完整。
6. 报告/CSV 失败、KeyboardInterrupt 保持异常/退出语义，显示关闭且不虚构 finished。

人工项：下一次正常 C04 真实终端运行观察动态行；本卡不授权额外全市场或 TuShare 请求。

---

## 9. 边界与停止条件

- 不修改 C02、C03、C05、C06、C07、C15 或 `.specify/feature.json`。
- 不修改指标请求、共享限流、算法、阈值、分类、qfq SQL、CSV、JSON schema、退出码。
- 不引入公共 progress 包、新 CLI 参数、表、线程、网络请求或依赖。
- 不运行真实 TuShare/MySQL/全市场，不控制进程，不 commit/push/deploy/定时。
- C05/C06 必须在本卡实施验收后各自单独编卡。

---

## 10. 需求内专属 Harness

- 复用 `tests/pattern_detection/test_macd_scanner_io.py` 的 scanner fixture、FakeTransport 和临时 outputs。
- 新增 FakeTqdm、FakeTextStream、FakeClock；断言单实例、刷新次数、幂等关闭。
- A/B 测试记录 transport 请求参数和次数，并读取实际临时 CSV/JSON，不只断言 mock。
- C04 算法 fixture、`test_macd_scanner.py`、`tests/fixtures/c04/`、SQL、C02/C03 均为受保护路径。
- TDD：先在旧实现上因缺 progress 契约/后端而 RED，再写生产代码。

---

## 11. 交付物清单

后续只允许修改：

- `docs/raw-materials/c04-improve-macd-scanner-progress.md`
- `specs/004-run-macd-scanner/spec.md`
- `specs/004-run-macd-scanner/plan.md`
- `specs/004-run-macd-scanner/research.md`
- `specs/004-run-macd-scanner/tasks.md`
- `src/pattern_detection/10-MACD全市场扫描选股.py`
- `tests/pattern_detection/test_macd_scanner_io.py`
- `README.md`
- `docs/reports/C04-macd-scanner-progress-acceptance.md`
- `docs/STATUS.md`

明确不修改 `pyproject.toml`、`uv.lock`、C04 算法 fixture/算法测试、集成测试、SQL、`.specify/feature.json`、`specs/008-backfill-sector-windows/` 或 C07 文件。

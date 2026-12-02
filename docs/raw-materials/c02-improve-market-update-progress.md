# C02 维护子卡：行情日更进度显示降噪

> **切片标识：** C02-M01 | **所属阶段：** C02 已交付能力维护  
> **工程粒度：** 单一维护切片；只改变运行可观测性，不改变行情业务结果  
> **上游依据：** `docs/PROJECT_BRIEF.md`、`docs/TechnicalSolution.md`、`docs/AiProgrammingGuide.md`、`docs/raw-materials/c02-update-market-history.md`  
> **用户确认：** 2026-11-25 确认先只处理 C02 `data_ingestion.market_update`，C03–C05 后续逐卡推广，C06 实施时再纳入  
> **下游消费：** `numi-slice-dev C02-M01`：规格 → 消歧 → 计划 → 任务审查 → TDD 实施 → 六证据验收  
> **待决事项：** 无。交互终端采用 `tqdm`；非交互日志采用低频文本快照；最终 JSON、审计报告和退出码保持兼容。

---

## 1. 这一节做什么

### 1.1 一句话目标与通俗比喻

现在的 C02 像快递员每拿起、放下一件包裹都大喊一次；本卡把它换成大厅里的**一块实时电子进度牌**：同一行持续更新总进度和分类计数，真正失败才另起一行提醒。

```mermaid
flowchart LR
    U[操作者启动 market_update] --> CLI[C02 命令行入口]
    CLI --> MODE{stderr 是交互终端?}
    MODE -->|是| TQDM[tqdm 单行动态进度]
    MODE -->|否| SNAP[低频稳定文本快照]
    CLI --> CORE[C02 行情更新循环]
    CORE --> DB[(raw / qfq / bfq 三轨)]
    CORE --> REPORT[逐证券 JSON 审计报告]
    CORE --> FINAL[stdout 最终 JSON 摘要]
    SNAP --> MONITOR[现有只读监控脚本]
    DB --> C03[C03 形态雷达]
    DB --> C04[C04 MACD 扫描]

    style TQDM fill:#d9f7be,stroke:#389e0d
    style CORE fill:#e6f4ff,stroke:#1677ff
```

### 1.2 职责边界

```mermaid
flowchart TD
    subgraph InScope[本卡负责]
        A[全证券循环进度守恒] --> B[TTY 单行动态刷新]
        B --> C[非 TTY 低频快照]
        C --> D[监控解析新格式]
        D --> E[stdout 与 stderr 分流]
    end

    subgraph OutScope[本卡不做]
        F[不修改行情请求和复权算法]
        G[不修改三轨事务和数据库结构]
        H[不调整 200 次每分钟共享预算]
        I[不改 C03 C04 C05 C06 日志]
        J[不重启正在运行的同步进程]
    end

    InScope -.边界不可穿透.-> OutScope
```

本卡只交付一个闭环：运行 `python -m data_ingestion.market_update ...` 时，人工终端不再为每只证券输出两行；重定向日志仍能让监督脚本看到低频进度；任务结束后的业务结果与改造前相同。

---

## 2. 为什么这么设计：基准改造四步对比法

### 2.1 固定旧版与当前实现原来怎么做

已物理读取以下本地材料；没有连接旧库，也没有请求行情：

| 物理证据 | 已确认行为 |
| --- | --- |
| `docs/reports/C01-source-import-manifest.md` | 固定旧 commit 为 `bb0f96d493f6634a08a21750d96bcdd606231926`；旧 8 号脚本 blob 为 `e8b06d69fcee4f6760d237729be41825dd1ed468`，SHA256 为 `682b9170...51fb553`。本地 Git 对象当前不可用，因此以已留存并核验过的导入清单及本地复制源码为固定源证据。 |
| `src/data_ingestion/8-原始行情与复权数据采集.py:204-245` | `run_collection()` 用线程池逐证券处理，每完成 100 只或最后一只打印一行 `[行情进度]`；并发失败重试另打印一次摘要。旧行为本身不是逐只刷两行。 |
| `src/data_ingestion/market_update.py:498-1082` | 当前 C02 自动日更在 `processing_codes` 上逐证券循环；真正进入 TuShare `_collect_one()` 前后分别打印 `daily_security_start` 与 `daily_security_done`。提前判定 `unchanged`、`pending` 的分支可能不打印这两行。 |
| `src/data_ingestion/market_update.py:1149-1200` | CLI 最后向 stdout 打印 JSON；业务函数内部的逐证券 `print()` 也写 stdout，因此真实执行时 stdout 并非纯 JSON。 |
| `scripts/monitor_c02_daily.py:23-63` | 监控通过配对解析 `daily_security_start/done` 推算采集完成数、批量/逐只数、计划对账数和当前证券。直接删除旧行会让监控失明。 |
| `tests/data_ingestion/test_market_update.py:1397-1423` | 已有测试要求自动 CLI 最终只给汇总、不展开数千条证券详情，但该测试替换了整个 `_update_market_history()`，尚未覆盖真实循环打印。 |
| `pyproject.toml` 与 `uv.lock` | `tqdm` 尚非项目直接依赖；它以 AKShare 的传递依赖锁定为 `4.70.1`，当前 `.venv` 可导入。 |

### 2.2 为什么要改

自动名单约 7,300 只时，进入真实采集路径的每只证券最多产生两行，终端会快速滚出上万行。用户难以看清总体进度、累计失败和剩余时间，日志文件也被重复事件淹没。

但旧日志不是纯噪声：只读监控正依赖它恢复“完成多少、当前处理谁”。所以正确改法不是删掉 `print()`，而是把**业务循环**和**显示策略**分开，并给交互终端、重定向日志两种明确策略。

### 2.3 做哪些且仅做哪些必要优化

1. **C02 内部进度观察器。** `_update_market_history()` 接受仅供内部使用的可选观察器；普通库调用默认静默，CLI 注入显示器。它不成为 `MarketUpdateRequest` 的业务字段。
2. **TTY 使用 `tqdm`。** 进度条总数等于本轮 `processing_codes`，每个证券无论提前跳过、成功、待处理还是异常都恰好推进一次；后缀显示状态累计和当前证券。
3. **非 TTY 使用低频快照。** 启动、每完成 100 只、距离上次快照满 60 秒、最终收尾时才向 stderr 输出稳定的 `daily_progress` 字段；不会恢复逐证券两行。
4. **输出流隔离。** 最终 JSON 继续写 stdout；进度、预取摘要和安全失败提醒写 stderr，方便脚本单独消费 stdout。
5. **直接依赖声明。** 将 `tqdm==4.70.1` 写入项目直接依赖并更新锁文件；不能依赖 AKShare 永远间接带入。
6. **监控兼容迁移。** 监控优先读 `daily_progress`，在过渡期仍能读旧 `daily_security_start/done`，便于查看改造前已产生的历史日志。

不建立全局日志框架，不把 C03–C06 顺手塞进本卡，也不增加数据库或持久任务表。

### 2.4 动手前必须防住的三个坑

1. **进度分母与业务结果不守恒。** 当前循环有多个 `continue`，只在 `_collect_one()` 周围更新进度会漏掉已齐、待上市等证券，进度条可能永远到不了 100%，甚至让操作者误判卡死。防范：进度推进绑定“每个 `processing_codes` 循环项形成一个 `SecurityUpdateResult`”这一事实；测试覆盖成功、提前继续、捕获异常三条路径，并断言 `completed == total == len(result.securities)`。
2. **动态控制字符污染日志或 JSON。** 强制启用 tqdm 会把 `\r`、ANSI 控制符写进重定向文件；继续将进度写 stdout 会让 `json.loads(stdout)` 失败。防范：只在 `stderr.isatty()` 时启用动态条；全部进度走 stderr；非 TTY 只写普通换行文本；测试分别捕获 stdout/stderr 并检查无控制符。
3. **异常或中断后进度条悬挂，真实失败被遮住。** `_collect_one()` 可等待限流或抛出异常；若显示器未在 `finally` 关闭，光标会留在半行，下一条错误看不清。若打印原始异常又可能泄露上游响应。防范：观察器为上下文管理器，CLI 全局失败和 `KeyboardInterrupt` 都关闭显示；单证券只显示既有安全状态/原因，完整细节仍进入脱敏审计报告，不输出原异常体或凭据。

---

## 3. 执行前置条件、约束承接与停机准则

### 3.1 上游架构约束承接表

| 约束 ID | 来源与要求 | 强度 | 本卡落实 | 验收证据 | 例外 |
| --- | --- | :---: | --- | --- | --- |
| FLOW-01 | `PROJECT_BRIEF.md`：一次一个原子能力，先卡片再 `numi-slice-dev` | MUST | 本轮仅 C02-M01；C03–C06 不修改 | 白名单 diff；C02 专项验收 | 无 |
| SAFE-01 | 凭据不输出、异常脱敏 | MUST | 进度仅使用代码、安全状态和稳定原因；不接收 transport 原异常 | 合成秘密异常不出现在两路输出 | 无 |
| DATA-01 | 旧表、字段、算法优先，失败不破坏旧数据 | MUST | 进度观察器只读运行状态；不碰采集、校验、事务和三张表 | 既有 C02 数据/事务测试全绿；无 SQL diff | 无 |
| RATE-01 | 中转服务所有接口和并发进程共享 200 次/分钟保守预算 | MUST | 不增加请求、重试、探测或并发；进度刷新只读内存计数 | 伪 provider 调用次数改造前后相同 | 无 |
| OFFLINE-01 | 默认测试离线，网络失败不是成功 | MUST | 使用合成证券和 fake reporter；不靠真实同步验收核心显示逻辑 | 专项 pytest 无网络/数据库 | 无 |
| OUTPUT-01 | C02 报告、失败分类、退出码可追踪 | MUST | 最终 JSON、逐证券报告及 0/1/2 退出语义不变 | CLI stdout JSON 与退出码回归 | 无 |
| OPS-01 | 不自动部署、定时、全量历史下载 | MUST | 只改源码、测试和说明；不启动或重启同步 | 命令记录与进程零干预说明 | 无 |
| CURRENT-01 | 用户当前正在全市场同步 | MUST | 当前进程保持原二进制行为，不发送信号；改造仅对下次启动生效 | 本轮无进程控制命令 | 无 |

### 3.2 进入条件

- C02 当前功能与安全交付状态以原卡和验收报告为准；本卡不重开其行情口径决策。
- 实施前必须读取 `src/data_ingestion/market_update.py`、`scripts/monitor_c02_daily.py`、相关现有测试和 `pyproject.toml/uv.lock` 的真实状态。
- `tqdm 4.70.1` 的 `tqdm(..., total=, file=, disable=)`、`set_postfix()`、`update()`、`close()` 在当前锁定环境中必须物理核验；签名或行为不符则停下修订计划。

### 3.3 停机准则

- 若必须修改 `MarketUpdateRequest`、行情 provider、三轨 writer、SQL 或限流器才能显示进度，立即停止并回卡片消歧。
- 若不能同时保证 stdout 可解析 JSON和旧监控可迁移，停止实施，不以删除监控换取进度条。
- 不终止或重启用户当前同步进程；是否切换到新版本由用户在本卡验收后自行决定。
- 普通代码缺陷最多三次有新证据的修复；连续两次无差异则记录现场并停止。

---

## 4. 依赖与被依赖

| 方向 | 组件 | 本卡关系 |
| --- | --- | --- |
| 上游 | `MarketUpdateRequest`、自动名单、`processing_codes` | 决定进度总数；业务契约不变 |
| 上游 | `_stored_codes()`、`_collect_one()` 和各提前分类分支 | 每个输入证券最终贡献一次状态 |
| 直接依赖 | `tqdm==4.70.1` | 仅 CLI 的交互式显示后端 |
| 下游 | CLI 人工终端 | 消费单行动态进度和最终摘要 |
| 下游 | 重定向日志与 `scripts/monitor_c02_daily.py` | 消费低频 `daily_progress` 快照 |
| 下游 | 自动化脚本 | 继续从 stdout 读取最终 JSON和退出码 |
| 下游 | C03/C04 | 只消费数据库行情；不感知本卡 |

依赖方向保持 `market_update` → 显示后端；业务 provider、存储层不得反向依赖 tqdm。后续 C03–C05 若推广，只复用已验证的设计原则，不在本卡预建公共包。

---

## 5. 功能与交互

### 5.1 贯穿实例

以下是合成示例，不代表真实行情。目标日 `2026-11-24`，自动名单恰有四只：

| 顺序 | 证券 | 行情路径 | 结果 | 累计进度 |
| ---: | --- | --- | --- | --- |
| 1 | `000001.SZ` | 批量缓存 | `updated` | `1/4, updated=1` |
| 2 | `600000.SH` | 无需采集，已齐 | `unchanged` | `2/4, unchanged=1` |
| 3 | `510300.SH` | 逐证券 | `pending/missing_target_date` | `3/4, pending=1` |
| 4 | `159919.SZ` | 逐证券并捕获安全异常 | `failed/update_failed` | `4/4, failed=1` |

交互终端只维持一条类似显示：

```text
C02 行情日更 100%|████████| 4/4 [00:03<00:00, updated=1 unchanged=1 suspended=0 pending=1 failed=1 current=159919.SZ]
```

失败可以通过 `tqdm.write()` 留下一条脱敏提醒，但 `pending` 不逐只刷屏；完整原因由最终报告保存。非 TTY 日志输出启动和最终快照，小样本不会每只打印：

```text
daily_progress completed=0 total=4 updated=0 unchanged=0 suspended=0 pending=0 failed=0 current=none phase=started
daily_progress completed=4 total=4 updated=1 unchanged=1 suspended=0 pending=1 failed=1 current=159919.SZ phase=finished
```

stdout 仍只有可解析的最终 JSON，例如：

```json
{"target_date":"2026-11-24","status":"partial","counts":{"updated":1,"unchanged":1,"suspended":0,"pending":1,"failed":1},"selected":4}
```

### 5.2 微观交互时序

```mermaid
sequenceDiagram
    autonumber
    actor U as 操作者/监督进程
    participant CLI as market_update CLI
    participant P as ProgressObserver
    participant C as C02 证券循环
    participant S as 数据源与三轨存储
    participant M as monitor_c02_daily

    U->>CLI: 启动目标日执行
    CLI->>CLI: 检查 stderr.isatty()
    CLI->>P: 创建 Tqdm 或 PeriodicText 观察器
    CLI->>C: 注入观察器，不改变业务请求
    C->>P: start(total=4)
    loop 每只证券，恰好一次结果
        C->>P: begin(code, refresh_reason, acquisition)
        C->>S: 原有读取/采集/事务
        S-->>C: 原有状态或安全异常
        C->>P: advance(SecurityUpdateResult)
        P-->>U: TTY 单行刷新或低频 stderr 快照
    end
    C->>P: close(final counts)
    C-->>CLI: 原 MarketUpdateResult
    CLI-->>U: stdout 最终 JSON + 原退出码
    M->>M: 优先解析 daily_progress，兼容旧 start/done
```

### 5.3 三段式处理伪代码

```text
# 阶段一：CLI 衍生显示上下文
observer = build_cli_progress(stderr_is_tty, stderr, monotonic_clock)

# 阶段二：业务循环保持原决策，每个代码只提交一次完成事件
with observer:
    observer.start(total=len(processing_codes))
    for code, stored in stored_codes:
        observer.begin(code, safe_refresh_reason, acquisition_path)
        result = execute_existing_market_update_decision(code, stored)
        append_result_once(result)
        observer.advance(result, safe_audit_fields)

# 阶段三：业务结果与显示分流
write_existing_audit_report(all_results)
stdout.write(existing_final_json)
return existing_exit_code
```

### 5.4 契约地图

| 契约 | 定义/实现位置 | 消费方 | 约束 |
| --- | --- | --- | --- |
| `MarketUpdateRequest/Result` | 现有 `market_update.py` | 库调用与 CLI | 字段不变 |
| `MarketUpdateProgressObserver` | C02 `market_update.py` 内部私有协议 | `_update_market_history()` | 只观察，不决定业务状态 |
| `TqdmMarketUpdateProgress` | C02 `market_update.py` | 交互 CLI | 仅 stderr TTY 启用 |
| `PeriodicTextMarketUpdateProgress` | C02 `market_update.py` | 非 TTY/日志 | 稳定字段、低频、无控制符 |
| `daily_progress` | stderr 文本行 | `monitor_c02_daily.py` | 字段向后只增不删；解析容错 |

---

## 6. 接口与契约

### 6.1 输入单 A：操作者业务意图

| 字段 | 类型 | 必填 | 示例 | 约束与默认 |
| --- | --- | :---: | --- | --- |
| `target_date` | `date` | 是 | `2026-11-24` | 沿用 C02，不因本卡改变 |
| `provider` | `Literal['akshare','tushare']` | 是 | `tushare` | 自动正式执行仍只允许 TuShare |
| `security_codes` | `tuple[str,...] | None` | 否 | `None` | 空为自动名单；显式执行仍最多 10 只 |
| `execute` | `bool` | 否 | `True` | 沿用现有 CLI 安全边界 |

操作者**不需要**新增 `--progress`、刷新频率或输出流参数。是否交互由 CLI 自动识别，避免日常命令变复杂。

### 6.2 输入单 B：系统衍生执行上下文

| 字段 | 类型 | 衍生规则 | 作用 |
| --- | --- | --- | --- |
| `progress_mode` | `TTY | PERIODIC_TEXT | SILENT` | CLI 根据 stderr TTY；库调用默认 SILENT | 选择显示策略 |
| `total_securities` | `int` | `len(processing_codes)` | 进度分母，不用数据库目标日行数冒充 |
| `progress_stream` | `TextIO` | CLI 固定 stderr | 与 stdout 最终 JSON 隔离 |
| `snapshot_every_securities` | `int` | 固定 100 | 非 TTY 数量节流 |
| `snapshot_every_seconds` | `float` | 固定 60.0 | 慢证券时仍能观察活性 |
| `monotonic_clock` | `Callable[[], float]` | 生产用 `time.monotonic`，测试可注入 | 不受系统时钟回拨影响 |

### 6.3 输出单 A：业务交付物

| 字段 | 类型 | 保证 |
| --- | --- | --- |
| `MarketUpdateResult` | 现有 dataclass | 与同一 fake 输入下改造前逐字段相等 |
| stdout 最终 JSON | 单行 JSON | 自动范围仍聚合 counts，不展开 securities |
| 进程退出码 | `0 / 1 / 2` | complete/closed 为 0，全局异常为 1，partial/范围拒绝为 2；保持现状 |

### 6.4 输出单 B：审计与可观测元数据

| 字段 | 类型 | 示例与规则 |
| --- | --- | --- |
| `completed` | `int` | `1432`；单调递增且不超过 total |
| `total` | `int` | `7324`；本次名单冻结后不变 |
| 五类累计数 | `dict[str,int]` | updated/unchanged/suspended/pending/failed，总和等于 completed |
| `current` | `str` | `600519.SH` 或 `none`；仅证券代码 |
| `phase` | `started/running/finished` | 非 TTY 快照的稳定阶段 |
| `refresh_reason` | 安全字符串 | 已有审计稳定值；不得包含原异常 |
| `market_acquisition` | `batch/per_security/none` | 便于监控批量路径效果 |
| `reconciliation_completed` | `int` | 已完成计划历史对账证券数 |

### 6.5 强类型接口

```python
class MarketUpdateProgressObserver(Protocol):
    def start(self, *, total_securities: int) -> None: ...

    def begin_security(
        self,
        *,
        security_code: str,
        refresh_reason: str,
        market_acquisition: str,
    ) -> None: ...

    def complete_security(
        self,
        result: SecurityUpdateResult,
        *,
        reconciliation_completed: bool,
    ) -> None: ...

    def close(self) -> None: ...


def _update_market_history(
    request: MarketUpdateRequest,
    provider: str,
    *,
    report_dir: Path | None = None,
    progress: MarketUpdateProgressObserver | None = None,
) -> MarketUpdateResult: ...
```

#### 一行行看它在干嘛

- `MarketUpdateProgressObserver` 是本地私有观察契约：它能看进度，不能修改请求、状态或数据库。
- `start(total_securities=...)` 在名单和排序冻结后调用一次，所以分母与实际循环一致。
- `begin_security(...)` 只携带安全、稳定字段，用于让 TTY 显示当前证券；非 TTY 可按 60 秒节流决定是否写活性快照。
- `complete_security(result, ...)` 是唯一推进点；输入直接使用已有结果对象，避免显示层自己重新猜状态。
- `close()` 必须幂等，正常结束、全局异常和中断都能清理终端行。
- `_update_market_history(..., progress=None)` 保证所有现有库调用默认静默；只有 CLI 显式注入观察器。
- `progress` 是执行技术上下文，不进入 `MarketUpdateRequest`，因此不会污染业务意图、报告序列化或下游契约。

---

## 7. 字段、规则与存储兼容

### 7.1 旧结构、当前结构与目标结构对比

| 对象 | 固定旧版 | 当前 C02 | 本卡目标 |
| --- | --- | --- | --- |
| 行情表 | `trade_stock_daily_raw/qfq/bfq` | 同名三表 | **完全不变** |
| 主键、列、索引 | 旧消费结构 | C01/C02 已验收结构 | **完全不变，无 SQL/DDL** |
| 业务报告 | 旧脚本摘要 | `outputs/market_update_<date>_*.json` 逐证券审计 | 字段、命名和写入时机不变 |
| 控制台进度 | 每 100 只摘要 | 真实采集逐只 start/done | TTY 单行；非 TTY 低频快照 |
| CLI stdout | 人类文本 | 最终 JSON混入内部 print 风险 | 最终 JSON保持，进度移 stderr |

本卡不涉及持久化迁移；不得用“显示相同”替代数据库验证。验收仍需运行现有三轨事务回归来证明没有间接影响，但不连接正式库。

### 7.2 进度守恒公式

任意刷新时刻必须满足：

```text
0 <= completed <= total_securities
completed = updated + unchanged + suspended + pending + failed
最终 completed = total_securities = len(MarketUpdateResult.securities)
```

同一证券最多调用一次 `complete_security()`；重复完成立即视为实现缺陷，测试不得通过去重掩盖。

### 7.3 TTY 规则

- `disable=False` 只在 CLI 且 stderr `isatty()` 为真时使用；进度条写 stderr。
- 描述固定为 `C02 行情日更`；total 为冻结后的 `processing_codes` 数量。
- `set_postfix()` 只显示五类累计、current；不得显示 token、URL、原始异常或完整上游响应。
- 正常证券不调用 `tqdm.write()`；仅 `failed` 可打印一条 `code + safe reason`，避免 pending 大量刷屏。
- `mininterval` 不低于 0.5 秒，避免高吞吐时过度刷新；具体性能不是业务 SLA。

### 7.4 非 TTY 规则

- 普通文本写 stderr，无 `\r` 或 ANSI。
- 必写 started 和 finished；running 仅在完成数较上次增加至少 100，或距上次快照至少 60 秒时写。
- 单证券失败允许立即写一条脱敏 `daily_failure`；不得把每个 pending 作为独立日志。
- `daily_progress` 采用空格分隔的 `key=value`，值中不含空格，供现有简单解析器读取。
- 监控优先使用本轮最后一条快照；若只有旧 start/done，继续使用旧解析分支。

### 7.5 stdout、stderr 和报告的职责

| 通道 | 内容 | 是否机器稳定 |
| --- | --- | :---: |
| stdout | 原有最终 JSON；范围拒绝/全局失败的现有安全码 | 是，保持现有测试语义 |
| stderr | 预取摘要、动态进度或低频快照、安全失败提醒 | 进度字段稳定，但不作为业务验收报告 |
| JSON 报告文件 | 每证券状态、缺日、请求窗口和审计 | 是，继续作为完成性核对依据 |

进度到 100% 只代表循环结束，**不代表所有证券成功或 C02 全市场验收通过**。

---

## 8. 验收标准与必须测试

1. **TTY 不刷屏：** 合成 1,000 只证券时使用 fake TTY，普通成功路径不产生 2,000 条 start/done；只创建一个 tqdm 实例，最终 `n == total == 1000`。
2. **状态守恒：** updated、unchanged、suspended、pending、failed 各一只以及提前 continue 分支混合时，累计和严格等于 completed，总结果与无观察器运行一致。
3. **stdout 纯净：** 真实循环 fake 数据执行后，stdout 可由 `json.loads()` 直接解析；进度只在 stderr。
4. **非 TTY 降噪：** 1,000 只快速完成的日志快照不超过 started + 每 100 只 + finished 的上界；不包含 `daily_security_start/done`，不含 `\r`/ANSI。
5. **慢任务可见：** 注入单调时钟跨过 60 秒且未满 100 只，产生一条 running 快照；不访问真实时钟等待。
6. **异常安全：** 单证券异常映射为现有 `failed/update_failed`，进度仍推进；合成秘密字符串不出现在 stdout、stderr 或报告。
7. **中断收尾：** 合成 `KeyboardInterrupt` 或全局异常时观察器 `close()` 恰好达到幂等清理效果，不吞异常，不虚构 finished。
8. **库调用静默：** `update_market_history(request)` 不显式注入观察器时不产生 tqdm 或进度文本。
9. **监控迁移：** 新快照能显示 total/completed/五类累计/current；旧 start/done fixture 仍能解析。损坏行跳过，不导致监控崩溃。
10. **依赖明确：** `pyproject.toml` 直接声明 `tqdm==4.70.1`，`uv lock --check` 或当前等价冻结检查通过。
11. **业务零漂移：** C02 专项和全量默认离线回归通过；provider 调用次数、`MarketUpdateResult`、报告及退出码断言无变化。
12. **当前进程不受扰动：** 实施与验收不发送终止信号，不宣称正在运行的旧进程会热更新。

---

## 9. 不做清单与停止条件

- 不修改 C03、C04、C05、C06 的循环显示；它们须后续逐卡处理。
- 不建立 `common/progress.py`、全局日志框架、遥测平台或 Web 进度页面。
- 不增加 `--quiet`、`--json`、`--progress` 等新 CLI 开关；自动模式已足够。
- 不压缩或删除逐证券 JSON 审计报告。
- 不把 pending 当失败逐只报警，也不把 100% 显示成 PASS。
- 不调整证券处理顺序、并发、请求批次、限流、重试或超时。
- 不修改三轨表、索引、事务、复权锚点、有效行情日或历史对账规则。
- 不连接旧库，不启动真实行情下载，不重启当前全市场同步，不配置定时。
- 若实现必须越过上述任何边界，停止并请求新的原料卡或用户授权。

---

## 10. 专属 Inner Harness

### 10.1 测试夹具

- `FakeTTY`：实现 `write/flush/isatty`，捕获 tqdm 输出并声明 TTY。
- `FakeNonTTY`：捕获普通文本且 `isatty=False`。
- `FakeClock`：可手动推进 0、59、60、120 秒，不使用 sleep。
- 五类 `SecurityUpdateResult` 合成样本。
- 真实 `_update_market_history()` 决策循环所需的离线 monkeypatch：固定名单、日历、已存日期和 `_collect_one()`，不得只测试观察器自身。
- 新旧两种监控日志 fixture：`daily_progress` 与 `daily_security_start/done`。

### 10.2 TDD 顺序

1. 先写 stdout/stderr 隔离及 TTY 单实例测试，运行并确认因逐证券 stdout 打印而失败。
2. 再写提前 continue、异常和五状态守恒测试，确认现有代码缺观察器而失败。
3. 最小实现私有观察契约、静默观察器和 TTY 后端，使第一组转绿。
4. 先写非 TTY 100只/60秒节流和监控新旧兼容测试，确认失败，再实现文本后端与解析迁移。
5. 最后声明直接依赖、更新锁文件，运行专项、C02 全回归和项目全量离线门禁。

### 10.3 专属命令与断言

```bash
.venv/bin/pytest -q tests/data_ingestion/test_market_update.py tests/data_ingestion/test_c02_daily_monitor.py -k 'progress or stdout or monitor'
.venv/bin/pytest -q tests/data_ingestion/test_market_update.py tests/data_ingestion/test_c02_daily_monitor.py tests/data_ingestion/test_c02_backfill_monitor.py
.venv/bin/ruff check src/data_ingestion/market_update.py tests/data_ingestion/test_market_update.py scripts/monitor_c02_daily.py tests/data_ingestion/test_c02_daily_monitor.py
.venv/bin/ruff format --check src/data_ingestion/market_update.py tests/data_ingestion/test_market_update.py scripts/monitor_c02_daily.py tests/data_ingestion/test_c02_daily_monitor.py
.venv/bin/pytest -q
git diff --check
```

预期断言：专项测试覆盖 TTY、非 TTY、五状态、提前分支、异常、中断及监控兼容；默认 pytest 不连接网络或数据库；全量测试实际计数以实施当轮输出为准，不预填通过数。

### 10.4 实施后人工观察项

在用户下一次自行启动真实日更时观察：终端是否保持单行、Ctrl-C 后光标是否正常、最终 JSON 报告是否生成、`monitor_c02_daily.py` 是否能读新快照。这些是人工运行体验证据，不以本卡实施时擅自发起全市场任务代替。

---

## 11. 交付物物理白名单

### 11.1 本轮原料卡唯一产物

| 路径 | 用途 |
| --- | --- |
| `docs/raw-materials/c02-improve-market-update-progress.md` | 本维护子卡的唯一设计产物 |

### 11.2 后续 `numi-slice-dev` 获批后可修改或创建

| 路径 | 允许内容 |
| --- | --- |
| `specs/002-update-market-history/spec.md` | 追加 C02-M01 用户故事与验收情境 |
| `specs/002-update-market-history/plan.md` | 追加显示分层、依赖和测试设计 |
| `specs/002-update-market-history/tasks.md` | 追加测试先行的维护任务，不改历史完成事实 |
| `specs/002-update-market-history/research.md` | 记录 tqdm 本地签名、TTY/非 TTY 行为核验 |
| `src/data_ingestion/market_update.py` | 私有观察契约、TTY/非 TTY 后端及 CLI 注入 |
| `tests/data_ingestion/test_market_update.py` | 真实循环、输出分流、状态守恒与中断回归 |
| `scripts/monitor_c02_daily.py` | 新快照优先、旧日志兼容解析 |
| `tests/data_ingestion/test_c02_daily_monitor.py` | 新旧日志解析和损坏行测试 |
| `pyproject.toml` | 直接声明 `tqdm==4.70.1` |
| `uv.lock` | 冻结项目对 tqdm 的直接依赖关系 |
| `README.md` | 说明交互进度、重定向快照、stdout JSON和下次启动生效 |
| `docs/reports/C02-market-update-progress-acceptance.md` | 六证据验收报告 |
| `docs/STATUS.md` | 实际命令、结果、限制与下一步 |

白名单之外的业务源码、SQL、C03–C06 文件、远端配置、定时任务和正式数据均不得触碰。实施完成也不自动 commit、push、部署或重启任务。

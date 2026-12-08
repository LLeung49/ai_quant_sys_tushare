# C15-M01：整理每日流程和后续计算进度

状态：根据用户提供的 2026-12-07 原始终端输出完成复评，原料卡已刷新、待审阅。该日志显示七个步骤均运行到完成，但行情、扫描和行业/轮动结果存在 partial，不将流程完成当作数据完整。

## 1. 做什么

把每日流水线变成一张简洁的进度单：知道当前步骤、花了多久、哪些地方 partial 或失败；运行详细结果仍可查，不让满屏字典遮住关键结论。

```mermaid
flowchart LR
  D["daily_local 每日入口"] --> A["C02–C06 已有采集/扫描"]
  D --> B["C10 MACD 池"]
  D --> C["C07 中期 / C08 短期"]
  M["C12-M01 映射独立入口"] --> P["本卡：清晰进度与结果"]
  A --> P
  B --> P
  C --> P
```

本卡不改算法、交易数据、数据库、请求次数或调度。C09/C11–C14 主要是只读 API 或页面，不会因编号在后就强行增加后台日志；C12-M01 映射工具是独立命令，单列处理，**不并入每日流程**。

## 2. 现状和选择

已读取 `scripts/daily_local.py`、`src/data_ingestion/market_update.py`、两个扫描脚本、`src/morning_conference/sector_rotation2/run_macd_daily.py`、`medium_term_rotation.py`、`short_term_rotation.py`、`sector_etf_mapping.py`、`scripts/build_sector_etf_map.py` 和对应测试，以及 C02、C03、C04、C05+C06 进度维护卡。

- 用户提供的日志中，形态扫描输出 **292 条逐标的候选**（股票 195、ETF 97），是行数最多的来源；C03 的 `scan_pattern_radar()` 内调用 `export_candidate_pool()`，该函数保存 CSV 的同时逐条 `print`。CSV 两份和扫描报告是业务产物，必须完整保留，不能因压缩展示而省略、截断或改变排序。
- 日志中三轨覆盖重复出现 **7 次**；行业完整计划被打印为一条很长的 JSON，加上 **31 条逐批明细**（29 partial、2 complete）。行业阶段总结果 partial，未返回行业为空；这不是 31 批都 partial。`--inventory-preview` 现状是 `只读库存预演: ` 前缀加完整 JSON，保留这一精确兼容形式。
- 实际 C10、中期、短期只分别输出两层简短摘要；本次 C10 11.76 秒、中期 0.60 秒、短期 41.61 秒。应保留其质量原因、运行 ID 和结果，不因编号靠后就注入细粒度日志；短期若需反馈，优先层级开始/结束提示。
- C02 已使用进度条；C03/C04 各有进度观察器，但 C15 直接调用两者时未传入观察器。C03 进度能绑定逐证券完成；C04 当前 `_notify_progress` 在扫描结果形成后统一通知，不能把其条形显示宣称为实时扫描进度。是否改善 C04 实时性应以代码实际工作点为准，不额外改业务语义。
- ETF 映射工具并未出现在用户提供的这次日志中；它的 stdout 是完整 JSON，包含行业、锚点和摘要，既有重定向和 `plan_digest` 消费必须保留，不能误认成本次刷屏原因。

**建议：** 以 C15 入口为主，复用既有 TTY/非 TTY 约定；进度展示与业务计算分离。每日入口首先将 C03 的逐条候选改为按股票/ETF及等级汇总、保留两份完整 CSV 与报告；C03 独立命令原有详细输出默认不变，避免影响原有用法。C15 复用 C03 已有进度观察器，按其关闭/异常契约接线；C04 观察器若仅在结束后回放，不显示虚假实时进度，除非能以最小修改接入真实工作点。其次精简重复覆盖输出、行业计划和正常逐批明细，异常及 partial 原样可见。C07/C08/C10 保留现有有用摘要，只补必要层级阶段提示；ETF 映射 JSON 保持不变，不因本次日志扩大修改。

三个具体风险：

1. **进度完成不等于业务成功。** 行业一批 partial 仍可能完成；短期某层失败而之前层级已提交。只显示“已处理”，最终状态/失败点、已提交范围沿用实际返回与异常；不能把 100% 标为完整或成功。
2. **压缩输出破坏可追溯性或机器消费。** 保留错误、隔离代码、缺失项、partial 原因及报告路径；`--inventory-preview` 和映射命令原 stdout JSON、字段、摘要及退出码必须兼容，TTY 控制字符不进入重定向日志。
3. **进度回调干扰事务或请求。** 仅观察既有执行，重试不算完成项；不增加 TuShare 请求、改变顺序/并发/回滚。异常或中断关闭进度显示，原错误仍按现有行为传播，不输出凭据和原始响应体。

## 3. 前提与约束

### 3.1 约束承接

| 约束 | 本卡落实 |
| --- | --- |
| 用户确认、单卡推进 | 本轮仅编制一张维护卡；任务审阅后才能实施 |
| 原有行为和旧实际表优先 | 不改算法、SQL、DDL、来源、输入输出业务 schema 或数据写入范围 |
| TuShare 限流 | 不增加网络请求或改变并发、重试及节流；不把进度刷新视为请求 |
| 用户已确认隔离边界 | 801890.SI、801078.SI 和 pending 原样保留，不触发补数或重试 |
| 数据质量诚实 | partial、跳过和独立事务保持原语义；动态条仅表示已处理数量 |
| 输出兼容 | C15 只读 inventory JSON、ETF 映射 JSON 与 digest 保留，库调用默认静默；不新增依赖 |
| 安全/本机 | 默认离线测试；不连旧库、不输出凭据，不自动定时或正式写库 |

若需要改公开业务结果/接口、默认执行范围或数据库事务，停止并重新审阅。日志由用户直接提供；只作为此次运行的展示证据，不能据此推断其他运行、所有异常或所有 ETF 映射命令的实际输出。

## 4. 依赖和消费者

`daily_local.py` 串联 C02、C03、C04、C06、C10、C07、C08，按配置可含 C05。`build_sector_etf_map.py` 另行运行。输出消费者包括人工终端、重定向文件和 `--inventory-preview`/ETF 映射 JSON 解析者。观察器只读计数，不影响任何后端 API 或前端页面。

## 5. 场景与流程

实际 2026-12-07 为 7 个步骤、行业计划 31 批；以下为设计示例。示例 TTY：`[4/7] 行业日线 18/31 批，partial 18` 单行刷新；结束保留 `行业日线 partial：31/31 批，29 partial、2 complete，隔离 2 个行业` 与实际缺失详情。非 TTY 以换行输出开始、每 10 批或每 60 秒、结束；1 批表示一次原有计划批次的处理终态，不把异常隔离复试算成额外计划批次；复试/失败详情单独报告。

```mermaid
sequenceDiagram
  actor U as 操作者
  participant D as 每日入口
  participant S as 既有业务步骤
  participant P as 显示器
  U->>D: 指定日期并执行
  D->>P: 开始步骤和冻结计划量
  D->>S: 原有参数、顺序与事务
  S-->>P: 真实处理终态或阶段
  P-->>U: 单行进度或低频快照
  S-->>D: 原有结果或异常
  D-->>U: 状态、partial/失败原因和报告路径
```

显示器结束或中断都须关闭；不吞掉失败。初始、正常、失败、中断均保留步骤名和真实退出状态。不能在预演模式访问来源或写库。

## 6. 契约与数据字典

操作者输入不变：`--date`、`--step`、`--execute`、`--refresh-members`、`--inventory-preview`。内部派生当前步骤编号、冻结批次数、已处理、partial/失败计数和耗时；不能把这些变成操作者必填项。

| 输出 | 示例 | 约束 |
| --- | --- | --- |
| 进度 | `industry_progress completed=18 total=31 partial=18` | stderr；TTY 单行，非 TTY 普通换行 |
| 步骤结果 | `行业日线 partial，隔离 2 个行业` | 保留真实状态、原因及缺口；不能虚报成功 |
| 机器结果 | 现有 inventory / ETF 映射 JSON | 原 stdout 格式、字段和 digest 不变，不混入进度 |
| 错误 | 步骤、异常类别及安全原因 | 非零退出、原事务与已提交范围保留 |

内部可采用 `progress(event: DailyProgressEvent) -> None` 形式的可选观察器：事件只携带步骤、阶段、已处理及结果计数；缺省不输出。接口用于展示，不改变命令入参或对外业务对象。

## 7. 数据和状态

本卡不新建或修改持久数据；`trade_stock_daily_*`、`trade_sector_daily`、`sector_rotation_*` 和 `trade_sector_etf_map` 的 SQL、结果与事务均沿用既有实现。`outputs/` 中已存在的扫描/行情报告继续作为明细证据。若确需保存 C15 完整行业计划，优先复用现有只读 `--inventory-preview`，不默默新增持久状态文件。

## 8. 验收标准

1. 使用脱敏 fixture 模拟 292 条 C03 候选：C15 默认仅输出按类型/等级汇总及完整 CSV/报告路径，不逐条刷屏；股票/ETF CSV 的行数、排序、内容与修改前一致，C03 独立命令原默认详细展示保留。C03 真实进度计数及关闭行为在 TTY/非 TTY 分别测试。
2. 离线模拟 31 批正常处理（29 partial、2 complete）：TTY 无逐批刷屏、非 TTY 输出开始/低频/结束，无 ANSI/回车污染；完成计数等于原始计划批数。
3. partial、缺失、两已知隔离行业、source_empty 复试、全局失败和 KeyboardInterrupt 均有覆盖；复试不重复累计，失败不伪装为成功，异常与原退出码保留。
4. 同输入下业务步骤调用顺序、provider 请求次数、结果对象、报告路径及事务行为一致；不改变 C02–C08/C10 既有规则。
5. `--inventory-preview` 和 `build_sector_etf_map.py` 的 stdout 仍可按原格式解析，映射摘要一致；stderr 进度不混入 JSON。
6. 离线默认全量 pytest、适用 Ruff、Web 测试/构建通过；真实 12 月 7 日数据不重跑、不写库，若需后续真实执行由用户另行指定。

## 9. 不做什么

不统一重写全项目日志、不新增依赖或全局日志平台、不更改前端页面、不自动运行 ETF 映射、不联网补数、不修改数据库、不生成虚假进度/ETA、不清理历史日志或扩展数据范围。

## 10. 离线保护网

测试 `FakeTTY`、非 TTY 字符流、假时钟与假业务服务；覆盖批次完成、复试、失败和中断的计数守恒。对映射命令捕获 stdout/stderr 做 JSON/digest 比对；对比修改前后的调用顺序、返回值和失败退出码。长计算若无可靠分母只给阶段信息，不模拟进度。

## 11. 最小拟交付物

- `scripts/daily_local.py` 与 `tests/scripts/test_daily_local.py`：步骤摘要、C03 进度接线、批次进度与异常边界。
- `src/pattern_detection/9-形态选股雷达.py` 与 `tests/pattern_detection/test_pattern_radar.py`：拆分 C15 的候选摘要展示和完整 CSV 写入，独立命令默认展示兼容。
- `scripts/build_sector_etf_map.py` 与 `tests/morning_conference/test_sector_etf_mapping.py`：仅在已核验确有必要时补 stderr 阶段反馈；未发现需要时保持不改，stdout JSON 和 digest 均不变。
- `src/morning_conference/sector_rotation2/short_term_rotation.py`、`src/morning_conference/sector_rotation2/macd_pool.py` 及对应已有测试：仅当需要真实观察器时注入可选回调；库调用默认不输出，不改业务参数和结果。
- `docs/reports/C15-M01-daily-progress-acceptance.md`、`README.md`、`docs/STATUS.md` 与 `specs/c15-m01-improve-daily-progress/`：记录规则、离线验证及限制。

本次仅交付原料卡，尚未修改业务代码、联网、写库或提交；待用户审阅后进入规格、计划与任务流程。

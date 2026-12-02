# Feature Specification: C05+C06 申万行业流程进度显示

**Feature Branch**: `[reinit/legacy-akshare-baseline]`
**Created**: 2026-11-25
**Status**: Draft
**Input**: 经用户确认的 `docs/raw-materials/c05-c06-improve-industry-progress.md`：为新增的有限 C05 TuShare 同步命令及现有 C06-M01 窗口回填增加低噪声进度显示。

## User Scenarios & Testing

### User Story 1 - 观察 C05 行业成员同步 (Priority: P1)

操作者通过新增的 C05 有限 TuShare 同步命令运行指定行业时，能看到冻结行业范围的源收集进度，并在结束时看到原业务结果及原因汇总。

**Why this priority**: C05 是 C06 成员统计的上游，服务目前没有操作者命令入口；增加有限命令后，操作者能运行被明确指定的同步范围并观察进展。

**Independent Test**: 使用 fake transport 和事务连接调用新增命令，指定 3 个行业，核对源收集进度恰好推进 3 次且同步服务结果/事务语义不变。

**Acceptance Scenarios**:

1. **Given** 操作者显式提供目标日和 3 个行业代码，**When** 新命令执行同步，**Then** 进度总数为 3，每个完成源收集的行业恰好推进一次；若源读取失败则关闭进度并遵循既有 fail-fast 与事务规则。
2. **Given** 操作者未提供行业代码或目标日，**When** 调用新命令，**Then** 参数校验拒绝隐式全量范围，不发出 TuShare 请求或数据库写入。

### User Story 2 - 观察 C06-M01 有限窗口回填 (Priority: P1)

操作者通过现有命令执行目标日 `2026-11-19` 的 61 交易日窗口时，能观察每个行业日审计键的处理终态，并在结构化结果中保留可用与缺口事实。

**Why this priority**: 该窗口最多有 165 个行业及 10,065 个行业日键，现入口仅结束后输出 JSON；运行时反馈不能取代窗口完整性和 C07 输入门禁。

**Independent Test**: 加载窗口 fixture，构造 9,455 个可用与 610 个不可用行业日键，断言总分母 10,065、所有键各有一次处理终态，且原结果仍是 partial、没有为缺口写假行情。

**Acceptance Scenarios**:

1. **Given** 冻结 31 个一级、134 个二级行业及 61 个交易日，**When** 窗口所有键处理完毕，**Then** 进度总数为 10,065，源空行业对应缺口仍在原审计中。
2. **Given** TTY 与非 TTY 两种终端，**When** 窗口运行，**Then** TTY 仅使用单行动态显示；非 TTY 输出 started、每 100 项或 60 秒快照及 finished，进度写 stderr，原 JSON stdout 可直接解析。

### Edge Cases

- 空工作范围沿用原业务行为，不伪造非零分母或完成事件。
- 429 重试不能重复推进工作项，也不能改变请求节流、退避或调用顺序。
- 终端写入异常或 KeyboardInterrupt 必须关闭显示器；不得覆盖服务异常、改变事务提交/回滚或伪造 finished。
- 进度完成但存在源缺口、成员不完整或业务 partial 时，结果状态与原因保持原样。
- 日志不得输出原始响应、SQL、连接信息、凭据或未脱敏异常正文。

## Requirements

### Functional Requirements

- **FR-001**: C05 新增的有限 TuShare CLI 与 C06-M01 窗口 CLI MUST 以各自冻结后的业务工作项作为进度分母；C05 按显式行业代码计，窗口按 `(level, industry_code, trade_date)` 唯一键计。
- **FR-002**: 每个成功完成源收集/行业日处理的工作项 MUST 恰好推进一次；网络请求、响应行数、重试次数和数据库写入行数不得作为工作项完成数。原服务 fail-fast 时不得为未处理项伪造终态或 finished。
- **FR-003**: TTY MUST 仅在 stderr 上提供单个动态进度行；非 TTY MUST 仅在 stderr 输出 started、每 100 项或 60 秒的 running 快照和 finished。
- **FR-004**: 进度显示 MUST 在服务调用默认静默，并由 C05 新增有限 CLI 与既有 C06-M01 CLI 选择显示模式；C06-M01 原业务 stdout/JSON、结果对象、报告 schema 和退出码保持兼容。
- **FR-005**: C05 新命令 MUST 要求显式 `--as-of-date` 和至少一个 `--industry-code`，固定 TuShare 来源；不得默认同步全目录。摘要输出稳定 JSON，进度只写 stderr。
- **FR-006**: 进度到 100% MUST 仅表示冻结工作项都有处理终态；不得推导全目录/全历史覆盖、成员完整、事务成功或 C07 READY。
- **FR-007**: 显示器失败或中断 MUST 关闭显示，并保留原有业务异常优先级、事务边界、提交/回滚和退出语义。
- **FR-008**: 该改动 MUST 不增加 TuShare 请求或更改请求参数、顺序、重试、并发、退避及共享每分钟 200 次预算。
- **FR-009**: 进度和聚合摘要 MUST 只包含安全代码、稳定原因与计数，不得泄漏原始响应、SQL、连接信息、凭据或异常正文。
- **FR-010**: C05/C06 业务表、字段、SQL/DDL、来源、单位、成员统计、覆盖分母、PARTIAL/READY 规则及 JSON 业务报告 MUST 保持不变。
- **FR-011**: 默认验收 MUST 离线执行，并覆盖 C05 新 CLI 与 C06-M01 窗口 CLI 的有限输入、成功、不可用、失败、异常关闭及进度守恒。

### Key Entities

- **行业工作项**：C05 新命令中操作者显式提供的冻结行业代码；进度表示该行业源范围已校验收集，不代表事务提交。
- **行业日工作项**：由层级、行业代码和交易日唯一确定的窗口审计项；可用性来自现有窗口收集与缺口结果。
- **进度快照**：仅运行期显示的总数、完成数、终态分类计数和阶段；不持久化，不成为业务表或报告字段。

## Success Criteria

### Measurable Outcomes

- **SC-001**: 两条获准的处理路径中，每个成功处理的冻结工作项进度事件恰好一次；失败中断时不虚构未处理项或 finished。
- **SC-002**: TTY 测试只观察到一个动态显示实例；非 TTY 测试仅在启动、每 100 项或 60 秒、结束时产生普通文本快照。
- **SC-003**: 对同一离线 fixture，注入进度显示前后 TuShare 请求记录、SQL/事务记录、业务结果和退出码完全一致。
- **SC-004**: 10,065 键窗口样例结束显示 100% 时，610 个不可用键仍在原缺口结果中，业务状态仍为 PARTIAL。
- **SC-005**: 进度关闭或日志输出异常测试中，原业务异常、事务结果和脱敏边界均保持既有行为。

## Assumptions

- 新增的 C05 CLI 是用户明确批准的范围扩展；仅支持显式有限行业范围和目标日期，不提供全目录默认值。
- C06 普通 `prepare_sector_market_data` 目前是无命令行调用方的库服务，本切片不新增其调用入口。
- 旧 AKShare `industry_meta.main --show` 与 TuShare C05 同步不是同一流程，不在本切片改造。
- TTY 与非 TTY 的区分由现有 CLI stderr 决定；普通库调用不显示进度。
- 本切片不新增持久化实体、外部接口或依赖，复用已锁定的进度库。
- 固定用户工作区与 feature 指针优先保留；SpecKit 文档在 `specs/010-improve-c05-c06-industry-progress/` 下隔离生成，不切换分支。

## Clarifications

### Session 2026-11-25

- Q: 是否需为此临时日志优化生成 `data-model.md`、`contracts/` 和 `quickstart.md`？→ A: 不需要时省略；只保留规格检查清单与实现确实需要的文档。
- Q: C05 同步没有命令行调用方时，是否把有限同步入口一并纳入本切片？→ A: 是；新增命令要求显式目标日和行业代码范围，不提供隐式全目录同步；C06 普通库服务和旧 AKShare `--show` 不新增或改造入口。

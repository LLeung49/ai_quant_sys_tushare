# C11：生成只读板块机会快照

日期：2026-12-05。状态：**原料卡已审阅；规格、计划和任务待审阅，实施与验收未开始**。

用户已确认纯只读内存组合，允许将业务规则按 C08 风格合并；真实验收只读正式库 2026-12-01 至 12-03 的既有 C07/C08 成功快照，不写库、不联网补数。

## 1. 做什么

C11 像给中期趋势和短期异动做一张对照卡：对同一交易日、同一行业，先看中期所处状态，再结合短期方向，给出旧版的机会状态、观察建议及证据。它是 C12、C13 和 C14 可读取的研究输入，不是交易指令。

```mermaid
flowchart LR
  M["C07 中期成功快照"] --> O["C11 只读组合与旧规则"]
  S["C08 短期成功快照"] --> O
  O --> R["机会及质量只读查询"]
  R --> E["C12 ETF 候选"]
  R --> T["C13 趋势个股"]
  R --> W["C14 只读驾驶舱"]
```

本卡按用户“不接入写入能力”的明确范围，拟**按请求只读现有成功快照、内存中计算结果**；不建表、不持久化新机会快照、不提供自选或决策写接口。这里的“快照”是标明输入日期和来源的计算结果，不冒称已冻结、可复现的历史持久化记录。C12/C13 若需要物理快照或稳定 ID，必须另经用户确认，不能由本卡暗中增加写入。

## 2. 为什么这样设计

**固定旧版已物理核对**，旧提交 `bb0f96d493f6634a08a21750d96bcdd606231926`，只读归档，未连接旧库：

| 旧文件及 Git blob | 已核对事实 |
| --- | --- |
| `research/orchestrator/service.py` `7854f2de570d7cfc373c311253fecaf401afab53` | `build_sector_opportunity_snapshots` 以 v1 行为主体，按 `sector_name` 精确连接 v2 标签，逐行生成 `sector_opportunity`；默认 `persist=True` |
| `orchestrator/rules.py` `88f5e523951f0730629b6b0c99a2ae1629fcd7d2`、`labels.py` `7d6e77b5797ea102d4b60d5e8c8996fdfcb174b7` | `score_eligible` 不成立抛错；风险优先，短期标签归一为 positive / negative / mixed / neutral / none |
| `orchestrator/confidence.py` `cba0564ecf6b92d7d29f425d44aae9e05220890a` | 从 phase confidence、participation、五日排名变化和方向计算支持/冲突数、置信度、原因及 playbook；不预测收益 |
| `orchestrator/store.py` `63ca2bea056cf080459c30495493bc6bc3c979f0`、`run_daily.py` `478e9a704714bbf75724308946b647d3471b1147` | 旧版写入 `research_candidate_snapshot`、创建运行日志，支持 live/delayed/backfill；默认加载 v1 / `v2_short_term`，既不隔离当前 TuShare 新短期模型，也未在旧 SQL 按成功日志和来源限定 |
| `api/research_router.py` `67d8f34a10faa87198c4b974916a37e82d6d4967` | `GET /api/v1/sector-rotation/research/opportunities` 读旧表；同文件还包含 watchlist/decisions POST，不属于本卡 |
| `web/.../research-cockpit/TodaysOpportunities.tsx`、当前 `web/src/features/legacy-sector-rotation/research-cockpit/` | 旧摘要及当前保留的驾驶舱组件依赖其他候选与摘要接口；C11 提供机会读取契约，不把 C12–C14 假装已经完成 |

**四种选择。** ①完整复制旧研究系统会引入自选、人工决策和财务等无关能力，放弃；②直接使用旧表/API 假定当前库已有数据且旧 SQL 能识别新短期模型，证据不足，放弃；③复用现有 C07/C08 成功快照、固定旧纯函数和最小只读接口，采用；④实时联网或补齐全部历史，放弃。旧 `CandidateSnapshot` 字段用于输出兼容参考，不把临时对象说成真实数据库行。

**三个具体陷阱。**

1. **标签缺失与短期未运行：** 旧函数把缺失 v2 行变成空标签并判 `none`，会把短期运行失败伪装成“无异动”。先核验同日期、层级、来源的成功 C08 运行；某行业无行或 `score_eligible=0` 时标 `not_available/partial`，不把它当有效 `none`。确有成功行且标签为空才传入旧 `none`。
2. **不同来源和新旧模型：** 旧 SQL 固定 `v2_short_term`，当前 TuShare 的实际模型是 `v2_short_term_pit_v1`；忽略 `source_stage` 或 run 状态会混用旧源和失败快照。查询显式按日期、层级、来源及模型与 `run_id` 成功日志校验，不能回退最近其他日期。
3. **分数/阈值与缺值：** 旧证据里 `phase_confidence >= 0.60`、`participation_score > 0`、`rank_change_5d > 0`，支持数不少于 3 才 high；这些是不同量纲，不能相加成新收益分，更不能将 NULL 填零制造证据。保留原值和判断顺序，非有限或非法值标质量异常，不静默输出“无机会”。

## 3. 前提与边界

### 3.1 上游架构约束承接

| 约束 | C11 的具体承接 |
| --- | --- |
| 固定旧版、旧消费字段优先 | 物理读旧 service / rules / 表及只读接口；输出保留旧字段语义，以下第 7 节如实区分旧物理表和当前内存结果 |
| 按既有尺度对照 | 固定旧纯函数 + 同输入离线 fixture；用户 2026-12-05 明确不拉真实 AKShare，TuShare 阶段只读已有本地 C07/C08 事实 |
| 两个源分别独立、风险优先 | 中期 v1 拥有行业全集；短期仅提供标签，不重新计算中期得分；缺 v2 时披露不可用 |
| 本机只读，不引入写入能力 | 不复制 `run_daily.py` 的建表/写日志/持久化，不提供 watchlist、decision 或交易写端点；接口本身只读 |
| C07/C08 时点与质量 | 两条输入均需相同日期/层级/来源且成功；有记录不等于有足够质量，partial、跳过和未知均显式披露 |
| 用户既定实用范围 | 301661.SZ 两行业保持 partial；362 pending 继续隔离，不追查、不批量补数；不扩大短期历史 |
| 无财务、Repair Alpha、调度 | 不接财务、修复个股、外部行情服务、定时器或额外平台；C12/C13/C14 的工作不提前冒充完成 |
| 凭据与库 | 只访问独立项目库、不连旧库，凭据不输出；默认离线测试；本卡不发 TuShare 请求，不把每分钟 200 次要求描述成已有运行保证 |

**已批准例外：** 用户已明确以离线固定旧纯函数对照替代真实 AKShare 基线，并要求不接写入能力；因此不实现旧模式的持久化、实时/回填写入。此调整只适用于本卡，不自动授权修改全局历史架构文档或把当前结果称为历史时点快照。

## 4. 依赖及消费

| 输入/消费方 | 事实和边界 |
| --- | --- |
| C07 | `sector_rotation_sector_daily_snapshot`：日期、层级、名称、`score_eligible`、lifecycle、phase、confidence、`participation_score`、`rank_change_5d`、`composite_score`；以 `sector_rotation_run_log` 成功运行过滤 |
| C08 | `sector_rotation_short_term_daily_snapshot`：名称、`short_term_labels`、`score_eligible`、覆盖状态；TuShare 模型 `v2_short_term_pit_v1`，通过成功日志和 `source_stage=tushare` 限定 |
| C09 | 已有板块行情抽屉；C11 不重复读取证券 K 线、不新增行情计算 |
| C12/C13/C14 | 读取本卡机会字段及可用性；C11 不输出 ETF/个股候选、写操作或假 ID |
| 现有 Web | 当前已有研究驾驶舱部分组件，但其其他候选 API 未完成；本卡不将整套驾驶舱标为可用 |

## 5. 一次具体使用

以下是**离线 fixture 示例，不是正式库事实**：2026-12-03 二级 `种植业`，中期成功行 `score_eligible=1`、`lifecycle_state=trending`、`phase_confidence=0.70`、`participation_score=0.2`、`rank_change_5d=1`、`composite_score=0.65`；同日短期成功行标签 `pulse_up`。旧规则得到方向 `positive`、状态 `trend_reinforced`、playbook `trend_follow`；四项支持、零冲突，置信度 `high`，候选分数仍为 0.65。若 C08 当天未成功，结果应标不可用，不可把缺失当 `none`；若短期成功行标签为空，则旧规则 `none` 得到 `trend_continue`。

```mermaid
sequenceDiagram
  actor U as 用户或只读消费方
  participant API as 机会只读接口
  participant DB as 本地 C07/C08 快照和成功日志
  participant F as 固定旧纯规则
  U->>API: 日期、行业层级、来源
  API->>DB: 读取同日成功的中期与短期事实
  DB-->>API: 行业行、运行和覆盖信息
  API->>API: 检查模型、来源、质量和唯一身份
  API->>F: 对可用的同行业输入组合分类
  F-->>API: 状态、建议、证据与分数
  API-->>U: 只读结果与 partial / 不可用原因
```

流程：①验证业务日期和层级，系统派生源模型与成功 run；②以同日同层级中期行业为主逐行关联短期，阻断缺失与无效输入；③对可验证输入运行旧规则并返回结果和来源说明，**不写库**。

## 6. 接口和字段

### 输入单 A：业务意图

| 字段 | 类型 / 必填 | 示例 | 规则 |
| --- | --- | --- | --- |
| `as_of_date` | ISO 日期 / 是 | `2026-12-03` | 必须为请求日期，绝不回退到最近日期 |
| `level` | 1 或 2 / 否 | `2` | 默认 2，仅允许申万一级、二级 |
| `sector_name` | 字符串 / 否 | `种植业` | 不传返回该截面；传入须精确匹配，不能跨层按名称猜代码 |
| `source_stage` | 枚举 / 否 | `tushare` | 默认 `tushare`；隔离其他来源，无法证明数据则不可用 |

### 输入单 B：系统派生

| 字段 | 类型 | 来源 / 约束 |
| --- | --- | --- |
| `medium_model_version` | 字符串 | C07 对应 `v1`；由系统确定，不要求用户填写 |
| `short_model_version` | 字符串 | TuShare 使用 `v2_short_term_pit_v1`，基线来源使用 `v2_short_term`；不可混用 |
| `medium_run_id` / `short_run_id` | UUID | 来自各自成功日志，与对应快照日期、层级、模型、来源一致 |
| 行业身份与覆盖 | 名称、层级、质量 | 同一截面必须唯一；partial 和缺行分别记录，不能匹配跨日同名记录 |

### 输出单 A：业务结果

| 字段 | 类型 | 示例 / 约束 |
| --- | --- | --- |
| `sector_name`、`sector_level` | 字符串、整数 | `种植业`、2；沿旧行业名主体，唯一性不足时不猜 |
| `candidate_status`、`candidate_score` | 枚举、可空数 | `trend_reinforced`、0.65；score 沿用 C07 的 `composite_score`，不是收益预测 |
| `feature_json` | 对象 | 生命周期、phase、短期方向、playbook、支持/冲突数、置信度；字段保留旧含义 |
| `reasons_json`、`risk_flags_json` | 数组 | 原因与风险，保留旧语义；没有证据不补造 |
| `availability` | `available` / `partial` / `not_available` | 区分可计算、部分缺失、没有成功输入；空结果不等于无机会 |

### 输出单 B：溯源

返回请求日期、来源、两个模型及各自成功运行 ID、覆盖/跳过数量、质量说明；计算时间可展示但不冒称历史可得时间。旧 `snapshot_mode`、`data_available_at`、`execution_eligible_at` 没有充分证据时不可填伪值；本卡结果没有持久化 `id`，不支持依赖该 ID 的写操作。

```python
@dataclass(frozen=True)
class SectorOpportunityQuery:
    as_of_date: date
    sector_level: int = 2
    source_stage: str = "tushare"
    sector_name: str | None = None

def read_sector_opportunities(query: SectorOpportunityQuery) -> SectorOpportunityResult:
    """只读组合指定截面的机会结果与可用性。"""
```

一行行看：查询对象只含操作者意图；日期决定截止截面，层级决定申万范围，来源隔离事实，可选名称缩小结果；读取函数返回机会与溯源/可用性，并无写库参数。具体结果类型在实现时按上表字段定义，不能附加伪持久 ID。

## 7. 规则与物理结构

**旧分类按顺序：** `exit` 或 phase `accel_down` → `avoid`；`divergence/crowded` 遇 negative/mixed → `risk_reduce`，否则 `cooling_watch`；`trending` 遇负/混合 → `trend_conflict`、正 → `trend_reinforced`、其余 → `trend_continue`；`emerging` 或 `reversal_confirmed` 遇负/混合 → `repair_watch`、正 → `recovery_confirming`、其余 → `recovery_confirmed`；`repair` 遇正 → `recovery_early`，其余 → `repair_watch`；其他 → `neutral`。`score_eligible=false` 不计算。短期正标签为 `pulse_up/extreme_up/limit_cluster/short_rebound_candidate`，负标签为 `pulse_down/extreme_down/limit_panic/short_breakdown_candidate`；正负同现 `mixed`，仅 `volume_spike` 为 `neutral`，没有已知标签为 `none`。

**建议映射：** trend_reinforced/continue → trend_follow；trend_conflict/cooling_watch → hold_only；recovery_early → early_repair；recovery_confirming/confirmed → repair_probe；repair_watch/neutral → observe；risk_reduce → risk_reduce；avoid → avoid。mixed 或指定负向冲突时 confidence 为 low，否则支持数 ≥3 为 high、其余 medium。保留旧 `reasons` 和 `risk_flags` 顺序；这些类别只是研究辅助。

### 7.1 旧物理表、当前存量与本卡目标

| 对照 | 真实结构与用途 |
| --- | --- |
| 固定旧版 | `research_candidate_snapshot`，由 `orchestrator/store.py` 创建并由研究路由读取，物理 DDL 如下；旧唯一键并不包含 `sector_level`，不能假定同名不同层级必然无冲突 |
| 当前项目 | 仓库 SQL 001–007 有行情、C07/C08、C10 表；未发现该研究表的项目 migration。本轮没有连接数据库检查，因此不声称物理库是否存在此表或其中数据 |
| 本卡目标 | 不建表、不写表；从现有 C07/C08 表及成功日志只读计算，结果是临时视图，不声称与旧表 SQL 物理兼容或拥有持久化 ID |

旧实际 DDL（只作物理对照，**不是本卡待执行脚本**）：

```sql
CREATE TABLE IF NOT EXISTS research_candidate_snapshot (
    id BIGINT NOT NULL AUTO_INCREMENT,
    as_of_date DATE NOT NULL,
    entity_type VARCHAR(32) NOT NULL,
    entity_code VARCHAR(128) NOT NULL,
    sector_level TINYINT NULL,
    sector_name VARCHAR(128) NULL,
    strategy_type VARCHAR(64) NOT NULL,
    candidate_status VARCHAR(32) NOT NULL,
    candidate_score DOUBLE NULL,
    research_status VARCHAR(32) NOT NULL,
    validation_status VARCHAR(32) NOT NULL,
    execution_status VARCHAR(32) NOT NULL,
    model_version VARCHAR(64) NOT NULL,
    config_hash VARCHAR(64) NOT NULL,
    run_id VARCHAR(64) NOT NULL,
    snapshot_mode VARCHAR(16) NOT NULL,
    data_available_at DATETIME NULL,
    run_at DATETIME NULL,
    execution_eligible_at DATETIME NULL,
    availability_basis VARCHAR(32) NULL,
    rank_in_sector INT NULL,
    feature_json JSON NOT NULL,
    reasons_json JSON NOT NULL,
    risk_flags_json JSON NOT NULL,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (id),
    UNIQUE KEY uk_research_snapshot_identity
      (as_of_date, entity_type, entity_code, strategy_type, model_version, config_hash, snapshot_mode),
    KEY idx_research_rank (as_of_date, sector_level, sector_name, strategy_type, rank_in_sector),
    KEY idx_research_snapshot_execution (snapshot_mode, execution_eligible_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8;
```

## 8. 可判定验收标准

1. 对固定旧 `labels/rules/confidence` 同输入离线 fixture，逐项比较方向、状态、playbook、支持/冲突数、置信度、原因与风险；覆盖所有生命周期及阈值两侧。
2. 混合标签、空标签、短期未运行、单行业短期缺行、`score_eligible=0`、NULL 和非有限值分别有断言；空标签与输入不可用不能混淆。
3. API 对来源、日期、层级、模型、成功运行隔离；两个成功日但请求缺日不得回退；重复名称或身份冲突显式拒绝/标记，不合并。
4. 仅在后续用户授权的本地数据范围只读检查实际 C07/C08 截面；报告候选、partial、不可用和缺口，不连接旧库、不联网；不能因本卡编制就声称真实结果已存在。
5. 证实读取调用不执行任何 INSERT/UPDATE/DELETE/DDL；没有 POST 自选/决策、财务、Repair Alpha、定时及外部行情请求。

## 9. 不做什么

不创建 `research_candidate_snapshot`，不建机会物理快照、运行日志或历史补算，不伪造 live/backfill 的持久化及可执行时间；不复制旧 watchlist/decisions 写接口，不做财务、Repair Alpha、证券候选、策略交易或完整驾驶舱。不能以空候选替代失败，也不能用当前成员或未来数据伪装历史。任何未来需要实体快照写入或稳定 ID 的要求须另行明确授权。

## 10. 离线保护网

| 测试 | 例子与预期 |
| --- | --- |
| 旧规则同输入 | `trending + pulse_up` → `trend_reinforced`；`exit + pulse_up` → `avoid`；各状态和建议映射逐项匹配固定旧纯函数 |
| 冲突/阈值 | 正负标签同时存在 → mixed；confidence 恰为 0.60 算支持，小于 0.60 不算；三个支持无冲突 → high，有冲突 → low |
| 数据质量 | v1 不合格不输出可用机会；短期无成功记录与成功但空标签分别为 not_available 与 none；partial 真实披露 |
| 来源与日期 | TuShare 读取 `v2_short_term_pit_v1`，基线与来源分开；拒绝跨日期、层级和 run 的拼接 |
| 只读 | mock/假连接对写 SQL 立即失败；接口不存在自选、决策 POST；既有 C07/C08 查询和 C09 抽屉回归 |

默认使用 `.venv/bin/pytest -q` 与项目现有离线测试设施；后续可为本卡添加具体单测文件。真实本机只读验收与浏览器样本必须另行报告，不能用 fixture 成绩代替。

## 11. 后续交付物白名单

下列为审阅通过后实施的最小文件集；当前仅编写规格文档，尚未创建业务或测试文件：

- `src/morning_conference/sector_rotation2/sector_opportunities.py`：按用户批准合并旧纯规则与只读组合；不复制旧写入 store 或每日写入口。
- `src/morning_conference/sector_rotation2/api/research_router.py`、现有 `api/router.py`、`api/repository.py`：仅新增机会只读路由和成功快照读取；沿用 `/api/v1/sector-rotation/research/opportunities`，清晰返回临时结果与可用性。
- `tests/fixtures/c11/legacy_rules.py`、`tests/morning_conference/test_sector_opportunity.py`、`tests/api/test_sector_opportunity_api.py`：固定旧纯函数对照、质量和只读契约；测试文件名避免与现有模块冲突。
- `docs/reports/C11-sector-opportunities-acceptance.md`、`docs/STATUS.md`、`README.md`，以及项目流程要求的一套 `specs/c11-build-sector-opportunities/` 规格、计划和任务。

原料卡已获审阅；当前只编制规格、计划与任务，未编写业务代码或测试，未查询本地或旧数据库，也未联网获取行情。是否需要持久化快照不是本卡已授权事项。

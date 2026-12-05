# C11 规格：只读板块机会

**分支** `feat/c11-sector-opportunities` · **状态** 任务待审阅，未实施 · **来源** 已审阅 C11 原料卡和用户补充

## 用户场景

### US1：同日组合中短期事实（P1）

给定交易日、层级和来源，以 C07 成功中期截面为主体，精确匹配同日 C08 成功短期截面的行业，按固定旧规则计算方向、机会状态、建议及可解释证据。中期或短期未运行、某行业缺行或不合格应显示不可用；短期成功且该行标签为空才是旧规则的 `none`。

**独立验收：** 以固定旧纯函数及相同离线输入逐项比较方向、状态、建议、支持/冲突、置信度、原因及风险；边界输入分别覆盖，任何读取不执行写 SQL。

### US2：通过既有路径只读查询（P1）

调用 `GET /api/v1/sector-rotation/research/opportunities`，传指定日期、可选层级和行业名称，获得该截面的内存计算结果及来源/可用性，不回退其他日期、层级或来源。用户能够区分空结果、部分质量受限和无成功输入。

**独立验收：** 离线 API 测试覆盖参数、截面隔离、成功与缺失、partial 和错误；接口只支持 GET，不创造持久 ID 或写路径。

### US3：正式库已有数据只读验收（P1）

对正式库现有 2026-12-01 至 12-03 的 C07/C08 快照及成功日志进行有限只读验证，报告每一天、层级、可计算数、partial 和不可用原因；不写数据库、不联网补数据。

**独立验收：** 以只读连接和查询调用，检查明确的日期与来源并回读接口；实际缺失就如实报告，不将 fixture 当作真实成功。

## 功能要求

- FR01 只读 `sector_rotation_sector_daily_snapshot`、`sector_rotation_short_term_daily_snapshot` 和 `sector_rotation_run_log`；按 `run_id`、日期、层级、模型、来源同时匹配 `succeeded`；不得跨源或跨日回退，不读旧库或请求行情源。
- FR02 `source_stage=tushare` 时 C07 模型 `v1`、C08 模型 `v2_short_term_pit_v1`；离线基线使用其 `v2_short_term`，不得把其他来源的运行拼接。
- FR03 正负短期标签并存为 mixed；成功短期行且空标签为 none，缺行、无成功运行或 `score_eligible=0` 则不得当 none。中期不合格、输入非有限或身份重复不得输出可用机会；保留 partial 与质量原因。
- FR04 复现原料卡第 7 节风险优先分类、建议映射及旧证据顺序，包括 `phase_confidence >= 0.60`、`participation_score > 0`、`rank_change_5d > 0`，支持至少 3 且无冲突为 high，冲突为 low；不把分数量纲混算或缺值补零。
- FR05 输出旧语义 `sector_name`、`sector_level`、`candidate_status`、`candidate_score`、`feature_json`、`reasons_json`、`risk_flags_json`，另提供 `availability`、模型、来源、成功运行 ID 和质量说明。`candidate_score` 沿用中期 `composite_score`，不预测收益。
- FR06 查询路径为 `/api/v1/sector-rotation/research/opportunities`；明确日期、层级、可选名称和来源；响应保留 `opportunities` 顶层集合。结果内存生成，不制造数据库 ID、snapshot_mode、执行时间或可回溯冻结证据。旧客户端若要求持久 ID 或模式，必须显示不兼容，不能构造伪值。
- FR07 整个 C11 不建 `research_candidate_snapshot`、不写运行日志或其他表，不接 POST 自选/决策、财务、Repair Alpha、交易、调度与历史补采。使用现有 Python/FastAPI 和数据库连接，不增加依赖。
- FR08 用户明确授权 2026-12-01 至 12-03 现有正式库数据只读验收；不写正式库、测试库或任何业务表，不联网。离线测试以假数据模拟查询，不依赖数据库在线。
- FR09 用户准许将业务规则合并为轻量模块；保留旧 `labels/rules/confidence` 的固定源码和同输入离线对照。既有两个 partial 行业与 362 pending 保持原状，不追查、补数或扩大短期历史。

## 成功标准

1. 全生命周期、phase 优先级、正/负/混合/空标签、0.60 阈值和冲突边界均与旧纯函数同输入对照；每项有断言。
2. mock 连接拒绝任何 INSERT/UPDATE/DELETE/DDL；缺运行、缺个体、失败、空标签、partial、非有限数值和重复身份均有独立测试。
3. API 在指定日期的 C07/C08 同源成功记录基础上返回真实可计算项目和不可用说明；任何截面不可用时不返回误导性的成功空池。
4. 对 2026-12-01 至 12-03 现有正式数据进行只读验证，记录两层级可用数量、partial 和未生成项；覆盖不足则如实标部分或未通过。
5. 完整默认离线回归通过，记录实际命令与限制；本切片不修改 Web 或宣称完整研究驾驶舱已经可用。

## 约束与兼容性

既有研究驾驶舱客户端要求 `id` 和 `snapshot_mode` 等持久化字段，而本方案明确无实体 ID、无持久模式；不为迎合该客户端伪造数据。本切片提供可独立验证的只读接口，客户端适配属于 C14，历史结果随后可能随上游快照修订而变化。当前仅为规划，未联网、未读正式库、未执行测试。

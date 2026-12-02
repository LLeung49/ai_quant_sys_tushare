# C07 需求规格：恢复板块轮动中期

**状态：任务审查前；功能 NOT_RUN。** 来源：C07 原料卡与固定旧提交 bb0f96d493f6634a08a21750d96bcdd606231926。

## 用户场景

### US1：按目标日生成中期快照（P1）

给定目标交易日、行业层级、来源阶段和模型版本，系统只使用目标日及此前的同源行情与 PIT 成员计算中期指标。行业历史不足、成员覆盖未知或截面少于 20 个行业时，不生成伪排名，并返回可见的 partial/not_available 原因。

### US2：查看中期排名与生命周期（P1）

研究者选择一级或二级和可用日期，查看同一模型版本的排名、综合分、阶段、生命周期、来源与覆盖。以 2026-11-19 当前正式数据为例，只有一个 partial 行业日时页面必须显示数据不足，不能展示假榜单。

### US3：查看日期、历史轨迹与回放数据（P2）

研究者查看成功快照日期、交易日可用性、最多五个行业的历史轨迹及指定区间的全市场回放数据。API 只返回 succeeded 运行产生的同层级、同版本、同来源快照；缺口保持断开并说明。

## 外部业务意图输入

- as_of_date：显式目标日，不以服务器当前日期替代。
- sector_level：只允许 1 或 2。
- source_stage：akshare_baseline 或 tushare，禁止自动回退和跨源拼接。
- model_version：固定旧版默认 v1；变更模型参数必须新版本。

## 功能要求

- FR-001：复用固定旧版 v1 的 RS 5/20/60、横截面评分、阶段确认和 Lifecycle V0；相同输入可复现。
- FR-002：最低行业历史 60 个有效交易日；横截面至少 20 个有效行业；成员覆盖率低于 0.80 的行业不参与评分。
- FR-003：评分权重为趋势 0.45、速度 0.25、加速度 0.15、参与度 0.15，最低可用权重 0.60；缺失不填 0。
- FR-004：阶段进入阈值 0.25、保持阈值 0.10，最近三日候选至少出现两次才确认；历史读取严格早于目标日。
- FR-005：Lifecycle V0 输出 exit/divergence/crowded/trending/emerging/repair/neutral 及动作、原因、持续日，不改变分数或排名。
- FR-006：保留 sector_rotation_run_log 与 sector_rotation_sector_daily_snapshot 物理语义；失败运行有日志但不产生或覆盖成功快照，同日同版本重跑幂等。
- FR-007：快照记录 source_stage、data_source、coverage_status、source_observed_at 或等价可审计列；AKShare 与 TuShare 不共享历史序列。
- FR-008：提供 /api/v1/sector-rotation/available-dates、calendar-availability、snapshot、sector-history、replay 五个只读端点，保留统一错误信封。
- FR-009：页面展示日期、层级、来源、排名、阶段、生命周期与不可用原因；空结果不解释为无机会。
- FR-010：默认离线；独立测试库验证真实 DDL、旧查询、唯一键、回滚和幂等；正式有限联调与数据覆盖分开判定。

## 验收情境

1. 两个来源的点位不同且从不拼接；同一来源 60 日数据才能计算对应窗口。
2. 19 个行业或只有一天数据时 score_eligible 为 false，API/page 显示 not_available。
3. 20 个及以上有效行业按固定权重得到稳定排名；同分使用旧版 method=min 语义。
4. 阶段只读此前快照，三日两次确认；Lifecycle 状态变化正确累计 age。
5. failed 运行不进入五个只读端点；重跑只更新同一唯一快照。
6. 页面构建成功并能以离线 fixture 呈现完整、partial 和 not_available 三种状态。

## 明确不做

不实现 C08 短期、C09 新回放算法、C10 行情抽屉、MACD 池、研究候选、财务、Repair Alpha、策略调参、全量历史自动下载、定时、部署、旧库访问或两种指数拼接。

## 上游依赖与已批准调整

C05 industry_meta、C06 sector_market_data 与 trade_sector_daily 已物理存在。固定旧源码、DDL、API 和页面已从固定提交按 blob 读取。用户已批准将默认模型字面量校正为 v1，并扩展 pyproject/uv.lock 与最小 Web 构建入口白名单。


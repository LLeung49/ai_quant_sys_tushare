# C13 规格：只读趋势个股候选

**分支** `feat/c13-stock-candidates` · **状态** 已批准实施；验证证据及剩余测试见验收报告。

## 用户场景

### US1：组合行业与个股趋势（P1）

选择日期、层级和来源，以同日 C11 `trend_follow` 行业为入口，通过本地目标日成员、股票 qfq 和行业日线计算相对强弱、结构、持续性与风险，返回行业内排名、状态和质量说明。缺行业机会、成员/行情或足够历史不得伪造有效候选；C11 partial 和成员、上市、停牌证据局限向下传递。

**独立验收：** 对固定旧纯函数的相同输入逐项比较相对收益、分位、结构、风险、评分、排名和分类；单独记录用户确认的两处字段映射及持续性转换与旧实际输出的差异。

### US2：通过只读接口查询（P1）

`GET /api/v1/sector-rotation/research/stock-candidates` 按指定日期、层级、来源和可选行业返回临时 `stock_trend` 候选、来源及质量。显式 `snapshot_mode` 返回 422；不提供 Repair Alpha，不创建持久 ID，缺输入与有效空结果区分。

**独立验收：** 用离线 API 测试验证身份、来源、日期、截面和数据质量，拒绝写 SQL/外部网络及任何新增写接口。

### US3：本机只读数据验收（P1）

后续只读核查既有 C11/C05/C02/C06 本地数据及连续历史是否满足计算；记录可计算、partial、不可用与身份未知数量，缺失不补、不触发实时 TuShare 或 AKShare。

**独立验收：** 只读事务中的真实接口结果与来源和运行上下文可对账；数据不足如实受限，不以 fixture 冒充正式候选。

## 功能要求

- FR01 仅处理 C11 同日期、层级、来源且 `playbook=trend_follow` 的可计算行业，继承 C11 可用性；未成功运行、输入缺失或数据源不匹配不得回退他日或其他源。
- FR02 只读 `trade_sw_member_history`、`trade_sw_industry`、`trade_stock_daily_qfq`、`trade_sector_daily`、`trade_security_daily_suspension` 及已有本地名单；成员按 `in_date <= day < out_date`，日期内外及来源观察限制须披露。不得用当前 `trade_stock_status` 代替历史成员或请求实时上市信息。
- FR03 ETF 不进入股票候选；明确停牌/不符合上市年龄者排除；缺上市、停牌、可交易证据为 unknown 或 partial，不冒称已符合。120 日为自然日；待证据不足不得伪造时间或状态。
- FR04 同股票有效 qfq 的 `rebuild_source`、`rebuild_validation_status`、非空 `adjustment_asof` 一致，不混锚、pending、未来行或假价格；目标日须有有效行情。行业数据使用 C06 实际来源并标注差异，不证明当时可得的历史前复权。
- FR05 固定旧算法使用 5/10/20 日对齐的股票减行业简单收益、行业内有符号分位数、ER/ADX、结构、风险和行业排名；缺失、不足或非有限输入不补零，不允许跨行业或跨日期排名。参考前高须 `shift(1)`。
- FR06 用户已明确同意将 `alpha_persistence → persistence`、`trend_structure → structure`；用 `_signed_percentile + 0.5` 转成 `[0,1]` 后判断 `>=0.70`，最近最多 10 个可验证日期至少 6 日，`persistence=2×命中数/有效日数−1`。历史不足则质量阻断，不返回可用分数。
- FR07 为补足旧接口未定义的历史分位窗口，用户确认使用**每日行业内 5 日相对收益 `rr_5` 的 `_signed_percentile`** 作为持续性历史，再按 FR06 转换和计算；这是新实现选择，不宣称来自旧源码。每个历史截面使用该日可验证成员，避免用目标日成员倒灌历史。
- FR08 最终 `score_trend_candidates` 的分母、缺项处理及分类优先级保持固定旧函数；当风险非空时分母增加一次完整权重和，不私改为通常加权公式。热龙头需要可信涨停连续性；缺证据时沿旧函数 bonus=0 并明确 unavailable。
- FR09 `GET /api/v1/sector-rotation/research/stock-candidates` 保留旧路径，返回 `stock_trend` 临时 `candidates`、逐项/截面质量、上游和基准；显式 `snapshot_mode` 422，`stock_repair` 不接入；无持久 ID 或写接口。
- FR10 不建 `research_candidate_snapshot`、不写任何业务库或日志，不联网、不发实时 TuShare、不拉真实 AKShare，不接财务、Repair Alpha、定时或交易。既有两个 partial 行业及 362 pending 维持隔离，不追查或补数。

## 成功标准

1. 同输入逐项对照固定旧函数，并在报告中保留旧实际 `persistence/structure` 字段缺失、旧 signed 范围与 0.70 不匹配的输出；FR06 修正结果和差异另列，分数分母仍按旧实现。
2. 至少覆盖历史 5/6/10 天、0.70 临界值、组内并列、连续/缺日、`rr_5` 历史成员变更，验证当前截面不得倒灌历史；历史不足与合法无命中分别表示。
3. API 和存储测试覆盖不同日期/层级/来源/成功 run、成员区间与证据不足、混锚、停牌与未知、缺源、只读 SQL 和外部网络禁止；明确 422 与不支持 Repair。
4. 后续真实本机验收只读核实既有输入和少量样本，记录范围、数量及质量，不构造数据、不联网、不写库；如果真实历史不足则报告受限，不以 fixture 代替。
5. 完整默认离线回归、C11/C12 相关回归与适用 Ruff 通过；若不满足则不得宣称 C13 交付。

## 兼容性与限制

现有 C14 客户端要求持久 ID/mode，本结果没有这些数据；不修改前端、不宣称完整驾驶舱兼容。C13 查询与上游数据均为当前本地读取，不保证过去时点的历史可得性；C05 `source_observed_at` 晚于所需历史日时必须如实披露/降级，不能伪称历史点时。业务取值只供研究，不是交易建议。

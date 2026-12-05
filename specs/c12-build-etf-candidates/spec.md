# C12 规格：只读 ETF 研究候选

**分支** `feat/c12-etf-candidates` · **状态** 任务待审阅、未实施 · **输入** 已审阅 C12 原料卡及用户补充

## 用户场景

### US1：依据可验证映射组合 ETF 候选（P1）

给定日期、行业层级与来源，读取同日 C11 内存机会、已存在且目标日有效的本地 ETF 行业映射、C02 qfq 和 C10 成功 MACD 行，在内存应用旧选择器；返回状态、证据和来源。收益回归映射只称统计关联，不宣称 ETF 真实持仓或官方行业归属。

**独立验收：** 固定旧纯函数与同输入 fixture 比较选择器及 20 日执行证据的全部分支；缺映射或数据时不生成伪候选。

### US2：查询缺失、部分和可用状态（P1）

`GET /api/v1/sector-rotation/research/etf-candidates` 对目标日期按行业或全部行业返回候选、可用性及质量原因。映射表不存在、结构不兼容或无有效映射时明确返回 `not_available`，不是有效空结果，也不按 ETF 名称猜归属。

**独立验收：** 模拟缺表、结构不符、空映射、合法映射和查询失败；旧 `snapshot_mode` 显式传入时返回 422；无持久化 ID 或新增写端点。

### US3：正式库有限只读核验（P1）

仅以只读事务盘点正式库已有 C11、C10、C02 和映射事实并验证接口。若映射表不存在或证据不足，记录受限；不创建表、不生成映射、不联网补数。

**独立验收：** 报告请求日期、层级、来源、映射表存在性和适用结果；模拟/离线 fixture 不能代替真实候选。

## 功能要求

- FR01 只读 C11 同日期、层级及来源的机会，映射以及本地 ETF qfq、C10 实体日表和成功运行日志；C11 不可用、缺行及 partial 原样传播，不调用旧库或外部来源。
- FR02 不建、不写 `trade_sector_etf_map` 或 `research_candidate_snapshot`，不生成、刷新或推断映射；表不存在时 `not_available`，字段不符合可验证契约时标结构不兼容，数据库连接、权限或未知错误则如实返回错误，不伪装成缺表。
- FR03 仅读已有映射且校验实体、层级、有效期、质量、来源、版本、证据时点和失败事件；禁止未来证据、过期和冲突映射。旧收益回归 `return_exposure_derived` 只标记统计方法，不描述为实际持仓/官方归属；旧回归映射仅支持二级，一级无其他合格映射时不可用。
- FR04 ETF 行情使用截止目标日最近 20 条不同交易日有效 `trade_stock_daily_qfq`，目标日必须有行；仅 `ts_fund_ratio_v1`、`rebuild_validation_status=valid` 且同一非空 `adjustment_asof`；不拼混锚、未来价格、pending 或无效行情。当前基准不保证历史时点可得。
- FR05 按固定旧规则 `avg_amount_20 >= 10000000` 元为 liquid，`close_today / MA20 - 1 >= 0.10` 为 extended；价格非有限或非正、金额非有限或为负、缺行、重复日期及样本不足均不可用，不将缺失填零。
- FR06 MACD 查询使用 `sector_rotation_macd_entity_daily` 中 `entity_type=etf`、同代码/日/层级、模型 `macd_pool_v1` 及同源成功 run；缺运行/缺实体为不可用，真实 `is_triggered=0` 才进入 `wait_timing`。
- FR07 证据齐全时复现旧 `blocked` / `wait_timing` / `extended` / `ready` 的优先级，行业 `avoid/risk_reduce` 不允许；`candidate_score` 保持 NULL；缺映射、MACD 或行情时 `candidate_status` 为 NULL 并说明原因，不调用选择器伪装成有效结果。
- FR08 保留 `GET /api/v1/sector-rotation/research/etf-candidates` 路径，支持日期、层级、来源及可选行业；响应 `candidates`、截面/行业及逐项 `availability`、来源、方法与原因。显式 `snapshot_mode` 返回 422；不伪造 ID、模式或执行时间；不新增 POST/PUT/PATCH/DELETE。
- FR09 固定旧 `selector.py` 与 20 日证据函数逐分支用相同离线输入对照；不请求真实 AKShare、TuShare 或其他行情源。保留本地 301661.SZ 两行业 partial 与 362 pending，不追查或补数。
- FR10 正式验收仅只读盘点与接口核验，不创建表/视图、日志、候选或映射，不改行情；具体日期从本地已有成功事实中有限选择并记录。真实映射缺失时如实受限，不把离线 fixture 宣称为正式结果。

## 成功标准

1. 旧选择器全部状态与优先级及 20 日金额、距离阈值同输入逐项对照；新增缺失质量门禁与旧不安全默认明确区分。
2. 缺表/缺列/有效期外/失败事件/不可信来源/缺 MACD/混锚分别可判定；全部查询只读，无外部网络与写能力。
3. 接口验证日期、层级、来源及精确行业隔离，`snapshot_mode` 返回 422；无持久 ID，数据库失败与业务缺映射可区分。
4. 正式库只读验收给出实际表存在性、结构、可用日期及对应候选/受限数量；缺表则报告 `not_available` 和验收范围限制。
5. 新增专项、完整默认离线回归及适用 Ruff 通过；记录结果。C14 旧客户端依赖持久 ID 和 mode，不宣称兼容或已交付完整驾驶舱。

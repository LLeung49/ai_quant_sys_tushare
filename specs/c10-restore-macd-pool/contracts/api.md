# C10 接口契约

以下是供审阅的最小接口约定，沿用固定旧版路由形态并适配来源隔离；实际路径复用 `api/macd_router.py` 旧版已存在路径，不增加第二套行情路由。

- `GET /api/v1/sector-rotation/macd-pool` 标的池查询：`as_of_date`、`level`（1 或 2）、`model_version`、`source_stage`；返回日期、层级、模型、来源、运行状态、质量摘要、ETF / 行业分组与指标。零触发成功与未运行分别表达。
- `GET /api/v1/sector-rotation/macd-pool-dates` 可用日期：按层级、模型、来源查询关联成功运行且有实体指标的真实日期；不从仅有触发记录推断日期。
- `GET /api/v1/sector-rotation/macd-pool-trajectory` 轨迹：日期截止、实体类型 `etf|sector_l1|sector_l2`、实体代码、层级、来源及 `days` 2–5；按日期升序返回真实成功运行中的指标与缺值，不能跨来源或实体拼接。
- 兼容旧公开模型参数 `v1`，内部使用独立 `macd_pool_v1` 运行标识，映射单一且一致；未知模型拒绝。具体错误结构沿用现有 API 规范。
- 行情复用 `/api/v1/sector-rotation/etf-kline` 和 `/sector-kline`：传现有 `code`、`end_date`、`level`、`source_stage`，选择实体类型后调用对应端点；保留现有端点真实参数约束，不使用旧 ETF `stock_code` 参数。行业代码仅在可验证唯一映射时使用。
- 手动每日入口使用项目既有入口增加 C10 步骤，明确日期与层级；精确命令参数随现有入口设计落实，不新增独立调度或联网入口。

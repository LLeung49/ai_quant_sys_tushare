# C15 数据模型（最小内存编排，不建表）

| 模型 | 字段与约束 |
| --- | --- |
| 日常意图 | `target_date` ISO 已完成交易日；`step` 为 all 或既有单步；`refresh_members` 默认 false，开关仅允许 all；`execute` 默认 false；`inventory_preview` 默认 false，不可与 execute 同时使用。 |
| 行业身份 | 分类版本 SW2021、`sector_code`、`sector_level` 1/2、`data_source=tushare_sw_daily_v1`；两个已知隔离代码 801890.SI / 801078.SI。 |
| 处理窗口 | 开始/结束日期闭区间、每段 `(end-start).days+1 <=31`；起点不早于 `target-61天`，每行业至多最近 62 自然日。目标日已有行不应被当作缺失；缺历史起点显示未知。 |
| 遗留缺口 | 代码、范围及原因；超出 62 日的早期缺口不自动补齐。已知异常保留 partial 或缺口，不写假成功。 |
| 执行记录 | 各阶段状态（complete/partial/not_available/failed/skipped 按来源语义转换且保留原始状态）、耗时、原始报告/ID、已提交和未运行步骤、异常来源；请求估算和实数可未知。 |
| 成员证据 | 本地最新 `source_observed_at`、目标日期与覆盖状态；不得将观察时间冒充 PIT 完整证明。 |

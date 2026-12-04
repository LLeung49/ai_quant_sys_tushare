# 数据模型

- 快照：沿用 C07/C08 物理表和成功运行日志，按模型、来源、层级和日期读取，不新建表。
- 行情：行业读取 `trade_sector_daily` 官方来源；证券读取 `trade_stock_daily_qfq`，保留来源、`adjustment_asof` 与验证状态。
- 成员：本地 `trade_sw_member_history` 使用 `[in_date, out_date)`；两边界分别检查，未知结束表示仍有效。仅边界有效不证明期间连续或上市历史。
- 输出包括请求日、实际末日、bars、waves、质量、来源、复权基准与成员时点证据；无证据标 partial/unknown，不伪造值。

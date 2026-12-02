# 数据模型

实际只使用已交付 `trade_stock_daily_raw`、`trade_stock_daily_qfq`、`trade_stock_daily_bfq`，每表主键 `(stock_code, trade_date)`，字段类型、NULL、索引与 C02 卡 §7.1 完整 DDL 及 `sql/001_market_daily_tables.mysql.sql` 一致；本切片不改表、不新建表。

`MarketUpdateRequest` 为用户输入：目标日、可选起始日、可选证券列表、默认 dry_run；`SecurityUpdateResult` 为代码、逐证券状态、缺口日期、脱敏原因；`MarketUpdateResult` 为目标日、起始日、总体状态、证券结果与可选报告路径。证券名称、上市日、观察时间和名单完整性仅本次运行使用或记入报告，不假设有独立持久表。

权益事件和因子仅为运行信号及报告摘要，三表不保存事件快照或刷新任务。`rebuild_fingerprint` 是单行指纹，`rebuild_fetched_at` 为本地获取时间；股票 `adjustment_asof` 为 NULL，ETF 为目标日；运行时 `factor_hash` 不在三表持久化。这些字段不能单独证明完整历史版本或判断缺失事件已撤回。若确需持久状态须先证明现有表不足并回原料卡审阅，当前无 DDL 变更。


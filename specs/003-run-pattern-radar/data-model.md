# 数据与文件模型

## 输入和结果

按原料卡 §6：`PatternRadarRequest(target_date, security_codes, lookback)`；`PatternRadarResult` 输出目标日、状态、范围、两类路径、四项计数、跳过原因、名称状态及来源。状态和枚举取值遵循原卡；用户不填写内部查询窗口或来源元数据。

## 数据库

物理读取 `trade_stock_daily_qfq` 的 `stock_code, trade_date, open_price, high_price, low_price, close_price, volume, rebuild_source, rebuild_validation_status`；消费窗口须全部为 `valid`；完整 DDL 与三方对照见原料卡 §7.1 和 `sql/001_market_daily_tables.mysql.sql`。不创建表，不写行情或结果。

## 名单文件

保存在忽略的 `data/market_universe/` 中；采用按观察时刻区分的 JSON 文件，保存来源、观察时间、目标日、完整性状态、数量及每只证券代码、名称、类别、上市日期。文件内容不得包含凭据；类别证据不足不得标为已确认 ETF。新文件完整校验后原子发布，消费者校验目标日、完整性与结构；历史回看标识名单观察时间，不能当作历史成分。

仅清理专用目录内超过建议 30 天的名单文件，最近一份有效文件及使用中的文件保留。清理与读写并发的安全机制须测试；不可清理报告、行情、候选 CSV 或不认识的文件。

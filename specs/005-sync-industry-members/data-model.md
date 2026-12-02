# C05 数据模型与物理存储

- **IndustryIdentity**：`classification_version='SW2021'`、`industry_code`（指数代码）、`industry_name`、`industry_level` 1/2、`parent_code`、`is_published`、`source_observed_at`。版本+代码唯一；零成员行业保留。
- **IndustryMember**：`stock_code,l1_code,l2_code,in_date,out_date,source_observed_at`。版本+股票+L2+纳入日唯一；调出日边界待实证。
- **CurrentStockIndustry**：旧 `trade_stock_status` 的 `stock_code,stock_name,sector_1,sector_2`，仅当前投影。
- **CoverageAudit**：显式 L2 分母、各行业计数、来源、版本、观察日、状态和原因；用报告文件，不新建审计表。

| 表 | 固定旧版 | 当前仓库/正式库 | C05 目标 |
| --- | --- | --- | --- |
| `trade_stock_status` | 四列被旧 SQL 消费，旧物理 DDL 未证 | 仓库无 DDL；正式库待只读核验 | 保留原表和数据；缺表环境建最小兼容表 |
| `trade_sw_industry` | 无已证目录表 | 无 | 版本+行业代码主键，L1/L2、父级、发布状态、观察时点 |
| `trade_sw_member_history` | 无有效期表 | 无 | 版本+股票+L2+纳入日主键，行业/股票时点索引 |

目标完整列、类型及索引按 [原料卡 §7.1](../../docs/raw-materials/c05-sync-industry-members.md) 执行。`source_observed_at` 是抓取观察时刻，不是历史公布日。只写通过完整性校验的显式行业范围；范围外记录不变。

拟议时点查询为 `in_date <= as_of_date AND (out_date IS NULL OR as_of_date < out_date)`；真实边界未证时对争议日拒绝完备声明。L2 父码必须指向同版 L1；同股同日双 L2 未有合法证据时拒绝当前投影。空响应只有在独立覆盖证据下才可解释为零成员。

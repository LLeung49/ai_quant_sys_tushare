# C02-M03 数据模型

设计状态：待实施；表的实际存在与物理兼容尚未验证。依据原料卡§7，不增加字段或其他业务表。

## 每日停牌事实

表：`trade_security_daily_suspension`；键：`(stock_code, trade_date)`。它表示“这个证券日曾经被正向确认全天停牌”，更正后保留同一键，普通/未知日不建键。

```sql
CREATE TABLE trade_security_daily_suspension (
  stock_code VARCHAR(16) NOT NULL,
  trade_date DATE NOT NULL,
  evidence_status ENUM('confirmed','revoked','conflict') NOT NULL,
  evidence_source VARCHAR(32) NOT NULL,
  first_confirmed_at DATETIME(6) NOT NULL,
  last_observed_at DATETIME(6) NOT NULL,
  resolution_reason VARCHAR(64) NULL,
  PRIMARY KEY (stock_code, trade_date),
  KEY idx_suspension_date_status (trade_date, evidence_status)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
```

| 字段 | 校验与语义 |
| --- | --- |
| stock_code | VARCHAR(16) NOT NULL；带SH/SZ/BJ后缀，已有资产名单确认a_share，不凭代码前缀推ETF |
| trade_date | DATE NOT NULL；调用方已校验交易日历中的准确日期，history_start≤date≤target，不使用UTC运行日替换 |
| evidence_status | ENUM NOT NULL；首次只能confirmed；revoked/conflict只更新已有键 |
| evidence_source | VARCHAR(32) NOT NULL；仅ts_suspend_d_v1，固定适配标签，无URL和凭据 |
| first_confirmed_at | DATETIME(6) NOT NULL；UTC，首次保存后不变 |
| last_observed_at | DATETIME(6) NOT NULL；UTC、不得早于first_confirmed_at；不把它当供应商版本 |
| resolution_reason | VARCHAR(64) NULL；confirmed为空，更正为confirmed_not_full_day或price_evidence_conflict等固定原因，不接受敏感原文 |

主键支持按证券历史，二级索引支持按日管理；没有价格、名称、OHLC占位、全市场每天状态或新外键。DDL不带USE/CREATE DATABASE/DROP/ALTER旧表，也不使用IF NOT EXISTS隐藏结构冲突。

## 范围关系

三轨`trade_stock_daily_raw/qfq/bfq`物理结构见已有`sql/001_market_daily_tables.mysql.sql`，本卡不改。`history_start`仅在三轨均非空且各自MIN相等时成立；保存事务内重新核验。

无基线返回history_baseline_unavailable，起点不同返回history_start_mismatch，范围外返回suspension_date_out_of_range；均不新增。首次基线提交后可对同一显式范围已取证据重试。target晚于MAX价格日正常允许，因为停牌日没有K线。三轨最早价格当日若本身有价格，则价格冲突优先，不因处于边界而写停牌。

表的首条实际记录可晚于history_start；不为对齐MIN增加虚假记录。没有自动回扫/裁剪。读取也按当前有效下界过滤，已有范围外行不自动删除并在维护报告中明确异常。

## 状态跃迁

```mermaid
stateDiagram-v2
    [*] --> confirmed: 正向全天证据、范围合格、无价格冲突
    confirmed --> confirmed: 更晚同类证据，保留首次时间
    confirmed --> revoked: 准确当日明确非全天证据
    confirmed --> conflict: 当日有效价格反证
    revoked --> confirmed: 更晚正向证据且无价格冲突
    conflict --> confirmed: 更晚正向证据且当前无价格冲突
```

revoked/conflict之间的新明确证据可更新已有行；所有更新仍要求观察时间不倒退。同时间同内容不变，同时间矛盾拒绝且不覆盖。没有“任意写status”公共入口，没有空响应触发的跃迁。

## 冲突和原子性

读写均检查同日三轨有效行情，实际有效性沿已有价格校验规则，包括前复权研究隔离语义，不擅自以正价替换所有口径。新正向证据与价格冲突：零新增。已有确认与价格冲突：有写权限的处理路径标conflict；只读路径不写，但过滤掉该确认。

每证券单事务，状态变更失败全回滚该证券。价格只查询，不和价格writer构成一个新跨流程事务。后到价格的并发测试在确认提交后用第二连接写价，再调用读服务，须不返回该停牌日。读服务不宣称一个返回集合永久不变，结果是一次一致读取的观察。

## 结果模型

`ConfirmedSuspension`及`SuspensionWriteResult`字段与[契约](contracts/daily-suspensions.md)完全相同。inserted_count、updated_count、unchanged_count按已提交的事实键分类计数，不使用MySQL对UPDATE返回2的倍率。错误/范围外/冲突不混入成功计数。重放应保持首次时间与主键数。

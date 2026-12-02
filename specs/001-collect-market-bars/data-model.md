# C01数据模型与物理契约

日期：2026-11-17。以下DDL/字典逐字承接确认原料卡§7.2–7.2.2，已在A/B新库真实应用与核验，完整证据见docs/reports/C01-market-bars-acceptance.md。最终SQL仅sql/001_market_daily_tables.mysql.sql；不自动生成其他业务表。

## 实体、关系和生命周期

每表以(stock_code,trade_date)唯一，同证券三轨日期集合一致，无FK/代理ID。none/front/back分别映射raw/qfq/bfq，bfq在旧项目表示后复权。原MarketBatch包含三轨及来源/失败等，不另建持久化批次实体。CollectionResult的success/partial/failed/pending是运行结果，不是新增状态表。

写入流程为取数→校验→同证券三轨事务→commit或rollback；失败只在结果中记录，不写零行情。重跑业务主键和值不变，时间/批次元数据可刷新。AKShare临时对照库与TuShare正式库使用同一DDL，二者隔离，既有qs不参与、不删除。

股票成品adjustment_asof未知NULL；ETF为目标日。股票新静态快照须完整覆盖现存qfq窗口，ETF变基准须完整重投影，历史不覆盖更新目标。检查在同事务，不创建版本/指针表。价格HALF_UP6，量精确6位、额精确4位，Decimal工作50位；量额/溢出/非法、价格量化为零拒绝。

## 三表完整设计（原料卡直接承接）

### 7.2 目标DDL与字段字典

以下独立新库DDL按已读旧列定义，A/B都用同一版本。raw完整旧部署未知；不能把该新库定义说成旧库实测。

```sql
CREATE TABLE trade_stock_daily_raw (
  stock_code VARCHAR(16) NOT NULL,
  trade_date DATE NOT NULL,
  open_price DECIMAL(20,6) NOT NULL,
  high_price DECIMAL(20,6) NOT NULL,
  low_price DECIMAL(20,6) NOT NULL,
  close_price DECIMAL(20,6) NOT NULL,
  volume DECIMAL(24,6) NOT NULL,
  amount DECIMAL(24,4) NOT NULL,
  pre_close DECIMAL(20,6) NULL,
  suspend_flag TINYINT NULL,
  data_source VARCHAR(32) NOT NULL,
  ingested_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  rebuild_batch_id VARCHAR(64) NOT NULL,
  rebuild_source VARCHAR(32) NOT NULL,
  rebuild_fetched_at DATETIME(6) NULL,
  rebuild_fingerprint CHAR(64) NOT NULL,
  rebuild_validation_status VARCHAR(16) NOT NULL,
  PRIMARY KEY (stock_code,trade_date),
  KEY idx_raw_trade_date (trade_date)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
```

```sql
CREATE TABLE trade_stock_daily_qfq (
  stock_code VARCHAR(16) NOT NULL,
  trade_date DATE NOT NULL,
  open_price DECIMAL(20,6) NOT NULL,
  high_price DECIMAL(20,6) NOT NULL,
  low_price DECIMAL(20,6) NOT NULL,
  close_price DECIMAL(20,6) NOT NULL,
  volume DECIMAL(24,6) NOT NULL,
  amount DECIMAL(24,4) NOT NULL,
  turnover_rate DECIMAL(12,4) NULL,
  adjustment_asof DATE NULL,
  refreshed_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  rebuild_batch_id VARCHAR(64) NOT NULL,
  rebuild_source VARCHAR(32) NOT NULL,
  rebuild_fetched_at DATETIME(6) NULL,
  rebuild_fingerprint CHAR(64) NOT NULL,
  rebuild_validation_status VARCHAR(16) NOT NULL,
  PRIMARY KEY (stock_code,trade_date),
  KEY idx_qfq_trade_date (trade_date)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
```

```sql
CREATE TABLE trade_stock_daily_bfq (
  stock_code VARCHAR(16) NOT NULL,
  trade_date DATE NOT NULL,
  open_price DECIMAL(20,6) NOT NULL,
  high_price DECIMAL(20,6) NOT NULL,
  low_price DECIMAL(20,6) NOT NULL,
  close_price DECIMAL(20,6) NOT NULL,
  volume DECIMAL(24,6) NOT NULL,
  amount DECIMAL(24,4) NOT NULL,
  turnover_rate DECIMAL(12,4) NULL,
  adjustment_asof DATE NULL,
  refreshed_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  rebuild_batch_id VARCHAR(64) NOT NULL,
  rebuild_source VARCHAR(32) NOT NULL,
  rebuild_fetched_at DATETIME(6) NULL,
  rebuild_fingerprint CHAR(64) NOT NULL,
  rebuild_validation_status VARCHAR(16) NOT NULL,
  PRIMARY KEY (stock_code,trade_date),
  KEY idx_bfq_trade_date (trade_date)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
```

三表均无外键/代理ID，不另建证券/发布/补采表。全部逐列类型、可空性、主键/索引以以上三段完整DDL为准；不是只给raw让实施再推导。

| 字段 | 含义及取值 | 复用或差异理由 |
| --- | --- | --- |
| stock_code / trade_date | 后缀代码/交易日 | 原字段、股票ETF共表，不能靠重复mode列替代三表 |
| 四个*_price | 对应表口径OHLC | 保留旧20,6；B在写前显式ROUND_HALF_UP至六位，误差≤0.0000005，量化后零值仍拒绝 |
| volume | 成交量，手，非负 | 原名，改24,6容纳小数；B超过六位非零小数/溢出拒绝，不能取整 |
| amount | 成交额，元，非负 | 原24,4；B千元×1000；超过四位非零小数/溢出拒绝，不隐式截断 |
| pre_close / suspend_flag | 昨收/停牌事实，可空 | 本卡基础请求不要求这些字段；无证据写NULL，不能填0假装事实 |
| data_source | raw实际来源 | A保留真实AKShare来源，B=tushare；不复制qmt默认值 |
| ingested_at / updated_at / refreshed_at | 入库/更新时刻 | UTC写入，沿旧时间字段，不当交易日 |
| turnover_rate | 换手率，可空 | 本卡未取daily_basic，保持NULL不写0 |
| adjustment_asof | 可证实的源复权基准，允许NULL | A沿原实际传参留证；B股票静态基准未证写NULL，ETF必要适配写目标日。不得把请求截止日伪装为成品源基准或权益事件日 |
| rebuild_batch_id | 有限采集批次标识 | 沿旧writer列，不新增批次表；业务幂等依主键/内容，不依随机ID |
| rebuild_source | 来源及口径标签 | A沿旧源；B股票ts_stk_factor_pro_v1，ETF ts_fund_ratio_v1；足以识别直接取数/必要适配，不把两类混成一个投影公式 |
| rebuild_fetched_at | 抓取UTC时间 | 沿旧字段，无凭据 |
| rebuild_fingerprint | 本行规范内容SHA256 | 沿旧字段，Decimal统一序列化；三表对账不以更新时间作相等标准 |
| rebuild_validation_status | valid | 仅有效数据写入；隔离/失败在结果报告，不写0行情占位 |

逐字段说明在实施时落到 `docs/DATA_DICTIONARY.md`，标记“目标/实际已验证”，不新建第二份同名词典。这里没有持久化精确价格JSON、因子表或文件快照；物理精度明确为旧存储契约，不声称无限精度或任意历史版本恢复。

### 7.2.1 每张表为何存在、谁读谁写

| 表 | 必要性 | 写入/读取 |
| --- | --- | --- |
| trade_stock_daily_raw | 原始事实及两类复权对照；沿旧采集事务 | C01 provider→原writer；C02更新事实核对及三轨验收 |
| trade_stock_daily_qfq | 原两个扫描器、ETF/股票K线及相关计算实际消费 | C01直接价格或必要ETF适配写；C03/C04及后续旧SQL读 |
| trade_stock_daily_bfq | 用户要求后复权，旧采集/每日检查三轨之一 | C01写供应商hfq语义；三轨验收/旧每日检查读，不把bfq缩写当raw |

### 7.2.2 逐列物理字典

R/Q/B分别指raw/qfq/bfq，✓为本表实际列，—为不建该列。类型/NULL是目标设计，不是声称已在数据库部署。三表各自使用代码+日期主键，trade_date索引；不设外键/额外唯一键。

| 列名 | MySQL类型 | 可空 | R/Q/B | 字段含义 |
| --- | --- | --- | --- | --- |
| stock_code | VARCHAR(16) | 否 | ✓/✓/✓ | 带交易所后缀证券代码，主键第一列 |
| trade_date | DATE | 否 | ✓/✓/✓ | 交易日，主键第二列；不是抓取时刻 |
| open_price | DECIMAL(20,6) | 否 | ✓/✓/✓ | 本表价格口径的开盘价 |
| high_price | DECIMAL(20,6) | 否 | ✓/✓/✓ | 本表口径的最高价，参与包络校验 |
| low_price | DECIMAL(20,6) | 否 | ✓/✓/✓ | 本表口径的最低价，参与包络校验 |
| close_price | DECIMAL(20,6) | 否 | ✓/✓/✓ | 本表口径的收盘价 |
| volume | DECIMAL(24,6) | 否 | ✓/✓/✓ | 成交量（手），非负，三轨不随价格复权 |
| amount | DECIMAL(24,4) | 否 | ✓/✓/✓ | 成交额（元），仅在输入千元时乘1000 |
| pre_close | DECIMAL(20,6) | 是 | ✓/—/— | 未复权昨收；不能把技术因子接口的不同口径pre_close直接塞入；本卡未取则NULL |
| suspend_flag | TINYINT | 是 | ✓/—/— | 有证据的停牌标记；空响应不能自动记停牌，未取NULL |
| data_source | VARCHAR(32) | 否 | ✓/—/— | 原始行真实来源，不沿用qmt默认值 |
| ingested_at | DATETIME | 否 | ✓/—/— | 首次入库UTC时间，默认CURRENT_TIMESTAMP |
| updated_at | DATETIME | 否 | ✓/—/— | raw更新时间，默认/ON UPDATE CURRENT_TIMESTAMP |
| turnover_rate | DECIMAL(12,4) | 是 | —/✓/✓ | 换手率；本卡最小字段未消费则NULL，不用0代替缺失 |
| adjustment_asof | DATE | 是 | —/✓/✓ | 可证明的源基准；股票成品未证NULL，ETF必要适配为目标日 |
| refreshed_at | DATETIME | 否 | —/✓/✓ | 投影表刷新UTC时间，默认/ON UPDATE CURRENT_TIMESTAMP |
| rebuild_batch_id | VARCHAR(64) | 否 | ✓/✓/✓ | 沿旧有限采集标识，无批次表依赖，不承担主键去重 |
| rebuild_source | VARCHAR(32) | 否 | ✓/✓/✓ | 来源/口径标签，区分股票直接三轨与ETF因子适配 |
| rebuild_fetched_at | DATETIME(6) | 是 | ✓/✓/✓ | 实际抓取UTC时刻；不是历史信息可得时间的证明 |
| rebuild_fingerprint | CHAR(64) | 否 | ✓/✓/✓ | 规范内容SHA256，供回读和幂等对账 |
| rebuild_validation_status | VARCHAR(16) | 否 | ✓/✓/✓ | 仅写valid行；无效数据不造价格占位 |

列数核对：raw18列、qfq16列、bfq16列。价格/量额精度、来源基准、未知值和时间统一遵守本节规则。完整DDL和逐列字典已在卡内，后续DATA_DICTIONARY只同步已落地版本，不能把本卡缺的设计留待实施才猜。


## 数据库用途与命名

正式业务库`ai_quant_sys_tushare`跨切片长期复用；固定自动测试库`ai_quant_sys_tushare_test`只放测试数据；`ai_quant_sys_tushare_akshare_baseline`仅迁移期间保留作AKShare对照。正式/测试库不含切片编号或日期。三种用途沿用本文同一三表结构；已有正式库及数据保留，测试清理只能在固定测试库执行。

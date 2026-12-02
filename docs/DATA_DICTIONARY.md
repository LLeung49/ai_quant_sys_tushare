> **2026-11-30 C02-M04 实施中：** 股票raw允许既有`ts_stk_factor_pro_v1`与新日`ts_stock_daily_v1`跨日共存；计算所得复权轨使用`ts_stock_ratio_v1`。qfq `adjustment_asof`为实际归一基准，bfq为该行重算时的因子核验截止日，未改变的历史bfq不因日期推进而重写。三表DDL不变；固定测试库、有限正式试点及部分证券迁移已有实证，1197只候选的正式批次正在运行，全市场和完整历史缺口验收未完成。旧段落保留为历史事实。[C02-M04验收记录](reports/C02-M04-stock-adjustment-acceptance.md)区分当前范围与历史记录。

### C02-M04 股票来源与基准契约（当前实施）

- 三轨沿用`trade_stock_daily_raw`、`trade_stock_daily_qfq`及历史表名`trade_stock_daily_bfq`；后者在本项目表示后复权。股票raw每个交易日可分别保留旧`ts_stk_factor_pro_v1`来源或使用新`ts_stock_daily_v1`来源，复权结果使用`ts_stock_ratio_v1`。ETF仍沿既有单独路径处理。
- 在因子完整并通过校验时，使用对应交易日原价与因子计算；qfq以经验证的共同基准因子归一，bfq使用独立因子轨道。`adjustment_asof`逐轨记录：复用等价基准时qfq基准日期可早于本次目标日，而bfq因子截止日可为目标日；不得以两轨日期相同作为成功条件。
- 对增量重叠日，仅当旧raw来源为`ts_stk_factor_pro_v1`、OHLC和成交量精确相等，且`daily`千元金额按HALF_UP保留0.01千元再乘1000严格等于旧库存金额时，接受已知接口精度差，保留旧raw金额并记录差值。库内已有`ts_stock_daily_v1`来源时金额必须精确相等；其他差异保持pending。
- 三轨更新前读取状态，事务内锁定并核对漂移；异常或证据不完整不得标为完成。确认全天停牌使用`trade_security_daily_suspension`事实表，写入范围不早于该证券三轨共同历史起点；目标日无价格不能单独证明停牌，也不生成虚构价格行。
- 以上是已实现的契约和部分实测，不代表每只证券已迁移、历史缺口已补齐或全市场验收通过。详细实验范围与未决项见[C02-M04验收记录](reports/C02-M04-stock-adjustment-acceptance.md)和[C02-M04目标日缺行分诊](reports/C02-M04-target-missing-triage.md)。

# C01行情三表数据字典

## C02-M03 每日停牌事实（正式库单键验证）

`trade_security_daily_suspension`的完整DDL见`sql/005_security_daily_suspension.mysql.sql`；固定测试库已验证，2026-11-27经用户授权在正式库创建，实测七列、主键和日期索引并仅写入`000635.SZ`的2026-11-13一条确认事实。七列分别为`stock_code`、`trade_date`、`evidence_status`、`evidence_source`、`first_confirmed_at`、`last_observed_at`、`resolution_reason`；证券与日期联合主键，日期和状态联合索引。只有已确认全天停牌创建键，更正仅更新已有事实；第一条停牌日无需等于行情起点。无记录不等于正常，价格冲突由业务读取排除。原始/qfq/bfq行情结构不因该表改变；详细范围、来源和状态语义见`docs/raw-materials/c02-m03-persist-daily-suspensions.md`。

**后续试点更新：**上述“一条”为2026-11-27建表试点的当时范围。之后经单独授权为`000635.SZ`补入11月16、17、18、19、20和23日六条确认事实；七日状态和无行情冲突已只读回查。正在运行的批次预演另有15条拟新增确认事实，是否写入以最终批次证据为准，不据此推断当前全表数量。

2026-11-17。状态：已在MySQL8.4.13的AKShare临时对照库及TuShare正式库应用并核验，三表为BASE TABLE/InnoDB/utf8mb4，实际列数18/16/16。

范围仅原始、前复权、后复权三表；AKShare临时对照库与TuShare正式库隔离，自动测试只用固定测试库，不能连接旧库或依赖qs。下文继承确认卡§7.2，实际验证结果见本节末尾。字段的来源/NULL/单位/精度与读写方以本字典及原料卡为准。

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

R/Q/B分别指raw/qfq/bfq，✓为本表实际列，—为不建该列。类型/NULL已在两个新库真实核验，不代表旧库部署实况。三表各自使用代码+日期主键，trade_date索引；不设外键/额外唯一键。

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

## 实际核验（2026-11-17）

A/B三表均为BASE TABLE、InnoDB、utf8mb4_0900_ai_ci；全部列类型/NULL、代码日期主键、日期索引真实核对通过。各库每表4条有限样本、每库12条。股票TuShare的qfq/bfq adjustment_asof为NULL、rebuild_source=ts_stk_factor_pro_v1；ETF为2026-09-18、ts_fund_ratio_v1。A沿旧实际传参为2026-09-18、akshare_daily，不将其当源锚点已证明。真实固定测试库8项验证通过，含Decimal/旧SQL/幂等/故障回滚/完整窗口。详见验收报告。

## C02 当前使用情况（实施中）

C02 通过证券代码和交易日读取以上三表，比较目标交易日窗口的日期集合；缺口和名单仅在当次运行结果/本地报告中表达，不新增数据库表。有限 A/B 三轨 SQL 回读已通过；自动名单预览已实测，自动增量入口已具备历史缺口保护但未执行全市场验收；长窗口复权和全市场日更尚未交付。详见[C02实施记录](reports/C02-market-update-acceptance.md)。

增量写入会先读取已有三轨的 `trade_date`、`rebuild_source`、`rebuild_fetched_at` 和复权表的 `adjustment_asof`，事务中锁定后再次比较；如果期间发生变化则拒绝短窗口写入。`rebuild_fetched_at` 用于检测本地并发写入，并非供应商历史版本。对账进度由本地运行报告记录，不新增事件表或任务表；报告缺失会重新安排对账。

## C03 名单文件和行情读取（实施中）

C03 不增加数据库表，读取 `trade_stock_daily_qfq` 的 `stock_code`（证券代码）、`trade_date`（交易日）、`open_price`、`high_price`、`low_price`、`close_price`（前复权 OHLC）、`volume`（成交量）及 `rebuild_source`（行情来源/重建标记）。同一证券扫描窗口内来源混杂、行情无效或历史不足会跳过。

自动名单写入 `data/market_universe/universe_<目标日>_<随机标识>.json`：`target_date` 为目标交易日，`observed_at_utc` 为观察时间，`provider` 为来源，`completeness` 当前固定 `unverified`，`count` 为证券数；`securities` 按证券代码映射 `asset_type`、`name` 和 `list_date`（可空）。该文件记录观察结果，不证明来源完整或 ETF 分类准确。目录中的 `.snapshot.lock` 用于协调读取与清理，并非业务数据。

## C04 MACD 扫描消费字段

C04 复用同一 qfq 表，不增加表或列。股票读取 `stock_code`、`trade_date`、`close_price`、`volume`、`rebuild_source`、`rebuild_validation_status` 及 OHLC 有效性；额外从 `stk_factor_pro` 读取 `ts_code`、`trade_date`、`close_qfq`、`macd_qfq`、`macd_dif_qfq`、`macd_dea_qfq`。`close_qfq` 仅用于核对与表内 `close_price` 的当次一致性，不写回库；指标不持久化。ETF 沿用表内 qfq 收盘价和成交量计算旧 TA-Lib MACD。C04 JSON 报告的 `security_sources` 逐证券记录实际通过校验的行情和指标来源；指标校验失败时为 `null`，原因在 `skip_reasons` 或 `failure_reasons`。股票成品柱值按供应商 `2 × (DIF − DEA)` 语义展示，ETF TA-Lib 柱值为 `DIF − DEA`；两者不作同量纲横向比较。股票 qfq 的 `adjustment_asof` 现有样本为空，无法据此证明历史点时版本。

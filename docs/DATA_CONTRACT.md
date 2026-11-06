# 数据契约（M0 最小实现与后续要求）

最小实现见 src/quant_sys/market.py，合成 fixture 见 tests/fixtures/bars.json。
代码保留交易所后缀，交易日 DATE（上海语义）；价格模式 raw/qfq/hfq 显式标注。
OHLC、量额使用 Decimal，有限值、高低包络；raw 要求正价；qfq/hfq 暂不强制正价，旧负价例外待核验。
volume 手（lot），amount 元（CNY），保留小数量，turnover_rate 缺失为 NULL。
fixture 三种投影仅展示类型，并非真实复权公式验证，不可作为成交价格。
主键为证券、日期、模式、投影版本，重复拒绝，额外字段拒绝。provider/version/anchor 必填。

| 来源字段 | canonical/兼容层 | 约束 |
| --- | --- | --- |
| ts_code | stock_code | 不丢交易所 |
| trade_date | trade_date | 上海交易日 |
| open/high/low/close | *_price | 不提前舍入 |
| vol | volume | 各接口单位分别验证 |
| amount | amount | 股票千元转元仅候选，M1 文档核验后实现 |
| pct_chg | pct_change（后续） | 百分点语义 |
| daily_basic.turnover_rate | turnover_rate | 缺失不可填零 |

旧 trade_stock_daily_qfq 读法已核验；raw/qfq/bfq 的完整 DDL 与 bfq 命名含义仍待确认。
后续表/侧表须保留 interface、batch_id、fetched_at/available_at（带时区）、quality_status、
projection_version、adjustment_anchor、单位、原始响应引用。M0 尚无数据库 DDL/migration。

发布契约：raw/qfq/hfq 日期集合一致、因子完整、无未解释必需缺口；不能仅凭非空批次判定完整。
覆盖分母为当时上市且在范围内的证券；停牌需证据，空响应不可当停牌。输出缺失/跳过清单和分子分母。
分页、重复页、满页、429、超时、恢复需 M1/M2 测试；半批失败不得部分发布，重跑幂等。
因子变化须按锚点/版本重建受影响历史及快照，不仅补最近十天。
成员关系使用有效区间与信息可得时间；第二阶段预留 ETF 分红/因子、指数权重、真实交易价与信号价区分。

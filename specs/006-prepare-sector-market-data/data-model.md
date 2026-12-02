# C06 数据模型

- `SectorMarketCommand`：`start_date/end_date: date`、非空去重 `industry_codes: tuple[str,...]`、`source_stage: Literal['akshare_baseline','tushare']`。区间明确且起点不晚于终点。
- `SectorDailyBar`：行业代码、名称、层级、`SW2021`、交易日、开高低收、量额、来源及观察时点；点位与量额必须有明确单位和有效来源。
- `SectorDailyStats`：目标日成员数、有效收盘数、有前收分母、涨/跌/平、领涨股及百分比，缺口明确；无可信事实的涨跌停、换手率为 NULL。
- `Coverage`：行业、日期、行情/成员分别记录 `complete/partial/failed`、分母和缺失原因；没有记录不等于零。
- 物理目标 `trade_sector_daily` 的全部列、类型、索引严格引用 [原料卡 §7.1](../../docs/raw-materials/c06-prepare-sector-market-data.md#71-旧结构当前存量与目标物理表)；旧表已有结构和数据在 DDL 应用前只读核验。名称主键与代码唯一键冲突不得覆盖。

`in_date <= 日期 < out_date` 是用户确认的项目规则；无法证明 C05 成员范围完整或当时可知时，只能 partial。AKShare 等权和 `sw_daily` 分库/分来源，禁止跨源接成一条序列。

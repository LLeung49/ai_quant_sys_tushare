# C06-M01 数据模型

命令：`SectorWindowBackfillCommand(target_date, sector_levels=(1,2), observations=61, source_stage='tushare', execute=False)`。

审计结果包含 61 个交易日、按层级代码集合、最大 10,065 个目录日键、稳定来源缺口，以及一级/二级各自 READY/PARTIAL/FAILED。只把完整 61 日、来源一致的行业行写入现有 `trade_sector_daily`；成员字段允许 NULL，coverage/status 必须可审计。

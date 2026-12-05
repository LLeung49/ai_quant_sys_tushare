# C12 数据模型

不新增物理表或持久实体。原料卡第 7.1 节保留固定旧版 `trade_sector_etf_map` DDL；C11 卡保留旧 `research_candidate_snapshot` DDL，二者均不是待执行的迁移。

- 查询 `as_of_date`：必填 ISO 日期；`level`：1 或 2、默认 2；`source_stage`：`tushare|akshare_baseline`、默认 tushare；`sector_name` 可空，非空精确匹配。
- C11 机会：日期、层级、来源、`candidate_status` 与 `availability`；`avoid/risk_reduce` 为不允许，缺失/不可用不是允许，partial 必须向下传递。
- 映射：旧表名 `trade_sector_etf_map`，读取 `sector_level`、`sector_name`、`etf_code`、`mapping_type`、`mapping_method`、`effective_from`、`effective_to`、`quality_status`、来源及证据日期、`mapping_version`、`config_hash`、`rank_no`、`failure_reason` 和对应方法的完整质量元数据。实际库缺表/缺列为不可用，非缺表的数据库异常不可吞没。
- ETF 行情：`trade_stock_daily_qfq` 的证券、20 个不同日期、正有限 close、非负有限 amount、来源、校验状态、非空统一复权锚点；最后一行为请求日，不使用未来行或跨锚数据。
- C10：`sector_rotation_macd_entity_daily` 的日期、代码、层级、`model_version=macd_pool_v1`、`is_triggered`，与 `sector_rotation_run_log` 同 `run_id`、日期、层级、模型和 `source_stage` 的 succeeded 行关联。
- 返回候选：行业、层级、ETF 代码/可空名称、`candidate_status: blocked|wait_timing|extended|ready|null`、`candidate_score: null`、`feature_json`、`reasons_json`、`risk_flags_json`、`availability: available|partial|not_available` 和原因；未能确定 ETF 身份时只返回行业级不可用说明，不创造伪证券。
- 截面：日期、层级、来源、`availability`、`candidates`、按行业的映射质量和缺失原因及数量；无表或全体缺映射为 `not_available`，部分缺失为 `partial`。请求失败不能冒充业务空集合。

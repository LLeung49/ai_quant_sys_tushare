# B01 数据模型

- PrepareMarketHistory：asset_type 为 a_share/exchange_etf；operation 为 daily_update/retry_missing/bounded_history；target_date 可选；security_codes 可选且有界历史必须提供；history_start_date 有界历史必填且不晚于目标日。
- SecurityProblem：security_code 可空；code 是可脱敏的稳定错误代码。
- MarketPreparationResult：status 为 success/partial/failed/nothing_to_retry；包含 prepared_codes、missing_target_codes、errors、coverage_complete、日期、类别、范围、来源与 run_id。
- 保存窗口以证券、日期和明确复权基准标识；旧窗口与新锚点不得混用。

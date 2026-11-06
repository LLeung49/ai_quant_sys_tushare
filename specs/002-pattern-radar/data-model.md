# B02 数据模型

- `PatternRadarRequest`：target_date 为 date；security_codes 为非空代码元组，去重后逐证券读取。日期/范围非法在 I/O 前拒绝。
- `ScanSecurity`（复用）：code、name、asset_type；类别限定 a_share/exchange_etf，名称缺失单列 unknown_security_name；不从空行情判断停牌。
- `DivergenceDetail`：previous_price、recent_price、previous_dif、recent_dif、days_apart，对应旧 div_info。
- `PatternDetection`（现有类型补记）：security_code、name、asset_type、has_divergence、bullish_patterns（中文名/函数名/强度）、combined、volume_ratio、divergence；已补充 close、change_pct、macd，以恢复旧终端字段，不增加新的用户输入。
- `PatternCandidate`：代码/名称/类别、signal_level（A-双重共振/B-底背离放量/C-形态放量）、close、change_pct、volume_ratio、bullish_patterns（中文名）、macd、可空 divergence。B 类形态字段空，C 类背离字段空。
- `SkippedSecurity`（复用）：security_code 和 reason；允许 missing_history/insufficient_history/missing_target_day/unknown_asset_type/unknown_security_name/invalid_history。
- `PatternRadarResult`：target_date、input_scope（explicit_subset/local_universe）、scanned_count、detections、candidates、skipped、csv_paths。中间信号保留，导出过滤不删 detections。

数据流只读 B01 → 判断窗口 → 算法 → 中间结果/候选 → 按类别 CSV/终端；不存在新增任务状态或数据库迁移。

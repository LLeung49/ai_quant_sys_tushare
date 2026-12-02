# 扫描契约

以原料卡 §6 的 `MacdScannerRequest` 和 `MacdScannerResult` 为准：目标交易日、可选证券代码；结果包含目标日、范围、complete/partial/failed、选中/扫描/跳过/失败数量、逐证券原因、股票与 ETF 文件、本地名单观察时间、数据来源和报告路径。四项数量守恒；只允许已验证来源，异常不输出凭据。完整字段与 CSV 口径实施前逐项与原料卡对齐。

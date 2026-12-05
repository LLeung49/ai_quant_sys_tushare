# C12 HTTP 只读契约

`GET /api/v1/sector-rotation/research/etf-candidates`

请求：`as_of_date=YYYY-MM-DD` 必填；`level=1|2` 默认 2；`source_stage=tushare|akshare_baseline` 默认 tushare；可选 `sector_name` 精确匹配。非法日期、层级、来源、空白名称返回 422。用户确认：只要显式传入旧 `snapshot_mode`（包括空值）返回 422，不暗中忽略。

响应：`as_of_date`、`sector_level`、`source_stage`、`availability`、`candidates`、行业级映射可用性及原因、数量和可核验来源。映射表不存在或所需结构不兼容以 `not_available` 返回；若存在已核验的有效映射，可返回对应候选。真实无候选和无法判定需区别。连接、授权或其他查询失败使用错误响应，不伪造 not_available 或空成功。

候选含 ETF、行业、旧状态及证据，缺证据时状态为 null；映射未知时不生成伪 ETF。没有持久 `id`、`snapshot_mode`、可执行时间或稳定历史保证；不兼容旧 C14 客户端的必填 ID，C14 适配另做。本接口只注册 GET，不暴露写入方法。

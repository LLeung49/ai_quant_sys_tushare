# C13 HTTP 只读契约

`GET /api/v1/sector-rotation/research/stock-candidates`

`as_of_date=YYYY-MM-DD` 必填；`level=1|2` 默认 2；`source_stage=tushare|akshare_baseline` 默认 tushare；`sector_name` 可选精确名称；`strategy_type` 省略或 `stock_trend`。参数非法、显式传入旧 `snapshot_mode`（含空值）或请求 `stock_repair` 均返回 422，不暗中回退。

响应包含 `as_of_date`、`sector_level`、`source_stage`、`availability`、`candidates`、行业级质量及上游成功运行/来源、有效和缺失数量。候选字段按 `data-model.md`；C11 无成功输入、历史不足、行情或成员无证据时标明 `not_available/partial`；有成功输入且无 `trend_follow` 行业才是有依据的有效空结果。数据库连接/授权/未知查询失败以错误响应处理。

该接口只读内存组合，无伪造的 `id`、`snapshot_mode`、历史冻结或执行时点；不暴露 POST/PUT/PATCH/DELETE。现有 C14 客户端需要持久 ID 和 mode，本切片不宣称兼容，后续单独适配。

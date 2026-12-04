# 只读接口契约

现有 C07/C08 日期、历史、回放接口保持兼容；查询限定日期、来源、模型、层级，1–5 行业。

`GET /api/v1/sector-rotation/{sector-kline|stock-kline|etf-kline}`：传实体代码、截止日，行业另带层级及来源。成功返回 `bars`、`waves`（适用行业）、`requested_end_date`、`actual_end_date`、`meta`，包含真实来源、价格基准、adjustment_asof、覆盖和异常行数；不晚于截止日。参数非法 422；无有效行情各自返回对应 `*_KLINE_NOT_FOUND` 的 404；错误沿现有 error 包装。实际字段与现有 C07/C08 契约兼容并由实现前测试固定。

所有抽屉请求严格只读本地；禁止 TuShare、`fetch_stock_listing_intervals` 以及其他实时请求。领涨仅对本地历史成员在两个边界日分别有效、两端价格真实有效且基准可比的证券排名；证据不完整披露 partial/unknown，不能推断全程上市或 PIT。

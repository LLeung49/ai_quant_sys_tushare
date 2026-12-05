# C11 HTTP 只读契约

`GET /api/v1/sector-rotation/research/opportunities`

请求 `as_of_date=YYYY-MM-DD` 必填；`level=1|2` 默认 2；`source_stage=tushare|akshare_baseline` 默认 tushare；`sector_name` 可选精确名称。日期、层级、来源和名称非法返回项目现有 422 错误格式。旧 `snapshot_mode` 表示持久化模式，本卡没有这类记录：若调用方显式传入该参数，返回 422 并说明本接口仅提供临时计算，不能静默忽略造成误解。

成功读取的响应包含 `as_of_date`、`sector_level`、`source_stage`、`availability`、`opportunities`、来源模型/运行 ID、有效及缺失数量和原因。每个机会遵循 `data-model.md`；允许混合可用与不可用行业，个体不可用时状态为 null 并解释原因。无成功输入以 `not_available` 明确表示，不等同有效空列表；查询错误使用错误响应，不伪造成功数据。

不能返回伪造的 `id`、持久化 `snapshot_mode`、入场时间和稳定性保证。现有 C14 客户端要求 ID 和 mode，因此不声称直接兼容；不在本卡新增客户端适配或 POST/PUT/PATCH/DELETE 端点。

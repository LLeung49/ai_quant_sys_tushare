# C14 数据模型（仅前端内存）

| 模型 | 字段与约束 |
| --- | --- |
| 研究选择 | `asOfDate`：`YYYY-MM-DD` 且非空；`level`：1 或 2；`sourceStage`：`tushare`；`sectorName`：可选精确非空行业名称，空表示不传。 |
| 独立区块 | 请求状态：loading / error / success；成功响应 availability：`available` / `partial` / `not_available`；`quality_reasons` 字符串数组以实际字段为准，缺失不伪造通过。区块级及行业/行级原因分别保留。 |
| 板块机会 | 响应 `opportunities[]`；`sector_name` 必需、状态和分数可 null、`feature_json.playbook` 为实际数据；可用性及原因来自原始响应。 |
| ETF 候选 | 响应 `candidates[]`；`etf_code` 必需、`etf_name` 可 null、分数/状态可 null；counts 的单位为行业。 |
| 趋势股票 | 响应 `candidates[]`；`stock_code` 必需、`stock_name` 可空、分数/排名/状态可 null；counts 的单位为候选。上游缺失时根响应可能无 counts。 |
| 行情选择 | 类型 `sector` / `stock` / `etf`；代码必须是响应中的真实非空代码；日期、级别、来源来自当前选择。行业名称仅在同日期/层级/来源已有快照响应匹配唯一非空代码后可交接。 |
| 追溯信息 | `medium_run_id`、`short_run_id` 可 null；不能伪造持久候选 ID、执行时间或历史研究记录。 |

React key 仅为界面上稳定区分当前返回行的复合键，不能向用户宣称是持久 ID；历史数据以当前本地证据计算并保留原始质量限制。

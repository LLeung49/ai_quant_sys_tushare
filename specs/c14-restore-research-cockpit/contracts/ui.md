# C14 只读页面与请求契约

通用选择：`as_of_date=YYYY-MM-DD`、`level=1|2`、`source_stage=tushare`；精确行业可选 `sector_name`。GET 三端点：

| 区块 | 路径 | 数组及身份 | 备注 |
| --- | --- | --- | --- |
| 板块 | `/api/v1/sector-rotation/research/opportunities` | `opportunities[]` / `sector_name` | 行业并非证券代码。 |
| ETF | `/api/v1/sector-rotation/research/etf-candidates` | `candidates[]` / `etf_code` | counts 为行业数，缺映射返回不可用。 |
| 个股 | `/api/v1/sector-rotation/research/stock-candidates` | `candidates[]` / `stock_code` | `strategy_type` 省略或 `stock_trend`；counts 为候选数，早退可缺失。 |

所有请求不包含 `snapshot_mode`，不请求 `stock_repair` 或旧 summary/latest-date/watchlist/decisions；空日期不请求。各区块请求错误独立，不能转成成功空。响应等级、行业和行级 quality 原样传达；只在 available 且列表空时显示可靠空。`candidate_score/status` 可 null，不要求持久 id、execution time、model/config 信息。

复用 `fetchAvailableDates` 和 `fetchSnapshot` 进行日期及行业代码查询；行业仅能在同日/层级/来源的响应中唯一找到非空代码时打开抽屉，其余明确不可用。股票/ETF 仅传原始代码。`MarketDrawer` 接收 `date`、`level`、`source`、`initialEntity`、`initialCode`；不合成其他身份。

用户可从独立入口或行业详情进入；历史选择展示当前证据即时计算说明。历史研究记录、自选、决策及写操作明确不可用；不调用写方法。

# C12 只读 ETF 研究候选验收记录

## 固定基线与只读范围

固定旧提交 `bb0f96d493f6634a08a21750d96bcdd606231926`：`selector.py` Git blob `322690499475bbc98fd19224ebc28bdc9d5591a9`，`execution_evidence.py` `a38dd2f22d66262394b0e4ed5fdfd1ce043895cb`，`mapping.py` `579c838f4e790c2d470032ea510a59590ab7788b`。选择器和 20 日证据使用固定旧纯函数同输入 fixture 对照；不连接旧库、不拉真实 AKShare、不请求 TuShare 或其他外部来源。

正式库 `ai_quant_sys_tushare` 仅进行本机只读查询与进程内 FastAPI TestClient 接口回读；C12 使用同一连接执行 `SET TRANSACTION ISOLATION LEVEL REPEATABLE READ`、`SET TRANSACTION READ ONLY`、`START TRANSACTION WITH CONSISTENT SNAPSHOT`。元数据不可见时只读探测并仅将 MySQL 1146 表不存在识别为缺表，权限及其他数据库异常不冒充缺表。没有建表、建视图、写数据库、生成映射或修改行情；凭据不记录。

## 正式库只读盘点

`trade_sector_etf_map` 确认不存在。三个目标日一、二级的 ETF 候选接口均返回 `not_available` 和 `mapping_table_missing`，候选 0；一级各 30 个行业不可用，二级各 123 个行业不可用，其中已包含 C11 本身不合格行业，不表示这些行业都有合格机会或可映射 ETF。

| 日期 | 有效 ETF qfq 目标日记录 | C10 一级 / 二级成功 ETF 实体 | 映射及 C12 接口 |
| --- | ---: | ---: | --- |
| 2026-12-01 | 1736 | 1592 / 1592 | 缺表，not_available |
| 2026-12-02 | 1735 | 1593 / 1593 | 缺表，not_available |
| 2026-12-03 | 1733 | 1592 / 1592 | 缺表，not_available |

ETF qfq 数量仅代表目标日有效源记录，不证明连续 20 日或同锚可用；C10 数量按 `macd_pool_v1` 同日/层级/来源成功运行关联。C11 的成功中短期运行在接口中同视图读取，原有 partial 和不合格状态保留。没有合格真实映射，因此**真实 ETF 候选覆盖受限，尚未恢复真实候选**；离线合法映射测试不作为真实数据库证据。

## 验证结果与限制

- `.venv/bin/pytest -q tests/morning_conference/test_etf_candidates.py tests/api/test_etf_candidates_api.py tests/api/test_sector_opportunity_api.py tests/api/test_macd_pool_api.py`：179 passed，1 条既有 Starlette/httpx 弃用警告。覆盖旧选择器组合和 20 日边界、缺行/混锚、合格统计映射、同日失败事件、只读事务、缺表、结构不兼容及权限错误。
- `.venv/bin/pytest -q`：1038 passed、61 deselected、同一警告；默认完全离线。
- 对 C12 候选模块、研究路由与 repository、C12 专项测试和旧纯函数 fixture 执行 `.venv/bin/ruff check`：通过。
- 接口 `GET /api/v1/sector-rotation/research/etf-candidates` 显式旧 `snapshot_mode` 返回 422；无候选持久 ID 和写接口。按用户授权，不新增映射表、映射生成或修复；如需真实 ETF 候选需另行处理映射来源。C14 客户端适配不属于本切片。

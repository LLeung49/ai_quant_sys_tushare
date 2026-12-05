# C11 只读板块机会验收记录

## 范围与基准

仅从独立正式库 `ai_quant_sys_tushare` 读取 2026-12-01 至 12-03 的 C07/C08 快照与成功日志，不连接旧库、不接外部行情，不创建表、不写入数据库。C11 没有持久化研究快照或 ID，也不提供自选/决策写接口。使用已有连接配置但不记录凭据；C11 数据查询在同一连接执行 `SET TRANSACTION ISOLATION LEVEL REPEATABLE READ`、`SET TRANSACTION READ ONLY`、`START TRANSACTION WITH CONSISTENT SNAPSHOT`，连接关闭结束事务。测试中的内存 FastAPI TestClient 不走 HTTP 网络。

固定旧版 `bb0f96d493f6634a08a21750d96bcdd606231926`：`labels.py` blob `7d6e77b5797ea102d4b60d5e8c8996fdfcb174b7`、`rules.py` `88f5e523951f0730629b6b0c99a2ae1629fcd7d2`、`confidence.py` `cba0564ecf6b92d7d29f425d44aae9e05220890a`；同输入离线 fixture 对照旧规则，未拉 AKShare 历史。

## 真实只读结果

每个截面均按日期、层级、模型、来源和 run_id 与成功运行匹配；接口返回实体总数与 C07 行数一致、两个 run_id 与只读源一致。代表性复核一级 `交通运输`、二级 `IT服务Ⅱ` 的机会状态与纯规则输出一致。

| 日期 | 一级：完全可用 / 部分可用 / 不可用 | 二级：完全可用 / 部分可用 / 不可用 |
| --- | --- | --- |
| 2026-12-01 | 0 / 27 / 3 | 0 / 120 / 3 |
| 2026-12-02 | 0 / 27 / 3 | 0 / 120 / 3 |
| 2026-12-03 | 0 / 27 / 3 | 0 / 120 / 3 |

三日六截面均为 **partial**；这不是完整覆盖。12-03 一级不可用：传媒、社会服务、银行，均 `short_not_eligible`；二级不可用：动物保健Ⅱ、橡胶、非金属材料Ⅱ，均为中期和短期不合格。不追查或修补上述缺口。其他可计算行业仍因至少一个输入覆盖为 partial 而标注 partial。

## 测试与限制

- `.venv/bin/pytest -q tests/morning_conference/test_sector_opportunity.py tests/api/test_sector_opportunity_api.py`：91 passed，1 条既有 Starlette/httpx 弃用警告。覆盖旧状态/方向/证据、缺行与空标签、partial、重复身份、非法参数、旧模式参数拒绝、无新增写端点及只读 SQL。
- `.venv/bin/pytest -q`：869 passed、61 deselected、同一条警告；默认离线，不将 live 测试列为通过。
- 对 C11 规则模块、研究路由、共享路由/repository 及 C11 测试/旧函数 fixture 执行 `.venv/bin/ruff check`：通过。
- 接口为 `GET /api/v1/sector-rotation/research/opportunities`；按用户批准显式 `snapshot_mode` 返回 422，结果不包含伪造持久 ID。现有 C14 客户端要求持久 ID 的适配尚未完成，不能声称完整研究驾驶舱可用。按请求内存计算，结果可能随上游历史快照更新而改变，不证明历史当时可得。

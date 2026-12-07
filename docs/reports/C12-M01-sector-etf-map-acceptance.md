# C12-M01：实施和只读预演记录

状态：T001–T021 已执行，用户验收通过。映射是二级行业**收益统计关联，不是 ETF 官方归属或真实持仓**；正式库建表、写入及回读结果见下文。

## 一致性与实现

固定旧 `return_exposure.py` 离线 fixture 的 Git blob 哈希为 `517b0bbe93db291cd5ff0390a828461925fb6e52`；同输入旧规则与新实现、预演计算均有对照。旧公式之外增加的非正价格、非有限值、目标日缺失、来源质量、复权混锚等拒绝是本卡质量边界，不说成旧函数已有。映射来源字段均为本地组合数据集标识 `tushare_local_sw2_etf_v1`，不修改 C12 的相等校验；报告单列 ETF `ts_fund_ratio_v1` 与行业 `tushare_sw_daily_v1`。预演/执行使用可选 `plan_digest` 对比，不创建状态文件；正式写入仍需用户另行授权。

## 2026-12-04 正式库只读预演

`outputs/c12_m01_preview_2026-12-04.json` 是本地忽略的只读结果报告，非写入凭据或授权。目标日窗口 2026-09-03 至 2026-12-04；预演时正式库中 `trade_sector_etf_map` 不存在，无既有映射事件受影响；后续已获授权建表写入。

| 项目 | 结果 |
| --- | --- |
| ETF 名单 | 1747；当日更新报告状态隔离 13，符合本轮输入 1734 |
| 二级行业 | 123 个计算；1 个二级已知隔离行业不处理，另一已知隔离行业为一级，不在本卡范围 |
| 计划映射 | 369 条（123 行业各最多 3 条），拟写失败事件 0；均按旧规则标 `qualified` 置信度 |
| 不足样本 | 10824 个行业–ETF 组合不满足连续共同收益最低样本；这是组合数，不是独立 ETF 数 |
| ETF 复权锚点 | 1732 只为 2026-12-03，2 只为 2026-12-04；逐 ETF 锚点在预演输出 |
| 物理来源 | ETF `ts_fund_ratio_v1`；行业 `tushare_sw_daily_v1`；行业复权锚点不适用 |
| 计划摘要 | `f1f357b8bbfa31d73c3f63925cf5bff98ae65327082c60803d545dcd333ace3d` |

名单观察时间是 2026-12-06，晚于目标日，当前前复权基准也不证明历史时点可得；不能将本次统计结果声称为 12-04 当时冻结的真实持仓。可写条数不等于 C12 的 ready 候选数，也不证明 ETF 真实行业归属。

## 验证

- 旧代码 blob 已验证；专项离线测试包括旧函数对照、49/50 收益边界、Top3、低置信、缺口、来源/混锚、缺表/不兼容表、只读 SQL 和计划摘要不匹配。
- 固定库 `ai_quant_sys_tushare_test` 显式 opt-in 集成测试 1 passed：检查数据库名、旧表唯一索引、同日重跑、逆序有效期、失败事件、注入错误回滚、未修改的 C12 `valid_mapping` 和实际 repository 读取。测试库缺失的行情/MACD 依赖表按现有 DDL 补建；该测试阶段未对正式库执行 DDL。
- 全量离线 pytest、Ruff、Web 测试及构建的最终结果见下方追加记录；Web 构建保留大包警告，后端保留既有 Starlette 弃用警告。

以上记录为正式执行前的验证；正式建表、映射写入及 API、浏览器验收证据见下节。

最终命令：`.venv/bin/pytest -q` 为 **1123 passed、62 deselected、1 条既有警告**；专项 `tests/morning_conference/test_sector_etf_mapping.py` 为 **18 passed**；`C01_RUN_MYSQL=1 .venv/bin/pytest -q -o addopts='' tests/integration/test_sector_etf_mapping_mysql.py` 为 **1 passed**（固定测试库）；适用 Ruff 通过；`npm test --prefix web` 为 **24 passed**，`npm run build --prefix web` 通过且有大包警告；`git diff --check` 通过。后续如代码或输入变化，旧预演摘要不应直接作为新范围。

## 2026-12-07：授权执行与真实回读

用户审阅 12-04 预演并授权正式库建表及 123 行业、369 条映射写入。执行前只读确认 `DATABASE()=ai_quant_sys_tushare`、表缺失和计划摘要 `f1f357b8bbfa31d73c3f63925cf5bff98ae65327082c60803d545dcd333ace3d` 与批准值一致，随后执行 `sql/008_sector_etf_map.mysql.sql`；脚本实际支持的日期参数为 `--date`，使用 `--date 2026-12-04 --execute --plan-digest <上述摘要>` 完成 123 个行业事务。执行回执 `outputs/c12_m01_execute_2026-12-04.json` 显示 369 行、无失败。只读 SQL 回读正式库为 369 行/123 个二级行业，类型 `return_exposure_derived`，quality/confidence 均 qualified，两个来源字段均为 `tushare_local_sw2_etf_v1`。

同日本机 C12 GET 返回：二级 HTTP 200、partial、360 条候选（5 ready、170 wait_timing、185 blocked）；一级 HTTP 200、not_available、0 条候选。9 条映射没有形成候选：上游 3 个行业机会不可用。二级候选的质量均为 partial；当天没有 extended，不能声称已用真实数据验证该状态，既有离线旧规则测试覆盖该分支。返回 360 条含跨行业重复 ETF，并非去重证券数。映射行和候选数量不同并非写入缺失。

本机浏览器抽验：研究驾驶舱二级加载 360 个部分可用 ETF 候选，真实显示 READY、WAIT_TIMING、BLOCKED；一级加载完成显示不可用。发现页面原先未展示接口已返回的 `mapping_note`，为落实用户要求，最小修改 `web/src/features/legacy-sector-rotation/research-cockpit/SectorResearchCockpit.tsx` 展示该真实字段，并在 `researchCockpit.test.ts` 增加渲染回归；先见失败、修复后通过，页面已实际显示“统计关联，非持仓或官方归属”。这两处是本次验收发现所需的前端补充，未改后端 C12 计算。

本轮 Web 25 passed、构建通过（Vite 大包警告）；后台默认离线回归见下方追加。未联网补数，未提交、合并或推送。

本轮最终后端默认离线 `.venv/bin/pytest -q`：**1123 passed、62 deselected、1 既有 Starlette 弃用警告**；Web `npm test --prefix web`：**25 passed**，`npm run build --prefix web` 通过（大包警告）；`git diff --check` 通过。

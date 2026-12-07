# C15 实施计划：每日入口与整体验收

**分支** `feat/c15-daily-workflow` · **日期** 2026-12-06 · **规格** [spec.md](spec.md) · **状态** 待审阅。

## 概要与技术背景

在 Python 3.11、现有 MySQL/TuShare 客户端和已有日常脚本上，保留服务/表/算法，以最小编排实现成员可选、行业隔离、有界增量与可追溯验收。实际 `prepare_sector_market_data()` 每调用独立连接、commit/rollback；C05 同步有来源请求与事务；`market` 外每步调用 `check_market`。不新增业务服务、数据库表或第三方依赖。既有 `.specify/memory/constitution.md` 不存在；以项目入口、技术方案及已批准原料卡为约束。

## 现状与已确认修正

- 物理源码 `scripts/daily_local.py`：`all` 包含 members，industry 按五行业最早日期算批次且跨度 `(target-start).days > 31` 即停；日志主要是 print，无全链事务。C10 在 medium/short 前不影响依赖。
- 两个行业 `801890.SI`、`801078.SI` 与 301661.SZ 缺口为**同一对**；原料卡已统一，不再追查或扩展为四个。
- 31 日和 62 日使用闭区间，两端包含；原实现的 `>31` 差值检查不能当作新闭区间正确性证明。
- 现有 transport 0.4 秒仅共享同 checkout 的文件锁；不声称跨 checkout/其他来源进程的 200 次/分钟已有保证。

## 设计

1. `scripts/daily_local.py` 保留 `--date`、`--step`、`--execute`；`--refresh-members` 仅用于 `--step all`，单步 members 本身即显式请求；无效组合 argparse 报错。纯计划不读库、不联网、不写入；新增 `--inventory-preview` 作为可选本地只读盘点，不和 `--execute` 同时使用，仅针对 all/industry，校验正式库并显示成员最近观察、目标日已存在行、分级同源最新日、窗口、隔离和请求估算（不能估算写未知）。
2. all 步骤 `market,pattern,macd,industry,macd_pool,medium,short`；可选 members 插在 industry 前。保留当前 `check_market` 的 99%/三轨一致判定和各步真实失败/partial 规则；不将普通步骤计划展示为已执行盘点。
3. 默认隔离 `801890.SI` 与 `801078.SI`；报告代码、影响 301661.SZ、目标日未处理/已有数据状态，不删除已有行、不生成新 complete。健康行业查询必须约束本地 `classification_version=SW2021`、`sector_level`、`data_source=tushare_sw_daily_v1`，不能混入其他来源/级别的最大日期。
4. 对健康行业，只考虑 `(目标日-61天) .. 目标日` 的缺口。已存在目标日且相关区间无需补则不重跑；已知同源最新日早于 62 日时，先记录更早缺口，最近 62 日从下界开始处理；无历史行时标记“历史起点未知”，从最近 62 日起计算，不断言更早缺口已完整。将实际待处理区间按自然日闭区间分段，每段最多 31 日（`end <= start+30天`），尾段不越过目标日。健康行业仅在起止窗口完全相同时合批，每批最多 5 个；仅有可证明的个体异常需要隔离时才单行业处理；C06 成本/请求估算如实披露，不新造独立采集脚本。
5. 可归因的个体问题必须由已有服务返回结构或能明确识别的行业特定缺数证据确认才隔离；已知两行业直接跳过。认证/限流/DB/全局来源以及任何无法证明归属的异常立即停止，不根据异常字符串猜“个体”；利用既有事务 rollback，避免把异常吞成成功。隔离存在时总体应报告 partial，不能退出码 0 就说所有行业成功。
6. 当前实现的真实请求数没有全链统一计数；不加重试/并行、不擅自声称记录全量调用次数；能直接取证的计数记录，缺计数明确 unknown。使用现有本 checkout transport 锁的 0.4 秒及现有重试；严格停止明显限流及跨进程预算无法保证的场景。
7. 真实演练：先离线全回归，再以只读库存预演、可验证交易日历及已完成收盘/发布事实选取最新已完成交易日。整理正式库写入范围、成员选项和来源请求估算后取得用户明确授权，再执行与回读。检查三个页面及 C12 不可用；如浏览器不可用，留真实 NOT_RUN 并请求用户人工检查。

## 文件与测试

- `scripts/daily_local.py`：仅必要的 CLI、计划与窗口编排、失败边界；不创建公共平台或一次性脚本。
- `tests/scripts/test_daily_local.py`：优先测试计划/执行、日期范围、源级别过滤、现有目标行、边界、隔离与系统故障、部分提交、实际计数 unknown。
- `README.md`、`docs/reports/C15-daily-workflow-acceptance.md`、`docs/STATUS.md`：使用方法与证据。
- `specs/c15-run-daily-workflow/`：本规划产物。保持用户的共享指针不变，不新增数据库对象/依赖或后端算法改动。

## 质量门禁和停止点

`pytest -q tests/scripts/test_daily_local.py`、全量 `.venv/bin/pytest -q`、Ruff（脚本与测试）、`npm test --prefix web`、`npm run build --prefix web`；真实数据/浏览器只能在独立授权后验收，记录实际状态与警告。当前只生成任务待审，不执行一致性分析或编码，不 commit/merge/push。

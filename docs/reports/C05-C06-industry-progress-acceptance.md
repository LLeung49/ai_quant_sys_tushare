# C05+C06 行业流程进度优化验收记录

**状态：** 离线软件验收 PASS；真实服务与数据库验收 NOT_RUN。
**范围：** `specs/010-improve-c05-c06-industry-progress/`，遵守原料卡白名单。

## 基线

- 日期：2026-11-25；分支：`reinit/legacy-akshare-baseline`。
- `.specify/feature.json` 指向 `specs/008-backfill-sector-windows`；010 前置检查使用 `SPECIFY_FEATURE_DIRECTORY` 与 `SPECIFY_FEATURE_NO_PERSIST=1`，未切换指针。
- 项目解释器：`.venv/bin/python` 为 Python 3.11.15；系统 `python3` 为 3.9.6，不满足项目要求；没有 `python` 命令。pytest 9.2.0、Ruff 0.17.5、tqdm 4.70.1 可用。
- 物理签名复核：C05 `_fetch_tushare_scope(industry_codes, transport=None)`、`sync_sw_industry_members(command)`；C06 `fetch_sector_window_bars(...)`、`_collect_sector_window_rows(connection, context, fetcher)`、`backfill_sector_windows(command, fetcher=None)`。
- C05 源收集按行业循环、收集全部行业后再开启单事务；C06 窗口上下文冻结 `audit_key_count`，现有入口只输出 JSON。
- 初始本切片实现文件为工作区未跟踪文件（由既有重初始化引入），实施前不将其误记为本切片新增；未清理其他工作区改动。

## 一致性审查

只读对照 spec、plan、tasks 与原料卡：18 个任务均在批准白名单，功能要求及两条用户故事均有对应任务；未发现阻断性矛盾。质量清单 19/19 已勾选。真实服务、MySQL、正式同步/回填均不在本验收范围。

## 实测结果

- 实施：C05 `_fetch_tushare_scope` 与同步服务增加默认静默的可选观察回调；新增有限 CLI，要求 ISO `--as-of-date` 和重复 `--industry-code`，固定 TuShare。C06-M01 现有回填服务/入口增加每个冻结行业日键的观察与 stderr 进度。无数据表、SQL/DDL、请求参数/顺序、重试、限流、JSON业务字段、业务结果或退出语义改动。
- C05 进度仅在该行业目录及当前/历史成员范围都通过现有校验后推进一次；后续事务失败时仍安全报错、回滚，进度不声明事务成功。C06 来源缺失/不完整仍进入原 gaps；对应冻结窗口键按 unavailable 推进，不生成假行情。
- 定向命令：`.venv/bin/python -m pytest -q tests/data_ingestion/test_sw_industry_source.py tests/morning_conference/test_industry_meta.py tests/morning_conference/test_sector_windows.py tests/scripts/test_sync_c05_industry_members.py` → **38 passed**。
- 全量默认离线命令：`.venv/bin/python -m pytest -q` → **509 passed, 48 deselected**，22.33 秒；1 条既有 Starlette/httpx 弃用警告。未启用标记的真实集成测试不计入通过。
- Ruff：范围内 `.venv/bin/ruff check ...` → **All checks passed**；范围内 `.venv/bin/ruff format --check ...` → **9 files already formatted**。
- `git diff --check` 退出 0。补充 Markdown 行尾空格检查发现报告初稿一处空格，已移除；复检通过。
- 进度守恒 fixture：165 行业 × 61 日期 = **10,065** 唯一终态键，**9,455 available + 610 unavailable**；无缺失、重复或假 bar。失败事务测试核对回滚与不产生完成态。Fake stream/clock/Tqdm 覆盖 TTY 单实例、非 TTY 启动/100 项/60 秒/结束、空范围、幂等关闭与写失败。
- 手动真实 TTY 视觉观察：**NOT_RUN**。真实 TuShare、MySQL、C05正式同步、C06正式回填：**NOT_RUN**，本任务未连接或写入。
- 保护边界：git 分支仍为 `reinit/legacy-akshare-baseline`；`.specify/feature.json` 仍指向 `specs/008-backfill-sector-windows`。未改 SQL/DDL、依赖锁、C06-M02/C07 业务文件；未提交、推送或部署。

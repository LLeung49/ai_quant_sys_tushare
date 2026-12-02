# C02-M01 行情日更进度显示｜实测验收报告

> **文档性质：** 真实执行验收报告  
> **执行日期：** 2026-11-25 | **分支：** `reinit/legacy-akshare-baseline`  
> **结论：** 功能范围 PASS；全项目静态门禁 PARTIAL；真实终端人工观感与真实全市场数据覆盖 NOT VERIFIED。

## 1. 验收范围

本次只修改 C02 `data_ingestion.market_update` 的显示与监控：TTY 使用单个 `tqdm`，非 TTY 使用低频 `daily_progress`；stdout 最终 JSON、报告、业务状态、退出码、provider 调用次数和库调用默认静默保持兼容。没有修改 C03–C06、SQL、三轨事务、复权、限流、重试或并发策略，也没有启动、停止或重启用户正在运行的同步进程。

## 2. 六证据

| 证据 | 实测结果 | 证据摘要 |
| --- | --- | --- |
| 外层质量门禁 | PARTIAL | `.venv/bin/pytest -q`：`445 passed, 44 deselected, 1 warning`；`git diff --check`：退出 0。全项目 Ruff 仅在白名单外固定旧文件 `src/morning_conference/sector_rotation/sector_index_builder.py` 失败：3 个未使用导入，且该文件整体未格式化；本卡涉及文件 Ruff/格式通过。 |
| Inner Harness | PASS | `pytest ... -k 'progress or stdout or monitor'`：`7 passed, 66 deselected`。 |
| C02 回归 | PASS | `test_market_update.py + test_c02_daily_monitor.py + test_c02_backfill_monitor.py`：`76 passed`。 |
| 依赖冻结 | PASS | `UV_CACHE_DIR=/tmp/c02-uv-cache uv lock --check`：退出 0，`Resolved 50 packages`；项目直接声明 `tqdm==4.70.1`，未新增包版本。 |
| 白名单与防作弊 | PASS | 新测试先观察到缺少 `progress=`、TTY/Text 后端和监控解析器的 RED，再最小实现转绿；未加 skip、未删除旧断言。改动限于原料卡白名单。 |
| 交付边界 | PARTIAL | 合成/fake TTY、fake clock、异常与中断均已离线验证；未运行真实 TuShare/MySQL/正式日更，未在人工真实终端观察动态刷新。 |

类型检查没有项目配置，记为 `NOT_CONFIGURED`。第一次 `uv lock --check` 因默认 `~/.cache/uv` 无写权限退出 2；改用 `/tmp/c02-uv-cache` 后同一冻结检查通过。

## 3. AC14–AC20 对号

- **AC14 PASS：** fake tqdm 处理 1,000 个完成事件，仅创建一个实例，`n == total == 1000`；已删除逐证券 start/done 输出。
- **AC15 PASS：** updated/unchanged/suspended/pending/failed 各 1 的真实循环结果守恒；带观察器与静默运行的 `MarketUpdateResult` 和 provider 调用顺序一致。
- **AC16 PASS：** CLI stdout 可解析为单个 JSON；文本后端没有 `\r`/ANSI，数量阈值按每 100 只节流。
- **AC17 PASS：** fake monotonic 在不足 100 只但达到 60 秒时产生 running 快照。
- **AC18 PASS：** 单证券异常仍为 `failed/update_failed`；RuntimeError 与 KeyboardInterrupt 都清理显示，原始秘密不输出；报告写入失败不虚构 finished。
- **AC19 PASS：** 监控优先读取最后一段新快照，损坏行被跳过；无新格式时兼容旧 start/done。
- **AC20 PARTIAL：** 直接依赖、专项、全量 pytest、diff 和 C02 文件 Ruff 均通过；全项目 Ruff 保留上述白名单外既有失败。

## 4. 约束核对

| 约束 | 结论 |
| --- | --- |
| FLOW / DATA | 进度观察器只消费 `SecurityUpdateResult`；请求、存储、三轨和报告结构未改。 |
| SAFE / OUTPUT | 失败只输出代码和既有安全原因；进度走 stderr，最终 JSON 保持 stdout。 |
| RATE / OFFLINE | 新实现不增加请求、重试或并发；验收全部离线。 |
| OPS / CURRENT | 没有 commit、push、部署或定时；没有控制现有同步进程，源码变化只影响下次启动。 |

## 5. 未验证事项

- 真实终端中 tqdm 的视觉刷新需在下一次新启动的 C02 任务人工观察。
- 本报告不重新证明真实全市场行情覆盖、三轨集合或业务 PASS；权威证据仍是本轮 `market_update_*.json` 和数据库只读核对。
- 当前已经运行的同步进程不会热更新为新显示方式。

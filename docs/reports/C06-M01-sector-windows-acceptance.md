# C06-M01 一、二级行业 61 日窗口验收记录

日期：2026-11-25。范围：SW2021 一级、二级，目标日 2026-11-19。

本报告承接前会话已执行的有限正式回填，完成验收文档收口。**前会话记录：功能测试通过、两层 C07 输入 READY；正式目录数据覆盖 PARTIAL。证据留存及切片整体结论为 PARTIAL，不能据此宣称六证据 DoD 全绿或 C07 已通过验收。**

本轮授权仅为读取必要证据、编写本报告和更新 STATUS；没有重跑 pytest、MySQL、TuShare、preview 或 execute，没有连接正式库重新回读。下文“前会话记录”均来自 [交接检查点](../../.handoff/20261125T103435Z-c06-m01-formal-window-backfill.md)，不是本轮实测输出。原始终端日志、完整请求计数和逐行业回读明细未随检查点保留，本报告不补造日志、退出码、耗时或缺口代码。

依据：[原料卡](../raw-materials/c06-m01-backfill-sector-windows.md)、[任务清单](../../specs/008-backfill-sector-windows/tasks.md)、[实施计划](../../specs/008-backfill-sector-windows/plan.md)。交接记载分支为 `reinit/legacy-akshare-baseline`、revision 为 `dac8970`；工作区含既有重初始化变更与未提交实现，不代表该 revision 已包含交付代码。未提交不触发本轮自动 commit。

## 1. 外层适用门禁

| 检查 | 前会话记录 | 本轮状态及证据限制 |
| --- | --- | --- |
| 全量默认离线 `.venv/bin/pytest -q` | 464 passed、45 deselected、1 warning | NOT_RUN；依据交接的 Next action。deselected 不计通过；warning 原始文本未保留 |
| C06-M01 专项 | 26 passed | NOT_RUN；原始命令组合、耗时与终端日志未保留，不把下方建议复核命令冒充原命令 |
| 独立测试库 `C01_RUN_MYSQL=1 .venv/bin/pytest -q tests/integration/test_sector_windows_mysql.py` | 1 passed | NOT_RUN；仅代表固定测试库物理事务验证，不能替代正式源覆盖证据 |
| C06-M01 适用 Ruff / format | 交接列为已验证门禁 | NOT_RUN；本轮未获得原始输出与退出码 |
| `git diff --check` | 交接列为已验证门禁 | 本轮实际运行退出 0；收口后再次检查，结果见 STATUS |
| 全项目 Ruff / format | 既有记录为 PARTIAL | 固定旧 `sector_index_builder.py` 的格式及 3 个未使用导入边界见 C06/C07 既有报告；本轮未复跑或修复 |
| 独立构建、类型检查 | 本卡未改前端、依赖或构建配置；未配置独立 Python 构建/类型门禁 | 不借用 C07 前端 build 作为本卡证据；类型检查 NOT_CONFIGURED |

以下是原料卡给出的后续复核命令，**本轮没有执行**，也不承诺复跑时测试数量仍等于前会话快照：

```bash
.venv/bin/pytest -q tests/data_ingestion/test_sw_daily_source.py \
  tests/morning_conference/test_sector_market_data.py \
  tests/morning_conference/test_sector_windows.py
C01_RUN_MYSQL=1 .venv/bin/pytest -q tests/integration/test_sector_windows_mysql.py
.venv/bin/pytest -q
.venv/bin/ruff check src/morning_conference/sector_rotation/sector_market_data.py \
  scripts/backfill_c06_sector_windows.py \
  tests/morning_conference/test_sector_windows.py \
  tests/integration/test_sector_windows_mysql.py
.venv/bin/ruff format --check src/morning_conference/sector_rotation/sector_market_data.py \
  scripts/backfill_c06_sector_windows.py \
  tests/morning_conference/test_sector_windows.py \
  tests/integration/test_sector_windows_mysql.py
git diff --check
```

## 2. Inner Harness 与断言对应

本轮读取实际测试，确认存在以下断言；其执行结果引用前会话，不作为本轮新通过证明。

| 能力 | 物理测试依据 | 证明范围 |
| --- | --- | --- |
| 固定目标日、61 日、双层目录上下文 | `test_command_defaults_to_two_levels_and_target`、`test_command_rejects_non_target_date`、`test_context_requires_full_window`、`test_formal_context_requires_exact_two_level_catalog` | 参数与不足窗口拒绝、正式目录数量校验 |
| Preview 不请求行情、不提交 | `test_preview_reads_context_without_fetching_or_writing` | mock 连接事件只有 close；正式 preview 会只读查询项目库，并非零数据库 IO |
| 空源与缺日不伪造行情 | `test_fetch_records_empty_source_without_fake_bars`、`test_complete_source_requires_exact_expected_dates` | 返回 `source_empty` / `source_gap`，不发布该行业不完整序列 |
| 单行业请求与分层 readiness | `test_fetcher_receives_one_code_tuple_per_request`、`test_readiness_is_evaluated_per_level`、`test_readiness_excludes_target_member_coverage_below_threshold` | 每次一个行业；两层独立；0.79 排除、0.80 纳入 |
| 原子发布与失败回滚 | `test_execute_collects_before_single_transaction_and_commits`、`test_execute_rolls_back_on_publish_failure` | 先收集，再 persist / readback / commit；发布错误 rollback |
| CLI 默认 preview、摘要输出 | `test_cli_defaults_to_preview_and_rejects_other_anchor` | 不默认 execute；拒绝其他目标日；摘要不打印完整目录 |
| 上游字段、单位与异常门禁 | `tests/data_ingestion/test_sw_daily_source.py` | 万股→手、万元→元；空源、OHLC、代码、重复、4000 行饱和、字段/日期/数值及传输错误 |
| 真实 SQL、幂等、NULL、范围外保留、rollback | `test_window_upsert_nulls_range_preservation_and_rollback` | 固定独立测试库建表、重复 upsert 不增行、范围外行保留、NULL/数值断言、回滚恢复 |

`tests/fixtures/c06/sector_windows.json` 是目录与窗口元数据示例（514 bytes），没有完整 61 日日历和行情数组；本轮所读窗口测试也未加载该 JSON。不能把 fixture 的存在解释为原料卡第 10 节全部数据情境已由该文件自动覆盖。完整 Harness 与原料卡的一一覆盖证明仍有限，未在本轮改测试或补 fixture。

## 3. 交付物物理核对与正式存储记录

原料卡白名单共 6 项，本轮逐项确认已有 5 项非空，并创建第 6 项报告；收口后核对 6/6 存在。除本报告和 STATUS，本轮不修改其他文件。

| 交付物 | 本轮写入前物理核对 |
| --- | --- |
| `src/morning_conference/sector_rotation/sector_market_data.py` | 32,728 bytes |
| `scripts/backfill_c06_sector_windows.py` | 1,846 bytes |
| `tests/fixtures/c06/sector_windows.json` | 514 bytes |
| `tests/morning_conference/test_sector_windows.py` | 9,157 bytes |
| `tests/integration/test_sector_windows_mysql.py` | 3,463 bytes |
| `docs/reports/C06-M01-sector-windows-acceptance.md` | 本轮新建 |

物理表继续采用 `sql/003_sector_daily.mysql.sql` 的既有 26 列 `trade_sector_daily`，主键 `(sector_name, sector_level, trade_date)`、唯一键 `(classification_version, sector_code, trade_date)`。本轮只读取 DDL；独立 MySQL 的 1 passed 是前会话的物理验证记录，不以对象属性存在冒充建表或 SQL 兼容实测。

### 有限正式回填结果（前会话记录）

| 项目 | 已记录事实 |
| --- | --- |
| 目标日 / 61 日窗口 | 2026-11-19 / 2026-08-19 至 2026-11-19 |
| 目录分母 | 一级 31、二级 134，共 165 个目录，10,065 个目录日键 |
| 请求预算 | 165 个行业请求预算；不是实际传输次数或重试次数 |
| 正式执行 | 已完成，交接记载退出码 0；原进程不得因此重启 |
| 发布 / 正式回读行数 | 共 9,455 行：一级 1,891、二级 7,564 |
| 已发布行业窗口 | 均为 61 日、来源 `tushare_sw_daily_v1` |
| 空源缺口 | 10 个二级行业；逐代码列表未留存于本轮证据，不能由“未发布目录”名单反推 |
| 目标日成员覆盖合格行业 | 一级 30、二级 113；两层均 READY |
| C07 排名、快照与生命周期 | NOT_RUN；本卡没有执行 |

由行数推导：一级 `31×61=1,891`，二级 `124×61=7,564`；共 155 个行业有完整行情窗口，剩余 `10×61=610` 个目录日键为空源缺口，`9,455+610=10,065`。这是检查点数字的守恒推导，不是本轮新增 SQL 回读。

目录行情覆盖为一级 `31/31`、二级 `124/134`；成员覆盖合格行业相对全部目录为 `30/31`、`113/134`，必须与已发布行业分母分开报告。当前 `audit_sector_window_readiness` 的 `coverage_ratio` 实际按已发布行业计数（正式记录对应 `30/31`、`113/124`），并额外要求该比例不低于 0.80；空源目录仍在上下文审计分母及 gaps 中，但不在该 readiness 比例分母。此实现口径与原料卡强调的目录分母不同，两种分母下本次均不改变 READY 结论；本轮仅披露，未改算法。

## 4. 前序切片回归

前会话记录的全量默认离线 464 passed 用于支撑当时的前序回归，45 deselected 为未运行的显式外部测试。现有 `tests/conftest.py` 默认阻断 socket/MySQL 外部 IO，并要求 MySQL、AKShare、TuShare 测试显式开关。本轮没有重新执行前序测试，因此不能保证当前工作区仍复现相同数量或据此新增回归通过结论。

旧 C06 报告中的“正式库仅一个行业一天”是较早联调快照；C06-M01 的上述窗口记录承接并扩展该快照，不改写旧报告。C07 此前的功能有限范围 PASS 也不等于本次回填后已运行正式排名。

## 5. 全局不变量与上游约束

| 原料卡 §3.1 约束 | 本轮读到的实现/既有证据 | 限制 |
| --- | --- | --- |
| 固定旧源码、最小改造 | 复用同名表与现有统计/持久化；既有 C06 旧 SQL 测试记录 | 未重新比对固定旧仓库 blob，不连接旧库 |
| TuShare 直接数据优先 | `_collect_sector_window_rows` 默认使用 `fetch_sw_daily`；正式记录全部为 `tushare_sw_daily_v1` | 正式来源同一性引用前会话回读 |
| 历史成员不冒充当前成员 | `_window_members` 使用 `in_date <= day < out_date`；事后目录观察保留 `membership_observed_after_target` | C05 于 11 月 25 日观察，不能证明历史当时可得性 |
| NULL、来源和统计可见 | 复用 `compute_member_statistics`；独立测试保留 `top_stock=NULL`，DDL 允许缺失值 | 未取得正式 partial 原因前十项及逐行统计日志 |
| 正式库保留、固定测试库 | 入口检查正式库配置；已有表上 upsert、readback 后 commit；异常 rollback；MySQL fixture 仅清理测试库 | 正式事务前后完整计数及范围外行审计原始输出未保留 |
| 共享 200 次/分钟 | 现有 transport 每次尝试先经工作区文件锁；槽间隔 0.4 秒；业务 429 等待 60 秒后重试 | 已核对运行代码存在；165 是预算，实际请求/重试计数未留存，不能保证跨机器/绕过 transport 的账号总量 |
| 默认离线、外部失败非成功 | 默认测试 IO 拒绝；非空但缺日的行业记 gap，结构/身份/传输异常向外抛出 | 未重新运行异常矩阵；不把失败或 deselected 计为成功 |
| 单原子能力、停止边界 | 本轮只修改报告和 STATUS；没有 C07 调用、后续日期补采、DDL 修改、全历史、提交或部署 | 任务清单与 quickstart 仍为旧软停点文本，本轮保留，不擅自勾选尚缺逐项证据的任务 |

成员 partial 必须保留：`801217.SI`、`801768.SI`、`801786.SI` 的成员历史缺失，`801992.SI` 为部分成员记录，以及关联一级父级的限制仍成立；这些是原料卡已知成员问题，不能当作本次 10 个空源行业的完整列表。官方行情完整、成员覆盖达到 0.80、历史成员当时可得性完整是三项不同结论。READY 不将 `coverage_status=partial` 改成 complete。

## 6. 剩余人工项、证据限制与停止点

- 已完成有限回填无需重启；本轮文档收口不授权再次请求或发布。
- 10 个空源二级行业的逐代码明细、正式事务前后计数、至少三个行业首尾日抽样、partial 原因分布、实际请求/重试计数仍缺原始留存证据；不以推导或计划补造。
- Harness fixture 覆盖证明、readiness 比例分母差异及旧任务状态已如实披露；未借文档收口修改功能或测试。这些限制使本报告不能宣称六证据 DoD 已全绿。
- 全项目固定旧 builder 的静态门禁边界保留；跨机器账号共享预算及历史成员当时可得性未证明。
- C07 正式计算、11 月 19 日之后的数据覆盖、全历史和三级分类不在本轮范围；后续动作需要单独授权。

收口结果：验收记录与 STATUS 已补齐，前会话功能测试和正式回填结果有明确来源，目录数据覆盖及证据完整性维持 PARTIAL。停在 C07 之前，等待用户审阅。

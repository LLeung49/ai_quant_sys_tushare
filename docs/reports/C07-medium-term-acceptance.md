# C07 板块轮动中期验收报告

日期：2026-11-25。结论：**目标日首批正式计算、持久化及 SQL/API 回读 PASS；数据覆盖与切片整体验收仍为 PARTIAL。**

本轮承接已审阅并完成的 C07 18 项实施任务，仅执行正式首次生成与验收，没有改业务代码、算法、SQL 文件或测试断言。此前“C06 只有一行业一天”的描述是实施时快照，已由 C06-M01/M02 和本轮正式库核验取代。C07 消费 C06 已有行业行情，不另行向 TuShare 请求行情。

## 1. 外层门禁

- `.venv/bin/pytest -q`：**509 passed、48 deselected、1 warning，22.38 秒，exit 0**。这是当前工作区的本轮实测，不继承前轮 438/508 计数；包含其他会话增加的测试，不能归为本轮新增测试。
- `.venv/bin/pytest -q tests/morning_conference/test_medium_term_rotation.py tests/api/test_sector_rotation_medium_term.py`：**14 passed、1 warning，0.47 秒，exit 0**。
- `C01_RUN_MYSQL=1 .venv/bin/pytest -q tests/integration/test_sector_rotation_medium_term_mysql.py`：**1 passed，0.14 秒，exit 0**；仅固定独立测试库。
- 对 `src/morning_conference/sector_rotation2` 与上述三个测试文件执行 Ruff check、format check：**exit 0，9 文件已格式化**。
- `npm run build --prefix web`：TypeScript 检查及 Vite 生产构建 **exit 0**，20 模块，59ms；不等同浏览器验收。
- `git diff --check`：**exit 0**。
- `.venv/bin/ruff check src tests`：**exit 1**，仍仅 C06 固定旧 `sector_index_builder.py` 的 3 个 F401；`.venv/bin/ruff format --check src tests`：**exit 1**，仍仅该文件待格式化、71 文件合规。本轮保持固定旧 blob，项目全局静态检查未全绿；不能以 C07 范围通过掩盖此项。
- Python 静态类型及完整浏览器端到端门禁尚未配置，标为 NOT_CONFIGURED。FastAPI TestClient 仍有 Starlette/httpx 弃用警告。

## 2. Inner Harness

本轮 14 项专项验证 RS 周期、少于 20 行业不评分、固定权重、阶段三日两次、Lifecycle 不改变排名、五个只读 API、partial 和稳定错误信封；历史只读取目标日前同层级/模型/来源的 succeeded 快照、每行业最多最近 20 日、广度计数缺失保持 NULL，以及 AKShare/TuShare 的物理数据库边界。实际 `_period_return(..., 60)` 需要 **61 个价格观察值**，不是 60 行就能得到 RS60；本轮正式面板逐行业验证了相同的 61 日期集合及目标日终点。

## 3. 物理存储与交付物

先只读确认正式库 `ai_quant_sys_tushare` 两张 C07 表均不存在，再经工具审批执行现有 `sql/004_sector_rotation_medium_term.mysql.sql`，只创建 `sector_rotation_run_log` 与 `sector_rotation_sector_daily_snapshot`。实际 SHOW CREATE TABLE、行数、索引保存在 `outputs/c07_formal_bootstrap_20261125.json`。快照五列唯一键为 `(as_of_date,sector_level,sector_name,model_version,source_stage)`，run_id 为日志主键；未重建或迁移 C06。

正式计算固定 **2026-11-19 / v1 / tushare**，读取 **2026-08-19 至 2026-11-19** 的 61 个交易日：

| 层级 | C06 行数 | 可读行业/目录 | 目标日成员覆盖最低值 | C07 快照/可评分 | 运行日志 |
| --- | ---: | ---: | ---: | ---: | --- |
| 一级 | 1,891 | 31/31 | 99% | 31/31 | succeeded，skipped=0 |
| 二级 | 7,564 | 124/134 | 96% | 124/124 | succeeded，skipped=0 |

两条日志的主键独立；快照总数 **155**，日期、层级、模型及来源与相应日志一致。全部 `data_source=tushare_sw_daily_v1`、`coverage_status=partial`，RS5/20/60 非空，均满足成员覆盖门槛 0.80。

SQL 回读与同输入只读复算核对 **全部 38 个 SNAPSHOT_FIELDS 及 coverage_ratio**，数值按数据库小数精度比较，NULL/字符串严格一致。未以再次写入证明幂等，也未宣称已做正式故障注入/回滚演练。

通过真实 repository SQL 的 FastAPI TestClient，对两个层级各执行 available-dates、calendar-availability、snapshot、sector-history、replay，全部 HTTP 200；目标日快照分别返回 31/124 条、availability=partial；日历返回 61 行情日且仅一个快照日，单行业轨迹仅一个点，replay 仅当前目标日。另验证 2026-11-18 无快照返回 not_available，AKShare 来源查询不串入 TuShare 快照。此项为进程内 HTTP + 正式 SQL 联调，不是浏览器跨域/视觉验收。

独立测试库集成 1 passed 真实验证 DDL、目标列、五列唯一键及同日两来源行可并存，并回滚测试插入；该测试未覆盖服务事务全部故障分支，不能将其描述为生产失败保旧已实证。

交付物物理核对 **25/25 存在且非空**，见 `outputs/c07_formal_files_20261125.json`；实际页面使用 `lifecycle/derive.ts`，不是根目录 derive.ts。现有任务 18/18 保持，不重复创建规格或修改 008 feature 指针。

## 4. 历史回归

本轮全量默认离线 509 passed、48 deselected，C01-C06 回归未见失败。全部 9,455 条 C06 行按稳定键排序后的完整字段摘要在运行前、建表后及正式回读后相同：`55af22683ef9ee086961519f7223f58e17270560edfdff42eddd203e1499d03e`。C07 未修改上游数据；此摘要验证只覆盖 `trade_sector_daily`，不冒充对整个数据库的前后全量审计。

## 5. 系统不变量

固定旧 v1 配置与算法文件未改。按每日上市有效区间修订的 C06 统计直接作为 C07 输入；TuShare 仅使用正式库，基线隔离边界由专项测试核验，未拼接旧等权序列。macd_hist_delta、三项缺失广度及 participation_score 在全部正式快照保持 NULL，评分按现有可用权重规则产生；没有补造不可得特征或改变模型权重。

首次生成前两个层级均无既有 C07 历史，因此 **155 个 phase_confirmed 均为 neutral、phase_age=1，rank_change_1d/5d 均为 NULL**；这只是初始化，不能解释成所有行业已确认中性。一级 raw 阶段为 accel_up 9、neutral 17、accel_down 5，Lifecycle 全 neutral；二级 raw 为 accel_up 28、accel_down 28、bottoming_candidate 8、decel_up 1、neutral 59，Lifecycle 为 neutral 116、repair 8。8 个 repair 是现有规则的初步修复候选，尚无连续状态轨迹确认。

本轮业务来源请求 **0**；沙箱首次数据库只读连接失败后，显式通过工具审批连接独立项目库，不绕过沙箱。保持脏分支 `reinit/legacy-akshare-baseline`，保留其他会话改动；未提交、推送、部署、定时或进入 C08。

## 6. 剩余人工与数据项

- **正式首批生成已完成，整体仍 PARTIAL**。二级 10 个无官方行业行情目录未产生快照；C06 的有效成员历史缺价与观察限制仍保留，不能声称全目录或历史时点完备。
- 连续阶段/Lifecycle、1/5 日排名变化、20 日 Top10 持续性尚无真实多日轨迹验证。目前窗口仅最后一日有完整 RS60；若验收连续 20 个完整窗口快照，需另行明确向前扩展 C06 输入及按日顺序生成的有界范围，不能拿不足窗口的早期日期冒充。
- 未做浏览器人工视觉冒烟；已完成 TypeScript/Vite 生产构建。
- 真实 AKShare 多行业长窗口基线及同日真实双源对照仍 NOT_RUN；fixture 不替代真实基线。本轮仅对已经齐备的 TuShare 输入作正式生成，不把这项缺口抹去。
- 正式故障注入/失败保旧、重复写入演练未执行；本轮只读复算一致与数据库唯一键证据不能替代这些演练。
- 全项目固定旧 builder 的静态门禁仍失败，类型/浏览器端到端门禁未配置。
- FastAPI TestClient 警告等待上游 httpx2 迁移，不影响本次契约测试。

## 7. 本地证据与复核

忽略目录内保存 `outputs/c07_formal_{preflight,bootstrap,preview,execute,verify}_20261125.json`、交付物清单及有限操作脚本 `outputs/c07_formal_acceptance_20261125.py`。可使用以下只读模式复核（需要正常的数据库访问权限）：

```bash
PYTHONPATH=src .venv/bin/python outputs/c07_formal_acceptance_20261125.py verify
```

该 helper 是本地验收证据，不是新增业务 CLI。不要重复执行首次 bootstrap/execute；非空表保护会停止，且没有安排持续采集。下一步为页面真实联调和有界多日状态轨迹验收，C08 尚未启动。

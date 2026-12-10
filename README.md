# ai_quant_sys_tushare

C02–C08 已完成 2026-12-01 目标日的阶段验收；少量 `pending`、保护跳过和行业 `partial` 按实际报告保留。完整证据见 [STATUS](docs/STATUS.md)。下面是手动运行已交付能力的便利脚本。

## 每日手动增量（C02–C08）

在仓库根目录运行，先确认目标日已经收盘且 TuShare 当日数据已发布，替换日期为实际交易日。`.env` 需要配置现有 TuShare 和正式库连接；不要把凭据写在命令里。脚本按顺序执行，复用现有限流；不要并行启动多份日更。首次使用新日志建议观察输出；本次日志改动仅做离线验证。

```bash
# 仅显示计划，不访问来源或数据库
.venv/bin/python scripts/daily_local.py --date 2026-12-01
# 实际请求来源并写正式库：行情 → 形态雷达 → MACD 扫描 → 行业日线 → MACD 标的池 → 中期快照 → 短期快照（默认不刷新成员）
.venv/bin/python -u scripts/daily_local.py --date 2026-12-01 --execute
```

也可以按顺序分别运行；每一步成功后再运行下一步：

```bash
.venv/bin/python -u scripts/daily_local.py --date 2026-12-01 --step market --execute
.venv/bin/python -u scripts/daily_local.py --date 2026-12-01 --step pattern --execute
.venv/bin/python -u scripts/daily_local.py --date 2026-12-01 --step macd --execute
.venv/bin/python -u scripts/daily_local.py --date 2026-12-01 --step members --execute
.venv/bin/python -u scripts/daily_local.py --date 2026-12-01 --step industry --execute
.venv/bin/python -u scripts/daily_local.py --date 2026-12-01 --step macd_pool --execute
.venv/bin/python -u scripts/daily_local.py --date 2026-12-01 --step medium --execute
.venv/bin/python -u scripts/daily_local.py --date 2026-12-01 --step short --execute
```

日更结束后检查终端中目标日沪深股票及 ETF 三轨覆盖：各至少 99%、无单轨或双轨行；北交所不纳入该比例。两扫描器的报告和 CSV 路径会打印，`partial` 可能是已知缺价或保护跳过，需看报告；同一目标日再次扫描会覆盖同名 CSV，需留存时先另存。行情和扫描报告位于 `outputs/`，中期和短期结果分别写入现有快照表并由页面/API 读取。短期依次处理一级、二级：输入不足或写入失败会停止；`partial` 表示部分行业或指标缺失，应查看终端说明。

行业步骤按库存缺口分批更新：单窗口最多 31 自然日，每行业最多处理最近 62 日，更早缺口列出、不自动补史；两个已知行业隔离。默认不刷新成员，需要时显式执行 `--step members` 或 `--refresh-members`。可归因的个体异常隔离，其余失败停止；已提交的前序步骤和批次不会回滚，需结合报告确认。短期两层独立提交，二级失败时一级保留；重跑 `--step short` 会执行两个层级。脚本不会自动定时。

## 离线验证

Python3.11.5至3.11.x，依赖锁已生成：

```bash
uv sync --frozen
.venv/bin/pytest -q
.venv/bin/ruff check src tests
.venv/bin/ruff format --check src tests
.venv/bin/python 'src/data_ingestion/8-原始行情与复权数据采集.py' --help
```

默认禁止测试访问外部网络/真实DB；真实测试未开启时为deselected/NOT_RUN，不计PASS。完整操作见[C01验证指南](specs/001-collect-market-bars/quickstart.md)。

## MySQL正式库、测试库与临时对照库

| 数据库 | 用途 | 生命周期 |
| --- | --- | --- |
| `ai_quant_sys_tushare` | TuShare正式业务库，供后续所有切片复用 | 长期使用；已有库和数据保留 |
| `ai_quant_sys_tushare_test` | 自动化集成测试，验证结构/精度/事务 | 只放测试数据，与正式库隔离 |
| `ai_quant_sys_tushare_akshare_baseline` | AKShare迁移基线对照 | 迁移期间临时保留，不是日常运行依赖 |

正式库和测试库不按切片编号或执行日期命名，不为后续切片再建一套库。正式库若已存在就复用，不能清空或删除已有行情/qs表。

2026-11-17已实测连接与授权身份`quant_app@localhost`，并完成三个目标库的权限复核。正式库与临时对照库有SELECT/INSERT/UPDATE/DELETE/CREATE，测试库另有DROP；本地`.env`记录实际账号及凭据，默认目标已设正式库。源数据/运行摘要不会输出凭据。

以下是管理员环境准备语句，本机已由用户执行并核验通过，保留供重建环境使用。正式库已有数据应保留；授权不涉及旧项目数据库。

```sql
CREATE DATABASE IF NOT EXISTS ai_quant_sys_tushare CHARACTER SET utf8mb4;
CREATE DATABASE IF NOT EXISTS ai_quant_sys_tushare_test CHARACTER SET utf8mb4;
CREATE DATABASE IF NOT EXISTS ai_quant_sys_tushare_akshare_baseline CHARACTER SET utf8mb4;

-- 三个库的查询、插入、更新、删除权限。
GRANT SELECT, INSERT, UPDATE, DELETE
  ON ai_quant_sys_tushare.* TO 'quant_app'@'localhost';
GRANT SELECT, INSERT, UPDATE, DELETE
  ON ai_quant_sys_tushare_test.* TO 'quant_app'@'localhost';
GRANT SELECT, INSERT, UPDATE, DELETE
  ON ai_quant_sys_tushare_akshare_baseline.* TO 'quant_app'@'localhost';

-- 以下是建表/结构验收另需的权限；与上面的数据操作权限分开授予。
GRANT SELECT, INSERT, UPDATE, CREATE
  ON ai_quant_sys_tushare.* TO 'quant_app'@'localhost';
GRANT SELECT, INSERT, UPDATE, CREATE
  ON ai_quant_sys_tushare_akshare_baseline.* TO 'quant_app'@'localhost';
GRANT SELECT, INSERT, UPDATE, CREATE, DROP
  ON ai_quant_sys_tushare_test.* TO 'quant_app'@'localhost';
```

当前MySQL结构/事务测试要求测试库为空；只在该显式空测试库创建并清理自己创建的三表，不删除未知存量。正式库和临时对照库都不允许测试清理；同名行情表已存在时先核对，不能自动ALTER/DROP/TRUNCATE。三表完整结构见[SQL](sql/001_market_daily_tables.mysql.sql)和[字段字典](docs/DATA_DICTIONARY.md)。

通过环境变量或被忽略的项目本地`.env`设置DATABASE_URL，支持mysql://和mysql+pymysql://。日常TuShare指向正式库，自动化MySQL测试指向测试库，AKShare基线指向临时对照库；连接前校验完整库名，不接受任意前缀匹配，不再拼接切片编号或provider作为库名。不复制旧.env；不把连接串写在命令行或提交。

## 有限真实A基线

以下两日命令记录 C01 初始验证过程。现在临时对照库和正式库均已有五年样本；不要用短窗口覆盖已有长历史：TuShare 保护会拒绝不完整重投影，旧 AKShare 入口可能将不同窗口的复权结果混在一起。要继续刷新五年样本，请使用下面的 C02 入口。

先将安全DATABASE_URL指向`ai_quant_sys_tushare_akshare_baseline`，按SQL核对/准备三表；明确打开网络与写库开关：

```bash
C01_RUN_MYSQL=1 C01_RUN_AKSHARE=1 .venv/bin/python 'src/data_ingestion/8-原始行情与复权数据采集.py' --provider akshare --stock-code 600519.SH --start-date 2026-09-17 --end-date 2026-09-18 --workers 1
C01_RUN_MYSQL=1 C01_RUN_AKSHARE=1 .venv/bin/python 'src/data_ingestion/8-原始行情与复权数据采集.py' --provider akshare --stock-code 510300.SH --start-date 2026-09-17 --end-date 2026-09-18 --workers 1
```

`--dry-run`仍真实取数但不写库。必须显式代码/日期，≤10只、含首尾≤365自然日、workers1–2。成功才退出0，失败1、参数错误或pending2；空响应不是停牌。生产执行入口使用安全包装；保留旧main仅作原回归，不是支持的日常入口。

## 有限真实TuShare采集

安全本地配置中设置`TUSHARE_TOKEN`和HTTPS的`TUSHARE_API_URL`；实际值只放环境变量或忽略的`.env`。DATABASE_URL默认指向正式库`ai_quant_sys_tushare`。已验收的两日样本命令：

```bash
C01_RUN_MYSQL=1 C01_RUN_TUSHARE=1 .venv/bin/python 'src/data_ingestion/8-原始行情与复权数据采集.py' --provider tushare --stock-code 600519.SH --start-date 2026-09-17 --end-date 2026-09-18 --workers 1
C01_RUN_MYSQL=1 C01_RUN_TUSHARE=1 .venv/bin/python 'src/data_ingestion/8-原始行情与复权数据采集.py' --provider tushare --etf-code 510300.SH --start-date 2026-09-17 --end-date 2026-09-18 --workers 1
```

股票由stk_factor_pro直接取得三轨；ETF在当前没有已验证成品三轨接口的边界内用fund_daily/fund_adj适配。量手、额元，Decimal精度按旧表契约；逐证券摘要记录实际接口、来源基准及抓取时间。股票静态源基准未知为NULL，不是指定日点时历史；ETF基准为目标日。三表是最新可用快照，不提供任意历史版本恢复。

同证券三轨事务写入；失败保留该证券已有数据，其他证券可成功，整轮报告partial/failed。股票新快照须完整覆盖现存窗口，ETF换锚点须完整重投影，历史请求不得覆盖更新目标；否则明确requires_full_reprojection。重复输入不增业务主键，written_rows是驱动影响行数。

A/B两库均已完成600519.SH及510300.SH各两日回读，每表4条、每库12条。来源之间量额精度/后复权口径有差异，报告分列，不能混为同一序列。自动名单、日更和补采的最新实证见 [C02 验收记录](docs/reports/C02-market-update-acceptance.md)。


四初始文档及任务书说明范围；备份`.restart-backups/`只保留为本地历史，凭据/行情输出不提交，不自动push/部署或全量历史下载。

## C02 自动名单、增量与补采

C02 可在安全配置下查询名单、交易日历和已有三表，生成逐证券计划；默认预览，不写数据库。以下是旧有限样本示例，当前全名单日更命令见下文：

```bash
PYTHONPATH=src .venv/bin/python -m data_ingestion.market_update --provider tushare --target-date 2026-09-18 --start-date 2026-09-17 --stock-code 600519.SH --etf-code 510300.SH
```

不指定证券时预览当前股票/ETF名单；默认窗口为最近5个自然年，报告写入 `outputs/`。当前名单回看历史日期不代表历史时点完整名单。预览中 `pending` 表示缺口或需要刷新，不能当作采集成功。

显式加 `--execute` 才会写入；指定证券时限最多10只，TuShare 写正式库、AKShare 写临时对照库。TuShare 自动名单支持每日增量；已具备必要历史的证券可增量更新，缺失或异常证券逐只保旧并报告。2026-11-23 的完整自动执行对目标日 2026-11-19 观察 7,324 只，三轨各有 7,291 只，7 只确认停牌、26 只待处理、0 只失败，报告仍为 `partial`；详见 [C02 验收记录](docs/reports/C02-market-update-acceptance.md)。TuShare 长窗口在单次结果安全上限内完整刷新：股票及 ETF 最多 3650 个自然日，ETF 复权因子单次达到 2000 行时会拒绝拆页；超限或响应异常则保旧并标记待处理。股票静态复权源基准未知，不能当点时回测数据。

已核实来源价格修订时，可对明确列出的最多 10 只证券同时使用 `--execute --force-full-refresh`，从已有最早日期完整重刷三轨并记录审计；该选项拒绝自动名单和预览范围，不应作为普通日更开关。

TuShare 执行使用 `outputs/market_update_*.json` 记录每只证券的请求范围、权益刷新原因及历史对账状态；请保留报告。信号正常的已入库证券可按新增交易日获取，发现权益事件或因子变化时完整刷新该证券已有窗口。计划按约 20 个交易日分批核对历史，报告丢失或损坏会重新排队；这一周期的全市场耗时和接口额度尚未验证，两次对账之间可能暂时发现不了供应商的历史修订。通过 Python 直接调用且不提供报告目录时继续使用完整窗口保护，不启用报告驱动的增量路径。

### C02 日更监控

日更日志可用现有监控工具查看，日期应与实际运行的目标日一致：

```bash
PYTHONPATH=src .venv/bin/python scripts/monitor_c02_daily.py --target-date 2026-12-01 --watch
```

进度数量不能代替日更报告和三轨覆盖核对。请求间隔保护覆盖本工作区中通过 `TushareTransport` 发出的请求，其他工作区或设备不共享此锁；发生限流时按现有机制退避。

## C03 形态雷达

雷达从项目库的 `trade_stock_daily_qfq` 读取行情，并复用 C02 自动名单更新生成的 `data/market_universe/` 同交易日快照；它不在扫描时请求 TuShare。名称缺失时显示代码，脚本会提示其中股票的 ST 状态未核实。名单保存后会清理超过 30 天的旧快照并保护最新文件；读取和清理通过工作区锁协调。名单基础检查通过且逐证券无阻断问题时可返回 `complete`；无近期比较基线、名单异常或行情缺失等情况返回 `partial`，脚本以非零退出。基础检查不证明历史时点名单完整；历史 CSV 不表示本次有新结果。

雷达会展示名单观察时间与完整性标记，拒绝使用扫描窗口中校验状态不是 `valid` 的行情行。对 2026-11-19 确认的 20 个待上市代码，有效期截至该日；数据源提供上市日期时以实际日期为准。该有限例外不是持续名单完整性证明。每日名单分别检查沪深北股票和沪深 ETF 与最近 30 天内有效观察的数量及代码留存；首次缺少基线、任一组为空、数量变化超过 20% 或基线代码留存低于 80% 时不判通过。每日运行报告写入 `outputs/pattern_radar_*.json`，包含检查明细与逐证券跳过、失败原因。旧 `run_radar` 函数保留作旧逻辑对照，不具备现行雷达质量门禁。

项目 `.venv` 已按锁文件安装 TA-Lib；可从项目根目录运行：

```bash
PYTHONPATH=src .venv/bin/python 'src/pattern_detection/9-形态选股雷达.py'
```

运行依赖本地安全数据库配置、已有 qfq 数据和同目标日的名单快照。脚本默认扫描 qfq 表的最新日期；2026-11-19 全名单实跑的功能验收与数据缺口见 [C03 验收记录](docs/reports/C03-pattern-radar-acceptance.md)。此入口已在 macOS 验证，Windows 兼容性尚未验证。

C03 在交互式终端的 stderr 使用单个 `tqdm` 进度条；重定向或后台运行时改为低频 `radar_progress` 文本快照（启动、每 100 只或 60 秒、结束）。stdout 不再逐代码展开跳过和失败清单，只输出按原因聚合的计数；完整逐证券原因仍保存在 `outputs/pattern_radar_*.json`。进度达到 100% 只表示所选证券均已产生 scanned、skipped 或 failed 终态，不会把 `partial`、名单完整性或行情覆盖误报为业务通过。该显示变化只对修改后新启动的 C03 进程生效。

## C04 MACD 全市场扫描

正式入口为 `src/pattern_detection/10-MACD全市场扫描选股.py` 中的 `scan_macd_market(MacdScannerRequest(...))`；直接执行脚本时以 qfq 表最新日期和该日观察名单扫描，`partial` / `failed` 会以非零退出。股票按交易日批量读取 TuShare `stk_factor_pro` 前复权 DIF、DEA、柱值并逐证券核对同日 qfq 收盘价；ETF 使用已入库 qfq 收盘价按旧 TA-Lib MACD(12,26,9) 计算。两类均沿用旧 SMA20 量比、金叉和 CSV 字段，质量无效或指标缺失会记录原因，不把缺数算作未命中。

本轮 JSON 报告写入 `outputs/macd_scanner_<目标日>_<随机标识>.json`，包含数量守恒、逐证券跳过/失败原因与实际行情/指标来源；有命中的类别才生成对应 14 列 UTF-8 BOM CSV。输出名单是观察范围；即便状态为 `complete`，显式有限范围也不代表全市场完整。旧 `run_macd_pool_scanner` 仍保留用于旧算法对照，但不具备正式入口的质量门禁。验证命令和实际限制见 [C04 验证说明](specs/004-run-macd-scanner/quickstart.md)及[验收记录](docs/reports/C04-macd-scanner-acceptance.md)。

交互式终端的 C04 入口在 stderr 使用单个 `tqdm` 进度条；重定向或后台运行时输出低频 `macd_progress` 快照（启动、每 100 只或 60 秒、结束）。stdout 仍只保留最终业务摘要，逐证券原因继续写入 JSON。进度达到 100% 只表示每只证券已有终态，不代表名单、行情或指标覆盖完整；该显示只对修改后新启动的进程生效。

## C05/C06 申万行业操作

C05 操作者入口要求显式目标日和至少一个行业代码；每个行业代码重复传入一次，只同步指定有限范围，不提供隐式全目录运行：

```bash
PYTHONPATH=src .venv/bin/python scripts/sync_c05_industry_members.py --as-of-date 2026-11-19 --industry-code 801016.SI --industry-code 801017.SI
```

进度只写 stderr，业务结果以 stdout JSON 和进程退出码为准。C05 进度表示行业源数据已收集并校验；它达到 100% 不代表数据库事务提交成功、成员历史完整或 C07 已就绪。执行 C06-M01 窗口回填时，现有 `scripts/backfill_c06_sector_windows.py --execute` 也将进度写入 stderr，原 JSON 摘要仍留在 stdout；窗口缺口与 readiness 仍以原 JSON 结果为准。

## 手动每日行情同步与两套扫描

截至 **2026-11-24 20:34 CST** 的正式库只读查询，raw/qfq/bfq 三表的最新日期均为 **2026-11-19**，当日各有 7,291 只；2026-11-20 及之后尚无入库行。以下命令在项目根目录运行，使用被忽略的本地 `.env` 或环境变量中的正式库 `DATABASE_URL`、`TUSHARE_TOKEN` 和 HTTPS `TUSHARE_API_URL`，不要将凭据写进命令。当前没有正在运行的本项目采集/扫描进程（同一时间点的本机进程检查）；开始前仍应自行确认没有其他终端正在运行同一任务。

以下是保留的历史单模块命令。日常优先使用 C15 统一入口；旧例子中的日期仅供查阅，不应直接重跑。

C02 在交互式终端的 stderr 使用单行 `tqdm` 进度条；重定向或后台运行时改为低频 `daily_progress` 文本快照（启动、每 100 只或 60 秒、结束），不会再逐证券打印开始/结束两行。stdout 仍只保留最终 JSON，逐证券结果和业务是否通过仍以 `outputs/market_update_*.json` 报告为准；进度达到 100% 只表示循环结束，不代表全市场验收通过。此改动只对修改后新启动的进程生效，不会热更新已经运行的同步任务。

```bash
PYTHONPATH=src .venv/bin/python -m data_ingestion.market_update --provider tushare --target-date 2026-11-20 --execute
PYTHONPATH=src .venv/bin/python -m data_ingestion.market_update --provider tushare --target-date 2026-11-23 --execute
PYTHONPATH=src .venv/bin/python -m data_ingestion.market_update --provider tushare --target-date 2026-11-24 --execute

PYTHONPATH=src .venv/bin/python 'src/pattern_detection/9-形态选股雷达.py'
PYTHONPATH=src .venv/bin/python 'src/pattern_detection/10-MACD全市场扫描选股.py'
```

两套扫描器的脚本入口都取 **qfq 表当前最大交易日**；因此最后一条日更运行后，应先查看其 `outputs/market_update_<目标日>_*.json`，确认目标日确实已有行情与同日 `data/market_universe/` 名单，再执行扫描，避免误扫旧日期。C03 报告位于 `outputs/pattern_radar_<目标日>_*.json`，C04 报告位于 `outputs/macd_scanner_<目标日>_*.json`；逐证券 `pending`、跳过和失败要从报告核对。C02 有任何未就绪证券时可能以退出码 **2** 结束，C03/C04 结果为 `partial` 时以退出码 **1** 结束；这不抹去已成功入库或生成的候选，但也不能当作全市场无缺口。请逐条运行并检查报告，不用 `&&` 串联来判断整个流程成功；若出现全局失败或大量逐只 `failed`，先排查再推进下一交易日。C02 的历史对账和限流退避可能使单日执行较久，不要并发启动另一轮。C04 扫描会向 TuShare 请求股票成品指标，受共享限频约束；未配置定时任务。

## C10 MACD 标的池

Web 的“MACD 标的池”展示 ETF、申万一级和二级的散点、排名与已有运行的真实轨迹，点击标的可打开本地行情抽屉。`--step macd_pool` 仅使用本地行情和同日 TuShare 名单快照，不联网补行情；运行会写 C10 结果表及运行日志。名单中名称不可确认或行情/复权基准不合格的 ETF 会跳过，行业历史的 partial 覆盖在页面提示。前复权为当前库保存的基准，不证明历史时点可得。旧版对照使用固定纯函数和同输入离线样例。

## C11 只读板块机会

`GET /api/v1/sector-rotation/research/opportunities?as_of_date=2026-12-03&level=2` 在只读事务内组合本地 C07 中期与 C08 短期成功快照，返回机会状态、来源与可用性。该结果按请求计算、不落库、不提供持久化 ID；显式 `snapshot_mode` 返回 422，现有研究驾驶舱客户端适配留给 C14。输入缺失或 partial 会明确报告，不联网补数。

## C12 只读 ETF 研究候选

`GET /api/v1/sector-rotation/research/etf-candidates?as_of_date=2026-12-04&level=2` 只读同一一致视图中的 C11 机会、已有行业映射、C02 ETF qfq 和 C10 成功 MACD；不创建或更新映射。结果内存计算，不生成持久 ID；显式旧 `snapshot_mode` 返回 422。2026-12-04 的二级收益统计关联映射已入库，表示走势关联而非真实持仓或官方归属；一级和缺有效映射日期仍不可用。

C13 趋势个股只读接口：`GET /api/v1/sector-rotation/research/stock-candidates?as_of_date=2026-12-03&level=2`。基于 C11 趋势行业和本地成员/行情临时计算，不生成持久 ID；显式 `snapshot_mode` 返回 422。持续性使用每日行业内 `rr_5` 有符号分位数加 0.5 后比较 0.70，这是用户确认的新口径。为隔离 pending，读取同日 `outputs/market_update_YYYY-MM-DD_*.json`，仅使用 updated/unchanged 的 A 股；报告缺失或无效时返回不可用。上市/停牌未知及晚到观察保留 partial，历史截面不保证严格 PIT。详细证据见 `docs/reports/C13-stock-candidates-acceptance.md`。

研究驾驶舱入口提供板块机会、ETF 候选和趋势个股三个只读区块，可选日期、层级和精确行业，使用已有行情抽屉。历史日期基于当前本地数据即时计算，并非冻结研究记录；记录、自选和决策不可用。ETF 映射缺失或股票质量报告不足时显示不可用或 partial，详见 `docs/reports/C14-research-cockpit-acceptance.md`。

## C15 每日入口

每日入口中的 C03 显示真实扫描进度和按类型、等级的候选摘要，完整 CSV 和报告仍会生成；单独运行 C03 保留逐只详情。行业进度按原计划批次统计并保留 partial、隔离与失败说明；相同覆盖结果只压缩重复显示，不减少检查。C04 只显示步骤摘要，不伪造实时进度；短期一级、二级分别提示开始和结束。非交互输出使用普通日志行。

`.venv/bin/python scripts/daily_local.py --date YYYY-MM-DD` 只显示计划；`--inventory-preview` 只读本机库存，不请求来源。核实交易日、来源数据和范围后，追加 `--execute` 才执行并写库；`--step` 可选单步，默认 all 不刷新 members，需显式 `--refresh-members` 或 `--step members`。健康行业相同窗口最多 5 个合批，单窗最多 31 自然日，每行业本次最多最近 62 日，更早缺口不自动补；801890.SI 与 801078.SI 是同一对已知隔离行业。各步骤独立提交，partial 和故障需结合报告核对。

2026-12-04 首次正式流程中途因来源上市状态冲突停止，经用户确认修复后分步恢复，未证明一次 uninterrupted 全链。真实回读及页面抽验限制见 `docs/reports/C15-daily-workflow-acceptance.md`。

## C12-M01 ETF 行业统计映射

运行 `.venv/bin/python scripts/build_sector_etf_map.py --date YYYY-MM-DD` 可只读预演；正式库建表或追加 `--execute --plan-digest <预演摘要>` 写入前须核对日期与范围并取得明确授权。输出的 `source_provider` 与 `price_source` 标识本地组合数据集，报告分别列出 ETF 和行业物理来源及复权锚点；不接入每日入口或自动定时。按行业独立事务提交，运行失败时应先核对实际已提交范围。2026-12-04 二级映射与接口回读见 `docs/reports/C12-M01-sector-etf-map-acceptance.md`。

研究驾驶舱 C14-M01：ETF 参考资料使用本地维护清单，单一行业且身份无冲突的条目标为待核验；冲突及未归类资料单独列出。基金身份与行业关联需分别核验，资料不是历史冻结映射。当前验收范围与限制见 [C14-M01 记录](docs/reports/C14-M01-research-cockpit-redesign-acceptance.md)。

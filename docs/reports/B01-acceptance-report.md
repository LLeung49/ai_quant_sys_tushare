# B01 交付验收报告

日期：2026-11-07。**结论：PASS（有限范围开发切片的六项证据 DoD，工作区交付，待 Review/提交）。**

这不是全市场数据、真实点时覆盖、数据许可或第一阶段整体验收。原料卡明确允许证据不足时返回 partial；这类业务运行状态与代码切片 DoD 是两个判定。下文旧 PARTIAL 记录保留为历史，本节为当前结论。

分支 `feat/b01-scanner-market-data`；HEAD `5c9f5b4` 仅提交了宪章，项目源码和测试仍未跟踪。未新增 Git 提交。本报告按更新后的 `numi-slice-dev` 第七阶段交付，不冒充 `numi-acceptance-gate` 提交后模式 B，也不能以空 diff 证明此前测试未修改。用户此前已批准 Spec Kit 任务、迁移、停牌字段并授权持续完成；本轮“没问题，继续吧”承接清单校准与收尾，不重启任务软停。

## 1. 外层适用门禁

以下为本轮实际命令，均退出 0；默认离线命令不加载 `.env`：

```text
uv sync --frozen --extra api
  同步成功（移除可选 pymysql）；未修改锁文件
.venv/bin/ruff check src tests
  All checks passed!
.venv/bin/ruff format --check src tests
  46 files already formatted
.venv/bin/pytest -q
  139 passed, 2 skipped in 0.95s
.venv/bin/quant-sys config-check
  退出 0；未加载 .env，token/数据库 missing，其余配置 valid
.venv/bin/quant-sys data-demo
  synthetic-offline / published，raw、qfq、hfq 各 2 行
npm run build --prefix web
  tsc --noEmit && vite build，26 modules transformed，built in 346ms
```

Python 静态类型、自动分层、完整业务端到端自动门禁：**NOT_CONFIGURED**；按新版 skill 如实列缺口，不阻断本切片。前端只是既有工程占位构建，不能作为业务页面验收。

## 2. Inner Harness 与逐场景核验

```text
.venv/bin/pytest -q tests/test_scanner_market_data.py tests/test_scanner_market_source.py tests/test_market_prepare_cli.py
  55 passed in 0.50s，退出 0
```

| 原料卡第 8 节 | 本轮证据与覆盖边界 |
| --- | --- |
| 两证券部分成功、5/20 qfq、100000/400000 元 | `test_fixture_partial_publication_and_adjustment`；fixture 与临时 SQLite |
| 缺口专用补采、空清单/不可得、失败保留 | 数据编排与跨连接持久缺口测试；MySQL 同步验证 |
| 空响应、因子、OHLC、重复、截断、全局故障 | 源、入口、故障注入测试；空响应不推断停牌 |
| 因子/基准变化与失败保护 | 历史重投影、较早目标日独立发布、缺因子不替换旧版本 |
| 上市前/全天停牌/状态未知 | 新增 `test_listing_suspension_and_unknown_share_one_prepare_and_retry_flow`：同次准备使用独立供给的上市区间证据；另两只分别有全天停牌证据与无证据，保留待补和覆盖未核验；重启连接只补缺口，已准备 release 不变 |
| 证据不足、空名单、非交易日、无凭据 | 编排和 CLI 离线样本；真实准入单列，不从 Mock 推断 |

另增加 `test_raw_revision_is_saved_even_when_qfq_prices_are_unchanged`：原始价及因子同步修订后 qfq 数值相同，但版本和三轨更新、旧发布仍可读、重跑幂等。测试最初把整条 qfq 对象当成相等而失败，定位为测试将版本元数据也比较；调整为分别断言价格相等、版本不同后通过。既有实现已正确处理，无业务代码修复，没有放宽任何既有断言。

## 3. 交付物物理核对与范围

原料卡第 11 节与 Spec Kit tasks 已逐路径校准；同一张表作为 tasks 的文件约束，覆盖 T001–T016。**27/27 文件存在且非空**。表为生成本报告前的物理快照，报告、状态和交接等元文档会在收尾继续增长：

| 文件 | 行数 | 字节 |
| --- | ---: | ---: |
| `src/quant_sys/scanner_market_data.py` | 226 | 8353 |
| `src/quant_sys/scanner_market_source.py` | 471 | 21648 |
| `src/quant_sys/market_prepare_cli.py` | 269 | 13299 |
| `src/quant_sys/cli.py` | 78 | 3146 |
| `src/quant_sys/transport.py` | 198 | 7920 |
| `src/quant_sys/scanner_cli.py` | 158 | 6904 |
| `sql/002_scanner_gaps.mysql.sql` | 7 | 292 |
| `sql/003_scanner_universe.mysql.sql` | 7 | 261 |
| `tests/test_scanner_market_data.py` | 208 | 6529 |
| `tests/test_scanner_market_source.py` | 698 | 29686 |
| `tests/test_market_prepare_cli.py` | 486 | 16244 |
| `tests/test_mysql_scanner_source_integration.py` | 152 | 6653 |
| `tests/fixtures/scanner_market_data.json` | 13 | 591 |
| `README.md` | 71 | 5518 |
| `specs/001-prepare-scanner-market-data/spec.md` | 88 | 5486 |
| `specs/001-prepare-scanner-market-data/plan.md` | 33 | 1986 |
| `specs/001-prepare-scanner-market-data/research.md` | 7 | 665 |
| `specs/001-prepare-scanner-market-data/data-model.md` | 6 | 664 |
| `specs/001-prepare-scanner-market-data/contracts/prepare-market.md` | 7 | 721 |
| `specs/001-prepare-scanner-market-data/quickstart.md` | 11 | 422 |
| `specs/001-prepare-scanner-market-data/checklists/requirements.md` | 18 | 704 |
| `specs/001-prepare-scanner-market-data/tasks.md` | 68 | 5383 |
| `docs/raw-materials/b01-prepare-scanner-market-data.md` | 239 | 21152 |
| `docs/raw-materials/README.md` | 87 | 8714 |
| `docs/reports/B01-acceptance-report.md` | 78 | 12759 |
| `docs/STATUS.md` | 651 | 106385 |
| `docs/session-handoff.md` | 91 | 12299 |

报告由原 `B01-scanner-market-data-acceptance.md` 改名，保留完整历史，不并存重复报告。扫描器兼容文件仅承接已准备行情读取，不以此声明 B02/B03 完成。

## 4. 既有回归与独立 MySQL

全量离线 **139 passed、2 skipped**；跳过项为两项需显式启用的 MySQL 集成，未计作通过。已有底座契约子集：

```text
.venv/bin/pytest -q tests/test_m0.py tests/test_storage.py tests/test_projection.py tests/test_data_pipeline.py tests/test_mysql_store.py tests/test_transport_limits.py tests/test_fund.py tests/test_stock_publish.py tests/test_stock_slice.py
  76 passed in 0.11s，退出 0
uv sync --frozen --extra api --extra data --extra mysql
  同步成功，仅恢复锁定的可选 pymysql，退出 0
QUANT_SYS_RUN_MYSQL_INTEGRATION=1 uv run --env-file .env --no-sync pytest tests/test_mysql_integration.py tests/test_mysql_scanner_source_integration.py -q --tb=no
  2 passed in 0.09s，退出 0
```

独立 MySQL 测试仅写唯一测试 scope 并清理，使用模拟行情，没有调用真实 TuShare。本轮不新增任何真实端点覆盖结论。

## 5. 不变量与 Review

- 目标日/复权：显式日期传递，Decimal 投影；较早目标日不覆盖最新版本；上市区间未知不虚构完整。`scanner_market_source.py::fetch_and_save/load_window` 及专属回归。
- 三轨/失败保护/幂等：逐证券暂存，发布与缺口同事务；全局错误不切换暂存数据；重复请求不重复发布；SQLite 与独立 MySQL 均有证据。
- 缺口/状态：名单与成功行情分离，缺口持久化；停牌必须独立证据，未知保留待补；旧数据不能伪装目标日数据。
- 凭据/外部 I/O：默认离线、真实 MySQL 明确 opt-in，`.env` 被 `git check-ignore .env` 确认忽略；未回显配置值，未访问旧库/全量历史/远程部署。
- 保护基线：本轮写入前对 53 个源码、测试、SQL 和依赖/CI 文件做 SHA-256 快照；收尾对比只变更 `tests/test_scanner_market_source.py`，仅新增两项测试。生产源码、保护测试、迁移、锁文件和 CI 本轮未改。快照不补造此前未提交历史的审计证据。
- 复杂度：没有新增公共类型或抽象；既有 MarketHistorySource 为应用装配依赖，原料卡已同步实际二参签名，不要求操作者输入。

## 6. 剩余外部项与下一步

- 真实全市场证券名单、历史上市/退市/停牌点时事实、覆盖完整性和实际吞吐未验收。日常入口未接权威 expected_days，故保守返回 partial，不能拿当前名单冒充历史名单。
- ETF 单位/因子/历史与第三方服务留存展示许可、全部端点权限仍需有限实证；既有少量样本不代表全量准入。本轮不要求新凭据或全量下载。
- 历史名称当前只提供观察时点证据，不提供未经验证的历史名称；下游应继续展示缺失原因。
- Git 工作区无项目代码提交基线，待用户代码 Review/提交；本轮不自动提交所有未跟踪文件，不 push。若需独立提交后模式 B，先建立真实提交基线。
- 下一个候选是 **B02 形态雷达**：按该卡独立核对现有实现、固定旧版算法/CSV/参数及 B01 窗口契约；B03 随后，均不得继承本报告 PASS。

---

# 历史验收与评估（保留原始时间和当时结论）

# B01 行情准备验收记录

状态：**PARTIAL**（2026-11-05）。本报告记录已验证范围，不表示全市场或全部需求完成。

- 离线：`tests/test_scanner_market_data.py`、`tests/test_scanner_market_source.py`、`tests/test_scanner_end_to_end.py` 覆盖有限范围、缺口、去重、旧历史同锚点重算、缺因子保护、全局失败不切换已暂存证券及模拟提供方到 TA-Lib 扫描。
- MySQL：`QUANT_SYS_RUN_MYSQL_INTEGRATION=1 uv run --env-file .env --no-sync pytest tests/test_mysql_integration.py tests/test_mysql_scanner_source_integration.py -q --tb=no` 实际 `2 passed`。测试使用唯一临时 scope 并清理，覆盖多证券原子发布与第二证券全局失败不切换已有版本。
- 真实端点：只读请求 `600000.SH` 的 `2025-10-29..2025-10-30`，`daily`、`adj_factor`、`trade_cal` 各返回 2 行且字段吻合；`stock_basic` 返回 1 行且字段吻合。另用同一证券 `2025-07-01..2025-10-30` 和内存 SQLite，准备结果 `partial`、已准备 1、覆盖未核验，两个 TA-Lib 扫描器各扫描 1 只。未把行情原始响应写入检查点或项目数据库。
- 本机总回归见 [STATUS](../STATUS.md)。

未完成：日常全市场名单/状态、批量高效抓取与超过 10 只的日常 CLI、停牌证据、ETF 真实历史/单位、第三方数据许可、历史名称点时事实和大范围回补；仅从本地已准备过的证券形成日常名单。复权因素历史修订的全面检测及全市场性能均未验收；真实接入失败不能被离线测试替代。

## 2026-11-06 增量验证

结论仍为 **PARTIAL**。新增原料卡合成 fixture；在临时 SQLite 上确认两证券部分结果、前复权收盘 5/20 和成交额 100000/400000 元。先构造供应商刷新漏掉旧日期的回归：修复前测试失败（未抛错且可能替换旧历史）；修复后拒绝该更新并保留原 release。相关离线测试 9 passed；全量离线 `94 passed, 2 skipped`；`uv sync --frozen --extra api`、Ruff check、Ruff format 均通过。真实端点和 MySQL 本轮未运行。

另发现补采范围的重要缺口：当前默认证券范围由已成功发布的证券 scope 构成，首次失败或目标日缺失且尚无 scope 的证券不会被持久化到这一范围。因此从现有 scope 推导的空缺口清单无法证明此前请求没有未完成证券，不能认定 B01 的可靠补采清单已实现。需要在不破坏既有发布/保护契约的前提下设计并测试持久化缺口及其提交、恢复语义；现有 `nothing_to_retry` 的测试仅覆盖本地已保存证券，不证明这一需求通过。日常全市场名单、ETF、覆盖证据及门禁未配置项仍同上，不能判定切片完成。

## 2026-11-06 补采清单修复进行中

新增独立持久缺口表；SQLite 跨进程读取、无清单拒绝伪报、全局失败保持缺口和写入故障回滚发布均有离线测试。独立 MySQL 的项目账号执行新表迁移返回 1142（无 CREATE 权限），待用户以有权限账号对独立数据库应用 `sql/002_scanner_gaps.mysql.sql` 后重新执行 opt-in 集成。结论仍为 PARTIAL。

## 2026-11-06 MySQL 集成与入口补充

用户已将迁移应用至独立开发库；隔离 MySQL 集成两次 `2 passed`，包括补采记录及重建数据源。日常本地名单已移除 10 只入口限制，11 只仅通过离线编排测试；显式历史范围仍有 10 只/365 天上限。交易日历缺目标日不再当成已确认休市。最新离线 99 passed、2 skipped，Ruff 检查通过。名单完整性、日常效率及 ETF 等外部事实仍未验收，状态仍 PARTIAL。

## 2026-11-06 独立证券名单增量

名单与已准备行情分离，按观察日限制历史使用；股票和 ETF 分别按独立参考接口建名单，已增加失败保留、持久化和类别过滤离线测试。独立 MySQL 名单和缺口隔离测试 2 passed；股票及 ETF 各只读核验 1 只参考资料。最新全量离线 103 passed、2 skipped；Ruff 通过。未验证全市场名单完整性和大名单更新性能；状态仍为 PARTIAL。

## 2026-11-06 分段连接与回归

连接分段且设整体上限；350 只、1051 次模拟请求的临时 SQLite 处理通过。空覆盖证据不再冒称完整，重复、非法 OHLC、缺因子和结构错误不发布。离线全量 111 passed、2 skipped；G4/G5 子集分别 48/32 passed，MySQL opt-in 2 passed。未验证真实大规模性能和许可；上市/停牌点时证据和 G2/G3 门禁仍未就绪，结论仍 PARTIAL。

## 2026-11-06 六项证据核对（PARTIAL）

1. G1 PASS；G2 Python 类型检查 NOT_CONFIGURED；G3 自动分层 NOT_CONFIGURED；G4/G5 的既有子集分别 48/32 passed（范围 PARTIAL）；G6 120 passed、2 skipped；G7 合成 data-demo PASS、真实全业务 E2E NOT_CONFIGURED。不能声称 G1–G7 全绿。
2. B01 专属行情、源和入口离线三组 36 passed；覆盖两证券 fixture、持久补采、失败回滚、复权修订、截断和停牌证据；更大规模/实际状态证据未完全覆盖。
3. 原料卡第 11 节列出的服务、测试、fixture、验收报告、状态及交接文件均物理存在。实际变更包括清单外的 CLI、数据源、transport、MySQL 迁移与测试，详见 Spec Kit tasks，不声称严格白名单完全一致。
4. 全量离线回归 120 passed、2 skipped；独立 MySQL opt-in 2 passed。
5. 通过离线及独立库测试检查日期、投影、缺口、事务回退、无凭据输出与旧资源隔离；真实数据完整性、全部历史修订及并发范围未全部证明。
6. 单股票、单 ETF 参考字段只读样本可用；单股票停牌探测空记录空字段，尚未证明停牌能力。真实名单完整性/大范围性能、ETF 单位/历史/许可和全市场状态均未验收；不含全量历史下载。

## 2026-11-06 按重生成实施指引重新评估（非正式提交后验收）

结论仍为 **PARTIAL**。新指引第 4.3/5 节要求适用且已配置门禁通过，并明确未配置项；同时明确若 `numi-slice-dev` 要求更严格 G1–G7 全绿，必须记录该流程门槛未满足。现有 G2 Python 静态类型检查与 G3 自动分层未配置，完整业务 E2E 未配置，不能称严格技能 DoD 通过；本项目指引并未要求必须由 B01 新建这些门禁。

本轮实际：`uv sync --frozen --extra api` 退出 0；B01 三组专属测试 36 passed；全量离线 120 passed、2 skipped；Ruff check 通过、format 46 files already formatted；`config-check` 退出 0（未加载 .env）、`data-demo` 合成三轨各 2 行 published。真实 MySQL 本轮未执行；历史的独立 MySQL opt-in 2 passed、有限真实样本证据见前文。

原料卡第 8 节：合成数据、缺口补采、失败保护、因子修订与部分异常有离线证据；上市前/确证停牌/状态未知的完整组合和真实覆盖并未完整验收。数据源和有限规模验证不证明全市场名单、停复牌点时事实、ETF 单位/历史及许可或实际性能。交付清单文件均存在，但实际修改包含清单外文件，Spec Kit tasks 已记录。当前 Git 仅宪章已提交，代码及测试均未跟踪，普通 `git diff` 无法证明保护测试未改动；本次是工作区进度评估，不是 `numi-acceptance-gate` 所述提交后的正式模式 B 验收。下一步核对原料卡剩余场景和实际使用链路，解决严格技能 DoD 的适用方式；不得把本次测试视为全市场业务完成。

## 2026-11-06 历史重采边界

新增回归先复现较早目标日覆盖较新行情，修复后按目标日隔离历史发布范围，保留最新指针并可分别读取；SQLite 及独立 MySQL 编排测试通过。新增已知上市日的离线交易日样本；仍不代表真实上市与停牌点时事实已完备。全量离线 122 passed、2 skipped，MySQL opt-in 2 passed，Ruff 通过；严格技能门槛及外部事实仍未齐，结论 PARTIAL。

### 同轮最终结果

历史目标不再只能拒绝：已按目标日隔离发布并从相应 release 读取名称；最新及历史窗口可分别读取，SQLite 和 MySQL 编排验证通过。最新专属三组 44 passed、完整离线 128 passed、2 skipped、MySQL opt-in 2 passed，Ruff 通过。外部覆盖与技能全绿限制仍同上，不能当作严格 DoD PASS。

## 2026-11-07 ETF 身份与名单截断验证

股票资料满 6000 行拒绝覆盖旧名单；显式 ETF 必须先核验 ETF 专用资料、上市日期和交易所。单只 ETF 有界真实行情准备结果 partial、成功 1、覆盖未核验；三个 ETF 单日样本候选量额单位的隐含均价均落在对应高低区间内，仅为合理性检查。独立 MySQL 模拟 ETF 准备及既有回归 2 passed；B01 专属 51 passed、全量离线 135 passed、2 skipped，Ruff 通过。源返回未知状态时全局失败并中止；真实权限、数据许可、全市场覆盖及严格技能全部门槛仍未全部验收，状态仍 PARTIAL。

### 2026-11-07 股票名单分区

SSE、SZSE、BSE 分区读取并验证代码归属，任一分区失败或满页不会覆盖已有名单；离线模拟三分区与失败保护通过。沪深北各有单证券有限资料样本返回 1 行，北交所另有一只候选样本返回空，空结果不代表权限结论；未证明完整市场覆盖。最新离线 137 passed、2 skipped，专属 53 passed，独立 MySQL 2 passed，Ruff 通过。任务清单和实际交付文件已核对，严格技能全门禁及 Git 提交后验收仍未通过，结论 PARTIAL。

## 2026-11-07 按三项更新后的 skill 重新评估

**结论：B01 已形成可验证的有限范围行情准备闭环，但当前仍为 PARTIAL，尚不能按完整切片 DoD 声称交付；不以 G2/G3 未配置作为阻断理由。**

- `numi-slice-dev` 新版明确只要求适用且已配置的外层门禁通过，未配置或阶段后置检查如实说明即可，不阻断切片；因此本报告更早“G2/G3 未配置导致严格技能门槛未满足”的判断已过时。外层已配置检查本轮通过；专属三组 53 passed；卡片第 11 节文件均存在；全量离线 137 passed、2 skipped；契约与不变量子集分别 48 passed、32 passed；独立 MySQL opt-in 2 passed。但实际交付物包含原卡第 11 节未列出的源码、测试、SQL 与 README 等；tasks.md 有记录，尚不满足新版技能要求的原卡清单 1:1，不能把已授权的额外工作隐瞒为清单完全一致。
- `numi-acceptance-gate` 新版说明常规 `numi-slice-dev` 切片无需重复执行独立验收；其模式 B 仍明确要求代码提交后检查 diff。当前 Git 仅宪章已跟踪，`git ls-files src tests docs pyproject.toml uv.lock | wc -l` 为 0，不能用普通 `git diff` 审计受保护测试；本次是工作区评估及实际测试，非提交后模式 B。`.env` 确认被忽略。
- `numi-project-requirements` 以 `docs/DemandAnalysis.md` 的业务可观察结果为依据，不将第一阶段整体交付等同 B01。B01 已有有限股票/ETF、缺口、失败保护、历史隔离和明确未核验状态；但真实权威证券历史及覆盖尚未打通。实现 `market_prepare_cli.py` 构造 source 时未提供 `expected_days`，因而真实日常入口不能证实覆盖且会报告 partial；名单只保存代码及观察日且刷新覆盖旧快照，不能提供历史证券范围。卡片允许证据不足时明确 partial，因此真实覆盖/权限/ETF 单位与许可应列外部未验，而不是要求无证据伪造 success；若评价个人日常全市场目标则尚未达成。
- 原料卡还要求上市前、确证停牌与状态不可证实的完整样本；现有分别有上市前合成、停牌和未知测试，但真实点时事实及一个贯穿三类状态的验收尚未证明。固定旧版差异和资源/事务并发完整审阅也不能由测试总数替代。

本轮命令与结果：`uv sync --frozen --extra api --extra data --extra mysql` 退出 0；`.venv/bin/pytest -q` 137 passed、2 skipped；专属三组 53 passed；Ruff check 通过、format 46 files already formatted；config-check 退出 0（未加载 .env）、data-demo 合成三轨各 2 行；明确 opt-in 的独立 MySQL 两项 2 passed。未请求真实 TuShare，本轮不扩大外部样本结论。

下一步：按用户之前授权继续核查 B01 卡片验收与缺口；明确实现附加文件与原料卡第 11 节的对应关系，补足点时状态可观察性及真实使用路径；保留已验证与外部未验证的区分。Git 基线/提交后的独立模式 B 是可选的后续正式审查，不应编造已执行。

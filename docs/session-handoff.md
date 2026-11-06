# 最新交接：B02 完成有限范围 DoD（2026-11-07）

- 用户“继续”已确认 B02 tasks；T001–T015 完成。规范报告 `docs/reports/B02-acceptance-report.md`，旧报告迁名且历史原文保留；B02 待 Review/提交，无新业务裁决问题。
- 当前分支 feat/b02-pattern-radar，基线 6646539；本轮三份源码修改、专属测试/fixture、README 和切片文档。公共契约、投影、存储、SQL、依赖锁、CI、黄金摘要与既有断言不改。工具目录未跟踪，不批量提交。
- 结果：冻结 uv 成功；B02 专属 80 passed；B01 55 passed；旧算法/消费者 6 passed；底座子集 40 passed；全量 218 passed、2 skipped（MySQL opt-in）；Ruff/format 47 文件、CLI 合成演示、前端构建均通过。本轮无真实 TuShare/MySQL 请求。
- 保留旧算法，修复 ST/st 大小写偏差，补强共享窗口数值边界、恢复三类终端详情与统计、安全处理数据库/导出错误；实际中文脚本临时 SQLite 测试通过。22 路径动作：21 个非空现存文件、1 个报告迁名删除。
- Python 类型/自动分层/完整业务 E2E 未配置；真实全市场/历史名称状态/单位权限许可未验证。B01/B02 有限 PASS 不代表一期全验收。
- 下一候选 B03：Review/提交后按 numi-slice-dev 独立核验旧 MACD 扫描与已确认卡片，推进 Spec Kit、展示 tasks 并遵守审核软停；不再重复 B01/B02，不连接旧库/全量下载/push。

---

# 历史交接：B02 任务待审核（2026-11-07）

- 用户同意 B01 后继续；本轮建立项目快照 `6646539`（103 文件），切换 `feat/b02-pattern-radar`；未 push。工具目录和 `.env` 未提交。B01 报告中“源码尚未跟踪”是提交前历史，本条为更新事实。
- 已执行 numi-slice-dev 的前置核验和 Spec Kit specify/clarify/plan/tasks：目录 `specs/002-pattern-radar/`，15 任务，22 交付路径与 B02 卡完全对齐；没有需新增裁决的业务歧义。必须按阶段五停在任务审核，用户回复“继续”才进入本轮业务编码。
- 新旧固定源码 `scan_one` 200/200 对照一致，既有相关四组 7 passed；提交前完整离线 139 passed、2 skipped，Ruff 通过。B02 新 fixture/CSV/终端验收均 NOT_RUN，不能继承 B01 PASS。
- 缺口已落任务：独立 fixture、读取/阈值/CSV 边界，旧 ST/st 大小写语义（现 lower() 过度过滤），中文三类分组/详细信息/排序/统计，安全导出故障；已有算法不重写。
- 当前无源码/测试/SQL/依赖/CI 差异，仅文档变化；Spec Kit 新目录尚未跟踪，`.specify/feature.json` 为忽略的本地指针。读取 docs/STATUS.md 最新条目和 B02 tasks 后继续 T003，不重新进入 B01。

---

# 最新交接：B01 收尾（2026-11-07）

- B01 有限范围实现及六项证据 DoD PASS；真实全市场/外部准入未验收。规范入口：`docs/reports/B01-acceptance-report.md`；原报告改名且完整保留历史。路线图和卡片、Spec Kit 均已同步。
- 最新离线 139 passed、2 skipped；B01 专属 55 passed；底座子集 76 passed；独立 MySQL opt-in 2 passed；Ruff 和前端 build 均通过。未请求真实 TuShare。
- 本轮新增两项专属回归，无生产代码、保护基线、CI、锁或 SQL 变更。Git 分支 `feat/b01-scanner-market-data`、HEAD `5c9f5b4` 仅宪章，项目仍未跟踪；不得用空 diff 冒充审计，不自动提交全部文件。
- 下一安全动作：用户代码 Review/提交后，按 numi-slice-dev 继续 B02 独立核验已有实现和已确认卡片；随后 B03。B01 已交付有限能力，不再因未配置 G2/G3 或真实全市场未验而无限重启。
- 仍保留覆盖未证实的 partial；历史名单/名称、真实权限和单位/许可均不得猜测；不全量下载，不接旧库，不 push/部署。

---

# 当前跨会话断点

## 2026-11-07 三项新版 skill 后 B01 评估

- `numi-slice-dev` 新版明确未配置门禁不阻断；`numi-acceptance-gate` 说日常切片无需重复独立大验收；`numi-project-requirements` 以 PRD 业务要求评估，不把一期整体等同 B01。此前以 G2/G3 未配置单独阻断的结论失效。
- 本轮 B01 专属 53 passed，离线全量 137 passed、2 skipped，Ruff 和已配置检查通过，隔离 MySQL 2 passed；真实 TuShare 未重新调用。
- 保留 PARTIAL：原卡第 11 节与实际新增文件未 1:1；真实日常 source 未接入 expected_days、历史证券名单快照不保留；状态验收及外部覆盖/许可未全验。代码及测试均未跟踪，不能以 git diff 声称已完成保护基线审查。详见 STATUS 末尾及 B01 报告。

## 2026-11-07 B01 名单分区与验收边界

- 股票名单按沪深北分区读取并全局验证；ETF 身份经专用资料核验。离线 137 passed、2 skipped，B01 专属 53 passed，独立 MySQL 2 passed，Ruff 通过；沪深北各有单证券资料样本，ETF 有 1 只有限行情样本与 3 只单位合理性样本。
- 不得将有限样本视为全市场验收。严格 `numi-slice-dev` 要求的 G1–G7 全绿和提交后正式 diff 审计未满足；大多数项目文件仍未跟踪。待审查未跟踪交付物、受保护基线和剩余外部事实，再决定如何满足正式交付条件；详见 STATUS。

## 2026-11-07 B01 ETF 身份与资料满页

- 修复股票基础资料满 6000 行时覆盖旧名单的风险；ETF 显式证券需经 ETF 基础资料验证，上市前不抓取行情。来源返回未知状态会中止整批。
- 有界 ETF 真实内存准备 1 只 partial、覆盖未核验；3 只 ETF 单日候选单位合理性检查 3/3。全量离线 135 passed、2 skipped，B01 专属 51 passed，隔离 MySQL 2 passed，Ruff 通过。
- 真实全市场覆盖与性能、ETF 口径/历史/许可，以及严格技能全门禁和提交后验收仍未完成；下一步继续 B01 T006 和验收，详见 STATUS。

## 2026-11-06 B01 历史隔离最终验证

- 历史目标按日期独立发布并读取，最新版本保留；历史名称从对应 release 读取。测试覆盖上市前合成情况和请求前校验。全量离线 128 passed、2 skipped；B01 专属 44 passed；独立 MySQL opt-in 2 passed；Ruff 通过。
- `uv sync --frozen --extra api` 已运行，会移除 mysql extra；MySQL opt-in 前先同步 `--extra api --extra mysql`。真实证券状态、ETF 数据/许可及真实规模未验；严格技能 G1–G7 全绿和提交后正式验收未满足。下一步继续 B01 的剩余契约、覆盖与验收。

## 2026-11-06 B01 历史范围隔离

- 按用户要求继续 B01；修复历史重采覆盖更新行情的问题，较早目标日单独发布并可读取，同时保留最新指针；SQLite 与独立 MySQL 编排测试通过。已知上市前日期不误报缺口的合成测试通过。
- 全量离线 122 passed、2 skipped；MySQL opt-in 2 passed；Ruff 通过。真实证券状态、ETF 数据与许可、真实规模性能和严格技能 G1–G7 全绿仍未验收；B01 为 PARTIAL。详见 STATUS 末尾。

## 2026-11-06 B01 分段处理与停牌契约待决

- 已完成 350 证券/1051 模拟请求的有界分段离线测试、MySQL 隔离名单及缺口测试，最新全量 114 passed、2 skipped，MySQL opt-in 2 passed。真实全市场性能、证券状态和 ETF 单位/许可仍未实证。
- 原料卡要求输出确证停牌证据，但第 6 节固定返回字段无证据字段；已询问用户是否增加可空 `confirmed_suspensions`，未取得答复前不擅改公开契约。详见 STATUS。
- `specs/001-prepare-scanner-market-data/tasks.md` 记录新增 SQL、CLI 与测试等实际文件。G2/G3 尚未配置，B01 不可报全门禁通过。

## 2026-11-06 B01 独立证券名单继续

- 用户已应用 `sql/003_scanner_universe.mysql.sql`；股票/ETF 独立证券名单、观察日限制、失败保护和有限参考接口样本已完成。独立 MySQL 隔离测试 2 passed；离线全量 103 passed、2 skipped。
- 尚未完成：全市场名单完整性和证券点时状态、transport 1000 请求/300 秒约束下的大名单日常采集、复权历史修订与效率、ETF 行情单位/历史/许可；G2/G3 未配置。不要将 B01 标为完成。
- 下一步先阅读 STATUS 末尾，设计大名单受控分片与全局失败保护，先写离线测试，避免真实全量历史下载；如运行 MySQL opt-in，先 `uv sync --frozen --extra api --extra mysql`。

## 2026-11-06 B01 合成测试与刷新保护

- fixture 和部分成功/金额/复权测试已增加；已修复重新采集漏掉旧交易日仍替换旧数据的问题。全量离线 94 passed、2 skipped；Ruff 与 frozen uv sync 通过。
- B01 仍 PARTIAL：首次缺目标日、没有成功 scope 的证券不在从现有 scope 推导的补采名单中，自动补采可能漏掉证券；需先补跨进程失败测试，设计不破坏既有受保护 schema 的可靠持久缺口记录及全局失败事务，再继续任务清单。日常名单、数量限制、ETF 与覆盖证据尚未完成。
- 参见 STATUS 末尾与 `docs/reports/B01-acceptance-report.md`；真实服务、MySQL 本轮未运行。

## 2026-11-06 B01 任务清单软停等

- 宪章提交 `5c9f5b4`；当前分支 `feat/b01-scanner-market-data`，其他已有文件未跟踪。
- B01 的 Spec Kit 材料位于 `specs/001-prepare-scanner-market-data/`；任务与第 11 节存在适配器、CLI 及额外测试的范围差异，已明确列出，需审核。
- 相关离线测试 7 passed；尚无本轮业务代码修改。待用户确认后按 `tasks.md` 实施、记录 G1–G7 与六项验收证据。

## 2026-11-06 B01 技能流程核验

- 用户要求使用 `numi-slice-dev` 逐卡完成 B01–B03 及后续原子需求。此前未完整执行 SpecKit 流程和软停等，三个切片仍为 PARTIAL。
- 本机未找到 specify/speckit 命令、工程 `.specify`、`.codex/commands`，`uv tool list` 无已安装工具；当前工具列表也无 speckit 命令。尚未执行四个 SpecKit 阶段。
- B01 第 11 节 fixture `tests/fixtures/scanner_market_data.json` 不存在；其他清单项存在。main 无提交且文件未跟踪，未切换分支或改写既有实现。
- 下一步恢复 SpecKit 入口，完成 B01 的 H0、规格、消歧、计划和任务，给用户展示第 11 节交付对照并按技能软停等；不伪造已执行的命令或验收。B04 以后目前尚无原料卡。详见 STATUS 末尾。

## 2026-11-05 B01–B03 有限闭环继续开发

- 用户已授权连续完成 B01–B03，无需再次请求确认。详见 `docs/STATUS.md` 最新条目与三个 B01–B03 验收报告（均 PARTIAL）。
- 已实现单证券范围的 TuShare 接入、SQLite/MySQL 原子发布、旧算法扫描及中文入口；默认测试 91 passed、2 skipped，MySQL opt-in 2 passed，真实单股票内存链路扫描各 1 只；旧算法随机合成固定基线各 200/200 一致。
- 尚缺全市场名单和日期有效性、批量高效采集/超 10 只日常 CLI、历史名称及停牌证据、ETF 单位/历史/许可、完整旧页面显示及端到端验收。后续先读 STATUS 和代码，继续实现并核验，不能声称三项已完成。
- 同轮补充：支持本地已准备证券的日常默认和无缺口补采、两个扫描入口默认本地范围/最新日期；本地范围不等于全市场。最终默认离线回归 92 passed、2 skipped，Ruff 通过；详见 STATUS 最末记录。

## 2026-11-05 B01–B03 开发中

- 用户授权连续完成 B01–B03 并要求 uv 管理依赖。实施指引已补充 uv；NumPy 和 TA-Lib 已通过 uv 加入 data extra 及 dev 并更新锁文件。
- 已初步新增 `src/quant_sys/pattern_radar.py` 底背离与单证券计算，以及 `src/quant_sys/macd_market_scanner.py` MACD 门槛函数，离线测试新增 2 项；这不是完整扫描器。B01 及扫描读取、名称分类、CSV、中文入口、验收报告均未实现。
- `uv sync --frozen --extra api` 成功；pytest 78 passed、1 skipped；Ruff check 通过，format 32 文件通过。旧版固定输入算法对照及真实数据尚未验证。
- 下一步先读 `docs/STATUS.md` 最新记录及三张原料卡，核验现有 release 跨批次与逐证券部分成功的兼容，再实现 B01 和两个扫描闭环；避免引入旧库依赖或泄露配置。Git 尚无提交。

## 2026-11-05 数据源迁移目标校准

- 本轮按四个各自的 `numi` 技能更新调研、需求、技术方案与实施指引：优先复用固定旧版功能、代码和交互，替换 QMT/MiniQMT 与 AKShare 默认数据链路为 TuShare；申万指数行情优先直接使用 TuShare。旧合成行情与官方指数口径不能无证据拼接。
- 原任务书的三轨/发布要求与用户简化方向需逐项按旧消费依赖及测试审查；现有数据层与测试未修改。不能把本轮文档更新当作功能迁移验收。
- 本轮：`uv sync --frozen --extra api` 成功；`.venv/bin/pytest -q` 76 passed、1 skipped；Ruff check 通过，format 28 文件通过；`config-check` 退出 0（本轮未加载 `.env`）。Python 类型和自动无环门禁未配置，完整业务 E2E 未配置。
- 下一步：先读 `AGENTS.md`、任务书、`STATUS.md`、旧库清点及更新的四份文档；重新审阅 `docs/raw-materials/README.md` 与 B01 是否符合迁移优先方向，并按实际旧代码和有限样本校验依赖。ETF/申万单位、覆盖、权限及许可未全面核验。禁止全量下载、旧库写入、push 和部署。

## 2026-11-04 文档链重生成后的开发交接

- **范围与分支：** 第一阶段数据层后续与扫描器/页面迁移准备；本地 `main`，尚无提交、远程为空。不得创建远程、push、部署、全量历史下载或修改旧资源。
- **最短事实源：** 先读 `AGENTS.md`、`docs/PROJECT_BRIEF.md`、`docs/STATUS.md`、`docs/LEGACY_INVENTORY.md`，再读 `docs/AiProgrammingGuide.md`、`docs/TechnicalSolution.md`、目标原料卡和测试。用户当前指令和任务书优先；代码/命令结果优先于历史状态记录。
- **已确认决议：** 第一阶段目标范围为沪深北 A 股及场内 ETF，ST/停牌/退市必须可解释；用户确认固定旧仓库的复用/改造授权但旧库仍只读；研究驾驶舱首期只读；首期人工触发、检查和发布，不承诺自动日更。
- **当前实现：** 有受控 HTTPS transport、股票/基金 adapter、因子投影、SQLite/MySQL release store、checkpoint、Mock/离线测试和有限单日股票受控发布。`daily_basic` 已在 `publish_stock_day` 路径合并并作为质量门禁；没有发布 CLI/调度/全市场历史分母推导。两个中文扫描器、MACD 池、板块中期/短期/回放/行情抽屉/只读驾驶舱、业务 API/UI 都未迁移。`/health` 仅离线健康。
- **外部事实限制：** 第三方端点小样本可访问股票、ETF、因子、日历和申万相关接口；ETF/申万单位、历史覆盖/成员有效期、限流、数据留存/展示许可和旧板块 API 对照仍未验收。真实端点和 MySQL 均只能显式 opt-in 且不得输出 `.env` 值。
- **本轮门禁：** G1 PASS（Ruff check、format）；G2 Python NOT_CONFIGURED，前端 build PASS；G3 NOT_CONFIGURED；G4/G5 PARTIAL；G6 PASS（`76 passed, 1 skipped`）；G7 合成 `data-demo` 与前端 build PASS，完整业务 E2E NOT_CONFIGURED。`uv sync --frozen --extra api` 退出 0（16 packages）；`config-check` 退出 0，未加载 `.env` 时 token/DB 为 missing。
- **保护边界：** 不擅改任务书、公共模型/发布投影、既有黄金测试、CI 或依赖锁来制造绿灯；需要变更时先保留失败证据、说明兼容影响并更新技术/状态文档。
- **下一位第一步：** 运行 `git status --short --branch`，阅读 `docs/STATUS.md` 末尾与 `docs/TUSHARE_CAPABILITY_REPORT.md`；选择一个有界切片。建议先做 ETF/申万多样本有限核验，或从固定旧 commit 拆出一个中文扫描器的纯算法回归。先运行相关离线测试，且不读取/回显 `.env` 值。

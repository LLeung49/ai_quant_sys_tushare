# B02 形态雷达交付验收报告

- 日期：2026-11-07；分支 `feat/b02-pattern-radar`，基线 `6646539`，本轮改动待 Review/提交。
- 原料卡：[B02](../raw-materials/b02-pattern-radar.md)；执行任务：[T001–T015](../../specs/002-pattern-radar/tasks.md)。用户在任务展示后回复“继续”，按 `numi-slice-dev`、`speckit-implement` 串行实施。
- 结论：**PASS：本卡有限范围六项证据 DoD**。这不代表真实全市场、数据源权限/许可或完整第一阶段已验收。当前技能允许未配置门禁如实标识，未用历史 G2/G3 阻断。

## 1. 外层适用门禁

以下命令均本轮实际执行，退出码均为 0，不加载 `.env`：

| 命令 | 关键输出 |
| --- | --- |
| `uv sync --frozen --extra api` | Checked 20 packages in 5ms；锁文件未改 |
| `.venv/bin/pytest -q` | **218 passed, 2 skipped**；两项跳过为显式 opt-in MySQL 集成测试，不计为通过 |
| `.venv/bin/ruff check src tests` | All checks passed! |
| `.venv/bin/ruff format --check src tests` | 47 files already formatted |
| `.venv/bin/quant-sys config-check` | 退出 0；token/数据库状态 missing，其余配置 valid，不输出配置值 |
| `.venv/bin/quant-sys data-demo` | synthetic-offline；raw/qfq/hfq 各 2 行，published |
| `npm run build --prefix web` | tsc --noEmit 与 Vite 成功，26 modules；不等同业务 UI 验收 |

Python 类型检查、自动分层检查、完整业务端到端自动门禁：**NOT_CONFIGURED**。已有本地 SQLite 消费者测试只证明其覆盖的有限链路。真实 MySQL / TuShare 本轮 **NOT_RUN**，历史证据保留在 STATUS，不冒充本轮验证。

## 2. Inner Harness

实际执行 `.venv/bin/pytest -q tests/test_pattern_radar.py tests/test_pattern_radar_cli.py`：**80 passed**，退出 0。

- 固定旧 commit `bb0f96d493f6634a08a21750d96bcdd606231926` 的雷达源码仅存临时目录，22655 字节，SHA-256 `177aec1acb0bf5b209e5bc83d40faca0cdd6894ab5d1de3cd8e2c8908c018407`。只提取计算函数 AST，不导入旧数据库模块。
- 新 fixture 为合成数据（不是行情下载），seed 12 生成序列中的 0/1/4/9 号窗口覆盖无信号、背离、共振、形态。四组各 120 根，预期由固定旧计算函数独立生成，记录 commit/SHA 与 NumPy 2.4.6、TA-Lib 0.6.8，当前实现逐字段比对通过。既有 200 组黄金摘要未改。
- 窗口覆盖 59/60/120/121 根（向 source 请求最多 120）、目标日、qfq/锚点、日期递增、错代码、NaN、非法数值、负成交量和 OHLC 包络；允许有效包络的负前复权价格。名称/类别未知与无行情、预热不足分别报告；无信号仍计扫描成功。
- 算法覆盖严格大于 5%（-20→-19 不通过）、略高及略低、近零/非有限 DIF、10 种最后一根形态及 100/200 强度、共振使用未舍入量比。
- CSV 覆盖 A/B/C、0.3/1/1.5、±9.9%、ST/st 与 St/sT、14 列、BOM、名称和分类、排序、空字段、空结果不删除/谎报既有文件；保留导出前全部信号。
- 中文终端覆盖股票/ETF 三类分组、共振排序、单信号前 30 项且汇总全计、价格/涨幅/量比/背离/形态明细和分布。实际中文脚本由安装环境在临时目录启动，去除鉴权和 PYTHONPATH，合成数据经 B01 准备→SQLite→真实 TA-Lib→CSV，退出 0；没有仅靠 Mock 宣称入口完成。
- 默认日期/本地范围、未知名称、参数错误、数据库路径和输出路径失败均有离线断言。输出/数据库错误安全返回 1；未测试所有真实 MySQL 驱动错误类型。

失败先行记录：新增边界测试先暴露请求验证/数值转换与缺失形态函数；ST 大小写先 **2 failed / 64 passed**，最小修复后相关测试通过；终端/输出故障先 **5 failed / 4 passed**，补分组和安全错误后通过；SQLite 非法路径先复现 OperationalError 后修复。测试夹具曾误用 CanonicalBar 构造非法值、误把 SQLite store 当上下文管理器，已改为假对象/closing 纠正测试装配。既有断言、容差、黄金摘要和 skip 均未削弱。

## 3. 交付物物理核对

原料卡与 tasks 的路径表完全一致：22 个路径动作，21 个非空现存文件，1 个旧报告已迁名删除。中文薄入口是核验复用、无源码差异。报告历史原文见末节；不保留两份当前报告。下表为落盘核验快照，报告自身及进度文件可能因补写证据增加行数。

| Path | Status | Lines | Bytes | Task |
| --- | --- | ---: | ---: | --- |
| src/quant_sys/pattern_radar.py | present | 325 | 10920 | T006、T008 |
| src/quant_sys/scanner_windows.py | present | 70 | 2579 | T006 |
| src/quant_sys/scanner_cli.py | present | 222 | 9765 | T010 |
| src/pattern_detection/9-形态选股雷达.py | present | 6 | 155 | T011 |
| tests/test_pattern_radar.py | present | 448 | 16224 | T003–T005、T007 |
| tests/test_pattern_radar_cli.py | present | 231 | 7871 | T009、T011 |
| tests/fixtures/pattern_radar_bars.json | present | 2535 | 73651 | T003 |
| README.md | present | 81 | 6936 | T014 |
| docs/reports/B02-acceptance-report.md | present | 90 | 9382 | T012–T013 |
| docs/reports/B02-pattern-radar-acceptance.md | renamed, removed | 0 | 0 | T013 |
| docs/raw-materials/b02-pattern-radar.md | present | 209 | 12625 | T002、T014 |
| docs/raw-materials/README.md | present | 87 | 8927 | T014 |
| docs/STATUS.md | present | 693 | 115684 | T015 |
| docs/session-handoff.md | present | 122 | 16188 | T015 |
| specs/002-pattern-radar/spec.md | present | 92 | 7233 | T002 |
| specs/002-pattern-radar/plan.md | present | 60 | 4596 | T002 |
| specs/002-pattern-radar/research.md | present | 28 | 3083 | T001 |
| specs/002-pattern-radar/data-model.md | present | 11 | 1545 | T002 |
| specs/002-pattern-radar/contracts/pattern-radar.md | present | 23 | 2181 | T002 |
| specs/002-pattern-radar/quickstart.md | present | 19 | 1167 | T002、T012 |
| specs/002-pattern-radar/checklists/requirements.md | present | 15 | 776 | T002 |
| specs/002-pattern-radar/tasks.md | present | 84 | 7016 | T015 |

## 4. 前序与既有回归

| 实际命令 | 结果（均退出 0） |
| --- | --- |
| `.venv/bin/pytest -q tests/test_scanner_market_data.py tests/test_scanner_market_source.py tests/test_market_prepare_cli.py` | B01 完整专属 **55 passed** |
| `.venv/bin/pytest -q tests/test_legacy_scanner_regression.py tests/test_scanner_services.py tests/test_scanner_end_to_end.py` | 固定旧算法摘要和两个扫描器消费者 **6 passed** |
| `.venv/bin/pytest -q tests/test_m0.py tests/test_storage.py tests/test_projection.py tests/test_data_pipeline.py tests/test_mysql_store.py` | 底座不变量子集 **40 passed** |
| `.venv/bin/pytest -q -rs` | 全量 **218 passed, 2 skipped**，跳过原因仅为两项 MySQL opt-in |

共享 `scanner_windows.py` 数值校验和 `scanner_cli.py` 错误处理也影响 B03，故运行全量回归；B03 原料卡整体验收仍未执行，不能继承 PASS。

## 5. 全局不变量与保护边界

对照 TechnicalSolution 第 6 节逐项核查：

- 凭据：默认命令不加载 `.env`，`git check-ignore .env` 确认忽略；入口实测子进程移除鉴权变量。无真实凭据写入 fixture/报告。
- 离线与 IO：新增测试仅临时 SQLite/合成 transport/临时输出，本轮未连接旧库、真实提供方或本机 MySQL；扫描只调用 B01 读取接口，无行情下载。
- 日期与状态：目标日、窗口末日、复权模式与锚点一致才计算；缺失不推断停牌，无命中和无法计算分开，导出过滤不抹去中间信号。共享校验不写回行情或变更发布指针。
- 算法与兼容：固定输入四类与原有 200 组摘要对照；使用明确证券类别替代旧代码前缀近似，ST/st 和 ±9.9% 仅继承旧筛选语义。CSV 与终端分别测试，不承诺跨来源命中相同。
- 安全范围：旧版仅固定 commit 只读计算参考；无旧库操作、全量历史下载、远程仓库、push、部署或交易功能。旧源码许可/分发仍属外部未核验项。
- 保护基线：实际 `git diff --exit-code -- <保护路径>` 退出 0：任务书、PRD、技术方案、宪章，market/contracts/reference/projection/storage/storage_mysql，SQL/CI/依赖锁，既有底座测试及 bars.json、旧算法摘要/消费者测试均未改。AST 对比确认 `test_pattern_radar.py` 原有测试函数完全相同，仅增加场景。未增加多余公共实体；现有 PatternDetection 增加三个卡片已记录的显示字段。
- 文件范围：仅 B02 第 11 节白名单业务交付；`.agents/`、`.codex/` 及本地 Spec Kit 工具文件仍未跟踪，不纳入本轮交付。未自动批量暂存或提交工具目录。
- 物理收尾脚本确认原料卡/tasks 22/22 路径完全相同，21 个文件非空、旧报告已删除且原文完整迁入；所有新增/修改项目文件均位于白名单，T001–T015 勾选完成。`git diff --check` 独立执行退出 0。新交付文件尚未跟踪，普通 diff --stat 不含这些内容，已单独物理核验。

## 6. 外部与人工项、Review 和下一步

Harness 已完成有限范围自动验证。以下仍待真实环境/人工核验，不需要为本卡填入新 token 或执行全量下载：

- 真实全市场名单、吞吐、覆盖分母、历史名称/ST/停复牌状态和真实缺口。
- ETF 单位、历史范围、端点实际权限/配额、复权历史修订及数据许可；历史少量能力证据不证明全部能力。
- 真实独立 MySQL 的 B02 扫描命令与人工检查候选 CSV；本轮使用临时 SQLite，未声称真实数据库端到端已验收。
- 旧源码复用与分发许可；完整第一阶段 UI/每日流程及观察期后续切片验收。
- 人工 Review 重点：pattern_radar 的检测/候选分离和旧筛选规则；scanner_windows 的共享数值边界；scanner_cli 的三类排序/汇总与错误处理；fixture 的旧版来源。对话附行级链接与验证命令。

下一候选 **B03 MACD 扫描**。B01/B02 不再重新开工；Review/提交后按 numi-slice-dev 核验 B03 原料卡与固定旧脚本、装配 Spec Kit 并遵守任务审核软停。当前没有必须用户决定的实现歧义。

---

## 历史原文（2026-11-05，已由上述本轮结论更新）

# B02 形态雷达验收记录

状态：**PARTIAL**（2026-11-05）。

固定旧 commit 的 `scan_one` 等函数只读提取到内存，在 NumPy 2.4.6 / TA-Lib 0.6.8 下，对固定随机种子的 200 组 120 根合成 OHLCV 与新实现逐项比较：200/200 一致，其中 25 组有背离或形态。离线回归以固定基线摘要保存在 `tests/test_legacy_scanner_regression.py`，不依赖网络或旧库。

`tests/test_scanner_services.py` 验证了 A 级候选、预热不足和 ST 信号展示但不导出；`tests/test_scanner_end_to_end.py` 使用模拟行情、SQLite 和真实 TA-Lib 跑通读取。真实端点单股票内存链路各扫描器各处理 1 只，未验证全市场。

限制：实际使用入口目前需显式代码和类别；历史名称不具备点时证据时需人工提供；没有完整全市场输入、历史状态覆盖或全部旧版显示/错误路径对照，不能视为整卡验收通过。

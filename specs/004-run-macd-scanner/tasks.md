# C04 任务清单（功能交付已验收；目标日数据部分覆盖）

- [x] T001 复核原料卡、固定旧 blob 和 C01/C02/C03 存量输入，记录成品指标字段、用户对股票信号差异的确认和有限样本。
- [x] T002 在预算允许时核验股票批量结果与目标日名单、重复/空值/非有限值、分页饱和，以及跨日/表内价格复权版本；首次 429 停止并保留证据。
- [x] T003 穷尽可合理验证的 ETF 前复权成品接口；若无可用成品，以旧算法和已有前复权行情为后备，记录权限和限制。
- [x] T004 固定旧 10 号脚本及依赖、核验 blob；在独立 AKShare 库运行有限股票/ETF 基线，记录输出。
- [x] T005 冻结股票和 ETF 的旧 TA-Lib 阳性输入，测试 55/120 根、T0/T1、零轴、量比及无效数据；股票成品指标的受控样本与旧指标差异单列。
- [x] T006 已编写名单、身份日期、数据质量、异常脱敏、数量守恒、14 列 CSV、名称回退及旧空结果测试；现网与实表新入口仍由 T010 验证。
- [x] T007 在接口证据及前序基线满足原料卡后实施股票成品指标读取；失败不静默切换算法。
- [x] T008 实施 ETF 已确认的来源选择及前复权旧计算后备，并标示来源。
- [x] T009 实施目标日/名单/qfq 读取、筛选、报告和两类 CSV；保持前序兼容。
- [x] T010 测试独立 MySQL 实表、有限 A/B、前序回归、格式及白名单，更新 README、数据字典和验收报告。
- [x] T011 C02 自动日更与质量对账完成后，实施 C04 真实全名单扫描与六证据判定；功能与安全交付通过，来源缺价和新上市预热使目标日报告保持 `partial`。

依赖 T002–T004 → T005/T006 → T007–T010 → T011。计划未授权修改运行中 C02 进程；第三方覆盖及复权证据尚未完成。

2026-11-19 进展：T007–T009 的代码已写入正式入口，按日批量读取股票前复权指标、ETF qfq 后备、日期/质量/来源门禁、两类 CSV 与 JSON 审计已通过离线样本。T002/T003 仍缺目标名单逐代码、价格版本现网对照和 ETF 其他接口的足够实证；因此 T007–T009 不能勾为已验收。T010 已有旧版实表和有限两源只读证据，但新入口真实 MySQL/接口核验仍 NOT_RUN。自动批准审查因使用额度错误拒绝本轮真实接口只读探测，未执行该命令；不能绕过。T011 仍等待 C02。

2026-11-20 续验覆盖上述历史限制：2026-11-17 股票名单 5,580 只，`stk_factor_pro` 目标日批量 5,573 唯一代码、无满页，7 只未返回；其中 5,341 只已入库，5,308 只通过 55 根与跨日指标/价格门禁，33 只预热不足，另 232 只来源目标日有行情但 C02 五年门禁阻止入库。真实全名单扫描股票与 ETF 共 6,764 只通过、558 跳过、0 失败；一只复权价格修订证券经 C02 定向刷新后复扫通过。ETF `fund_factor_pro(trade_date=20261117)` 一次返回 2,185 个唯一代码，前复权 MACD/DIF/DEA 均为空、未复权字段均非空；结合官方只列未复权字段和 C01 对 `pro_bar` 无成品指标的核验，维持 qfq 行情 + TA-Lib 后备，不声称穷尽未来未公开接口。正式入口独立 MySQL 集成测试 1 passed，项目离线全量 355 passed、40 deselected，Ruff/格式通过。T002/T003/T007–T010 的实现与有限真实证据据此收口；T011 仍受 C02 完整日更和遗留缺口制约，不能勾选。

---

# C04-M01 任务清单（维护切片，待执行）

## Phase 1: 事实核对与 RED Harness

- [x] T012 [P] [US1] 在 `tests/pattern_detection/test_macd_scanner_io.py` 增加 TTY 单实例、最终进度守恒和 1,000 只混合终态的失败测试。
- [x] T013 [P] [US2] 在 `tests/pattern_detection/test_macd_scanner_io.py` 增加非 TTY started/running/finished、100 只/60 秒节流、无 ANSI 与 stdout/transport/CSV/JSON A/B 不变的失败测试。
- [x] T014 [P] [US3] 在 `tests/pattern_detection/test_macd_scanner_io.py` 增加 output_failed、KeyboardInterrupt、指标失败和原因脱敏的失败测试。

## Phase 2: 最小实现

- [x] T015 [US1] 在 `src/pattern_detection/10-MACD全市场扫描选股.py` 增加 `MacdScannerProgressObserver` 及 TTY `tqdm` 后端，保持 `progress=None` 默认静默。
- [x] T016 [US2] 在 `src/pattern_detection/10-MACD全市场扫描选股.py` 增加非 TTY `macd_progress` 文本后端和单调时钟节流，不改变业务请求与输出通道。
- [x] T017 [US3] 在 `src/pattern_detection/10-MACD全市场扫描选股.py` 按最终 `MacdScannerResult` 统一发送一次终态，处理报告/CSV 异常与 KeyboardInterrupt 的 close/finish 边界。

## Phase 3: 回归、文档与证据

- [x] T018 [P] [US1] 在 `tests/pattern_detection/test_macd_scanner_io.py` 完成静默与观察器结果、请求、SQL、CSV、JSON payload 相同的回归断言。
- [x] T019 [P] [US2] 更新 `README.md`，说明 TTY 动态行、非 TTY 快照和 100% 不等于业务 PASS。
- [x] T020 [P] [US3] 更新 `specs/004-run-macd-scanner/research.md`，记录 C04-M01 的观察器契约、TTY/Text 后端选择和不改变业务 IO 的事实核对。
- [x] T021 [P] [US3] 更新 `docs/reports/C04-macd-scanner-progress-acceptance.md` 与 `docs/STATUS.md`，记录专项、全量、静态门禁和人工 TTY 观察项。
- [x] T022 在 `src/pattern_detection/10-MACD全市场扫描选股.py` 与 `tests/pattern_detection/test_macd_scanner_io.py` 运行 Ruff/format/diff 检查，并核对 `.specify/feature.json` 与白名单。

## 依赖与软停

T012–T014 必须先 RED；T015–T017 依赖对应测试；T018–T022 依赖实现完成。C04-M01 任务清单生成后，必须执行白名单三态、Anti-Scope 和上游约束覆盖核验，并在用户确认前停止，不进入 `speckit-analyze` 或编码。

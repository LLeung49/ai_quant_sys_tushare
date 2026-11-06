# Tasks: B01 准备扫描所需行情

**Input**: `spec.md`、`plan.md`、`research.md`、`data-model.md`、`contracts/prepare-market.md`

## Phase 1: Setup

- [x] T001 对照 `docs/raw-materials/b01-prepare-scanner-market-data.md` 与 `docs/reports/B01-acceptance-report.md` 核验已有实现和未完成验收。

## Phase 2: Foundational

- [x] T002 在 `tests/fixtures/scanner_market_data.json` 建立原料卡两证券、因子、金额和可控证券状态合成样本。
- [x] T003 在 `tests/test_scanner_market_data.py` 先补请求约束和稳定错误离线测试；核验 `src/quant_sys/scanner_market_data.py` 的 DTO 及注入接口与目标契约。

## Phase 3: User Story 1 - 准备扫描行情 (P1)

**Independent Test**: 两证券样本验证 5/20 前复权、金额、成功和缺口。

- [x] T004 [US1] 在 `tests/test_scanner_market_data.py` 补部分成功、十自然日、空名单、非交易日和两证券结果测试。
- [x] T005 [US1] 在 `src/quant_sys/scanner_market_data.py` 修复上述测试暴露的业务编排问题。
- [x] T006 [US1] 按失败证据评估并在必要时调整 `src/quant_sys/scanner_market_source.py` 与 `src/quant_sys/market_prepare_cli.py`，使有限样本及日常名单处理遵守第 7 节；不触发全量历史下载。

## Phase 4: User Story 2 - 补采缺口 (P2)

**Independent Test**: 注入可靠缺口，检查只请求待补证券、失败保留旧数据、空清单与不可得区分。

- [x] T007 [US2] 在 `tests/test_scanner_market_data.py` 覆盖可靠缺口、空清单、清单不可得与失败重试。
- [x] T008 [US2] 在 `src/quant_sys/scanner_market_data.py`、必要时在 `src/quant_sys/scanner_market_source.py` 修复缺口判定及补采行为。

## Phase 5: User Story 3 - 失败保护与可信覆盖 (P3)

**Independent Test**: 注入全局错误、因子修订与状态不明，核验历史可读性和不完整状态。

- [x] T009 [US3] 在 `tests/test_scanner_market_data.py` 与 `tests/test_scanner_market_source.py` 验证空响应、非法 OHLC、重复、截断、缺因子、状态不明及脱敏。
- [x] T010 [US3] 在 `tests/test_scanner_market_source.py` 补充因子变化、原子提交失败、历史回退和跨基准窗口离线测试。
- [x] T011 [US3] 在 `src/quant_sys/scanner_market_data.py` 和必要的 `src/quant_sys/scanner_market_source.py` 修复测试暴露问题；存储与投影受保护文件保持只读。

## Phase 6: Polish & Cross-Cutting Concerns

- [x] T012 在 `docs/reports/B01-acceptance-report.md` 记录六项证据、适用且已配置的检查结果及外部未核验项。
- [x] T013 按 `specs/001-prepare-scanner-market-data/quickstart.md` 运行依赖同步、专属测试、全量离线回归、Ruff；必要时执行有界独立 MySQL 和已授权真实只读测试并单列结果。
- [x] T014 更新 `docs/STATUS.md` 和 `docs/session-handoff.md`，逐项核对 `docs/raw-materials/b01-prepare-scanner-market-data.md` 第 11 节交付物。

## Dependencies & Execution Order

T001 → T002–T003 → US1 → US2 → US3 → T012–T014。测试先行；已有相关测试已通过不代表缺失场景已覆盖。US2 使用 US1 的可用行情；US3 故障注入不依赖真实服务。独立 fixture 与纯文档准备可并行，但本轮按用户要求串行执行。

## Implementation Strategy

先实现并独立验证 US1，再处理补采和安全保护；任务中的适配、迁移和测试路径已在原料卡第 11 节逐项列明。不能改动受保护的 `storage.py`、`storage_mysql.py`、`projection.py`、公共契约或已有黄金测试。

## 实施中追加的实际文件与原因

用户要求持续完成 B01；实现过程发现可靠缺口和证券名单无法由已发布行情范围推导，增加以下文件并记录范围变化：

- `sql/002_scanner_gaps.mysql.sql`、`sql/003_scanner_universe.mysql.sql`：独立新库中的缺口及证券名单表；用户已分别应用。
- `src/quant_sys/market_prepare_cli.py`、`src/quant_sys/cli.py`、`src/quant_sys/transport.py`：名单刷新、有限请求和大名单有界连接。
- `src/quant_sys/scanner_cli.py`：保留两个扫描器默认只扫描已准备行情的行为，避免把证券名单等同已准备行情。
- `tests/test_market_prepare_cli.py`、`tests/test_scanner_market_source.py`、`tests/test_mysql_scanner_source_integration.py`：离线和独立 MySQL 回归。
- `README.md`：更新名单与运行说明。

以上文件曾超出原卡第 11 节；2026-11-07 根据用户“没问题，继续吧”的收尾授权补全清单。没有据此扩展业务范围；不以当前普通 Git diff 证明此前受保护文件未改。

## 2026-11-07 收尾任务（承接已批准的实施，非新一轮功能）

- [x] T015 在 `tests/test_scanner_market_source.py` 追加上市区间/停牌/未知状态同流程及重启补采测试；追加原始价与因子同时修订、qfq 数值相同仍更新三轨的回归。保留已有断言。
- [x] T016 逐项核对原卡第 11 节文件，收敛验收报告为 `docs/reports/B01-acceptance-report.md`，同步路线图、STATUS 和交接；复验门禁及独立 MySQL。

本任务清单引用和实施路径以原料卡第 11 节的逐文件表为准，覆盖 T001–T016；原 `B01-scanner-market-data-acceptance.md` 改名保留全部历史，不并存重复报告。

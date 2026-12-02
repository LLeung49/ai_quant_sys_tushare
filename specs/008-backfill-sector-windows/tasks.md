# Tasks：C06-M01 一、二级行业 61 日窗口

**状态：强制软停等，尚未编码。** 输入：spec、plan、修订后的 C06-M01 原料卡。

## Phase 1：事实与 Harness

- [ ] T001 在实施前只读核对正式库目录、61 日历、现存 `trade_sector_daily`、共享请求进程和不变量；结果写入 `docs/reports/C06-M01-sector-windows-acceptance.md` 的前置证据，不新建额外研究报告。
- [ ] T002 [P] 在 `tests/fixtures/c06/sector_windows.json` 固定两层目录、61 日历、完整/缺日/空源/成员 partial/错误来源样本。
- [ ] T003 [P] 在 `tests/morning_conference/test_sector_windows.py` 先写失败测试：preview 零网络零写库、61 日推导、目录全纳入、分层 readiness、空源、partial、守恒和来源隔离。
- [ ] T004 [P] 在 `tests/integration/test_sector_windows_mysql.py` 先写独立测试库 DDL、幂等、rollback、NULL、范围外保留和旧 SQL 回读测试。

## Phase 2：分层窗口服务

- [ ] T005 在 `src/morning_conference/sector_rotation/sector_market_data.py` 增加分层窗口命令/执行上下文、qfq 交易日推导、31+134 目录冻结、最大 10,065 键审计分母和 preview。
- [ ] T006 在同一服务实现逐行业 `sw_daily` 对账：完整 61 日才可发布，空源/未发布目录记录稳定 gap，结构/身份冲突停止整批。
- [ ] T007 在同一服务批量复用 C05 PIT 成员与 C01 qfq 统计，保持半开规则、NULL、不填平盘和 partial 原因。
- [ ] T008 在同一服务实现 execute 单事务 upsert、回读、失败 rollback、幂等和一级/二级 readiness。
- [ ] T009 在 `scripts/backfill_c06_sector_windows.py` 增加显式 preview/execute CLI，默认 preview，拒绝隐式全量和非 2026-11-19 锚点范围。

## Phase 3：验证与真实有限联调

- [ ] T010 运行 Inner Harness 和独立 MySQL；修复失败，不放宽断言。
- [ ] T011 运行全量离线、适用 Ruff/format、git diff check，并核对白名单无缺无多。
- [ ] T012 在明确真实执行开关和共享预算下，有限请求两层行业窗口；记录请求/重试、事务前后计数、首尾日和分层缺口，网络失败不判成功。
- [ ] T013 在 `docs/reports/C06-M01-sector-windows-acceptance.md` 写六项证据并更新 `docs/STATUS.md`；不运行 C07，不自动进入下一切片。

## 白名单与约束映射

| 原料卡白名单 | 任务 |
| --- | --- |
| `src/morning_conference/sector_rotation/sector_market_data.py` | T005–T008 |
| `scripts/backfill_c06_sector_windows.py` | T009 |
| `tests/fixtures/c06/sector_windows.json` | T002 |
| `tests/morning_conference/test_sector_windows.py` | T003、T010 |
| `tests/integration/test_sector_windows_mysql.py` | T004、T010 |
| `docs/reports/C06-M01-sector-windows-acceptance.md` | T001、T012–T013 |

SpecKit 文档和项目要求的 `docs/STATUS.md` 是流程记录。白名单 6/6 覆盖，缺 0、多 0。T005/T009 落实业务输入与 preview；T006/T012 落实 TuShare 直接数据和共享请求预算；T007 落实 PIT/NULL；T004/T008 落实旧表、事务和正式库保护；T003/T010/T013 落实离线与六证据。未触碰 C07、二级之外分类、全历史、C01/C05 公共接口、DDL 新表、旧库、提交或部署。

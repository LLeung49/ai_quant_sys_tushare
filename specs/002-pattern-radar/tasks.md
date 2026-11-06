# Tasks: B02 迁移形态选股雷达

**Input**: [spec.md](spec.md)、[plan.md](plan.md)、[research.md](research.md)、[data-model.md](data-model.md)、[contracts/pattern-radar.md](contracts/pattern-radar.md)。
**状态**: 用户回复“继续”确认任务后实施；T001–T015 完成，有限范围六项证据 DoD PASS（2026-11-07），待 Review/提交。证据见 `docs/reports/B02-acceptance-report.md`；真实全市场和外部准入未验收。

## Phase 1: Setup

- [x] T001 核验 `src/quant_sys/scanner_market_source.py` 的 B01 读取/名称/范围签名及固定旧 commit；在 `specs/002-pattern-radar/research.md` 记录源码 SHA、现有差异及已有基线 7 passed。
- [x] T002 生成 `specs/002-pattern-radar/spec.md`、`plan.md`、`data-model.md`、`contracts/pattern-radar.md`、`quickstart.md`、`checklists/requirements.md`；校准 `docs/raw-materials/b02-pattern-radar.md` 的真实依赖和逐文件清单，记录无需新增业务裁决。

## Phase 2: Foundational

- [x] T003 在 `tests/fixtures/pattern_radar_bars.json` 保存合成 OHLCV、固定旧版预期和 commit/source SHA 溯源；在 `tests/test_pattern_radar.py` 读取 fixture，不依赖网络；保持已有黄金摘要只读。

## Phase 3: US1 - 读取行情并运行保留算法 (P1，MVP)

**Independent Test**: 一只 A 级合成标的及一只 45 根不足样本，实际扫描数 1；无命中与不能计算分别可见。

- [x] T004 [US1] 在 `tests/test_pattern_radar.py` 增加 59/60/120 根、缺目标日、无行情、未知类别/名称、复权锚点/日期/有限值、去重及无命中测试；必要的失败样本必须先于实现。
- [x] T005 [US1] 在 `tests/test_pattern_radar.py` 补严格 5%（前 DIF -20、近 DIF -19）、略高于 5%、近零/非有限 DIF、10 种形态及共振边界，实际运行锁定 TA-Lib，与 fixture 旧结果逐字段对照。
- [x] T006 [US1] 按失败证据最小修改 `src/quant_sys/pattern_radar.py` 和 `src/quant_sys/scanner_windows.py`：请求/窗口验证、类型及旧形态函数；不重写算法，不改 B01 存储和投影。保留现有结果并补记 PatternDetection 显示所需 close/change_pct/macd。

## Phase 4: US2 - 兼容 CSV 与导出过滤 (P2)

**Independent Test**: A/B/C 阈值和股票/ETF 分组文件、14 列/BOM、排序/空字段符合固定旧版。

- [x] T007 [US2] 在 `tests/test_pattern_radar.py` 先补 A/B/C、量比 0.3/1/1.5、强形态 200、涨跌幅 ±9.9%、ST/st 与混合大小写差异、排序、无候选不新建、无背离/无形态留空及类别近似差异样本。
- [x] T008 [US2] 在 `src/quant_sys/pattern_radar.py` 按失败样本修正过滤/CSV 行为，恢复旧大小写语义；若已有规则通过则不重写。输出候选过滤不得删除中间信号。

## Phase 5: US3 - 中文展示及使用入口 (P3)

**Independent Test**: 临时 SQLite 经中文脚本输出分类信号/数量、跳过原因和本次文件；不触发提供方请求。

- [x] T009 [US3] 在 `tests/test_pattern_radar_cli.py` 先补股票/ETF 三组展示、共振与单信号排序、单组显示前 30 而统计计全部、旧价格/涨幅/量比/背离/形态字段、默认范围/日期、未知名称及导出错误测试。
- [x] T010 [US3] 在 `src/quant_sys/scanner_cli.py` 的 pattern 分支恢复 T009 的终端语义，并安全处理文件写入失败；保留 macd 分支和现有命令选项。
- [x] T011 [US3] 核验 `src/pattern_detection/9-形态选股雷达.py` 薄入口；在 `tests/test_pattern_radar_cli.py` 用安装环境和临时库执行实际脚本并检查退出码，不靠 sys.path 注入或真实凭据。

## Phase 6: Polish & Cross-Cutting

- [x] T012 依 `specs/002-pattern-radar/quickstart.md` 执行专属、原有算法摘要/消费者、B01 完整回归、冻结 uv、Ruff、基础 CLI 和前端构建；在 `docs/reports/B02-acceptance-report.md` 记录实际退出码、未配门禁及外部未验项，不预填 PASS。
- [x] T013 在 `docs/reports/B02-acceptance-report.md` 汇总六项证据，迁入 `docs/reports/B02-pattern-radar-acceptance.md` 的既有历史后删除旧命名文件，逐项核对本清单；不重复保留两份当前报告。
- [x] T014 更新 `README.md` 的雷达用法、`docs/raw-materials/b02-pattern-radar.md` 与 `docs/raw-materials/README.md` 的切片状态；仅在六证据满足时标完成。
- [x] T015 更新 `docs/STATUS.md`、`docs/session-handoff.md` 与本 `specs/002-pattern-radar/tasks.md`，记录实际基线、范围、测试/人工项和下一候选 B03；输出四维 Review 和复制可执行验证命令。

## Dependencies & Execution Order

T001–T002 → T003 → US1（T004–T006）→ US2（T007–T008）→ US3（T009–T011）→ T012–T015。先生成旧结果 fixture，再围绕缺口写失败样本，最小修复；对于已实现且通过的行为保留实现，仅补证据。用户要求串行，因此本轮不分派代理、不并行改同一文件。

## Parallel Opportunities

US1 算法测试与 US3 CLI 测试在文件层面可分开编写，但后者依赖显示字段，当前按序执行；同文件上的 US1/US2 不并行。可并行运行独立只读检查，无需并行开发。

## Implementation Strategy

MVP 为 US1：有效行情产生可解释信号、无效行情单列。接着完成 CSV 保留格式，再恢复终端。已有 200 组旧版摘要及 `tests/test_scanner_services.py`、`tests/test_scanner_end_to_end.py` 只执行，不改变已有断言；完整 pytest 同时覆盖 B03 共享消费者。

## 原料卡第 11 节交付物对照（100% 路径约束）

| 文件路径 | 任务 |
| --- | --- |
| `src/quant_sys/pattern_radar.py` | T006、T008 |
| `src/quant_sys/scanner_windows.py` | T006 |
| `src/quant_sys/scanner_cli.py` | T010 |
| `src/pattern_detection/9-形态选股雷达.py` | T011 |
| `tests/test_pattern_radar.py` | T003–T005、T007 |
| `tests/test_pattern_radar_cli.py` | T009、T011 |
| `tests/fixtures/pattern_radar_bars.json` | T003 |
| `README.md` | T014 |
| `docs/reports/B02-acceptance-report.md` | T012–T013 |
| `docs/reports/B02-pattern-radar-acceptance.md` | T013（迁入新报告后删除） |
| `docs/raw-materials/b02-pattern-radar.md` | T002、T014 |
| `docs/raw-materials/README.md` | T014 |
| `docs/STATUS.md` | T015 |
| `docs/session-handoff.md` | T015 |
| `specs/002-pattern-radar/spec.md` | T002 |
| `specs/002-pattern-radar/plan.md` | T002 |
| `specs/002-pattern-radar/research.md` | T001 |
| `specs/002-pattern-radar/data-model.md` | T002 |
| `specs/002-pattern-radar/contracts/pattern-radar.md` | T002 |
| `specs/002-pattern-radar/quickstart.md` | T002、T012 |
| `specs/002-pattern-radar/checklists/requirements.md` | T002 |
| `specs/002-pattern-radar/tasks.md` | T015 |

禁止触碰旧库、提供方、板块和新策略；不修改 pyproject.toml、uv.lock、CI、B01 公共存储/投影或黄金摘要。`.specify/feature.json` 仅为本地忽略的工具指针，不是共享业务交付。

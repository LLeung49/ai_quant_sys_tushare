# C15-M01 任务清单：每日流程进度与日志

**状态：T001–T020 已完成离线实施与验证；真实日更留待用户自行执行。** 使用 `SPECIFY_FEATURE_DIRECTORY=specs/c15-m01-improve-daily-progress`、`SPECIFY_FEATURE_NO_PERSIST=1`，不改共享指针。核心代码只允许 `scripts/daily_local.py` 与 `src/pattern_detection/9-形态选股雷达.py`。不自动 commit/merge/push。

## 基础准备

- [x] T001 核对 `docs/raw-materials/c15-m01-improve-daily-progress.md`、`scripts/daily_local.py` 及 `src/pattern_detection/9-形态选股雷达.py` 的调用与输出，在 `docs/reports/C15-M01-daily-progress-acceptance.md` 记录用户收紧范围与原始日志事实；不运行真实日更或访问数据库/网络。
- [x] T002 在 `tests/scripts/test_daily_local.py` 和 `tests/pattern_detection/test_pattern_radar_io.py` 建立假服务、时钟及 TTY/non-TTY 捕获，不接真实数据库、来源或用户输出目录。

## US1：C03 候选摘要与真实进度（P1）

独立验收：292 条合成候选的两份 CSV 与原行为一致，C15 显示摘要、独立 C03 保留详细输出；进度计数反映真实终态。

- [x] T003 [US1] 在 `tests/pattern_detection/test_pattern_radar_io.py` 先测试 195 股票与 97 ETF 合成候选：详细/摘要两模式 CSV 行数、列、内容、顺序一致，按类型和等级计数，摘要不逐只打印。
- [x] T004 [US1] 在 `tests/pattern_detection/test_pattern_radar.py` 测试空候选、单类型、CSV 写入异常和 C03 独立入口默认详细输出兼容；失败、返回值及路径不变。
- [x] T005 [US1] 在 `src/pattern_detection/9-形态选股雷达.py` 将候选展示控制与 CSV 导出分开；内部默认保留详细输出，C15 可选择摘要，不改筛选或排序。
- [x] T006 [US1] 在 `tests/scripts/test_daily_local.py` 先测试 C15 的 C03 观察器在 TTY/non-TTY 的真实逐证券计数、关闭与正常/异常/KeyboardInterrupt 传播，所有终态恰好推进一次。
- [x] T007 [US1] 在 `scripts/daily_local.py` 接入已有 C03 观察器并请求摘要展示，在 finally 关闭；保留质量、跳过/失败、CSV 和报告路径。

## US2：行业批次与步骤摘要（P1）

独立验收：31 批处理产生正确 complete/partial/失败进度；重复覆盖仅压缩显示，不减少检查。

- [x] T008 [US2] 在 `tests/scripts/test_daily_local.py` 先测试 31 个原计划批次（29 partial、2 complete），TTY 单行、非 TTY 开始/每 10 批或 60 秒/结束普通行，无 ANSI 或回车污染；不得显示长计划和逐批正常代码。
- [x] T009 [US2] 在 `tests/scripts/test_daily_local.py` 覆盖 `source_empty` 批次单行业复试、隔离和缺失：复试不增加原批次分母，单行业缺口及两已知隔离代码仍可见；全局失败停止，业务调用顺序和次数不变。
- [x] T010 [US2] 在 `tests/scripts/test_daily_local.py` 测试行业异常、中断、进度结束/关闭、非零退出及已提交范围提示；`partial` 不冒充 complete，进度完成不冒充业务成功。
- [x] T011 [US2] 在 `scripts/daily_local.py` 为行业计划和批次添加私有显示逻辑，汇总原批次 complete/partial，异常隔离、缺口、窗口信息与真实失败保留；不改底层事务/调用。
- [x] T012 [US2] 在 `tests/scripts/test_daily_local.py` 测试全链相同三轨覆盖去重、变化或错误即时显示、单步至少显示一次；断言原 `check_market` 每步调用不减少。
- [x] T013 [US2] 在 `scripts/daily_local.py` 实施覆盖摘要去重与步骤标识；严格保留所有覆盖门槛、原执行顺序和业务结果。
- [x] T014 [US2] 在 `tests/scripts/test_daily_local.py` 测试短期一级/二级开始与结束提示、第二层失败和第一层已提交；C04 仅有开始/完成摘要，无假实时条。
- [x] T015 [US2] 在 `scripts/daily_local.py` 编排层增加 C08 层级阶段提示，保留 C07/C08/C10 的结果、质量原因和运行 ID；不调用 C04 非实时观察器。

## US3：兼容、回归与记录（P1）

独立验收：库存预演与 ETF 映射的已有输出、调用/失败语义不变；不改变用户指定的禁改文件。

- [x] T016 [US3] 在 `tests/scripts/test_daily_local.py` 对照 `--inventory-preview` 既有 `只读库存预演: ` 前缀及完整 JSON；默认纯计划不连接库或来源，不向 stdout 混入进度。
- [x] T017 [US3] 对照 `scripts/build_sector_etf_map.py` 和 `tests/morning_conference/test_sector_etf_mapping.py` 的既有 JSON/digest 测试，确认未修改映射工具及其输出；不新增映射工具代码修改。
- [x] T018 [US3] 在 `tests/scripts/test_daily_local.py` 对照相同 fixture 的 provider/DB 请求次数与顺序、业务结果、异常/退出码、报告路径和 stdout/stderr，不添加网络请求或写库。
- [x] T019 运行 C03 与每日入口专项、`.venv/bin/pytest -q`、适用 Ruff、`npm test --prefix web`、`npm run build --prefix web`；在 `docs/reports/C15-M01-daily-progress-acceptance.md` 记录真实结果和警告，不运行真实日更。
- [x] T020 更新 `README.md` 与 `docs/STATUS.md`，说明 C15 汇总、C03 独立展示、partial 和输出兼容；报告未实测范围，不自动 commit/merge/push。

## 依赖和对照

T001–T002 → US1 T003–T007 → US2 T008–T015 → US3 T016–T018 → T019–T020；测试先于对应实现。同一入口/测试文件共享，不建议并行写入。MVP 为 US1 的 C03 摘要与真实进度。

- **齐**：原料卡中的每日入口、C03、对应测试、报告、README、STATUS 和规格目录均有任务。
- **按用户要求收窄**：原料卡原列的 `scripts/build_sector_etf_map.py`、`macd_pool.py`、`short_term_rotation.py` 可选修改已排除；C04 内部文件也明确不修改。映射现有输出仅作兼容验证。
- **缺/多**：无已确认交付文件遗漏；无超出用户收紧范围的核心业务代码文件。
- **约束映射**：CSV/独立入口 T003–T005；C03 真实进度 T006–T007；行业复试/partial T008–T011；覆盖门槛 T012–T013；C04/C08 T014–T015；JSON/业务守恒 T016–T018；离线门禁与文档 T019–T020。

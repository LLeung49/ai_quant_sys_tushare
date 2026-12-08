# C15-M01 实施计划

**分支** `codex/c15-daily-progress`；**状态** 任务清单待审阅。采用 Python 3.11、项目已锁定 tqdm，无新依赖。用户在原料卡审阅后明确收紧文件范围：本计划仅改两处核心代码，不修改 ETF 映射、C04、C08 或 C10 内部模块；此范围取代原卡中可选的其他模块修改。

## 现状和设计

用户日志中 C03 输出 292 条逐标的候选；`scan_pattern_radar()` 调用的 `export_candidate_pool()` 既写 CSV 又打印明细。将“展示明细”与“生成并保存相同 CSV”分离，增加只供内部调用的可选展示控制，默认保持 C03 独立入口当前行为；C15 调用摘要模式，输出类型/等级计数及实际路径。输出操作异常仍沿用现有失败语义，不改变扫描本身。

C15 复用 C03 已有 `_new_pattern_radar_progress(sys.stderr)`，实际逐证券推进；以 `try/finally` 关闭并保留异常。C04 的 `_notify_progress` 是完成后回放，C15 不接入它作为实时条，也不修改该模块，仅保留开始/完成摘要。

在 `daily_local.py` 添加私有、轻量的显示逻辑：全链每个步骤仍调用原 `check_market`，对相同覆盖仅首次展示、变更或错误即时展示；单步至少展示一次。行业执行路径只输出计划批数/窗口/隔离摘要，按冻结计划批次汇总 complete/partial；复试作为原批次内部处理且不重复推进；异常与缺失另行披露。TTY 可复用现有 tqdm，非 TTY 开始/每 10 批或 60 秒/结束普通行，确保真实状态与退出语义。

C08 一级/二级开始与完成直接在 `daily_local.py` 添加；C07/C10 的原有结果、质量及运行信息保持。现有 `--inventory-preview` 的前缀加 JSON 格式不变；独立 `scripts/build_sector_etf_map.py` 与其 JSON/digest 完全不修改。

## 文件与边界

| 路径 | 计划 |
| --- | --- |
| `scripts/daily_local.py` | 编排层摘要、C03 进度接线、行业批次展示、C08 层级提示 |
| `src/pattern_detection/9-形态选股雷达.py` | 内部展示控制与完整 CSV 导出分离，默认独立入口兼容 |
| `tests/scripts/test_daily_local.py` | 假服务/进度/时钟与真假 TTY、批次复试、失败中断、覆盖与 JSON 兼容 |
| `tests/pattern_detection/test_pattern_radar.py`、`tests/pattern_detection/test_pattern_radar_io.py` | 摘要/原详细展示和 CSV 行列、排序及内容对照 |
| `docs/reports/C15-M01-daily-progress-acceptance.md`、`README.md`、`docs/STATUS.md` | 验收证据及使用说明 |
| `specs/c15-m01-improve-daily-progress/` | 规格、计划与任务；不改共享指针 |

明确禁止修改 `scripts/build_sector_etf_map.py`、`src/morning_conference/sector_rotation2/macd_pool.py`、`src/morning_conference/sector_rotation2/short_term_rotation.py` 和 `src/pattern_detection/10-MACD全市场扫描选股.py`。不改数据库、网络请求、交易数据、web 或任何现有业务输出对象。

## 顺序与质量门禁

先完成 C03 输出/CSV 和每日入口的离线测试，再实施相应代码；随后覆盖 31 批、复试与失败中断、重复覆盖、单步和 C08 层级提示。分别断言 TTY 和非 TTY 输出，捕获 stderr/stdout 与原 inventory 前缀/JSON，验证独立 C03 默认行为；ETF 映射工具输出通过现有离线测试保持兼容，但本卡不修改它。

对照相同 fixture 的 provider/DB 调用顺序、次数、原业务返回对象、退出码、保存文件及字节/行列顺序；已有安全脱敏与 partial 信息保持。测试使用 mock/fake，默认离线；最终 `.venv/bin/pytest -q`、适用 Ruff、`npm test --prefix web`、`npm run build --prefix web`。不运行真实日更或写库；任务审阅通过后才执行一致性分析和编码。

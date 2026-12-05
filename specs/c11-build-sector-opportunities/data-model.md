# C11 输入与结果模型

无新物理表；原料卡第 7.1 节旧 `research_candidate_snapshot` DDL 仅为旧版对照，不执行、不映射为本项目现存表。

- 查询：`as_of_date` 必填 ISO 日期；`sector_level` 为 1 或 2、默认 2；`source_stage` 为 `tushare` 或 `akshare_baseline`、默认 tushare；`sector_name` 可空，非空精确匹配。
- 上游中期：`sector_rotation_sector_daily_snapshot`，日期、层级、名称、模型 `v1`、来源及 run_id；`score_eligible`、`coverage_status`、`lifecycle_state`、`phase_confirmed`、`phase_confidence`、`participation_score`、`rank_change_5d`、`composite_score`。唯一键含日期、层级、名称、模型和来源。
- 上游短期：`sector_rotation_short_term_daily_snapshot` 同身份维度，模型 TuShare `v2_short_term_pit_v1`、基线 `v2_short_term`；`score_eligible`、`coverage_status` 与可空逗号分隔 `short_term_labels`。匹配两个输入的 `sector_rotation_run_log` 必须成功且日期、层级、模型、来源及 run_id 全等。
- 单行业结果：`sector_name: str`、`sector_level: int`、`candidate_status: str | null`、`candidate_score: float | null`、`feature_json: object`、`reasons_json: list[str]`、`risk_flags_json: list[str]`、`availability: available|partial|not_available`、质量原因。不可计算项 `candidate_status` 为 null，不填 neutral。
- 截面结果：请求日期/层级/来源、模型名、两个实际成功 run_id（缺失为 null）、`availability`、`opportunities`、有效/受限/不可用计数和原因。C07 无成功输入或 C08 无成功输入时顶层 not_available；仅部分行业缺失/质量受限为 partial；完全可用为 available。
- 不是数据库记录：不生成 ID、创建时间、回填/实时模式或执行时间；输入快照被重算时相同请求的结果可能变化。

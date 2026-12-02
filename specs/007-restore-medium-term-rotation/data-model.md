# C07 数据模型

## MediumTermRotationQuery

as_of_date: date（必填）；sector_level: 1|2；source_stage: akshare_baseline|tushare；model_version: v1。交易日窗口、PIT 成员、run_id、配置哈希和输入指纹均由系统推导。

## ModelConfig v1

min_cross_section=20；min_coverage_ratio=0.80；phase_enter_threshold=0.25；phase_hold_threshold=0.10；score_minimum_weight=0.60；score_weights 固定为 0.45/0.25/0.15/0.15。任何参数改变必须使用新 model_version。

## MediumTermSectorRow

身份：as_of_date、sector_level、sector_name、model_version、run_id、source_stage。事实与覆盖：membership_asof_mode、coverage_ratio、coverage_status、data_source、source_observed_at。特征：rs_5/20/60、均线距离/斜率/加速度、量能和参与度。评分：五类分数、base/composite score、rank。状态：phase_raw/confirmed/age/changed/confidence、rank_change、top10_days、Lifecycle 六字段。所有无法证明的数值可空，缺失不使用 0。

## RunLog

run_id 主键；日期、层级、版本、配置哈希、来源阶段、上游最大日期、状态、开始/结束时间、有效/跳过数、错误摘要。状态只允许 running/succeeded/failed。

## 物理约束

快照唯一键保持 (as_of_date, sector_level, sector_name, model_version)，并以 source_stage 作为版本/来源隔离的强审计条件；若同一 model_version 可能跨来源，目标唯一键必须包含 source_stage，防止互相覆盖。最终 DDL 在任务 T003 物理核对后采用不会跨源覆盖的方案。API 只读 succeeded 运行，历史严格按日期升序且不跨来源。


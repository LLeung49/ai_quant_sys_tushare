# C11 决策与依据

- **规则**：固定旧 `labels/rules/confidence` 与同输入离线 fixture 是算法基准；用户明确不拉真实 AKShare 历史。旧聚合逻辑遇缺 v2 默认 `none` 的问题由质量门禁处理，不能作为证据充足。
- **存储**：用户明确只读内存组合；保留旧 `research_candidate_snapshot` 的物理 DDL 作为原料卡对照，不建表、不写日志，不宣称有持久化结果或稳定 ID。
- **来源**：C07 v1 与 C08 TuShare `v2_short_term_pit_v1` 的当前物理表及成功日志为事实，按来源、模型、日期、层级和 run_id 检查；不隐式采用旧 v2 名称。
- **质量**：中期或短期无成功运行是 `not_available`；有效记录的空标签为 `none`；部分行业无行或不合格为 `partial` 并逐项说明；不将部分缺口补零。
- **客户端**：现有驾驶舱候选 schema 要求持久 ID 和 snapshot_mode；本切片不造假 ID 或声称现有 C14 客户端能解析。旧 GET 路径保留，响应明确只读临时结果。
- **文件尺度**：规则与组合合并成 `sector_opportunities.py`，保留现有项目代码组织与 API 模块，不复制旧研究工作台及写入口。

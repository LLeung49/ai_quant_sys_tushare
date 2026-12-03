# C08 短期接口与页面契约

统一前缀 `/api/v1/sector-rotation/short-term`；每条接口显式限定 level 1/2、model_version、source_stage，拒绝来源/模型混合。

| 路径 | 输入 | 输出与边界 |
| --- | --- | --- |
| `/available-dates` | level、model_version、source_stage | 只返回存在 succeeded 短期快照的日期，不把空日志当快照 |
| `/snapshot` | as_of_date 与范围字段 | sectors、meta、availability、coverage_notes；无快照 404 `SHORT_TERM_SNAPSHOT_NOT_FOUND` |
| `/history` | sector_names 重复参数 1–5、start_date/end_date 与范围字段 | points/meta；空历史404 `SHORT_TERM_HISTORY_NOT_FOUND`；倒置日期与第6行业拒绝 |
| `/leaders` | as_of_date、范围、labels、min_intensity | 可评分且有标签或非 none 强度；标签 OR、强度有序过滤 |

meta 包含旧 run_status、field_version、source_max_trade_date、eligible/skipped、四 KPI及行业名单，另含 source_stage、availability、coverage_notes。未知 KPI/名单为 null，有充分证据但零命中为 0/空列表。错误统一 `{error:{code,message,details,request_id}}`，不暴露凭据或原始 SQL。

页面在既有中期/短期导航中提供日期、层级、来源、标签过滤、四 KPI、热力图点击和行业历史；未知、空结果、网络错误分别可辨识；未完成抽屉显示依赖提示。

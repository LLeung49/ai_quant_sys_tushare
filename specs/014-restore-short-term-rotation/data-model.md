# C08 数据模型

- **短期命令：** `as_of_date: date` 必填；`sector_level: Literal[1,2]` 必填；`source_stage: Literal[akshare_baseline,tushare]` 必填；`model_version: str | None`，来源与版本组合不匹配拒绝。默认预览，显式执行才持久化。
- **输入窗口：** 目标日及以前 70 个真实交易日、同源行业行情；未到70日或目标日无行的行业不可输出伪排名。目标日有效成员由 C05 半开区间与上市区间求交；观测晚于目标记 partial。
- **短期快照：** 物理表列、类型、可空性、索引与五列唯一键以原料卡 §7.1 的完整目标 DDL 为准；`rs_5` 可空，日期、层级、行业、模型、来源标识不可为空；运行日志复用 C07 的 `source_stage`、`input_fingerprint` 等必填列。字段和精度以该 DDL 原文为准，不由对象字段代替。
- **指标：** 收益、RS、广度和覆盖率是小数比例；分数范围 [-1,1]，连续天数为 0–5 或 NULL；零或未知分母、未知涨跌停和证据不足必须是 SQL NULL/JSON null，不是 0。
- **运行状态：** 默认 preview 不写；执行前比较实际输入及指纹；运行日志先 running，快照与 succeeded 同事务；失败回滚快照并标 failed，读取仅查询 succeeded。
- **输出：** 行业结果、可用性 available/partial/not_available、原因和 eligible/skipped/total 计数；KPI 未知为 null，已验证无命中才为 0。

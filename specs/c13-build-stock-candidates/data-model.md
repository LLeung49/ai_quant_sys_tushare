# C13 输入与结果模型

不新增物理表。旧 `research_candidate_snapshot` 的 DDL 见已审阅 C11 原料卡，仅供物理对照，不执行或写入。

- **请求**：`as_of_date` ISO 日期必填；`level` 1 或 2、默认 2；`source_stage` `tushare|akshare_baseline`、默认 tushare；`sector_name` 可空且精确；`strategy_type` 默认 `stock_trend`，拒绝 `stock_repair`。
- **行业机会**：C11 由同一只读一致视图中的 C07 v1、C08 对应源模型及成功运行组合；只处理 `feature_json.playbook=trend_follow`；行与截面 `availability` 必须保留。
- **成员/资格**：`trade_sw_member_history` 的 `classification_version/stock_code/l1_code/l2_code/in_date/out_date/source_observed_at`，半开区间；结合 `trade_sw_industry` 验证行业代码和层级。上市/停牌/交易资格分开记录 `confirmed|unknown|excluded` 与来源；名单观察晚于历史日不得说已证明 PIT。已确认停牌证据来自 `trade_security_daily_suspension`。
- **行情**：股票 `trade_stock_daily_qfq` 的 date/OHLC/volume/amount、来源、`rebuild_validation_status` 和 `adjustment_asof`；行业 `trade_sector_daily` 的 date/sector_code/close/data_source/coverage。目标日与历史截面不晚于各自计算日，无法对齐或混锚不构造特征。
- **持续性历史**：每个历史日行业内 `rr_5` 的 `_signed_percentile`、修正分位 `signed+0.5`、目标股票、历史日及该日成员/质量；最多最近 10 个可证明有效日，至少 6 日；旧和修正统计分开记录。
- **候选**：代码、可空名称、行业、层级、`candidate_status: risk_watch|hot_leader|trend_pullback|trend_leader|null`、`candidate_score: float|null`、`rank_in_sector: int|null`、`feature_json`、`reasons_json`、`risk_flags_json`、`availability: available|partial|not_available` 与质量原因；证据不足无可用分数。身份未知不能造成员或 ID。
- **响应**：请求日期、来源、层级、C11 运行上下文、行业及整体可用性、`candidates`、有效/partial/不可用/跳过数及来源限制；不包含伪持久化 ID、历史 mode 或执行时间。

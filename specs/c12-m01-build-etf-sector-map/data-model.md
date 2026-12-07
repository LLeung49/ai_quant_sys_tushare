# 数据与状态

- 命令：`as_of_date: date` 必填；`execute: bool = false`。目标日必须是本地实际可验证的已完成交易日；不能由日期输入推断已发布。
- 输入：按来源核验 ETF 和二级行业收盘、日期与质量；ETF `adjustment_asof` 不为空且同一窗口一致；行业不适用锚点标 `not_applicable`，适用但缺失标 `unknown`。
- 有效回归：`sample_count>=50`，近 60 个连续共同收益；corr、beta、r_squared、residual_vol、sector_fit_score 全为有限数，结果按分数/R²降序及代码升序最多 3 条；低置信可入映射但下游 blocked。
- 映射事件：旧物理表完整字段与索引见 `docs/raw-materials/c12-build-etf-candidates.md` 的 DDL；`sector_level=2`、`mapping_type=return_exposure_derived` 或行业失败事件，`source_provider=price_source=tushare_local_sw2_etf_v1`。目标日起有效，下一事件前一日失效，当前无后继时 `effective_to=NULL`。
- 预演审计：目标日、输入范围、名单质量与跳过、拟写映射及失败数、既有事件和影响、ETF/行业各自物理来源及锚点；执行前复核范围，发生实质变化则停止。无映射表与现有表不兼容分别报告。

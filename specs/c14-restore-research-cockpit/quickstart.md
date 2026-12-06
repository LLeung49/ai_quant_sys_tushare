# C14 验证计划（NOT_RUN）

1. 离线 `npm test --prefix web`：固定三种响应，覆盖请求参数、早退缺 counts、partial/空/错误、质量原因、错序、全部行和抽屉身份；mock 拒绝非 GET 与旧路径。使用现有依赖。
2. `npm run build --prefix web`、`.venv/bin/pytest -q`：记录真实输出与警告，确保中短期/MACD 和既有接口回归。
3. 只读使用本机 C07/C08/C11–C13 既有 2026-12-01 至 12-03 数据，不联网补行情；复核独立入口、行业详情、日期/层级与真实 partial/不可用、股票和可证实行业抽屉。
4. 正式库没有 ETF 映射时仅报告真实 ETF 区不可用；用 fixture 验证 ETF 抽屉正向交接，不虚称真实 ETF 候选。桌面端不可用则登记 NOT_RUN 并请用户人工核验。
5. 把真实/fixture/人工证据及限制分别写入 `docs/reports/C14-research-cockpit-acceptance.md`。以上均为后续已批准实施后的验证计划，不代表已运行。

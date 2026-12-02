# C04 实施计划

## 顺序

1. 对照原料卡、技术方案和旧代码/旧表，补齐分时批量与复权口径证据；全量补数过程保持运行、有限请求首次 429 立即停止。
2. 固定旧 blob，复制最小依赖，在隔离环境执行 AKShare 股票、ETF 有限基线；保留旧扫描输出和参数。
3. 用冻结行情和指标构造测试，先测试身份、日期、空值/非有限值、重复、覆盖、来源、量比与 CSV，再实现已确认的最小扫描适配；第三方契约不确定部分不得作为已通过的生产链。
4. 检查股票目标日/前两条有效交易日的数据覆盖及跨请求复权基准；ETF 前复权成品不可用经确认后，使用已有 qfq close 和旧计算。避免假定股/基字段统一或静默降级。
5. 复用既有名单及 qfq，逐证券记录状态；运行离线及独立测试库证据，形成六项验收，明确待 C02 项。

股票批量在两个日期返回唯一、非空样本，但未证明目标名单覆盖、分页、按日跨请求与表中复权锚点一致；ETF 其他前复权成品接口尚未穷尽。本计划不把这些缺口标记通过。服务业务码 429 的具体含义和传输层退避能力须单独核验。

---

# C04-M01 实施计划：进度与日志降噪

## 摘要

在已交付 C04 扫描入口外包裹私有进度观察器：TTY 使用单个 `tqdm` 动态行，非 TTY 使用低频 `macd_progress` 快照。业务算法、数据源、请求、SQL、CSV、JSON 报告和退出语义保持不变。

## 技术上下文

- Python 3.11+，复用现有扫描脚本与 pytest/ruff 基线。
- `tqdm==4.70.1` 已在项目环境中可用；不增加依赖，不修改 `pyproject.toml` 或 `uv.lock`。
- 进度只写 stderr；最终业务摘要继续写 stdout。
- 不引入数据库表、公共进度模块、线程、网络请求或 CLI 参数。
- 默认测试完全离线；真实 TuShare、MySQL、全市场运行仍 NOT_RUN。

## 分层与文件落位

| 层次 | 物理文件 | 责任 |
| --- | --- | --- |
| 入口/观察器 | `src/pattern_detection/10-MACD全市场扫描选股.py` | 私有 Protocol、TTY/Text 后端、终态归类和异常关闭 |
| Inner Harness | `tests/pattern_detection/test_macd_scanner_io.py` | FakeTqdm、FakeTextStream、FakeClock、A/B 结果守恒与输出不变 |
| 规格链 | `specs/004-run-macd-scanner/{spec,plan,research,tasks}.md` | 需求、设计、事实研究与任务审计 |
| 使用说明 | `README.md` | 低频输出和人工 TTY 观察说明 |
| 验收记录 | `docs/reports/C04-macd-scanner-progress-acceptance.md` | 六证据报告 |
| 状态记录 | `docs/STATUS.md` | 实际命令、结果、限制与下一步 |

## 设计红线与 Gotchas

1. 多阶段重复归类：只有最终 result 的映射才能推进观察器，集合断言保证无重无漏。
2. 批量指标失败：按最终证券失败映射计数，不按请求次数推进，不改变 transport 或限流。
3. 输出失败计数失真：CSV/JSON 完成前不发终态；失败关闭观察器且不发虚假 finished。

## 验证策略

先为 progress 参数、TTY/Text 后端、终态守恒和异常关闭编写失败测试，再实现最小观察器；每项任务完成后立即运行对应专项测试。最终执行原料卡第 10 节专项测试、C04 历史回归、Ruff、格式检查和 `git diff --check`。`.specify/feature.json` 必须保持 `specs/008-backfill-sector-windows`。

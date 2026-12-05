# C13 只读趋势个股实施计划

## 范围与技术约束

现有 Python 3.11、FastAPI、MySQL 和 pandas；延续 C11/C12 的单模块 `stock_trend_candidates.py` 与 GET 只读内存组合，无新增依赖。数据、C11、成员及历史在同一连接 `REPEATABLE READ`、`READ ONLY` 一致视图读取；不建表、不写库、不联网、不实时请求 TuShare、不拉 AKShare，不接财务、Repair、交易或页面。

SpecKit 指定 `SPECIFY_FEATURE_DIRECTORY=specs/c13-build-stock-candidates`、`SPECIFY_FEATURE_NO_PERSIST=1`；当前项目无 `.specify/extensions.yml` 和 `.specify/memory/constitution.md`。前置 C02/C05/C06/C11、C12 物理文件与 DDL 已核对。`data_loader.load_short_term_inputs` 会请求上市信息，C13 不复用其联网入口。

## 分步设计

1. 在 `tests/fixtures/c13/legacy_stock_trend.py` 固定旧 config、特征、结构、风险、评分与分类的必要纯函数；记录固定提交/blob。以一致 fixture 逐项比对旧函数，先写失败测试，明确旧 `persistence/structure` 缺失、旧 0.70 阈值不可达及旧加倍分母。
2. 实现用户确认的适配：`alpha_persistence → persistence`、`trend_structure → structure`；每个历史有效日计算该日行业内 `rr_5` 的旧 `_signed_percentile`，转为 `+0.5` 后按 `>=0.70` 统计。`rr_5` 作为短期相对强度历史的用户确认的新实现选择，不冒称旧源码指定。截取最多最近 10 个合法历史日期、至少 6 日，算 `2×count/n−1`；各历史日期使用当时可验证的成员和不晚于当日的行情。
3. 同输入给出固定旧函数与新适配两个结果并单列差异；保留 `score_trend_candidates` 的权重、NaN 处理和风险非空时 `total_weight += 1` 的分母，不能借字段映射改公式或隐式降低质量门槛。
4. `api/repository.py` 最小复用 C11 的同 cursor 成功快照读取，增加按目标日和历史日有界的 C05 成员、C02 qfq、C06 行业和已存在的本地停牌/上市信息读取。`source_observed_at` 不能证明历史点时则记 unknown/partial；禁止将当天成员名单用于历史每一日。名单只作有来源的事实，不以当前名单推断历史上市/可交易。
5. `stock_trend_candidates.py` 做日期、代码、源、复权锚点、共同交易日与缺失校验；明确隔离股票与 ETF、pending，不以默认零替换必要数据。可信涨停连续性缺失则按旧值 bonus 0 并披露；C11 partial 不提升为 available。
6. 在现有 `api/research_router.py` 增加旧路径 `GET /research/stock-candidates`，只支持 `strategy_type=stock_trend`，显式 `snapshot_mode` 422，`stock_repair` 422；不返回伪造 ID、模式或执行时间。请求无成功行业、成员/行情不完整、历史不足与有效空结果分别有可用性。
7. 后续离线规则、API/只读测试和 C11/C12/C09 回归通过后，以只读一致事务核实正式库已有数据与真实接口样本；记录日期、样本、未知、partial、不可用、复权及 source_observed 限制，不做历史补数或任何数据库写入。

## 现有输入与可能限制

`trade_stock_status` 不含旧 SQL 的上市/停牌/可交易列；`trade_security_daily_suspension` 仅有明确停牌证据，缺记录不能证明可交易；本地名单 `list_date` 的观察时间可能晚于目标日，不据此冒称 PIT。历史分位需要多个日期和行业成员横截面，C11 三日快照不代表历史成员或股票行情一定足够。

## 验证与交付

默认离线 `.venv/bin/pytest -q`、C13 专项与 C11/C12/C09 回归，以及适用文件 `.venv/bin/ruff check`；只读本机核验与 fixture 分别记录。旧证据/用户认可的行为变化均写入 `docs/reports/C13-stock-candidates-acceptance.md`。实施前本计划与任务须经用户审阅。

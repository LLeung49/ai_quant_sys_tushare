# C13 任务清单：只读趋势个股候选

**状态：用户已批准；T001–T020 已实施并验证。** 使用显式目录 `specs/c13-build-stock-candidates` 和 `SPECIFY_FEATURE_NO_PERSIST=1`。不建表、不写库、不联网、不接财务或 Repair Alpha；显式旧 `snapshot_mode` 返回 422，不伪造持久 ID。

用户已确认 `alpha_persistence → persistence`、`trend_structure → structure`、signed percentile + 0.5 后与 ≥0.70 比较；保留固定旧最终分数分母。**用户已确认用历史每日 `rr_5` 的行业内 signed percentile 构造持续性**；旧源码没有确定这个窗口。

## 阶段一：基线核对

- [x] T001 物理核对固定提交 `bb0f96d493f6634a08a21750d96bcdd606231926` 的 `config.py`、`trend.py`、`trend_features.py`、`trend_risk.py`、`trend_structure.py` 纯函数及 blob，提取最小离线参考至 `tests/fixtures/c13/legacy_stock_trend.py`，在 `docs/reports/C13-stock-candidates-acceptance.md` 记录来源；不连旧库或拉真实 AKShare。
- [x] T002 核对 `sql/001_market_daily_tables.mysql.sql`、`sql/002_sw_industry_members.mysql.sql`、`sql/003_sector_daily.mysql.sql`、`sql/005_security_daily_suspension.mysql.sql`、`src/morning_conference/sector_rotation2/api/repository.py` 和 `sector_opportunities.py`；在 `docs/reports/C13-stock-candidates-acceptance.md` 记录来源、历史成员和只读限制，不调用实时上市接口。

## 阶段二：US1 趋势规则与内存组合（P1）

**独立验收：** 固定旧纯函数同输入逐项对照；用户已确认的映射和分位修正差异单列，历史或身份不足不可生成可用分数。

- [x] T003 [US1] 先在 `tests/morning_conference/test_stock_trend_candidates.py` 对固定旧函数及新实现在相同 fixture 下比较 5/10/20 日相对收益、行业内 signed percentile、并列与单样本、ER/ADX、MA 结构、shift(1) 突破和回踩。
- [x] T004 [US1] 先在 `tests/morning_conference/test_stock_trend_candidates.py` 对照旧流动性、波动、超涨惩罚、可信涨停 bonus、风险与全部分类优先级，覆盖阈值两侧、缺失/非有限、风险非空时分母额外加完整权重和的行为。
- [x] T005 [US1] 在 `tests/morning_conference/test_stock_trend_candidates.py` 固定旧缺失 `persistence/structure`、signed percentile ≤0.5 与旧阈值 0.70 不匹配的实际输出；分别断言用户已确认的 `alpha_persistence → persistence`、`trend_structure → structure` 和 `signed+0.5 >=0.70` 差异，不能修改旧分数分母。
- [x] T006 [US1] 先在 `tests/morning_conference/test_stock_trend_candidates.py` 以各历史日行业 `rr_5` 排名构造持续性，覆盖 5/6/10 个合法日期、0.70 临界值、3/6 命中 → 0、并列、日期缺口、历史成员变更与目标日成员不可倒灌。
- [x] T007 [US1] 在 `src/morning_conference/sector_rotation2/stock_trend_candidates.py` 合并旧纯函数与用户认可适配，保留行业内相对收益/排名、趋势/结构/风险、字段映射、修正持续性和旧最终分数分母；证据缺失/历史不足不得输出可用分数。
- [x] T008 [US1] 在 `tests/morning_conference/test_stock_trend_candidates.py` 先覆盖目标日和历史日成员半开区间、观察晚到、上市/停牌未知、已确认停牌、目标日缺行、重复日期、不同股票 qfq 源/锚点及未来值；unknown 和 partial 不提升为完整。
- [x] T009 [US1] 在 `src/morning_conference/sector_rotation2/stock_trend_candidates.py` 实现 C11 `trend_follow` 行业、历史成员和本地行情的只读内存组合，隔离股票与 ETF、pending、来源和时点，保留 C11 partial 与资格未知，不因缺涨停证据伪造 hot leader。

## 阶段三：US2 只读 GET 与一致视图（P1）

**独立验收：** API 样本可区分有效空结果、未运行、身份/历史不足和数据源错误；所有查询只读且无实时网络。

- [x] T010 [US2] 先在 `tests/api/test_stock_trend_candidates_api.py` 覆盖 `/api/v1/sector-rotation/research/stock-candidates` 的日期、层级、来源、精确行业、`strategy_type=stock_trend`、无 trend_follow 行业、C11 未运行、partial 和合法空结果。
- [x] T011 [US2] 在 `tests/api/test_stock_trend_candidates_api.py` 验证显式旧 `snapshot_mode` 含空值和 `stock_repair` 均返回 422；不生成 ID、持久 mode、执行时点，不提供自选、决策、Repair 或交易写接口。
- [x] T012 [US2] 在 `tests/api/test_stock_trend_candidates_api.py` 用 fake connection 断言 C11、各历史日成员、C02 qfq、C06 和本地停牌证据在同一 repeatable-read 只读视图中读取；本地文件资格报告独立读取并披露观察时点；任何 INSERT/UPDATE/DELETE/DDL 与外部网络调用均失败。
- [x] T013 [US2] 在 `src/morning_conference/sector_rotation2/api/repository.py` 最小复用 C11 同 cursor 成功快照查询，以有界目标日及历史日读取 C05、C02、C06、`trade_security_daily_suspension` 和已有本地名单证据；不调用 `fetch_stock_listing_intervals` 或任何实时 TuShare，保持 C11/C12 对外语义。
- [x] T014 [US2] 在 `src/morning_conference/sector_rotation2/api/research_router.py` 接入只读 `GET /api/v1/sector-rotation/research/stock-candidates`，仅支持趋势结果、明确 422 参数、返回 `candidates`、质量与来源；缺历史/身份与数据库错误不得伪装正常空候选。
- [x] T015 [US2] 运行 `tests/morning_conference/test_stock_trend_candidates.py`、`tests/api/test_stock_trend_candidates_api.py` 及既有 C11/C12/C09 API 回归；在 `docs/reports/C13-stock-candidates-acceptance.md` 记录固定旧值、确认修正值和差异，不以删除断言掩盖失败。

## 阶段四：US3 正式库有限只读验收（P1）

**独立验收：** 实际样本具备截面、成员和历史可用性证据；数据不足则报告受限，不生成伪候选或请求远程。

- [x] T016 [US3] 用只读一致事务盘点正式库 `ai_quant_sys_tushare` 的已完成交易日、C11 trend_follow、目标日成员、有效行情和可验证历史 `rr_5` 截面；优先检查已知 2026-12-01 至 12-03，记录实际日期和来源，不打印凭据或修改数据。
- [x] T017 [US3] 只读调用 `src/morning_conference/sector_rotation2/api/research_router.py` 的趋势个股 GET，逐样本对账上游运行、成员时点、实际末日、锚点、历史天数、候选及质量；无足够成员/历史时如实返回不可用，不联网补数。
- [x] T018 [US3] 在 `docs/reports/C13-stock-candidates-acceptance.md` 记录各截面的可计算、partial、不可用与上市/停牌 unknown 数量，以及真实/离线证据边界；不以用户此前接受的 C11 三日快照暗示 C13 历史已充分。

## 阶段五：离线回归和文档

- [x] T019 运行 `.venv/bin/pytest -q` 全量默认离线回归，以及对 C13 变更、固定旧 fixture 和测试的 `.venv/bin/ruff check`；将真实命令、结果、警告和局限写入 `docs/reports/C13-stock-candidates-acceptance.md`。
- [x] T020 更新 `README.md` 只读接口、历史持续性和资格限制，更新 `docs/STATUS.md` 的实际证据及下一步；不自动 commit、merge 或 push。

## 依赖与增量

T001–T002 → T003–T009（US1）→ T010–T015（US2）→ T016–T018（US3）→ T019–T020。旧函数及修正差异测试先于实现；US2 依赖规则，US3 依赖离线与接口。不同测试文件可在前置条件满足后并行编写，真实库只读验收串行。

## 与原料卡的三态对照

- **齐：** 固定旧函数、合并后的趋势模块、同事务只读查询、趋势 GET、旧/修正对照、资格/时点测试、真实只读核验及报告均有任务。
- **缺：** 无已承诺业务文件遗漏。实际历史成员、有效日线和持续性是否足够由 T016–T018 证明；不足只能报告受限。
- **多：** 此 `specs/c13-build-stock-candidates/` 规划产物由用户明确要求；无新表、写接口、财务/Repair、额外前端依赖或行情采集。
- **约束承接：** 旧纯函数与分母 T001/T003/T004；确认的字段/阈值修正及差异 T005–T007/T015；C11/成员/行情/时点 T002/T008/T009/T013；只读和 no-network T012–T014/T016–T017；无持久 ID、旧模式 422 和排除 Repair T011/T014；离线回归和记录 T018–T020。

**用户已确认的新实现选择：** 历史持续性使用每日同业 `rr_5` 的 signed percentile；旧源码没有指定历史窗口。字段映射、signed + 0.5、≥0.70 和旧分数分母是用户已确认的决定，不能与此新选择混为一谈。

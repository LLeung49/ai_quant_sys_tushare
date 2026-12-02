# 任务：C02-M04 股票统一复权基准

状态（2026-12-01）：T001–T014 已按已获批准的离线和固定测试库范围执行；T015、T018 仍为 PARTIAL，T016/T017 已按具体批准的单股范围执行；T019 持续更新，最终交付未完成。真实来源及正式库操作继续按各自已获批准的范围执行。

## 契约与测试先行

- [x] T001 固化600475实测close/因子与金额样本，明确四价模拟字段并保留 `tests/fixtures/c02/stock_adjustment_basis.json`。
- [x] T002 在 `tests/data_ingestion/test_tushare_market_provider.py` 添加统一目标因子、四价六位舍入、整体因子尺度变化、缺因子和非法数据的反例。
- [x] T003 在 `tests/data_ingestion/test_market_daily_batch.py` 添加股票daily及adj_factor各自按日批量的上限、分页、末页和首页复核：短页、页满、重复、错日期、空结果、页数上限、首页漂移、来源失败等反例；明确日批量小于6000不代表完整。
- [x] T004 在 `tests/data_ingestion/test_market_update.py` 测试旧raw与金额保留、数值和元数据差异分类、等价锚与历史修订未知、维护预算及停牌目标因子缺失。
- [x] T005 在 `tests/test_price_projection_store.py` 测试同一证券raw历史旧ts_stk_factor_pro_v1与新增daily来源跨日共存、旧raw与新qfq来源共存；qfq asof=A可早于max(incoming)且bfq asof=T不同的分轨守卫、整段验证、锁内漂移回滚、单轨受影响与重复执行幂等。
- [x] T006 在 `tests/pattern_detection/test_pattern_radar_io.py`、`tests/pattern_detection/test_macd_scanner_io.py` 与 `tests/morning_conference/test_sector_market_data.py` 覆盖统一复权及成品MACD价格不一致仍跳过。

## 最小实现

- [x] T007 在 `src/data_ingestion/tushare_transport.py` 添加daily受控白名单，保留现有共享限频与重试计数。
- [x] T008 在 `src/data_ingestion/tushare_market_provider.py` 实现已验证raw+独立因子的股票投影，沿用Decimal和字段单位；结果报告因子/基准/源信息。
- [x] T009 在 `src/data_ingestion/market_daily_batch.py` 加入股票daily及adj_factor各自按日批量上限、有界分页、末页及首页复核、覆盖证据及拒绝归因；保留ETF与停牌行为。
- [x] T010 在 `src/data_ingestion/market_update.py` 和 `src/data_ingestion/market_corporate_actions.py` 基于库存与因子制定逐证券逐轨差异、预算及pending；不覆盖旧raw量额。
- [x] T011 在 `src/data_ingestion/price_projection_store.py` 接入raw旧成品与新增daily跨日共存及分轨来源；qfq asof=A可早于max(incoming)、bfq asof=T可不同的锁内守卫与原子写入；保留库存来源、失败回滚、日期完整性。
- [x] T012 雷达已有单来源检查接受新股票来源，无需改源码；修改 `src/pattern_detection/10-MACD全市场扫描选股.py` 接受新来源，保留同基准及MACD直接指标检查，不自动替换算法。

## 验收与交付

- [x] T013 执行上述定向离线测试、相关全量离线回归及格式/静态检查，记录命令结果；异常不得通过放宽断言解决。
- [x] T014 在 `tests/integration/test_c02_mysql.py` 覆盖测试库事务、并发漂移和幂等；仅固定测试库，物理库名验证，实际执行单独留证。
- [ ] T015 核验daily和adj_factor各自的按日上限、分页、首页复核、末页及页满边界、跨页稳定性及股票/ETF差异；未获充分证据时保持PARTIAL，不扩大为全历史采集。
- [x] T016 生成单证券正式迁移预演：代码、窗口、每轨数值/元数据差异、历史量额与来源保护、预计请求和回滚依据；具体执行需用户确认。
- [x] T017 获准后进行有界正式试点，核对每轨全列、失败回滚与幂等；未授权不执行。
- [ ] T018 复测目标日市场批量性能、覆盖、C03/C04与行业成员输入；按用户授权范围执行，缺口和BJ策略独立报告，不重下五年原价。
- [ ] T019 更新 `docs/DATA_DICTIONARY.md`、`docs/TechnicalSolution.md`、`docs/reports/C02-M04-stock-adjustment-acceptance.md`、`docs/reports/C02-M02-market-increments-acceptance.md` 和 `docs/STATUS.md`，逐项记录实际证据与未完成项；不提交或合并。

## 依赖关系

T001—T006先行且先观察相应反例；T007—T012依赖对应测试；T013依赖实现；T014依赖store改造；T015为来源契约独立门禁；T016依赖T013—T015；T017依赖T016具体范围授权；T018依赖实际试点和相应授权；T019全过程更新，最终依照证据收口。旧存量及ETFs/BJ不以批量失败被清理或标成功。

**用户确认的重叠金额规则（T004/T005/T010/T011）**：仅旧raw来源为ts_stk_factor_pro_v1、OHLC/volume精确相等且daily千元amount经HALF_UP至0.01后乘1000严格等于库存amount时，接受精度差、保留旧raw金额并审计原值差。旧raw为daily来源时amount须精确相等；其他差异一律pending。C04成品MACD算法保持；价格不一致按原保护跳过并单独报告。T001–T013已批准离线实施；T014–T018各节点单独确认范围。

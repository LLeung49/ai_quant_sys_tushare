# C08 任务清单：短期板块轮动

**状态：用户已审阅，实施中。** 已完成一致性分析；保留现有 C07、中期 API、C04 与三轨行情行为。所有测试先于对应实现；真实 AKShare 历史采集不在范围。

## Phase 1：固定基线和样本

- [X] T001 [US1] 在 `tests/fixtures/c08/short_term_rotation.json` 准备同一份 70 交易日×20 非恒定行业样本及原料卡 §5 的 22/23、12/22 和量能 2 示例；包含缺日期、成员进出/上市、缺涨跌停、零分母和顺序反例。
- [X] T002 [US1] 在 `tests/morning_conference/test_short_term_rotation.py` 以固定旧版纯函数和同一 fixture 对收益/量能/评分/标签逐项对照；必要的逐证券滚动、PIT、NULL差异分别断言，标识旧/修订模型；不请求真实 AKShare。
- [X] T003 [US1] 在 `tests/morning_conference/test_short_term_rotation.py` 先覆盖 69/70 日、目标日缺行、少量行业隔离、逐证券顺序、零额/缺失、来源组合和原料卡 §7.3 精确阈值/权重。

## Phase 2：日常短期计算

- [X] T004 [US1] 在 `src/morning_conference/sector_rotation2/data_loader.py` 复用 C07 行业加载并补足短期必要的目标日、70个真实交易日、逐日成员/上市区间及 qfq 输入；只读同源数据、缺口显式标记。
- [X] T005 [US1] 在 `src/morning_conference/sector_rotation2/short_term_rotation.py` 实现原料卡 §7.3 的短期指标、逐证券滚动、五组权重、九标签和来源/版本隔离；未知涨跌停/零分母为 NULL，保留可用性和计数守恒。
- [X] T006 [US1] 在 `src/morning_conference/sector_rotation2/short_term_rotation.py` 接入 `--as-of-date`、`--level`、`--source-stage`、可选 `--model-version`、`--csv-output`、默认预览与显式 `--execute`；70 日不足的行业不可输出伪排名，不为少量缺失追查或新增特例。

## Phase 3：存储与查询

- [X] T007 [US2] 在 `tests/integration/test_sector_rotation_short_term_mysql.py` 先覆盖原料卡 §7.1 全列（含可空 `rs_5`）、五列唯一键、共享日志必填列、失败回滚保旧、重跑幂等及跨源隔离；仅固定测试库。
- [X] T008 [US2] 在 `sql/006_sector_rotation_short_term.mysql.sql` 写原料卡 §7.1 的短期快照 DDL，保留字段类型、NULL、索引和唯一键；不改C07表或停牌表。
- [X] T009 [US2] 在 `src/morning_conference/sector_rotation2/short_term_store.py` 实现实际输入指纹检查、短期快照与 succeeded 日志同事务、失败回滚和只读成功快照；不覆盖C07数据。
- [X] T010 [US2] 在 `tests/api/test_sector_rotation_short_term.py` 先覆盖四接口、succeeded过滤、1–5行业历史、错误信封、未知KPI null和零命中区别，并回归C07原有端点。
- [X] T011 [US2] 在 `src/morning_conference/sector_rotation2/api/repository.py` 和 `src/morning_conference/sector_rotation2/api/router.py` 接入原料卡 §6.5 四条只读短期接口，保留日期、来源、模型、元数据和稳定错误字面量。

## Phase 4：页面

- [X] T012 [US2] 在 `web/src/features/sector-rotation/api.ts` 接入短期查询与错误类型，保留现有中期调用。
- [X] T013 [US2] 在 `web/src/features/sector-rotation/ShortTermPage.tsx` 和 `web/src/main.tsx` 实现中短期切换、日期/层级/来源/标签过滤、四KPI、可点击热力图、行业历史及缺失/空/网络错误状态；复用现有React/CSS，不新增依赖。

## Phase 5：验证与实际数据

- [X] T014 [US3] 在 `docs/reports/C08-short-term-interface-research.md` 记录固定旧纯函数及同输入 fixture 对照、必要修订和未使用真实 AKShare 行情；不得将 fixture 称为真实来源验证。
- [X] T015 [US3] 按原料卡 §10 在 `tests/morning_conference/test_short_term_rotation.py`、`tests/api/test_sector_rotation_short_term.py` 和 `tests/integration/test_sector_rotation_short_term_mysql.py` 执行专项离线/固定测试库回归及 C07兼容检查；记录真实结果。
- [X] T016 [US3] 在 `docs/reports/C08-short-term-acceptance.md` 记录实际只读窗口盘点、目标日及行业范围；仅按必要缺口复用现有 C06 服务补至 70 日，不假设固定缺9日、不追查极少数缺口。
- [X] T017 [US3] 在 `docs/reports/C08-short-term-acceptance.md` 记录 TuShare 目标日短期快照、SQL/四API及页面实测；保留缺口为 partial/not_available，不采集真实AKShare历史。
- [X] T018 在 `docs/reports/C08-short-term-acceptance.md` 和 `docs/STATUS.md` 汇总完整离线回归、适用 Ruff/格式、Web构建、用户可见实测与剩余限制；不自动 commit/merge/push。

## 依赖顺序和审阅对齐

T001–T003 → T004–T006 → T007–T011 → T012–T013 → T014–T018；测试需先于各自实现。US1 为计算最小闭环，US2 补存储/API/页面，US3 完成固定旧基线和真实 TuShare 验收；接口和页面依赖真实目标输入，但离线fixture可先独立验证。各类文件符合原料卡 §11：2个新Python模块、C07 loader/API复用、SQL 006、3个Web路径、3个测试与fixture、2份报告；规格文档与状态是流程记录。没有引入新的数据源、公共表或依赖。

**状态更新：** 用户已批准任务审查；真实补数及正式快照仍需在 T015 后另行确认。C02–C07 实用阶段验收不改写其原始 partial；C04 算法不改。

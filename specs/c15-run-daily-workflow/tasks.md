# C15 任务清单：每日入口与第一阶段整体验收

**状态：用户已审阅；已完成的离线工作打勾，未勾选项仍有指定边界或来源确认待完成。** 使用 `SPECIFY_FEATURE_DIRECTORY=specs/c15-run-daily-workflow` 和 `SPECIFY_FEATURE_NO_PERSIST=1`；用户审阅通过后才进入一致性分析和实现。真实来源及正式库写入需另行明确具体日期和范围授权，不自动 commit/merge/push。

## 阶段一：事实核验与测试准备

- [x] T001 核对 `scripts/daily_local.py`、`src/morning_conference/sector_rotation/industry_meta.py`、`src/morning_conference/sector_rotation/sector_market_data.py` 和 `src/data_ingestion/tushare_transport.py` 的调用、来源锁及异常/事务语义，在 `docs/reports/C15-daily-workflow-acceptance.md` 记录，不访问外部来源或写库。
- [x] T002 在 `tests/scripts/test_daily_local.py` 建立无外网、无正式库的 mock/fixture，记录步骤、DB 读写、来源调用和各步骤事务结果；同日 C02 覆盖 fixture 保留 99% 和三轨一致约束。

## 阶段二：US1 预览、成员可选与既有步骤（P1）

**独立验收：** 纯计划零 DB/来源/写入；默认 all 不含 members、显式开关和成员单步准确且计划与执行一致。

- [x] T003 [US1] 先在 `tests/scripts/test_daily_local.py` 验证 `--date` 必填，`--step` 默认 all，`--execute` 默认 false；纯预览不调用库、来源、扫描或快照，步骤为 `market,pattern,macd,industry,macd_pool,medium,short`。
- [x] T004 [US1] 先在 `tests/scripts/test_daily_local.py` 验证 `--refresh-members` 仅允许 all、插在 industry 前，单独 `--step members` 直接执行；不兼容参数组合拒绝，预览和执行一致且不默认请求成员来源。
- [x] T005 [US1] 在 `scripts/daily_local.py` 接入最小选项解析和确定的步骤计划；保留现有单步、原 99% 三轨一致门槛、C02/C03/C04/C06/C10/C07/C08 服务与独立事务，不新增业务算法或表。
- [x] T006 [US1] 先在 `tests/scripts/test_daily_local.py` 覆盖行情不足、扫描失败、各快照/级别失败、partial 与先前已提交步骤；在 `scripts/daily_local.py` 输出目标日、步骤状态、耗时、既有运行 ID/报告、失败点与已提交范围，不将 partial 或中断称为全部成功。

## 阶段三：US2 有界窗口和异常隔离（P1）

**独立验收：** 两个已知行业不连坐健康行业；闭区间 31/62 边界和全局故障停止均能用 fixture 验证。

- [x] T007 [US2] 先在 `tests/scripts/test_daily_local.py` 固定 `801890.SI`、`801078.SI` 是 **301661.SZ 影响的同一对行业**，确认默认隔离、不发其行业来源请求、不覆盖已有记录、如实报告 partial/缺口，健康行业继续。
- [x] T008 [US2] 先在 `tests/scripts/test_daily_local.py` 检查每个 C06 窗口 `(end-start).days+1 <= 31`、每行业本次只处理闭区间 `[target-61天,target]`；覆盖 31/32、62/63 日、跨月/周末、目标日本已有行、无历史与历史起点未知。
- [x] T009 [US2] 先在 `tests/scripts/test_daily_local.py` 覆盖同一行业其它来源、级别、分类版本的最大日期不能掩盖 TuShare SW2021 本级真实缺口；超过 62 日的更早缺口被列出而不发补史请求。
- [x] T010 [US2] 先在 `tests/scripts/test_daily_local.py` 区分有证据的单行业异常、全局限流/认证/数据库/整体来源故障及无法归因异常；前者必要时单行业隔离后继续并 partial，后者立即停止，重试不绕过既有传输预算。
- [x] T011 [US2] 在 `scripts/daily_local.py` 按身份 `SW2021 + 代码 + level + tushare_sw_daily_v1` 读取库存；按自然日闭区间分段，健康行业窗口完全相同时每批最多 5 个调用现有 C06，仅需隔离可归因个体异常时单行业处理，单段 ≤31 日、每行业最多最近 62 日；已知两代码隔离并记录更早缺口。
- [x] T012 [US2] 在 `scripts/daily_local.py` 以可验证行业级证据处理个体异常，全局/未知故障 fail closed；保留每个现有事务的提交/回滚和实际 partial，缺准确请求次数时明确 unknown，不新建表或一键恢复脚本。

## 阶段四：US3 本地预演与整体验收（P1）

**独立验收：** 先验证只读库存计划，再等待对最新已完成日及真实写入/来源范围的明确授权；真实回读和 fixture 分证。

- [x] T013 [US3] 先在 `tests/scripts/test_daily_local.py` 验证 `--inventory-preview` 仅允许 all/industry、不能与 `--execute` 同时使用；只读查询本地成员观察/同源库存/已知隔离，不能发来源或写库，缺请求估算标 unknown。
- [x] T014 [US3] 在 `scripts/daily_local.py` 实现只读 `--inventory-preview`，输出目标日、成员观察、两个隔离行业、已存在行、各闭区间、超 62 日缺口、估算/未知与是否执行真实盘点；不将纯步骤预览描述为已盘点。
- [x] T015 [US3] 在 `tests/scripts/test_daily_local.py` 以 fixture 覆盖成员缺失、过旧/晚于目标日的观察、周末/未完成交易日和不可信日历；在 `scripts/daily_local.py` 保持来源时点未知/partial，不将成员低频复用冒充完整 PIT。
- [x] T016 [US3] 在 `docs/reports/C15-daily-workflow-acceptance.md` 先记录离线结果和只读预演，核实最新已收盘、数据已发布的交易日，列出范围/来源请求估算或 unknown；**本步骤后须取得用户对具体真实日更与正式库写入的明确授权**，不得把本卡审阅当作写入授权。
- [x] T017 [US3] 获授权后按 `scripts/daily_local.py` 一次真实执行 C02、C03/C04、C06、C10、C07/C08，回读正式库三轨、行业、成功日志和运行 ID、扫描报告及 partial/隔离；在 `docs/reports/C15-daily-workflow-acceptance.md` 记录真实日期、耗时、请求计数/unknown 和部分提交。**用户接受：来源冲突中断后经授权分段恢复，并非一次完整执行，按个人本机标准收口。**
- [x] T018 [US3] 本机浏览器只读抽验三个顶层标签、MACD、板块中期/短期及回放/行情侧栏、研究驾驶舱；在 `docs/reports/C15-daily-workflow-acceptance.md` 分别记录 C12 ETF 映射缺失、C13 质量依赖和已接受的 C14 K 线/截图限制；桌面不可用标 NOT_RUN 并请用户人工核验，不将 fixture 当真实候选。**已抽样验证中短期回放及股票、ETF 和行业侧栏，未逐帧或逐像素检查。**

## 阶段五：回归与文档

- [x] T019 运行 `.venv/bin/pytest -q tests/scripts/test_daily_local.py`、`.venv/bin/pytest -q`、`.venv/bin/ruff check scripts/daily_local.py tests/scripts/test_daily_local.py`、`npm test --prefix web`、`npm run build --prefix web`；在 `docs/reports/C15-daily-workflow-acceptance.md` 写实际数值、警告及未运行项。
- [x] T020 更新 `README.md` 和 `docs/STATUS.md` 的默认不刷新成员、单步/只读预演、31/62 日闭区间、同一对隔离行业、真实执行授权及证据限制；不自动 commit/merge/push。

## 依赖与三态对照

T001–T002 → US1 T003–T006 → US2 T007–T012 → US3 T013–T016 → 用户明确真实执行授权 → T017–T018 → T019–T020。各测试先于或伴随对应实现；T016 的预演可在离线门禁通过后先做，T019 的离线命令可在真实步骤之前执行以保证安全。

- **齐**：`scripts/daily_local.py`、对应测试、验收报告、README、STATUS 和指定规格目录均有任务；沿用原 C02–C10 和三页能力。
- **缺**：无原料卡文件遗漏；真实日更与页面已抽验；全链实际来源请求总数 unknown。
- **多**：无业务新表、新依赖、独立恢复脚本、映射生成或新后端算法；`--refresh-members`、`--inventory-preview` 为将原料卡已确认的可选刷新与只读预演具体化的 CLI 选项。
- **约束承接**：成员选择 T003–T006；301661.SZ 同一对行业及 31/62 日 T007–T012；限流/未知失败 T010/T012；预演/真实授权 T013–T017；三页/ETF 映射 T018；回归文档 T019–T020。

用户确认任务及 2026-12-04 条件授权。全链因来源冲突中断，经确认分段恢复；用户接受 T017 分段恢复并收口，T018 已抽样完成，T019/T020 已完成。详见验收报告。

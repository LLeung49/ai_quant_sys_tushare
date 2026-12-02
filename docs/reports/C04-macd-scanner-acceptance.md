# C04 MACD 扫描验收记录（功能交付通过；目标日扫描部分覆盖）

## 2026-11-24 C04 最终验收结论

**C04 扫描功能与安全交付 PASS；2026-11-19 全名单扫描结果 PARTIAL。** 固定目标日实跑 `scan_macd_market(MacdScannerRequest(target_date=date(2026, 11, 19)))`，正式报告 `outputs/macd_scanner_2026-11-19_4dc73b513f334871b356eea39901daa0.json`，执行日志 `outputs/c04_acceptance_2026-11-19_20261124.log`：选中 7,324 只（股票 5,581、场内 ETF 1,743），实际扫描 7,177、跳过 147、失败 0，数量守恒，报告状态 `partial`。使用目标日标签为 11 月 19 日、实际观察于 11 月 23 日的 C02 本地名单快照；这不证明 11 月 19 日历史点时成员完整。

147 只跳过与 C02 完整日更逐代码对账：22 只 `not_yet_listed` 均为 C02 对应待上市；11 只 `target_date_missing` 等于 C02 的 7 只独立确认停牌股票与 4 只 ETF 无有效目标价/源响应异常；114 只 `warmup_insufficient` 均在 C02 已入库成功集合，正式 qfq 表目标日存在但各只有 1–54 根，低于原定 55 根门禁。没有其他跳过原因，尤其没有指标价格或语义不一致。实际通过的 5,538 只股票指标来源为 `ts_stk_factor_pro_macd_qfq`，1,639 只 ETF 为 `qfq_talib_macd`，行情来源分别为 `ts_stk_factor_pro_v1` 与 `ts_fund_ratio_v1`；股票没有无声回退本地 MACD。

本轮股票候选 `outputs/MACD动能趋势股票池_股票_2026-11-19.csv` 为 4 行，UTF-8 BOM、旧 14 列序，代码唯一且均不在跳过集合；ETF 无命中，报告 `etf_csv=null`，没有将旧 ETF 文件冒充本次产物。候选仅是扫描输出，不证明投资绩效。

| 六项交付证据 | 判定 | 本轮实证与边界 |
| --- | --- | --- |
| 1. 外层质量门禁 | PASS | `UV_CACHE_DIR=/private/tmp/c01-uv-cache uv sync --frozen --offline`：Checked 38；`.venv/bin/pytest -q`：389 passed、40 deselected；`.venv/bin/ruff check src tests`、`.venv/bin/ruff format --check src tests`（44 文件）、`git diff --check` 均退出 0。真实可选测试不计入默认通过数。 |
| 2. C04 专属 Harness | PASS | 固定旧版 TA-Lib 股票/ETF 阳性样本、54/55/120 根、金叉时点、零轴、量比、非法值、来源价格核验、异常脱敏和 CSV 契约由离线套件覆盖；114 只真实预热不足另经正式库根数逐只核对。 |
| 3. 交付物与物理 SQL | PASS | 原料卡 §11 的 18 个白名单文件均存在且非空。先验为空的项目测试库运行旧版和正式入口 qfq 实表集成共 2 passed；正式全名单扫描实际读既有 qfq 表，不建新表。 |
| 4. 前序 C01–C03 回归 | PASS（功能） | 默认离线全套包含前序回归；C02 日更和 C03 全名单实跑均已有逐证券报告与真实库对账，二者数据覆盖仍为 PARTIAL。有限 AKShare/TuShare 两库只读旧算法对照 1 passed：两证券各 120 日均未命中，股票收盘价最大差 28.02、ETF 0，不能推广到全市场。 |
| 5. 架构及不变量 | PASS（已测范围） | 股票优先使用 TuShare 前复权成品 MACD/DIF/DEA 并与入库 qfq 价格核对；ETF 在已证实前复权成品字段不可用的接口范围内用 qfq+TA-Lib。类别、目标日、质量、来源及旧 CSV 语义保留；源持续完整性和跨请求原子快照不作保证。 |
| 6. 真实全名单与人工复核 | PASS（执行），PARTIAL（覆盖） | 正式扫描 7,324 条逐证券状态、147 跳过及 4 行候选已核对，0 失败；源端补发 4 只 ETF 有效目标价或新上市证券累计足够 K 线后需复扫。未定时、未提交或推送，C15 每日整体入口另行交付。 |

**交付边界：** C04 可交给 C15 串联；本次 `partial` 是正确的质量门禁结果，不改写为 `complete`。旧报告中九只价格修订问题已由 C02 全量重刷处理，最新扫描无价格/指标语义不一致证券。

## 2026-11-20 九只来源价格修订重刷复扫

显式 C02 `--force-full-refresh` 对 9 只来源目标日价格修订股票逐只完整重刷，报告 `outputs/market_update_2026-11-19_20261120T144526653786Z.json` 为 8 `updated`、1 `pending/missing_dates`，退出码 2。`002969.SZ` 缺 17 个历史交易日，旧三轨安全保留；强制选项未绕过历史完整性。随后 C04 正式复扫报告 `outputs/macd_scanner_2026-11-19_2d0454d276464396aee0002212d8ad7c.json`：目标名单 7,324、扫描 6,766、跳过 558、失败 0、状态 `partial`；价格或语义门禁由 9 只降为 1 只，唯一剩余 `002969.SZ`。其他跳过为目标日缺行情 424、预热不足 112、待上市 21。八只已重刷股票恢复扫描资格，整体仍受 C02 余下历史缺口限制。

## 2026-11-20 目标日 19 日正式扫描及价格修订

C02 修复版日更退出码 2、三轨各 6,879 只后，正式 MACD 扫描报告 `outputs/macd_scanner_2026-11-19_92a24b8519224fc1874741ae51f93329.json`：名单 7,324、扫描 6,758、跳过 566、失败 0，状态 `partial`、进程退出码 1。跳过原因为目标日行情缺失 424、预热不足 112、待上市 21、指标价格或语义不匹配 9。后续只读逐代码核验 9 只在 17/18 日的 TuShare `close_qfq` 与 qfq 表一致、19 日来源价格与表内差异分别为 -0.079950、-0.070120、-1.119080、-0.299920、-0.020120、-0.010000、-0.400420、-0.069920、-0.199280；同三日 MACD 柱值对 `2×(DIF−DEA)` 的误差仅 0～0.001，故本次 9 只主要由来源价格修订触发安全跳过。已新增最多 10 只、仅显式正式 TuShare 范围可用的 `--force-full-refresh` 完整重刷入口，离线 376 passed、40 deselected；九只真实刷新正在运行，尚未据此改判扫描验收。

## 2026-11-20 最终门禁续查

目标日 2026-11-17 的正式全名单审计仍为扫描 6,764、跳过 558、失败 0、总体 `partial`；股票成品指标批量覆盖、ETF 前复权成品不可用及项目 qfq + TA-Lib 后备均有本日只读证据，详见下节。C02 的[逐只缺口清单](C02-gap-triage-2026-11-17.csv)显示 442 只缺 qfq 目标日，其中 413 只来源目标日有行情但五年入库未通过。C04 没有把缺数据或不足 55 根的证券算作扫描成功。

适用离线回归在 C02 业务码 429 修复后为 357 passed、40 deselected；正式入口独立 MySQL 物理测试 1 passed，前序有限 A/B、文件与架构证据见下文。2026-11-19 全市场自动日更尚在运行，完整报告和三轨完成性未验证，故 [T011](../../specs/004-run-macd-scanner/tasks.md) 及六项最终证据仍为 **OPEN**。日更完成后需以目标日快照实跑 C04，再核对逐证券来源、跳过、CSV 和状态。

| 六项证据 | 当前判定 | 依据或缺口 |
| --- | --- | --- |
| 1. 外层门禁 | PASS（离线） | 357 passed、40 deselected；适用 Ruff、格式和 diff 检查通过。 |
| 2. MACD 专属算法 | PASS（固定样本） | 旧 TA-Lib 阳性、股票成品指标及 ETF 后备、版本/无效值边界见下文。 |
| 3. 交付物与物理表 | PASS（有限范围） | 白名单路径和正式入口独立 MySQL 1 passed。 |
| 4. 前序回归 | PARTIAL | 离线 C01–C04 回归通过；C02 全市场真实日更未结束。 |
| 5. 架构约束 | PASS（已测范围） | 股票直接用成品前复权指标，ETF 在已测接口字段为空时用 qfq + TA-Lib；逐证券来源和质量门禁可见。 |
| 6. 真实全市场验收 | OPEN | 17 日扫描 `partial`；待 19 日日更后重跑并核对源与输出。 |

## 2026-11-20 真实来源和数据库续验

后续只读补证：`fund_factor_pro(trade_date=20261117)` 返回 2,185 个唯一代码，所有响应行的 `macd_qfq/macd_dif_qfq/macd_dea_qfq` 均为空，未复权三个字段均非空；与官方仅列未复权成品字段及此前两只 ETF 样本一致。此接口在本次目标日没有可用的 ETF 前复权成品 MACD，继续用已有 qfq 行情及 TA-Lib；不推断所有未来接口永远不可用。股票目标日批量 5,573/5,580，差额 7 只；C04 对已入库股票 5,308 只完成跨日成品指标和存储价格校验，33 只预热不足，另 232 只来源有目标日行情但 C02 未入库。按 [任务清单](../../specs/004-run-macd-scanner/tasks.md) T002/T003/T007–T010 收口，T011 仍待 C02 完整日更及缺口处理。本轮项目离线全套 355 passed、40 deselected，适用 Ruff/格式通过；当前全市场结论仍 `PARTIAL`。

项目真实库中目标日 2026-11-17 三轨各有 6,880 只，名单当前观察快照为 7,322 只（质量 `baseline_unavailable`、历史完整性 `unverified`）。使用真实 MySQL 与 TuShare `stk_factor_pro` 三交易日指标、项目 TA-Lib 运行股票和 ETF 各一只的显式扫描：2/2 实际扫描、0 跳过、0 失败，状态 `complete`（仅限显式范围）。独立空测试库中新增正式入口物理 SQL + 受控供应商指标集成测试实际 **1 passed**；此前该测试为 NOT_RUN。

首次全名单扫描 7,322 只，实际扫描 6,763、跳过 559、失败 0；跳过含缺目标日行情 442、预热不足 116、价格/指标口径不一致 1（`000957.SZ`）。对这只证券三日只读复核：2026-11-17 库内 qfq 收盘价 9.46，当前接口为 9.39997；扫描器安全跳过。经 C02 显式单证券五年刷新后，单证券复扫 `complete`，再次全名单扫描为实际扫描 **6,764**、跳过 **558**、失败 **0**；只剩 442 缺目标日行情和 116 预热不足，无指标口径不一致。最终审计为 `outputs/macd_scanner_2026-11-17_c9a6d40c411948f4a605cfd4d6c2666c.json`，股票与 ETF CSV 已生成；总体仍 **PARTIAL**，不能将 6,764 只误称 7,322 只完整覆盖。

项目 `.venv` 曾缺 TA-Lib，离线同步因缓存缺包退出 1；随后按锁定 `uv.lock` 在线 `uv sync --frozen` 成功安装 TA-Lib 0.8.3。项目环境离线全量回归 352 passed、40 deselected（C02 新增保护测试之后的最终回归见 STATUS）；Ruff 与 diff 检查通过。T002 股票成品指标整批逐代码覆盖、T003 ETF 其他前复权接口及 C02 完整自动日更仍未闭合；本节新证据取代下文相应的历史 NOT_RUN 状态。

- 日期：2026-11-19
- 结论：**PARTIAL**；有限实现和离线质量门禁已完成，第三方接口及全市场真实验收未完成。
- 依据：[C04 原料卡](../raw-materials/c04-run-macd-scanner.md)、[接口调查](C04-macd-interface-research.md)、[任务清单](../../specs/004-run-macd-scanner/tasks.md)。

## 1. 外层适用门禁

隔离环境 `/private/tmp/c03-radar-verify/bin/python` 执行全量默认离线 `pytest -q -m 'not mysql and not akshare and not tushare'`：**351 passed、40 deselected**，退出 0。`.venv/bin/ruff check src tests`：All checks passed；`.venv/bin/ruff format --check src tests`：42 files already formatted；`git diff --check`：退出 0。旧版脚本从固定 blob 导入后，增加正式入口并格式化；格式化前后完整文件 AST 摘要一致，旧筛选及 CSV 行为由冻结测试覆盖。此处 `deselected` 不计通过。

## 2. C04 Inner Harness

冻结旧版 TA-Lib 股票与 ETF 阳性样本；股票成品指标受控样本验证 T0/T1 金叉，ETF 前复权旧计算后备、量比、零轴、54/55/120 根、无效数值、未来行、重复或饱和响应、价格版本不一致、异常脱敏、名称回退、两类 14 列 CSV、BOM 与逐证券数量守恒。C04 离线专项 `test_macd_scanner.py` 与 `test_macd_scanner_io.py` **31 passed**；全量离线回归 **351 passed**。实表新入口与真实接口链尚未运行，不将替身测试写成现网通过。

## 3. 交付物及物理表

白名单文件均已落盘；完整路径清单见原料卡第 11 节。C04 不建新表，沿用 `trade_stock_daily_qfq`；旧版真实 SQL 在明确为空的 `ai_quant_sys_tushare_test` 插入冻结股票/ETF 行并从物理表读回，两只均得到预期信号、目标日后行被排除，专项 **1 passed**（前一轮实测）。此前只读 `ai_quant_sys_tushare_akshare_baseline` 与 `ai_quant_sys_tushare` 两库、两证券各 120 根，旧算法四次均未命中；股票 qfq 共同日收盘价最大差 28.02，ETF 样本差 0，不能据此证明两源复权基准一致。新入口的物理 SQL 与受控供应商指标联动测试已编写并通过语法、Ruff 检查；真实 MySQL 执行仍 **NOT_RUN**。

## 4. 历史切片回归

上述 351 个通过的离线用例包括 C01/C02/C03 的当前离线测试；真实 MySQL、AKShare、TuShare 用例 40 个 deselected，不能宣称 C01/C02/C03 全市场真实验收随之完成。没有操作运行中的 C02 回填进程。

## 5. 上游约束和系统不变量

- 使用旧实际 qfq 表及字段，无新业务表或新配置键；股票优先 TuShare `stk_factor_pro` 前复权 DIF/DEA/MACD，ETF 仅在已测 `fund_factor_pro` 前复权字段为空的证据边界内用 qfq + TA-Lib。ETF 其他潜在接口仍待证实，故该项只是有门禁的有限实现。
- 股票成品指标的近两日金叉/零轴结果在两证券各 399 个目标日中分别有 6、4 日不同；用户已接受经质量核验后的股票来源差异。当前实现核对来源价格与表内对应三根 K 线，失败逐证券可见，且不会静默回退股票本地 MACD。供应商柱值与 ETF TA-Lib 柱值倍率不同，分别按原口径保留。
- 正式入口还要求股票 qfq 行来源为 `ts_stk_factor_pro_v1`、ETF 为 `ts_fund_ratio_v1`；旧 AKShare 基线行情即使数值偶然相同也不会和实时 TuShare 成品指标混用。对应离线回归已通过。
- 请求经项目共享限频传输层；业务码 429 会安全失败，但本次没有证明服务实际频率或跨工作区协调。默认测试离线；凭据只由既有安全配置读取，输出/报告不包含上游异常正文。扫描与报告保持同一目标日；有限范围的 `complete` 不代表历史名单完整。
- `security_sources` 只在指标实际通过校验后标记所用指标；失败和跳过的代码以固定原因记录。现有样本中的股票 qfq `adjustment_asof` 为空，价格近三日逐值核对不能代替复权基准长期一致性证明。

## 6. 剩余真实验收与人工项

1. T002：按目标日名单逐代码核对 `stk_factor_pro` 批量返回与缺失股票、分页/截断及近三日价格版本；先前仅取得 2026-11-17 的 5573 条和 2026-11-16 的 5572 条唯一记录，未保存整批代码用于对账。
2. T003：继续核实 ETF 其他前复权成品接口及权限；目前只有 `510300.SH`、`159919.SZ` 的 `fund_factor_pro` 前复权字段为空和官方该接口只列未复权字段的有限证据。
3. T010：在专用空测试库运行新增正式入口的物理 SQL + 受控接口验证，再对项目库做有限真实 A/B。此次只读接口探测在沙箱中报 `provider_failed`；随后申请授权执行被自动批准审查因**使用额度错误**拒绝，命令未执行，不能作为接口失败或通过的证据。
4. T011：C02 补数、遗留缺口、每日入口实跑及 C04 全市场扫描后，逐项收齐六项最终证据。本轮本地未发现 2026-11-17 的观察名单快照，默认扫描目前无法据此完成该日全市场验收。

没有发起提交、推送、定时任务、部署或旧库连接。

## 白名单文件物理核对（18/18）

下表大小和行数是生成本表时的快照；本报告自身随后增长。

| 文件 | 行数 | 字节 |
| --- | ---: | ---: |
| `src/pattern_detection/10-MACD全市场扫描选股.py` | 884 | 32779 |
| `src/pattern_detection/instrument_names.py` | 43 | 1586 |
| `tests/fixtures/c04/macd_scanner_cases.json` | 526 | 7726 |
| `tests/pattern_detection/test_macd_scanner.py` | 151 | 5283 |
| `tests/pattern_detection/test_macd_scanner_io.py` | 327 | 12174 |
| `tests/integration/test_c04_sources.py` | 148 | 5995 |
| `README.md` | 134 | 13123 |
| `docs/DATA_DICTIONARY.md` | 164 | 12744 |
| `docs/reports/C04-macd-scanner-acceptance.md` | 37 | 4923 |
| `docs/STATUS.md` | 580 | 106596 |
| `specs/004-run-macd-scanner/spec.md` | 16 | 2052 |
| `specs/004-run-macd-scanner/plan.md` | 11 | 1245 |
| `specs/004-run-macd-scanner/tasks.md` | 17 | 2381 |
| `specs/004-run-macd-scanner/research.md` | 25 | 3735 |
| `specs/004-run-macd-scanner/data-model.md` | 3 | 627 |
| `specs/004-run-macd-scanner/contracts/macd-scanner.md` | 3 | 458 |
| `specs/004-run-macd-scanner/quickstart.md` | 16 | 1391 |
| `specs/004-run-macd-scanner/checklists/requirements.md` | 10 | 557 |
# 2026-11-23 补数后真实全名单复扫（仍 PARTIAL）

19 日日更后，首次全名单真实报告 `outputs/macd_scanner_2026-11-19_607b452e29f54424aabcc7af11e85ea3.json`：7,324 入选、7,151 扫描、173 跳过、0 失败；其中 `002969.SZ` 因源指标与入库价格/语义不一致被安全跳过。该股票通过 C02 显式五年全量刷新并取得历史停牌证据后，复扫报告 `outputs/macd_scanner_2026-11-19_c018e3770004436788229c4980b6e5af.json`：7,152 扫描、172 跳过、0 失败，先前口径不一致消失。剩余跳过分别为目标日缺行情 36、预热不足 114、待上市 22，整体仍为 partial；观察名单不能证明历史点时完整性，且 C02 尚有历史缺口，故 C04 最终验收未通过。

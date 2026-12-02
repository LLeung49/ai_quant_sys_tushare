# C06-M02 每日上市有效成员统计：实施与验收记录

日期：2026-11-25。验收结论：**功能PASS，数据覆盖PARTIAL**。正式有限修复已提交并独立回读；以下保留过程与失败记录，最终门禁与剩余缺口见文末。未提交Git，不继承历史测试计数。

## 一致性预检与H0

用户已审阅28项任务并回复“继续”。只读speckit-analyze核对spec/plan/tasks、原料卡及TechnicalSolution：14项FR与5项SC均有任务覆盖，28项无孤立任务，白名单10/10、缺0、多0；0个阻断性问题，0个架构例外。需求checklist 16/16，未改marker。宪章/extensions.yml不存在，沿最新任务书治理；feature指针保持008，分支reinit/legacy-akshare-baseline，既有脏工作区保留。

实测环境：Python3.11.15、httpx0.28.1、PyMySQL包报告2.2.8、pytest9.2.0、Ruff0.17.5。首次无PYTHONPATH导入失败，补PYTHONPATH=src后验证成功；无安装/依赖变更。固定builder及现服务/两项测试/SQL/锁文件/feature指针起始hash已保存在忽略的outputs/c06_m02_before.json。

## 来源实施前有限核验（T002）

脚本 `/private/tmp/c06_m02_reference_preflight.py` 首次沙箱内数据库连接失败（0来源请求）；工具审批后相同脚本只读正式库，断言库名ai_quant_sys_tushare，事务结束rollback/close。实际来源6逻辑请求、6尝试、0重试，退出0：

| exchange | L行数 | D行数 |
|---|---:|---:|
| SSE | 2319 | 149 |
| SZSE | 2905 | 190 |
| BSE | 357 | 5 |

全部响应包含所需字段，证券唯一、交易所/状态一致，日期合法、D有退市日期、无页满；窗口全部5921个历史候选代码匹配5921，未触发P补查。P实际形式未调用/未实证；将来若需要必须单独核验，不能由此宣称所有状态能力都验证过。原始参考留在忽略outputs/c06_m02_reference_preflight_20261125.json，未写正式业务数据。

TuShare官方stock_basic文档将delist_date定义为“退市日期”，明确交易所SSE/SZSE/BSE与L/D/P参数。地址：`https://tushare.pro/document/2?doc_id=25`（本轮读取）。日期边界采用明确交易所公告样本对照：

- 武钢股份600005.SH：服务20170214；上交所2017-02-08公告明确自2017-02-14起终止上市。`https://www.sse.com.cn/disclosure/announcement/listing/c/c_20170208_4235564.shtml`。
- 000016.SZ：服务20261023；港交所相关PDF已下载，因本机无PDF文本提取工具，本轮不将该PDF作为已独立提取核验的日期依据。`https://www.hkex.com.hk/-/media/HKEX-Market/Services/Circulars-and-Notices/Participant-and-Members-Circulars/SEHK/2026/cc_SEHK_CTCSC_173_2026.pdf`。

据明确样本，本实现使用停止上市生效日不含的边界，不自动加减一天；这不是对全部5921只/66只逐个交易所独立核验，也不证明历史当时可得。未知/冲突必须拒绝。

## 六证据初始状态（实施前快照，最终结果见文末）

| 证据 | 当前状态 |
|---|---|
| 外层门禁 | NOT_RUN |
| Inner Harness | NOT_RUN |
| 10项物理交付物/真实SQL | NOT_RUN |
| 前序全量回归 | NOT_RUN |
| 不变量/架构约束 | 设计覆盖已核对，实施待验证 |
| 剩余真实/人工项 | preview、execute、回读NOT_RUN |

## 已执行验证（实施中）

- 来源/纯区间先RED（缺模块），实现后11 passed；预览/逐日/漂移/CLI先RED（缺服务），实现后11 passed。两条正式入口新增用例先RED（未调用adapter），接入后含原断言专项50 passed。新增实际transport重试计数用例后来源专项12 passed（模拟业务429，一次重试、7次slot、60秒退避被mock，无真实等待）。
- 固定独立MySQL首次沙箱连接受限；工具审批后2 passed in 2.38s，退出0。真实验证26列/SQL读取、非NULL及NULL保护、幂等、键/行数、回读失败后rollback、目标锁与源范围插入锁。测试只清本次创建对象/专用行，不删除既有对象。
- 默认离线全套490 passed、47 deselected、1 warning in 22.39s（FastAPI/Starlette既有弃用告警）；新增重试计数测试后需更新最终计数。Ruff初次2个未用import失败，删除本卡未用import后8个目标Python文件check通过；格式/diff检查通过。
- 生产参考刷新入口首次沙箱连接受限；审批后运行在写冻结证据前报listing_exchange_invalid，退出2，正式业务数据未写。正在核查源返回中的代码/交易所口径，不跳过校验或宣称已修复。

日期与质量实读补充：C01真实入库质量字面量为valid，已从price_projection_store SQL核实并修正本卡fixture/实现（并非修改历史测试断言）；新的上市来源观察晚于统计日也显式保留partial。参考刷新错误listing_exchange_invalid尚在定位，未发布冻结证据或正式统计更新。

## 交付物物理核对（本轮）

| 路径 | 行数 | 字节 |
|---|---:|---:|
| `src/data_ingestion/stock_listing_source.py` | 165 | 5971 |
| `src/morning_conference/sector_rotation/sector_market_data.py` | 1452 | 54090 |
| `scripts/recalculate_c06_sector_members.py` | 65 | 2352 |
| `tests/fixtures/c06/listed_membership_intervals.json` | 2691 | 75314 |
| `tests/data_ingestion/test_stock_listing_source.py` | 185 | 6661 |
| `tests/morning_conference/test_sector_member_recalculation.py` | 265 | 9973 |
| `tests/morning_conference/test_sector_market_data.py` | 328 | 11305 |
| `tests/morning_conference/test_sector_windows.py` | 355 | 11901 |
| `tests/integration/test_sector_member_recalculation_mysql.py` | 249 | 9396 |
| `docs/reports/C06-M02-listed-members-acceptance.md` | 48 | 4719 |

10/10文件存在非空。固定旧builder、全部SQL DDL、uv.lock与feature.json相对本轮起始hash未变。新服务只显式UPDATE既有8列，不改DDL；报告存在不代替正式修复通过。

## 参考刷新格式问题定位与修正

额外有限探测：SSE L单次2319行无异常；全6组诊断6逻辑/6实际请求、0重试，退出0，唯一前缀记录为SSE D的T600018.SH（20000719–20061020）。它不在5921所需证券中；来源ex字段为SSE，不是错误交易所。诊断存outputs/c06_m02_exchange_contract_20261125.json。早先门禁核验只检查了所需代码与exchange字段，没有覆盖全部参考代码字面格式，新adapter自行添加的“来源记录一律六数字”假设导致拒绝。

修复为允许历史参考T前缀原样保存，绝不剥前缀或映射到600018.SH；所需C05成员仍按完整代码精确匹配。新增T600018.SH与600018.SH并存不互相覆盖测试先RED，再修实现；无修改原卡公共签名/表/阈值/测试期望或日期校验。这是来源字面格式适配，不是忽略冲突证券或名单黑名单。

历史前缀回归已从RED转GREEN，四组专项52 passed。修正后参考刷新成功，6实际尝试、0重试、5921所需证券，零业务写；冻结证据已生成。仅这一成功刷新批次计数为6，不将多轮诊断合并误称本轮总请求数。

## 正式preview（写前可审阅差异）

零来源请求、零业务写；9455行业日，7386行统计变化；逐证券日排除41395条，合法有效却缺行情1226条，未知上市区间0。目标日预计一级31/31、二级124/124已发布目录达0.80门槛；完整二级目录分母仍134（124/134=92.5373%），10个无行情目录不补行。所有行保留partial。以下为此前低覆盖11个二级行业：

| 行业代码 | 原有行情/成员 | 新有行情/成员 |
|---|---:|---:|
| 801015.SI | 6/9 | 6/6 |
| 801053.SI | 11/14 | 11/11 |
| 801092.SI | 10/14 | 10/10 |
| 801111.SI | 10/14 | 10/10 |
| 801133.SI | 14/18 | 14/14 |
| 801191.SI | 24/34 | 24/24 |
| 801194.SI | 5/7 | 5/5 |
| 801202.SI | 12/17 | 12/12 |
| 801231.SI | 20/40 | 20/20 |
| 801764.SI | 26/33 | 26/26 |
| 801767.SI | 14/18 | 14/14 |

完整逐行业日旧新统计、逐证券原始行业/上市区间和排除、缺行情已落忽略preview JSON；正式执行前还需输入无漂移校验，preview结果不冒充已落盘结果。

## 正式execute与写后对照

成功预览展示后，经工具审批执行固定窗口 `--execute`，退出0、status=written，实际7386行统计变化；9,455行完整逐键回读通过。来源请求0/重试0，未知上市区间0；保护摘要与preview一致。未运行C07或重取行情。

本轮还新增“连接失败不能保留旧成功preview”的RED用例并修实现，专项服务12 passed；这仅改变失败审计处理，不影响已提交统计计算。独立MySQL补充成员历史与qfq源范围锁的并发插入测试。正式原preview备份至忽略outputs/c06_m02_initial_preview_20261125.json，标准preview文件下一步用于无写幂等复算；原execute审计继续保留。

## 写后独立实测与幂等复算

只读after脚本退出0：四表真实DDL、9455行总数、行键集合、18列保护摘要、C05完整读取记录及本窗口所消费qfq字段摘要、范围外行业行摘要，6项与before全部相同。正式本窗口外现有行业行数为0；独立MySQL另有范围外/已有行保护覆盖。目标日正式落盘一级31行业达标31、二级124行业达标124，全部9455行仍partial。随后正式只读preview重算变化0、更新0，零来源请求，统计幂等。

期间检测到其他会话新增C05/C06进度回调与测试，未覆盖或回退其改动；本卡仅将白名单test_sector_windows.py内CLI mock适配可选kwargs，原断言保留。最后回归一度遇到并发写入中的test_industry_meta缺pytest导入（收集失败）及新进度参数与旧mock不匹配；前者由另一会话更新后恢复，本卡未修改该文件；适配后本卡四组专项55 passed。不得用早先492通过数覆盖该次失败，最终全量结果另列。

## 收口时的并发门禁失败记录

本卡专项55 passed，独立MySQL扩展为3 passed in 4.57s。8个Python白名单文件Ruff check/format通过，diff检查退出0；C06正式回读及零变化幂等预览均成功。后续全量实际出现另一会话新加进度用例 `test_window_progress_conserves_10065_keys_and_preserves_partial_readiness`：507 passed、1 failed、48 deselected、1 warning；该用例给readiness的level1输入只含155个有行情行业且coverage=1，现算法返回READY，而新增断言期望PARTIAL。C06-M02原卡明确不改变readiness分母算法；本轮不为变绿修改既有算法或放宽该断言。该失败不影响已提交8列统计与独立写后保护核验，但在最终全回归通过前不宣称切片全绿验收。

另一会话随后将新进度用例的输入补上minimum_industries=200，以保持PARTIAL断言与明确阈值一致；本卡未修改其断言或readiness算法。已发现实际文件变化，重跑当前最终全量回归。

## 六证据收口

### 1. 外层适用门禁

8个白名单Python文件Ruff check通过、format --check通过（8 files already formatted），git diff --check退出0。PythonCLI无独立构建门禁；类型检查未配置，记NOT_CONFIGURED。固定旧builder未为全局lint重排或修补，未冒称整个仓库Ruff全绿。最后全量pytest结果已在文末记录。

### 2. Inner Harness

来源13个参数化用例结果、逐日/preview/CLI/漂移/失败审计13个测试结果与原C06/窗口回归均纳入专项。此前本卡四组55 passed；其他会话后续新增窗口进度测试计入最终全量，不借改断言让本卡变绿。独立MySQL3 passed in 4.57s，含字段与行保护、幂等、失败回滚、目标与C05/qfq范围并发锁。实际重试计数模拟业务429为7次slot/1次重试，未改变传输层0.4s锁/60s退避/最多3尝试机制；真实成功刷新6次/0重试。

### 3. 物理交付与SQL

10项白名单文件存在非空；实际四表DDL已写前/写后读取并完全相同，sector_daily仍26列与原键。正式行数9455不变。UPDATE仅8列SET，另外18列逐键回读相同；非NULL名称改变代码写前停止。C05源区间不写回退市日，C01价格不补采不补零，官方行业OHLC/量额/来源时间不改；源事实消费摘要前后相同。独立MySQL物理SQL验证包括NULL、非NULL top_stock_name/limit_up/avg_turnover、已有行数和回滚，不以对象字段冒充DDL。

### 4. 前序回归

所有当前默认离线测试必须通过；外部未选的mysql/akshare/tushare测试均记deselected，不计通过。本轮曾出现的并发未完成测试与修复经过已逐条保留，最终结果以下方最新命令为准，不继承历史464/490等计数。

### 5. 上游约束与不变量

| 原卡§3.1约束 | 本轮证据 |
|---|---|
| 固定旧源码/最小迁移 | 旧builder/uv.lock起始hash不变，旧fixture与既有测试保留 |
| 旧物理表/字段优先 | 四表DDL相同，26列旧SQL可读，8列UPDATE/18列保护 |
| 直接源/先核实 | stock_basic六组实证、5921精确匹配、武钢明确生效日公告样本；无猜分页 |
| 历史成员/可得时间 | 双半开区间按每日判断，当前D不删除整个历史；source/listing事后观察保留partial |
| 缺失不填0/失败保旧/幂等 | 1226条有效成员缺行情保留，未知证据/漂移拒绝、事务回滚；正式复算变化0 |
| 正式/测试隔离 | 正式只读/execute断言ai_quant_sys_tushare；MySQL验收断言ai_quant_sys_tushare_test，只清自建对象 |
| 200共享预算 | 使用现有transport，真实尝试/重试分记；本地锁不宣称跨机器保证 |
| 股票/ETF/三轨/页面保留 | 不改采集范围、扫描器算法/页面；前序全量回归；并行进度改动保留 |
| 默认离线/网络失败非成功 | offline_boundary自动拦外部IO；受限连接失败如实记录，外部实证经审批单列 |
| 固定范围/无C07 | 2026-08-19–11-19的61日，31/134目录，10个缺行情目录保持，不创建C07表或运行评分 |
| 凭据/工作区/不发布 | 日志只业务摘要，忽略配置不回显；现脏分支/008指针保持，无commit/push/部署/定时 |

### 6. 剩余项与覆盖限制

- 10个二级目录没有本窗口官方行情；继续保留缺口，不在本卡补采。
- 1226条有效成员缺行情记录涉及74只证券（按证券日计数可能跨层级重复），留审计供另卡归因/补采；不因缺行情剔除分母。
- 本次排除涉及379个不同证券，不只之前66只；排除41395条是行业/证券/日期记录数，不能称41395只。
- 退市边界是明确公告样本验证；并非5921只逐个交易所独立交叉核验。P未被真实调用，未来需使用时仍须实证。事后观察限制未消除，不宣称点时回测数据已验证。
- C07输入数量门槛已满足，C07正式生成/DDL尚未由本轮运行；后续按该切片独立执行。不自动提交、推送或部署。

## 最终执行结果与Review

- `.venv/bin/pytest -q`：**508 passed、48 deselected、1 warning in 22.37s**，退出0；包含其他并行维护新增测试，不能称全部508项由本卡新增。告警为既有FastAPI/Starlette弃用提示。
- `C01_RUN_MYSQL=1 .venv/bin/pytest -q tests/integration/test_sector_member_recalculation_mysql.py`：**3 passed in 4.57s**，退出0。
- 8个目标Python文件Ruff check、format --check和git diff --check退出0。曾失败的并发新增测试已由其输入明确阈值后重新全量通过，没有修改原readiness算法。
- 正式execute：9,455行范围，7,386行成员统计变化，18列/键/DDL/已读源事实保留；正式后续preview变化0。最终目标日一级31/31、二级124/134目录中124个达成员覆盖门槛，全部行业日仍partial。
- 10项实施文件均存在非空，任务28项完成。保持reinit/legacy-akshare-baseline、008 feature指针；用户既有脏工作区及并行进度变更保留，无commit/push/部署/定时。

重点Review：stock_listing_source.py的日区间与历史T前缀精确身份；sector_market_data.py的两条入口共享过滤、preview输入指纹及锁、显式8列UPDATE/26列回读、非空领涨名称保护和失败审计；MySQL测试中的固定库/已有对象保护。运行验证命令见原料卡§8与本切片quickstart。下一拓扑节点为C07正式生成，本轮未运行其DDL或计算。

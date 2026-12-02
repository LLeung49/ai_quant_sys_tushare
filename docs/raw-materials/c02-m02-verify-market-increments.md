# C02-M02：简化每日行情同步，按需修复前复权历史（原料卡）

> 状态：2026-11-26，`numi-atomic-requirements` / `mode=slice`。**本版已合并通俗说明、精简方案及三类价格分工；尚未实施。**
> 当前流程位置：规格、计划、任务及配套流程文档已按本版重建；任务清单待用户审阅，审阅通过前不得实施。
> 前置：[C02主卡](c02-update-market-history.md)、[进度维护卡](c02-improve-market-update-progress.md)、[项目任务书](../PROJECT_BRIEF.md)、[技术方案](../TechnicalSolution.md)。
> 日期说明：故障目标日为2026-11-23；历史报告生成于11月25日UTC；此前有限正式库观察为2026-11-26 00:12:21 +08:00。本轮只改文档，没有重新查库或取行情。

## 1. 这一节做什么

**把C02当作每天补账的程序：先把可靠的新行情记进去，发现哪只证券的前复权口径变了，再修那只证券的旧账；例行检查旧账每天限量做。**

### 1.1 每天运行一次，程序先做什么

操作者仍使用原来的行情更新入口，指定目标日。程序先按批读取本地缺哪些日期，再批量取回需要的新行情，顺带取得用于衔接比较的少量旧日期。

例如库里最新一天是11月20日，要补11月23日。程序除取得23日行情，也取得20日的对照行情；利用同一批价格和因子，判断新的一天能不能接上。

**可以重复利用的数据就不再另查。** 股票批量里已有因子就直接用，本地状态按批读取。普通日更不主动逐只查询分红公告，也不默认逐只下载五年历史。

### 1.2 原始、后复权、前复权分别怎么处理

| 行情 | 通俗理解 | 日常处理 | 何时动旧历史 |
| --- | --- | --- | --- |
| 原始行情 raw | 当天实际成交价格 | 取得新增数据，检查代码、日期、字段、单位、重复和覆盖，然后准备写入 | 发现缺口或上游确实修订旧值时，按具体范围处理 |
| 后复权 hfq | 用对应历史日期因子换算的价格 | 取得新增成品或完成必要的因子换算，再做基本质量检查 | 历史原价、历史因子或来源基准确有修订时定向处理 |
| 前复权 qfq | 按当前来源基准统一折算的历史价格，供扫描器使用 | 除基本检查外，再检查新旧口径能否衔接 | 已证实口径变化时，统一受影响证券的前复权历史 |

**分红除权引起的整段复权历史维护，主要集中在前复权。** 最新因子变了，不等于原始和后复权旧历史都要重刷；前提是对应的历史原价、历史因子和后复权基准本身没有被修订。

股票的原始、前复权、后复权都直接采用 `stk_factor_pro` 成品字段。当前ETF原价取 `fund_daily`，前后复权采用已有 `fund_adj` 最小适配：后复权=原价×当日因子，前复权再除以基准日因子。ETF后复权这一步计算简单，不因此引入整套前复权历史维护。

接口如果一次就返回三套价格，继续复用这次响应；不为区分职责拆成三次请求。**取得了历史原始/后复权作为计算或对照材料，也不等于要把它们的旧行全部重新写一遍。**

### 1.3 每天只做必要判断，缺证据就说明白

日常更新只分三种情况：

| 判断结果 | 接下来怎么做 |
| --- | --- |
| 数据齐全，前复权能够可靠接上 | 写入缺少的新日期 |
| 明确发现前复权口径变化 | 暂停这只证券的直接追加，安排它的前复权历史修复 |
| 数据或证据不足 | 写清缺什么，保留未完成；不强行拼接，也不默认重下五年 |

判断能接上，需要库内起点可信、新行情完整、必要日期的因子齐全、前复权真实重叠可核对，并且没有已知冲突。基本数值/覆盖检查用于三套数据；额外的复权衔接判断集中到前复权，原始/后复权不再各复制一套事件证明流程。

分红事件没有查询，状态就保持“未知/未查询”。**允许写入的理由是其他证据已经独立充分，不是把未知当成没有事件。** 已经知道的事件和历史纠错线索仍须处理；仅仅出现事件记录，不足以断定三套旧价格都变了。

本版复用现有对象和文件，不新增独立证据模块、三个证据对象、旧日期自动补写模式、ETF全页双读或严格网络取消框架。旧提案保存在历史复审记录中，本卡正文统一以本版为准。

### 1.4 今天的更新做完，再限量处理旧账

同一次调用的后段先处理已经证实需要修复的前复权证券，剩余额度用于轮流核对较早历史。对账没差异就结束，发现差异才改；原始/后复权可在同次来源响应中顺带比较，发现实际修订再单独归因，不预设三轨都需要重写。

历史后段采用**初始60秒软启动额度**，并保留 `ceil(N/20)` 的证券数上限。以7,324只为例，367只是最多安排的历史工作数，时间额度可能使实际数量远小于367；它不是每天必刷量。

到时间不再开始下一项，已经开始的请求或事务仍受自身超时/回滚规则约束，因此不是60秒硬结束。20个交易日轮转只是目标，可能延期；报告必须列出积压、最长未检查时间、实际处理量及耗时。

**例行检查没轮到，与已发现问题没修好，分开报告。** 前者记维护积压；后者仍是必要工作未完成，不能报目标日全部同步成功。

本卡保留单证券原子提交：正常增量三套一起写；需要修前复权时，原始/后复权只写新增行，前复权统一旧历史及新增行，在同一个事务中提交。若前复权证据不足，本卡不新增原始/后复权独立提交模式，报告仍区分它们“已取得/已校验”与“未提交”。

### 1.5 最后给操作者看什么

报告分别回答：今天拿到多少、校验通过多少、实际写入多少；哪些前复权需要修复、已经修好多少；哪些只是例行对账积压；哪些仍缺数据，以及下一步处理范围。

前复权未完成不能因为原始价有了就报扫描可用；C03/C04是否能运行，仍由它们原有的输入质量门禁判断。进度100%只说明名单走完，`failed=0`也不能掩盖大批未完成。

```mermaid
flowchart LR
    T["TuShare批量行情与因子"] --> C["C02：批读库存、复用数据"]
    H["本地历史与已知冲突"] --> C
    C --> B["原始/后复权：常规增量与质量检查"]
    C --> Q["前复权：衔接检查及必要历史修复"]
    B --> W["单证券事务提交至既有三表"]
    Q --> W
    W --> S["C03/C04原有输入质量门禁"]
    C --> R["日更、必要修复、维护积压分别报告"]
```

## 2. 为什么这么设计：四步对比及诊断证据

### 2.1 基准原来怎样做

固定旧 commit 为 `bb0f96d493f6634a08a21750d96bcdd606231926`，只读、仅本地复用。导入映射见 [C01 清单](../reports/C01-source-import-manifest.md)。此前诊断已物理读取当前导入的 `8-原始行情与复权数据采集.py`、provider、writer、校验器，以及当前 C02 调用链；不把旧仓库历史描述当作当前运行事实。

旧采集器从三表代码并集取名单，逐证券取三轨，完整校验后写入；旧表 `trade_stock_daily_bfq` 实际表示后复权。C02 已扩展自动名单、五年窗口、有效行情日、事件/因子检查及按日批量缓存。本次维护以**当前 C02**为直接行为基准，保留已经确认的 AKShare 基线及 TuShare 成品价格路线，不重新复制旧源码。

### 2.2 当前真实调用顺序

定位以本轮源码为准，关键文件 SHA256 已保存于忽略证据 `outputs/c02_m02_diagnosis_20261125.json`，历史运行没有保存对应源码 hash，不能证明运行当时与当前逐字相同。

| 次序 | 当前代码入口 | 实际行为与边界 |
| --- | --- | --- |
| 1 | `market_update._main` → `_update_market_history`，约 628 行 | 校验命令，取日历、自动名单，观察快照；默认目标日前五自然年 |
| 2 | `_reconciliation_plan`，约 110 行 | 从历史 JSON 推导完成记录及约 20 交易日轮转；报告不是供应商历史版本证书 |
| 3 | `_update_market_history`，727–751 行 | 大名单执行先建 `start+300s` 截止时间，依次预取最近三交易日行情、股票信号、ETF 信号，三者共用该时间；此时尚未按证券读出库内最新日 |
| 4 | `_stored_codes` 及证券循环 | 读三表日期集合，算上市资格、目标及历史缺日、既有范围、同日快跳和停牌证据 |
| 5 | 915 行附近 | 只要任一已有末日扩至目标日之后，直接 `pending/newer_history_exists`；未核验目标行的内容、质量和基准 |
| 6 | 934–1009 行附近 | 读既有状态；先取批量信号，缺失则 `_daily_action_check`；异常合并为 `pending/action_signal_unavailable` 并 `continue` |
| 7 | 1043 行以后 | 仅此前未被阻断的证券才 `DailyMarketCache.batch_for` 组装候选，比较旧末日三轨重叠；变化转重刷，不变才选缓存增量 |
| 8 | `_collect_one`，约 432 行 | 候选或逐证券取数，完整性、三轨、有效行情日与停牌核验，再调用 writer |
| 9 | `price_projection_store._write_projection_batch` | 单证券三轨同事务；窗口/增量保护、锁内漂移核对、提交或回滚 |
| 10 | `_write_report`，约 1238 行 | 写旧五类状态及 audit；缺分阶段覆盖、根错误和重刷决策汇总。进度 100% 仅表示循环走完 |

还有一条需要补强的路径：**缓存候选缺失但信号为 unchanged 时，仍可逐证券只取短增量，未在该路径强制执行来源价格与库存重叠比较**。不能把现有缓存路径的保护误认为覆盖所有增量路径。

### 2.3 已有报告和此前只读核验

报告：`outputs/market_update_2026-11-23_20261125T142506864578Z.json`；SHA256：`bd20b9e79e2642c7e89c3226eb2ae7e56c1fd23064bedfa27d882a6afd1f0d4f`。

| 历史报告分类 | 数量 | 此前诊断重新解析所得事实 |
| --- | ---: | --- |
| 全范围 | 7,324 | updated 19、suspended 7、pending 7,298、unchanged/failed 均 0，整体 partial |
| `action_signal_unavailable` | 3,051 | 股票 1,480、ETF 1,571；全体 missing 包含 11/23；2,633 只仅缺目标日，418 只另有旧缺日 |
| 上述 418 只 | 418 | 全部带 `historical_gap_proof=completed_full_report`；这是历史有效缺日证据，不能直接算成 418 个新历史故障，也不是最新供应商证明 |
| `newer_history_exists` | 4,242 | 股票 4,092、ETF 150；requested_end 全为 11/24；3,364 只 missing 为空，878 非空 |
| 上述 878 只 | 878 | **仅 3 只包含目标日缺口**，875 只只有较早缺日；4,242 只中 874 带历史缺日报告证明 |
| 其他 pending | 5 | historical_gap 1、需显式历史范围 2、尚未上市 2 |
| updated | 19 | 股票 1、ETF 18；全体标记 reconciliation_attempted/completed=true，不能把 19 算成已证实的普通增量成功量 |

报告 audit 明示股票 5,581、ETF 1,741，另两只 not_yet_listed 无 asset_type，不能仅按这份 audit 把两者强行分类。完整 7,324 行复核明细在 `outputs/c02_m02_report_securities_20261125.csv`；3,051 行的底层错误均标为 `untraceable`，没有编造逐只根因。

**此前固定时刻的有限库观察另列**：使用正式库 `ai_quant_sys_tushare`，assert 库名，单次 REPEATABLE READ / READ ONLY 事务，仅读三表的 11/20、11/23、11/24，结束 rollback/close；未连接旧库或写任何业务数据。最终每表读到 15,814 行。

| 历史报告分组 | 固定日期 | 三轨均存在且基础校验通过 | 三轨均缺 |
| --- | --- | ---: | ---: |
| newer_history_exists 4,242 | 11/20 | 4,241 | 1 |
| 同组 | **11/23** | **4,239** | **3** |
| 同组 | 11/24 | 4,242 | 0 |
| action_signal_unavailable 3,051 | 11/20 | 3,049 | 2 |
| 同组 | **11/23** | **0** | **3,051** |
| 同组 | 11/24 | 0 | 3,051 |

目标日三轨全缺而次日有三轨的 3 只是 `000892.SZ`、`002872.SZ`、`300500.SZ`。该诊断轮没有补写，也没有据此推断停牌；本轮不重新查库。

“基础校验”具体为正数有限 OHLC 和高低关系、非负量额、轨间量额一致、`valid`、已知 rebuild_source、批次/获取时间/64 位指纹存在、三轨批次和来源一致、两复权轨锚点一致，以及股票 NULL / ETF 非空锚点规则。**没有重算指纹、核验整段历史、取得上游新价格或因子，因此不证明复权基准整体相容，更不是扫描 READY。** 没有发现部分轨缺行，但不能外推到其他日期。

证据：`outputs/c02_m02_readonly_20261125.json` 含 7,293 只逐证券固定日期判定。第一次沙箱连接失败后经工具审批只读执行；辅助脚本前两次误把 rebuild_source 按通用来源名检查，随后物理核对 provider 的 `ts_stk_factor_pro_v1` / `ts_fund_ratio_v1` 后修正重读。早期“来源拒绝”是审计脚本错误，**不作为库内污染证据**；上表仅采用最终结果。

### 2.4 已证实问题、假设和缺口

| 结论层级 | 证据 | 可以得出的结论及限制 |
| --- | --- | --- |
| 已证实：信号失败先于缓存校验阻断 | 当前 956–1009 与 1043 行顺序 | 即使有缓存，也可能没有进入候选校验和写入；不证明这 3,051 只实际都已取得完整行情 |
| 已证实：批量错误整类抹平 | `market_corporate_actions` 多处分支直接 `{}` | 单日失败可丢掉整类已成功证据，批量条数 0 无法解释失败阶段 |
| 已证实：逐只回退放大 | `_daily_action_check` 先按 ts_code 取全部事件历史，再取区间因子 | 接口整体失败后仍可逐只重复；旧历史中未知 div_proc 也可能在当前增量前抛错 |
| 已证实：空 schema 风险 | `_reference_rows` 仅对 suspend_d / fund_daily 特许无 fields 的空响应 | dividend / fund_div 的 `fields=[]/items=[]` 会失败；本次是否出现此响应无法追溯 |
| 已证实：股票重复取因子 | `stk_factor_pro` 缓存有 adj_factor；股票信号另按日取 adj_factor | 可以复用前者，缺失或冲突时才有界补证 |
| 已证实：目标较旧的分类过粗 | 提前 newer guard；当前 4,239/3 固定日观察 | 不能因有较新历史就一律 pending，也不能一律 unchanged |
| 假设：行情耗尽共享截止时间 | 三预取共用 300s；transport 未接收 deadline | 存在结构风险；但给定总耗时 **131.2s < 300s**，若日志与当前实现相同，反而不支持本次已耗尽。不能列为本次已证根因 |
| 假设：schema、非法状态、满页、限流、超时、缺因子 | 都存在相应失败路径 | 没有同次请求摘要，不能指定哪条造成 stock_signals=0 或 etf_signals=0，更不能宣称两者同因 |
| 排除无依据的猜测 | 公开 fund_div 官方文档 doc_id=120 列有 div_proc | 不能因它是基金接口便说一定没有该字段；用户中转服务本次实际响应仍未知 |

给定日志的 `stock_days=3 / etf_days=3` 仅为日期字典数；`*_signals` 是 `(code, previous_date)` 对数，**不是唯一证券数**。未保存按代码的缓存、每轨结果或请求日志，无法还原当次 7,324 只的三轨覆盖率。已在本地 outputs 的文本日志中检索，未找到该次完整预取日志。

公开资料复核范围：沿用 [C02 接口调研](../reports/C02-interface-research.md)，此前诊断读取 TuShare fund_div 官方页确认字段；Google 一次组合检索因 OpenCLI `BROWSER_CONNECT` 失败，不算搜到反证，也未因此探测用户业务接口。没有重新实证权限、分页稳定性或事件语义。

### 2.5 本版仅做的必要优化与三个坑

先利用已有行情和因子，取消普通日更的事件请求；本地日期、元数据及衔接行按证券组批读复用；前复权基准变化只触发前复权历史修复，原始/后复权保持常规增量；历史工作限量；报告分清日更和维护。

1. **前复权变动被扩大成三轨重刷。** 新增分红会改变前复权的最新基准，容易把所有差异统一交给原全窗口writer。防范：记录差异所属轨；只有qfq变化时，保护所有原始/后复权旧行，仅把它们的新增行与qfq历史一起原子提交。若实际发现raw/hfq历史也变了，单列纠错，不默默忽略。
2. **少查事件被理解成不需要证据。** 原因是旧代码把事件检查放在价格之前，删除旧分支容易顺便删掉安全边界。防范：前复权须有可信起点、完整因子及真实衔接证据；缺证保留unknown。旧目标缺行只报告精确修复范围，不新增自动倒写或偷偷改目标日。
3. **有数据或少错误被理解成可以扫描。** 日期字典数不代表逐证券完整，原始价齐全不代表前复权可用，金额还可能多换算一次。防范：逐轨区分取得/校验/提交；输入千元只转元一次、成交量保留手；保留负前复权的既有研究隔离规则和下游门禁，不能把舍入误差直接判成已证历史变化。

此前纯离线反例和请求成本模型见 [复审记录](../../specs/011-verify-market-increments/research.md#r0-2026-11-26-二次复审先减少请求与分支保留写入底线)；它们不证明真实上游发生过错误，也不构成新的精度放宽授权。该记录中的“三轨统一历史刷新”等旧建议以本版分工为准。

## 3. 执行前置条件与停机准则

### 3.1 上游架构约束承接表

| 约束及出处 | 本卡落实与验证方向 |
| --- | --- |
| AGENTS / PROJECT_BRIEF：单卡 → 规格/计划/任务审查 | 本轮只统一本卡；旧011流程需重建并审查后才能实施 |
| 固定旧源码、本地复用；旧库禁连 | 不改固定旧基线；不连旧库；正式/测试/临时基线三库名称保持 |
| TechnicalSolution：成品优先 | 股票直接取stk_factor_pro；ETF沿已确认fund_daily+fund_adj最小适配，不因失败自行换路线 |
| 旧消费表和字段优先 | 三表完整DDL保持，无新增列/表/索引，bfq仍表示后复权 |
| 股票/ETF、三轨完整，未知不等于无事件 | 三轨基本质量检查；前复权额外核验；保留单证券事务，不新增raw-only发布 |
| 五年默认、有效价格日、保留更早已有历史 | 不造停牌/无价K线；不截短既有历史；例行工作不是无条件五年下载 |
| 已确认日常增量与定期对账 | 同一调用先日更再限量历史；区间外修订可能迟发现，非原子来源风险如实保留 |
| 全接口和并发进程共享200/min，重试计次 | 必要transport修补、本机共享协调及429退避；外部/多机未知，不称全账号实测达标 |
| 事务、幂等、并发漂移 | 增量保留原守卫；新增私有qfq修复路径同样锁内核对、三轨一事务、失败全回滚 |
| 三Web标签、两个中文扫描器、每日入口；驾驶舱只读 | 只动C02及必要transport，不改扫描器/API/页面或绕过输入门禁 |
| 默认离线；来源、测试库、正式写、全市场范围分别明确 | 本轮零业务API/数据库连接；实际外部步骤按有界范围单独留证 |
| 凭据和恢复材料 | 不输出配置值/token/headers/完整响应；.restart-backups不作业务依赖或分发 |

**没有新增上游例外。** 本版调整的是同一次原子提交中各表的写入范围，不删除任一轨，也不改现有公共writer对外含义。原始/后复权独立提交不在本卡范围。

### 3.2 进入与停止条件

实施前重新核对工作区与其他任务成果。当前分支 `reinit/legacy-akshare-baseline`，`.specify/feature.json` 保持 `specs/008-backfill-sector-windows`；不覆盖C06/C07/C08成果、不终止其他进程。

身份、日期、字段、单位不符，响应截断，前复权口径冲突无法解释，必要因子缺日或库存漂移时，停止该证券提交，其他独立证券继续。共享限流文件损坏等本地安全错误停止新增请求，不能把网络失败当成功空数据。

公开文档只能说明候选能力，不证明用户中转服务当前权限和响应。本轮不运行来源、数据库或功能验收。

## 4. 输入、输出与最小范围

沿用现有 `MarketUpdateRequest`、CLI、五年默认、显式证券范围和预览语义；不新建命令、后台服务、定时器或依赖。AKShare基线不变，只有TuShare日更内部顺序及必要writer分工调整。

输出仍为原三张行情表和 `outputs/market_update_*.json`。保留 `counts/status/reason/audit` 的兼容映射，新增 `report_schema_version=2` 及最小分阶段字段；旧报告缺证据时不自动补成已通过。

本版把 `refresh_decision` 明确限定为**前复权的本次衔接判断**，用 `refresh_projection=qfq` 声明，必要修复范围另列。raw/hfq实际历史纠错单列，不借用这个字段把三轨一概判重刷。

自动大回填仍须显式范围；现有显式全轨强刷至多10只的保护保持。它只用于确需全轨纠错或有界显式修复的情境，不是前复权变化时的默认路径。本卡不是正式写或全市场补跑授权。

## 5. 功能、流程与贯穿样例

### 5.1 一次每日调用的顺序

```mermaid
sequenceDiagram
    participant O as 操作者/每日入口
    participant C as C02编排
    participant P as TuShare与共享限流
    participant D as 既有三表
    O->>C: 原命令与目标日
    C->>D: 分组批读日期、元数据及必要衔接行
    C->>P: 批量取得近日期行情及已有因子
    Note over C: 三轨基本检查；前复权额外衔接判断
    alt 前复权可安全追加
        C->>D: 锁内复核，三轨只写新增日期，同事务提交
    else 前复权已证变化
        C->>C: 暂存必要qfq修复；本证券暂不提交
    else 证据不足
        C->>C: 记录具体缺项；只允许预算内补缺
    end
    Note over C: 全名单日更处理后，进入有限历史阶段
    C->>P: 优先取得必要qfq历史，余量轮转对账
    C->>D: qfq历史加新增行、raw/hfq仅新增行，同事务提交
    Note over D: raw/hfq已有行保持原值与元数据
    C-->>O: 日更结果、必要修复、维护积压及扫描输入分别报告
```

库存按约100证券一组处理，日期/元数据/必要重叠读取后复用；普通日更不追加全历史OHLC扫描。提交时仍执行锁内核对，不能用减少前置读库替代事务保护。

近日期缓存按实际缺口分组，默认最近三交易日；短取回退必须取得前复权所需的真实衔接日期。超出缓存的补缺最多桥接14个自然日，超出保留精确缺口，不自动下载五年。

### 5.2 哪些检查是三轨共同的，哪些只针对前复权

| 检查 | 适用范围 | 使用什么现成数据 |
| --- | --- | --- |
| 代码、日期、字段、合法数值、单位、重复、截断、有效价格日覆盖 | 三轨共同基本检查 | 本次批量响应及日历/已确认无价证据 |
| 新增日期三轨齐全、量额一致 | 三轨共同基本检查 | 已有MarketBatch与现有校验器，不另取一轮数据 |
| 库内起点可信 | 前复权追加前提，同时核对三表的本地来源/质量/日期状态 | 批读元数据与已有明确报告事实；不要求额外制造历史证书 |
| 必要衔接日期的因子完整、真实qfq重叠及基准相容 | 前复权额外检查 | 股票批量adj_factor、ETF已取fund_adj、当前qfq与库存衔接行 |
| 已知原价/后复权历史纠错、已知事件或基准冲突 | 按证据归属的轨处理 | 已经取得的响应和历史未解冲突；不主动为所有证券拉事件史 |
| 提交时未漂移、事务回滚、幂等 | 所有实际写入 | 锁内重读必要状态与业务内容，保护未写范围 |

前复权可追加须同时满足：可信库内起点、候选齐全、完整必要因子、真实衔接相容、无已知反证。任一不足为unknown；这几项复用同一批数据，在内存中判定，不分别追加一次接口或SQL。

因子变化只说明需要进一步判定，不能不看基准和价格就宣布三轨都变了。真实qfq历史值或可解释的qfq基准明确变化时记required；仅比例不确定、舍入无法解释等记unknown，不能用它单独触发五年下载或放宽现有精度。

股票成品的来源锚未知时继续保留NULL，不伪装成目标日锚。ETF只有前复权公式依赖最新基准分母；后复权对当日因子的正常使用，不附带最新基准桥接要求。

### 5.3 事件查询与缺数据怎么办

普通日更不主动调用 `dividend/fund_div`，不再批量信号失败后逐证券拉整段事件史，也不重复请求股票批量已有的因子。保留 `event_status=unknown`、`event_lookup=not_requested`。

缺哪段必要行情或因子，就在预算内补哪段；同一接口/参数/字段/分页请求去重并缓存成功或失败。整批发生权限/接口故障后，不再扇出上千次同类逐只请求。日常补缺不引入新的事件查询分支；已有已知事件仍结合日期、因子和基准判断影响，不能忽略或把未知改成无事件。

缺证与已证变化分开：缺证保留具体原因和下一步，已证变化进入qfq历史修复。原始/后复权确有历史修订时，记录受影响日期和轨，走已有显式有界纠错，不自动扩成全轨全量刷新。

### 5.4 前复权历史修复和例行对账的边界

先处理全名单日更，再进入历史后段。上限为 `ceil(N/20)` 个证券工作项和60秒软启动额度，必要qfq修复优先，对账占余额；同一证券去重。每次新请求、重试或退避前检查预算，事务开始后必须正常提交或回滚，不能中途强杀。

只有qfq变化时，历史修复覆盖该证券**已有最早qfq日期至本次允许目标日**，不受五年默认截短，不越过已授权末日；现有有效价格行不能因来源缺失被悄悄删除。raw/hfq只准备严格新增日期，旧行全列与审计元数据保持。

来源接口一次带回三轨历史时，复用一次响应，取其中qfq作为修复候选；raw/hfq历史仅供对照，不自动写回。ETF计算qfq历史仍可能需要旧原价及旧因子，这属于qfq取数成本，不能虚称完全不读取原始历史。

对账一致不改写任何已有行；只发现qfq变化就仅修qfq；发现raw/hfq也变了，单列实际纠错范围并保留必要未完成状态。保留已提交的日更事实，同时降级已发现冲突的输入可用性；对账来源失败但没有新冲突时单列维护失败/积压。

例行未完成不自动转日更pending；目标缺行/缺轨、前复权缺证、已知历史冲突或必要修复延期仍pending/partial。报告的完成范围是目标日日更，不是全历史已复核。

### 5.5 请求预算与实际限流

当前源码为checkout内文件锁、最短间隔0.4秒，每次重试占槽、最多3尝试；HTTP429/5xx退避2/4秒，业务429退避60秒。它尚不能保证所有checkout/机器/外部进程共享账户额度，不能把文档中的200/min当作已落实证明。

本版采用请求上限和软预算，不增加并发、不新建严格HTTP总取消框架：

- 近日期行情240秒、必要补缺60秒、历史后段60秒，均从各阶段开始分别计时，属于停止启动新工作的预算，不是全流程硬截止或五分钟承诺；记录超额。
- 逐证券回退最多20个逻辑请求、60次物理尝试，仍受补缺预算和14自然日范围限制；批量、分页、名单/日历/停牌、历史另计，报告逐项给真实次数。
- 本机同用户的本项目checkout共用 `~/.cache/ai_quant_sys_tushare/tushare_request_rate.lock`；固定锁序兼容旧checkout锁，保守0.4秒间隔，HTTP/业务429共享至少60秒冷却，重试计次。
- 测试用临时锁目录；状态损坏等本地协调错误拒绝请求。外部/多机调用仍未知，报告 `rate_scope=local_user_host` 和协调限制，不自动控制其他进程，也不增加“无法证明外部全迁移就阻断整个市场”的通用门禁。

ETF沿用2000行/页、最多5页及必要首页复核，不新增全页双读。身份/日期/重复/覆盖检查保留；它仍不是来源原子快照，报告 `source_snapshot_atomic=false`。

### 5.6 贯穿样例（合成 fixture，不是实盘结论）

`000001.SZ` 库存末日2026-11-20，目标11/23。示意OHLC均取表中价，成交量10手；11/20金额10千元映射10,000元，11/23金额11千元映射11,000元。已有三轨可信，必需日期及因子齐全。

| 日期 | 原始价 | 前复权 | 后复权 | 因子 | 普通结果 |
| --- | ---: | ---: | ---: | ---: | --- |
| 11/20库内与新对照 | 10 | 8 | 12 | 1.2 | 衔接相容 |
| 11/23新增 | 11 | 8.8 | 13.2 | 1.2 | 三轨各新增一行 |

事件没有查询，仍记unknown/not_requested。其他证据完整且锁内未漂移时，提交新增三行；历史重验仍为not_performed，不能把未查事件写成没有事件。

**发生变化的例子**：11/20原价10、当日因子0.96；旧前复权锚为1.2，因此qfq=10×0.96÷1.2=8，后复权=10×0.96=9.6。新的目标日因子为1.3，来源统一采用该锚后，11/20 qfq变成10×0.96÷1.3=7.384615；原始价10和后复权9.6没有变化。11/23原始价11、因子1.3，qfq=11，hfq=14.3。此时只修前复权历史。真实股票价格以TuShare成品为准；算式仅说明基准变化怎样影响前复权，不授权自行生成股票成品价。

写入范围为：raw只新增11/23的11；hfq只新增11/23的14.3；qfq把11/20更新为7.384615并写入11/23的11，已有更早qfq也须统一到同一新源口径。三部分同事务提交；raw/hfq的11/20及更早全部旧行连同元数据不动。修复预算不足则该证券仍pending，不写入一半。

**缺证的例子**：没有取得衔接日因子或qfq对照，记录具体日期缺项，预算内补缺；仍不足则不提交，不默认重下五年。

**较旧目标的例子**：ETF `510300.SH` 库内已有11/24基准，factor(anchor)=2；缺11/23，raw=4、factor(day)=1.8。兼容旧锚的qfq应为3.6，不能把按11/23自身锚得到的4硬塞进去。本版只报告缺行和包含较新末日的建议修复范围，不在旧目标命令里自动倒写。

```text
参数升格：读原命令、名单、日历；分组批读库存及实际缺口，准备软预算。
核心处理：批量取得三轨及因子；三轨基本检查，前复权判定衔接；
          可追加则事务提交；qfq变化暂存必要修复；缺证只作有界补缺。
历史后段：额度内先qfq修复再轮转对账；raw/hfq历史有实际纠错另列；
          qfq历史与raw/hfq新增行同事务提交，未动范围保持。
结果组装：分别报告取得、校验、提交、必要修复、维护积压与输入门禁；
          必要未完成仍partial，不能把处理100%解释为同步完成。
```

## 6. 接口与契约

### 6.1 输入单 A：操作者/业务意图

| 字段 | 类型/必填 | 示例 | 约束及默认 |
| --- | --- | --- | --- |
| provider | 现有枚举/是 | tushare | AKShare基线不变 |
| target_date | date/是 | 2026-11-23 | 沿项目交易日历，不以运行当天替代 |
| start_date | date/否 | 2021-11-23 | 原五年默认，不截短已有更早历史 |
| security_codes | tuple[str,...]/否 | (000001.SZ,) | 缺省原自动名单，长缺口保留显式有限范围 |
| dry_run / --execute | bool/否 | true | 沿用原预览/执行语义，预览不写业务表 |
| force_full_refresh | bool/否 | false | 原显式TuShare至多10只保护保持；不作为qfq变动的默认路径 |

### 6.2 输入单 B：系统衍生与执行上下文

| 字段 | 类型/必填 | 示例 | 人话说明 |
| --- | --- | --- | --- |
| asset_type | 原枚举/是 | a_share | 当前冻结名单中的股票或场内ETF |
| stored_dates / stored_state | 分轨日期及元数据/是 | latest=11/20 | 分组批读并复用；不拿一轨最新日代替全部 |
| overlap_dates / bridge_factors | 日期和因子映射/qfq判定时是 | 11/20至11/23 | 前复权需要的真实衔接材料，不作为raw的附加因子门槛 |
| stored_adjustment_asof | date?/是 | ETF qfq=11/20 | 库内真实前复权基准；股票NULL不补假值 |
| observed_full_state / overlap_digests | 状态和摘要/写入时是 | 三表元数据及参与判断行 | 供锁内核对，不是新增供应商历史证书 |
| known_conflicts | 原因列表/是 | qfq_basis_changed | 逐轨标注已有反证，不为未查事件补clear |
| market_budget / evidence_budget / history_budget | monotonic软预算/是 | 240/60/60秒 | 各阶段自己计时，不由操作者逐证券填写 |
| request_budget / rate_scope | 计数及范围/是 | fallback=20逻辑、60尝试 | 重试计次；全阶段真实次数另报 |

### 6.3 输出单 A：业务结果

| 字段 | 类型/必填 | 示例 | 人话说明 |
| --- | --- | --- | --- |
| acquisition_by_projection | 分轨覆盖/是 | raw/qfq/hfq的日期集合 | 区分obtained、validated、committed新增日期及refreshed历史日期 |
| increment_execution | 原阶段枚举/是 | written / verified_existing / blocked / no_valid_bar / failed | 只有事务成功才能记written；库存核验注明stored_target_rows |
| refresh_projection / refresh_decision | qfq及三态/是 | qfq / not_required、required、unknown | 此次前复权衔接是否需要历史修复；不是三轨共用重刷开关 |
| refresh_execution / refresh_range | 阶段和范围/是 | not_needed / not_started / deferred / succeeded / failed | 决策与实际结果分开；没有执行不填成功 |
| historical_corrections | 分轨日期及原因列表/是 | raw旧值更正 | 实际发现的原始/后复权历史问题；没有发现用空列表，不默认全轨重刷 |
| reconciliation_execution / maintenance_backlog | 阶段及数量/是 | deferred / 20 | 例行维护独立于日更必要未完成 |
| unresolved_reasons / next_action | 原因列表及文字/是 | qfq_factor_dates_missing / 补11/20因子 | 必要缺项及精确下一步，不能统一压成通用pending |
| c03_input / c04_input | ready / not_ready / not_evaluated/是 | not_evaluated | 未执行各自完整门禁时不报扫描PASS |

### 6.4 输出单 B：审计与溯源

| 字段 | 类型/必填 | 示例 | 约束 |
| --- | --- | --- | --- |
| decision_scope / history_revalidation | 原枚举/是 | increment_window / not_performed | 日常可追加不代表全历史供应商已重验 |
| event_status / event_lookup | 原枚举/是 | unknown / not_requested | 日常不主动查询；已有明确证据如实记录 |
| factor_coverage / overlap_coverage / basis_check | 计数及状态/qfq判定时是 | 2/2、1/1、compatible | 真实覆盖和缺日期清单，不以缓存日期数代替 |
| coverage_counts | 证券数和证券日数/是 | obtained=98、validated=96、committed=94 | 轨和阶段各有分母；新增行与历史重写行分开 |
| source_interface / stage / error_category | 白名单/有请求或异常时是 | fund_adj / evidence / timeout | 请求失败、限流、空响应、字段、非法值、截断、漂移、缺因子及预算分开 |
| request_metrics / timings | 次数及耗时/是 | attempts=3、retries=1 | 分阶段/接口记逻辑请求、真实尝试、重试、回退、缓存、页数及超额 |
| history_metrics | 数量/耗时/是 | qfq实际重刷行数 | due、尝试、成功、积压、最近成功日、最长未检时长及预计周期；无吞吐则不虚算 |
| source_snapshot_atomic / rate_scope | bool及原范围枚举/是 | false / local_user_host | 外部并发未知；不称全账号总量已保证 |
| protected_overlap_digests / preserved_history_write_counts | 摘要及分轨计数/qfq历史修复时是 | raw旧行写入0、hfq旧行写入0 | 绑定参与判断的衔接行，记录未写范围；全历史旧行摘要只在验收中验证，不给日更增加全列扫描 |

### 6.5 复用现有接口，只增加必要的内部写法

本版撤回上一稿尚未实施的 `StoredMarketEvidence`、`MarketIncrementEvidence`、`MarketRefreshDecision` 及 `evaluate_market_increment` 独立模块方案。它们不是已交付API；判定放在现有 `market_update.py` 私有逻辑，测试放入现有文件。

下面列的是保留的公共签名及拟新增的私有writer签名，省略函数体仅用于说明契约，不是可执行实现：

```python
from datetime import date
from .market_provider import MarketBatch

def update_market_history(request: MarketUpdateRequest) -> MarketUpdateResult: ...

def write_projection_batch(
    rows_by_mode: dict[str, list[dict]], adjustment_asof: date | None
) -> int: ...

def _write_qfq_refresh_with_increment(
    qfq_rows: list[dict[str, object]],
    raw_increment: list[dict[str, object]],
    hfq_increment: list[dict[str, object]],
    adjustment_asof: date | None,
    observed_full_state: list[list[tuple[object, ...]]],
    protected_overlap_digests: dict[str, str],
) -> int: ...
```

**一行行看它在干嘛：** `MarketBatch`继续表示当前来源三轨候选，不新造取数对象。`update_market_history`仍接受同一个业务命令并返回同一种结果；不增加操作者必填的内部参数。

`write_projection_batch`保留原三轨写入含义，原增量/全窗口守卫继续工作。新增私有函数只处理已证实的qfq修复：`qfq_rows`是完整受影响前复权候选，`raw_increment/hfq_increment`严格只含新日期；三套日期范围在这里允许不同。

`adjustment_asof`沿用股票NULL/ETF真实qfq锚，不能重锚股票。`observed_full_state`沿用当前三表元数据读出形状；`protected_overlap_digests`绑定参与判断的真实衔接业务值。函数内部按§7.3锁内再读、固定写入范围、一事务提交或回滚，不把范围不同的候选直接塞进要求三轨同日期集的旧校验器。

公有接口不变不代表新增私有路径免审查；它须进入新规格/计划/任务并验收后才能落地。既有provider的完整历史响应可以复用，不另造qfq取数平台。

### 6.6 报告样例与汇总守恒（合成 4 只）

```json
{
  "report_schema_version": 2,
  "target_date": "2026-11-23",
  "status": "partial",
  "progress": {"processed": 4, "total": 4, "percent": 100},
  "counts": {"updated": 2, "unchanged": 1, "suspended": 0, "pending": 1, "failed": 0},
  "stage_counts": {
    "increment": {"written": 2, "verified_existing": 1, "blocked": 1},
    "qfq_refresh_decision": {"not_required": 2, "required": 1, "unknown": 1},
    "qfq_refresh_execution": {"not_needed": 2, "succeeded": 1, "not_started": 1},
    "unfinished_securities": 1
  },
  "unfinished_reason_counts": {"qfq_factor_dates_missing": 1},
  "maintenance": {"due": 2, "attempted": 0, "succeeded": 0, "backlog": 2},
  "securities": [
    {
      "security_code": "000001.SZ", "status": "updated", "increment_execution": "written",
      "refresh_projection": "qfq", "refresh_decision": "not_required", "refresh_execution": "not_needed", "refresh_range": null,
      "decision_scope": "increment_window", "history_revalidation": "not_performed",
      "event_status": "unknown", "event_lookup": "not_requested", "basis_check": "compatible",
      "acquisition_by_projection": {
        "raw": {"obtained_dates": ["2026-11-20", "2026-11-23"], "validated_dates": ["2026-11-20", "2026-11-23"], "committed_dates": ["2026-11-23"], "refreshed_dates": []},
        "qfq": {"obtained_dates": ["2026-11-20", "2026-11-23"], "validated_dates": ["2026-11-20", "2026-11-23"], "committed_dates": ["2026-11-23"], "refreshed_dates": []},
        "hfq": {"obtained_dates": ["2026-11-20", "2026-11-23"], "validated_dates": ["2026-11-20", "2026-11-23"], "committed_dates": ["2026-11-23"], "refreshed_dates": []}
      },
      "historical_corrections": [], "reconciliation_execution": "deferred", "unresolved_reasons": [],
      "next_action": "日更已完成，例行对账保留积压", "c03_input": "not_evaluated", "c04_input": "not_evaluated"
    },
    {
      "security_code": "000002.SZ", "status": "updated", "increment_execution": "written",
      "refresh_projection": "qfq", "refresh_decision": "required", "refresh_execution": "succeeded",
      "refresh_range": {"start": "2026-11-20", "end": "2026-11-23"},
      "acquisition_by_projection": {
        "raw": {"committed_dates": ["2026-11-23"], "refreshed_dates": []},
        "qfq": {"committed_dates": ["2026-11-23"], "refreshed_dates": ["2026-11-20"]},
        "hfq": {"committed_dates": ["2026-11-23"], "refreshed_dates": []}
      },
      "historical_corrections": [], "reconciliation_execution": "not_due", "unresolved_reasons": [],
      "next_action": "前复权修复完成，原始与后复权旧行保持", "c03_input": "not_evaluated", "c04_input": "not_evaluated"
    },
    {
      "security_code": "510300.SH", "status": "pending", "increment_execution": "blocked",
      "refresh_projection": "qfq", "refresh_decision": "unknown", "refresh_execution": "not_started", "refresh_range": null,
      "historical_corrections": [], "reconciliation_execution": "not_due", "unresolved_reasons": ["qfq_factor_dates_missing"],
      "next_action": "有界补取11/20衔接因子，仍不足则保留未完成", "c03_input": "not_ready", "c04_input": "not_ready"
    },
    {
      "security_code": "600519.SH", "status": "unchanged", "increment_execution": "verified_existing",
      "verification_scope": "stored_target_rows", "refresh_projection": "qfq", "refresh_decision": "not_required", "refresh_execution": "not_needed", "refresh_range": null,
      "historical_corrections": [], "reconciliation_execution": "deferred", "unresolved_reasons": [],
      "next_action": "目标行库存核验通过；例行对账保留积压", "c03_input": "not_evaluated", "c04_input": "not_evaluated"
    }
  ]
}
```

该样例只展示核心字段，后3条省略重复审计/覆盖字段；实际输出按上表补齐。合成000002的库存只从11/20起，不能由此把真实证券历史截成两天。

各阶段证券数均为4；必要未完成1只、维护积压2只分别计算，不相加冒充3只日更失败。failed=0仍须partial及非零退出。qfq重写旧行数与raw/hfq新增行数分开统计；全历史日期不在JSON内无限展开，真实长范围报告用计数/区间/摘要。

## 7. 字段、存储与写入规则

### 7.1 物理三方对比、完整 DDL 与字典

| 对象 | 固定旧消费结构 | 当前 C01/C02 | 本卡目标 |
| --- | --- | --- | --- |
| 三轨表 | raw 原价、qfq 前复权、bfq 后复权，证券/日期键，OHLC/量额等 | 同物理表/旧消费列，加已有重建审计列；DDL 在 sql/001 | **完全沿用当前 DDL**，无新增列/表/索引 |
| 权益状态 | 旧事件比较/任务链另有表，见主卡旧源码映射 | C02 运行内判定和 outputs JSON，不依赖旧任务表 | 继续运行内，证据/报告扩充 JSON，不复制旧事件表 |
| 版本证据 | 旧实现不能替代新来源保证 | 行指纹、本地获取时刻、股票 NULL 锚/ETF 目标锚；不是全历史版本 | 不改其含义，额外内容摘要存既有报告；缺证据明确 unknown |

下列三表与此前已物理读取、本轮再次对照的 `sql/001_market_daily_tables.mysql.sql` 一致，供后续存储契约审查；**本轮没有执行 DDL，也没有重新 SHOW CREATE TABLE，因此它是源码定义，不冒充生产 DDL 全量审计。**

```sql
CREATE TABLE trade_stock_daily_raw (
  stock_code VARCHAR(16) NOT NULL,
  trade_date DATE NOT NULL,
  open_price DECIMAL(20,6) NOT NULL,
  high_price DECIMAL(20,6) NOT NULL,
  low_price DECIMAL(20,6) NOT NULL,
  close_price DECIMAL(20,6) NOT NULL,
  volume DECIMAL(24,6) NOT NULL,
  amount DECIMAL(24,4) NOT NULL,
  pre_close DECIMAL(20,6) NULL,
  suspend_flag TINYINT NULL,
  data_source VARCHAR(32) NOT NULL,
  ingested_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  rebuild_batch_id VARCHAR(64) NOT NULL,
  rebuild_source VARCHAR(32) NOT NULL,
  rebuild_fetched_at DATETIME(6) NULL,
  rebuild_fingerprint CHAR(64) NOT NULL,
  rebuild_validation_status VARCHAR(16) NOT NULL,
  PRIMARY KEY (stock_code,trade_date),
  KEY idx_raw_trade_date (trade_date)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE trade_stock_daily_qfq (
  stock_code VARCHAR(16) NOT NULL,
  trade_date DATE NOT NULL,
  open_price DECIMAL(20,6) NOT NULL,
  high_price DECIMAL(20,6) NOT NULL,
  low_price DECIMAL(20,6) NOT NULL,
  close_price DECIMAL(20,6) NOT NULL,
  volume DECIMAL(24,6) NOT NULL,
  amount DECIMAL(24,4) NOT NULL,
  turnover_rate DECIMAL(12,4) NULL,
  adjustment_asof DATE NULL,
  refreshed_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  rebuild_batch_id VARCHAR(64) NOT NULL,
  rebuild_source VARCHAR(32) NOT NULL,
  rebuild_fetched_at DATETIME(6) NULL,
  rebuild_fingerprint CHAR(64) NOT NULL,
  rebuild_validation_status VARCHAR(16) NOT NULL,
  PRIMARY KEY (stock_code,trade_date),
  KEY idx_qfq_trade_date (trade_date)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE trade_stock_daily_bfq (
  stock_code VARCHAR(16) NOT NULL,
  trade_date DATE NOT NULL,
  open_price DECIMAL(20,6) NOT NULL,
  high_price DECIMAL(20,6) NOT NULL,
  low_price DECIMAL(20,6) NOT NULL,
  close_price DECIMAL(20,6) NOT NULL,
  volume DECIMAL(24,6) NOT NULL,
  amount DECIMAL(24,4) NOT NULL,
  turnover_rate DECIMAL(12,4) NULL,
  adjustment_asof DATE NULL,
  refreshed_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  rebuild_batch_id VARCHAR(64) NOT NULL,
  rebuild_source VARCHAR(32) NOT NULL,
  rebuild_fetched_at DATETIME(6) NULL,
  rebuild_fingerprint CHAR(64) NOT NULL,
  rebuild_validation_status VARCHAR(16) NOT NULL,
  PRIMARY KEY (stock_code,trade_date),
  KEY idx_bfq_trade_date (trade_date)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
```

| 列 | 类型/可空 | 物理含义及本卡处理 |
| --- | --- | --- |
| stock_code | VARCHAR(16)/否 | 证券代码，股票/场内 ETF 共表，身份校验 |
| trade_date | DATE/否 | 有效价格日，与 code 组成主键 |
| open_price | DECIMAL(20,6)/否 | 对应轨开盘，Decimal 规范化 |
| high_price | 同上/否 | 对应轨最高价 |
| low_price | 同上/否 | 对应轨最低价 |
| close_price | 同上/否 | 对应轨收盘，不能代替整条 OHLC 核验 |
| volume | DECIMAL(24,6)/否 | 手；三轨不因复权改变成交量 |
| amount | DECIMAL(24,4)/否 | 元；输入千元乘 1000 一次 |
| pre_close | DECIMAL(20,6)/是，raw | 来源原始昨收，参与可用重叠比较 |
| suspend_flag | TINYINT/是，raw | 来源标志，不是目标日全天停牌的独立证明 |
| data_source | VARCHAR(32)/否，raw | 行情来源 tushare；**不是 rebuild_source** |
| turnover_rate | DECIMAL(12,4)/是，qfq/bfq | 来源换手率，可未知，不补零 |
| adjustment_asof | DATE/是，qfq/bfq | 股票静态来源未知为 NULL；ETF qfq记录实际计算锚；ETF后复权沿用既有采集范围元数据，该列不充当其价格分母，不为前复权变动改写已有后复权元数据 |
| ingested_at | DATETIME/否，raw | 首次入库时间 |
| updated_at | DATETIME/否，raw | 自动更新时间，保护范围中不得被无意义 UPSERT 改写 |
| refreshed_at | DATETIME/否，qfq/bfq | 更新时间；前复权修复不能无意义更新原始/后复权旧行 |
| rebuild_batch_id | VARCHAR(64)/否 | 既有写入批次；不是供应商全历史快照 ID |
| rebuild_source | VARCHAR(32)/否 | 股票 ts_stk_factor_pro_v1、ETF ts_fund_ratio_v1；不按 tushare 字面校验 |
| rebuild_fetched_at | DATETIME(6)/是 | 本地获取时间；新提交必须合法，不冒充供应商版本 |
| rebuild_fingerprint | CHAR(64)/否 | 单行业务字段及锚指纹；不能证明全历史未修订 |
| rebuild_validation_status | VARCHAR(16)/否 | 写入 valid 表示该批通过校验，不自动证明当前上游相同 |

股票 `_STOCK_FIELDS` 从 stk_factor_pro 直接获取 raw/qfq/hfq OHLC、量额、可选字段及 adj_factor，不用事件计算股票价格；股票 adjustment_asof 保持 NULL。ETF 从 fund_daily 获取原价，以 fund_adj 正因子计算 `qfq=raw*f(day)/f(anchor)`、`hfq=raw*f(day)`；沿已核验接口选择，不因失败宣称成品接口不存在。

批量现状限制：股票 cap=10000、ETF 行情 cap=5000；fund_adj 为2000/页、最多5页，尾页后重读首页。首页相同只排除部分漂移，不能证明所有页同一快照。

本卡拟取消日常主动事件预取，复用已有股票因子，不增加全页双读；仍拒绝已发现的分页矛盾，并保留原行情已取得的阶段统计。较小于cap的响应也须核对选中代码覆盖，不能因此宣称全市场齐备。

### 7.2 已有较新历史时的安全规则

先核验目标日各轨行，分别分类为**已存在且可核验、缺部分或全部轨、内容或前复权基准冲突**，不能仅因MAX(date)较新就一律pending或一律完成。

- 目标三轨齐且库存核验通过：记verified_existing及stored_target_rows范围；来源若已查出冲突仍需降级，不冒充已重验供应商全历史。
- 目标缺行：记精确代码、轨和日期，给出需要包含已有较新末日的建议有界修复范围；本卡不新增自动只插旧日模式，不把缺行算成功。
- 基准冲突或无法说明：保留具体原因和已有较新末日；未经明确范围不把target=11/23偷偷改为11/24执行。

ETF旧目标示例中的3.6与4差异只用于说明不能混锚，不构成本卡自动补写授权。此前4,239/3只的观察是固定时刻证据，不作为当前库存状态或新源完整性证明。

### 7.3 事务、前复权单独修复与数值规则

普通三轨追加继续使用现有窗口/增量守卫和公共writer；增强参与判断的重叠业务值漂移保护。固定轨序锁内核对，任一轨失败全部回滚，二次执行无重复或无意义审计更新时间变动。

新增私有qfq修复路径只解决“qfq历史范围与raw/hfq新增范围不同”这一件事：

1. 锁内重读三轨原观察元数据及参与证明的重叠内容；原始/后复权只接受严格晚于各自库存末日的新键，有旧缺口/轨间状态不齐不自动补写。
2. qfq候选从已有最早qfq日至允许末日，覆盖全部既有有效价格键和新增有效日；来源缺失/截断/非法或基准不明时拒绝，不能删旧行来假装完整。仅到期对账而没有新增日时，raw/hfq新增列表可为空。
3. 对新增日期验证三轨同日、量额及基本质量；对完整qfq窗口验证既有有效性/基准/覆盖规则。不能直接放宽旧validate_projection_batch的同日期要求，让所有调用方接受错位数据。
4. raw/hfq旧日期没有UPDATE、DELETE或UPSERT；qfq只在允许完整窗口内更新。正常qfq重刷不改raw/hfq旧行、指纹、锚、批次或时间戳；通过写入键限制和专项数据库反例证明，不为普通日更每次扫描全部历史全列。
5. 三部分同一个事务，任一步失败或观察状态漂移全部回滚；提交后分别报告新增和历史重写。全轨真实纠错仍走显式范围下的原完整刷新守卫，不能用新私有路径绕过。

来源一次返回三轨历史，可用其raw/hfq发现已有纠错；若确有冲突，本路径拒绝并报告，而非写回它们或掩盖差异。未重新取得raw/hfq全历史时也不能宣称它们全历史已复核。

沿用Decimal和当前精度规则：金额千元转元一次，volume为手；前复权允许现有负价研究隔离语义，不能一律按正价拒绝，也不能让隔离行绕过扫描门禁。不新增机械逐OHLC严格比例门槛，不以舍入偏差单独宣告基准变化。

只写原价不等于扫描可用。C03/C04的目标日、历史长度、前复权质量/连续性门禁保持；未实际运行完整门禁时输出not_evaluated。

## 8. 验收标准（本轮功能验收全部 NOT_RUN）

| # | 必须覆盖的情境 | 可判定结果 |
| --- | --- | --- |
| 1 | 普通无事件增量 | 零主动事件请求，复用批量因子，三轨只新增有效日期 |
| 2 | 前复权因新基准变化需修复 | qfq完整受影响历史统一；raw/hfq仅新增，旧行全列摘要保持 |
| 3 | 事件未查/不可用，但独立证据完整 | 保留unknown，允许可靠增量；不产生没有事件事实 |
| 4 | 前复权证据不足 | 列出缺日期/材料，必要未完成，无强制写和默认五年下载 |
| 5 | 信号、因子与行情矛盾 | 按轨归因；已知反证优先，不能一概判三轨重刷 |
| 6 | 原始或后复权确有历史修订 | 标记真实纠错范围，不因日常qfq修复擅自改写或忽略 |
| 7 | 停牌、源端无价与ETF占位 | 既有严格规则保留，不用昨收/零价造K线 |
| 8 | 新上市/长缺口/既有有效缺日证明 | 分清未上市和缺价，显式范围保护保留，不虚构可信起点 |
| 9 | ETF前后复权分工 | qfq使用真实基准分母；hfq只用对应日期因子；qfq变动不改旧hfq |
| 10 | 目标较旧但三轨完整 | 逐行库存核验后verified_existing，不因newer一刀切跳过 |
| 11 | 目标较旧且缺轨/冲突 | 精确报告缺口与建议范围，零自动倒写、零暗改目标日 |
| 12 | 批量阶段耗尽或接口整体失败 | 阶段独立起点/软预算，失败分类保留，不大量扇出重复请求 |
| 13 | ETF有界分页/批次矛盾 | 现有分页及首页复核保留，不加全页双读，不声称源原子快照 |
| 14 | 请求与SQL成本 | 普通日更没有逐只事件/重复因子；分组批读可计数，无全历史OHLC额外前置扫描 |
| 15 | 共享限流与429/重试 | 同用户本机共锁/旧锁顺序可验证，尝试计次；外部未知不假报达标 |
| 16 | 历史优先级与软额度 | required优先，轮转占余量；到额度停启动，超额/积压/最长未检可见 |
| 17 | 例行延期与必要未完成 | 前者独立维护积压，后者partial；已提交事实不被抹去 |
| 18 | 幂等、回滚、并发内容及元数据漂移 | 普通追加和qfq混合范围事务均覆盖；任一失败保旧、旧raw/hfq不变 |
| 19 | 数值、负前复权与舍入 | 复用既有单位/精度/隔离规则，不为求绿放宽公差或增加误拒门槛 |
| 20 | 报告、脱敏及下游门禁 | 新增/重写分轨计数守恒，100%非完成，无凭据/原响应泄露；未验扫描不报PASS |

普通缓存主路径用合成请求/SQL次数证明重复I/O减少；真实阶段耗时、实际日重刷量和预计对账周期必须由后续有界运行统计，不能以文档或单测宣称提速倍数。

## 9. 不做清单

- 不连接旧库，不改固定旧基线、DDL/表名/字段、扫描算法、API、Web、C08或每日入口。
- 不新增独立证据模块/三类证据对象、队列平台、后台服务、定时器或分布式限流系统。
- 不主动逐证券查询完整事件史，不重复下载批量已有因子，不默认加并发或ETF全页双读。
- 不因qfq基准变化默认重写raw/hfq旧行；不新增raw/hfq独立提交，也不把其到货当qfq扫描可用。
- 不新增旧目标自动补写，不暗中扩大日期，不静默全市场历史下载；未知不默认清白或必须五年重刷。
- 不以定期对账代替必要写前检查，不为性能删除事务/幂等/漂移保护；不放宽公差、删断言或skip求绿。
- 不自动业务探测、建库、正式写、全市场补跑、commit/push、部署或定时。

## 10. Inner Harness 与验证安排

先用独立fixture写测试，再实现现有文件中的最小改动。本轮只检查文档结构和改动边界，下面功能命令均未执行，不继承其他切片测试数。

```bash
.venv/bin/python -m pytest -q tests/data_ingestion/test_market_update.py tests/data_ingestion/test_market_daily_batch.py tests/data_ingestion/test_tushare_market_provider.py tests/test_price_projection_store.py
.venv/bin/python -m pytest -q
.venv/bin/ruff check src/data_ingestion/market_update.py src/data_ingestion/market_daily_batch.py src/data_ingestion/price_projection_store.py src/data_ingestion/tushare_transport.py tests/data_ingestion/test_market_update.py tests/data_ingestion/test_market_daily_batch.py tests/data_ingestion/test_tushare_market_provider.py tests/test_price_projection_store.py tests/integration/test_c02_mysql.py
.venv/bin/ruff format --check src/data_ingestion/market_update.py src/data_ingestion/market_daily_batch.py src/data_ingestion/price_projection_store.py src/data_ingestion/tushare_transport.py tests/data_ingestion/test_market_update.py tests/data_ingestion/test_market_daily_batch.py tests/data_ingestion/test_tushare_market_provider.py tests/test_price_projection_store.py tests/integration/test_c02_mysql.py
git diff --check
```

MySQL仅在明确固定 `ai_quant_sys_tushare_test` 范围后执行现有标记用例，清理前assert库名；重点验证qfq修复加raw/hfq新增同事务、raw/hfq旧行全列不变、故障回滚、双连接漂移和幂等。真实执行前单列命令及范围，不能以NOT_RUN勾成完成。

来源探测先列有限股票/ETF/变化样本、精确日期、接口及最大尝试，仅只读；用户中转服务未验证的权限/覆盖继续未知。正式有限写和全市场运行另外明确范围，不混在离线测试或来源探测中。

后续验收报告分开写功能、测试库、来源、性能、正式写及扫描结果。应同时保存必要失败/回退证据，禁止凭failed=0或100%宣布同步完成。

## 11. 交付物白名单与审阅停点

**本轮仅更新需求/计划文档，不改业务代码或运行行情任务。** 历史诊断、固定时刻数据库观察和此前复审记录保留，不更新成当前行情事实；本轮规格和任务用于审阅，不构成功能验收。

后续实施白名单收敛为11项；本轮没有创建未来模块、fixture、测试或实际验收报告：

| # | 确切路径 | 责任 |
| --- | --- | --- |
| 1 | `src/data_ingestion/market_update.py` | 批读复用、日更分轨职责、qfq判定/后段、旧目标分类和报告 |
| 2 | `src/data_ingestion/market_daily_batch.py` | 复用因子、保留分轨覆盖/错误，不加全页双读 |
| 3 | `src/data_ingestion/price_projection_store.py` | 保留原writer；增加qfq历史与raw/hfq新增的私有原子路径及漂移保护 |
| 4 | `src/data_ingestion/tushare_transport.py` | 必要共享限流/冷却、真实计次、脱敏和软预算 |
| 5 | `tests/data_ingestion/test_market_update.py` | 真实顺序、分轨判定、请求/SQL计数、预算、报告和旧目标 |
| 6 | `tests/data_ingestion/test_market_daily_batch.py` | 覆盖、因子、单位、ETF和现有分页反例 |
| 7 | `tests/data_ingestion/test_tushare_market_provider.py` | 原取数契约回归及transport测试；证明无需改取数公共接口 |
| 8 | `tests/test_price_projection_store.py` | 普通追加及qfq混合范围写入的保护、回滚、幂等和漂移 |
| 9 | `tests/integration/test_c02_mysql.py` | 固定测试库真实事务、旧raw/hfq保护与双连接漂移 |
| 10 | `tests/fixtures/c02/increment_evidence.json` | 正常/变化/缺证/ETF/旧目标/精度/混合范围事务样本 |
| 11 | `docs/reports/C02-M02-market-increments-acceptance.md` | 后续真实命令、结果、性能分母和限制 |

原15项中的新证据模块/独立测试、事件模块/测试退出本卡实施范围；这是撤回未实施提案，不删除任何现有文件。既有provider、校验器、SQL和消费方只作本轮只读依赖。

此前8份流程文档、35项任务和18项候选属于旧复审稿，不能与本版混用。现有8份流程文档已按本卡重建，当前任务清单为17项；旧目标自动INSERT、独立证据类型/模块、事件模块改造、全页双读及三轨统一历史重刷均不属于当前范围。

- `specs/011-verify-market-increments/spec.md`
- `specs/011-verify-market-increments/plan.md`
- `specs/011-verify-market-increments/tasks.md`
- `specs/011-verify-market-increments/research.md`
- `specs/011-verify-market-increments/data-model.md`
- `specs/011-verify-market-increments/contracts/market-update.md`
- `specs/011-verify-market-increments/quickstart.md`
- `specs/011-verify-market-increments/checklists/requirements.md`

下一阶段按本卡完成规格、计划与任务，审查11项交付物和上游约束后，在任务审阅停点交由用户确认；确认后再做一致性预检、实施及验收。本轮更新文档不等于授权正式补跑。

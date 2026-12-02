# M01：旧每日流程、页面与数据依赖对照

日期：2026-11-13。旧仓库固定 commit `bb0f96d493f6634a08a21750d96bcdd606231926`；以下链接指向该版本。结论来自只读源码和版本化 DDL，不代表旧库实际结构或数据状态。没有运行旧程序、连接旧库、应用迁移或下载行情。**这是迁移调查，不是功能已交付或验收通过。**

## 1. 结论与建议

1. 旧入口依次准备行情、合成一级和二级行业 K 线、运行两个扫描器，再计算短期、中期、MACD 池及三类研究候选；财务与 Repair Alpha 是显式可选步骤。现有新项目尚未跑通这一整体链路。
2. 优先在独立新库兼容目标业务实际读取的旧表名及字段，而不是把现有 `qs_*` 全部当成必建项。旧业务快照和运行状态有实际消费者，但表存在不等于所有字段必须一开始迁移。
3. `sw_daily` 可作为旧等权合成行业 K 线的**候选替代来源**；`index_classify`、`index_member_all` 可替代旧 AKShare 分类/成员获取。行情口径不同；成员广度、涨跌家数、评分、生命周期等仍需必要计算。字段、单位、权限与历史覆盖须核实，不把两种指数序列拼接。
4. 用户确认首期研究驾驶舱维持只读，不迁移观察名单增删改和决策写入；首期暂不接入财务及 Repair Alpha，相关展示位置明确提示不可用。
5. M02 宜先基于现有代码和固定样本完成一个扫描器的有限闭环，明确旧表兼容、日期、复权与单位，再推进另一个扫描器及申万页面。以下“建议”不自动改变原料卡或已有实现。

## 2. 每日入口与日期

旧 [PowerShell 包装](https://github.com/LLeung49/ai_quant_sys/blob/bb0f96d493f6634a08a21750d96bcdd606231926/scripts/run_daily_once.ps1#L1-L33) 转发日期、跳过行情、仅补缺、可选财务、仅计划参数；Mac 可使用等价入口。下面顺序与参数来自 [Python 编排器](https://github.com/LLeung49/ai_quant_sys/blob/bb0f96d493f6634a08a21750d96bcdd606231926/src/data_ingestion/run_daily_market_pipeline.py#L49-L89)。表中“标签”指 `DailyStep` 元数据，**不是**子进程参数。

| 次序/功能 | 旧调用与目标日 | 建议及依赖 |
| --- | --- | --- |
| 行情 | `8-原始行情与复权数据采集.py --start-date 目标日-10自然日 --end-date 目标日`；补缺时 `--missing-only` | 用 TuShare 适配并保留三种价格口径的消费需要；历史窗口和复权锚点另核验，不能假定十天足够 |
| 申万 K 线二级、一级 | `2-run_data_daily.py --level 2/1`；只有日期标签，没有目标日参数 | 优先改用官方行业日线；补上明确目标日和历史范围 |
| 形态雷达 | `9-形态选股雷达.py`；只有标签 | 保留算法与输出；明确传日期及历史窗口 |
| MACD 全市场扫描 | `10-MACD全市场扫描选股.py`；只有标签 | 同上；与 Web MACD 标的池是不同产物 |
| 短期二级、一级 | `sector_rotation2.short_term.run_daily --as-of-date 日 --level 2/1` | 保留短期快照和计算；依赖行业行情、个股及成员事实 |
| 中期二级、一级 | `sector_rotation2.run_daily --as-of-date 日 --level 2/1` | 保留评分、生命周期及历史快照 |
| MACD 标的池 | `sector_rotation2.run_macd_daily --as-of-date 日` | 依赖 ETF/行业行情及池算法，供第一个 Web 标签 |
| 板块机会 | `research.orchestrator.run_daily --as-of-date 日 --level 2` | 依赖中短期快照，供驾驶舱 |
| ETF 候选 | `research.etf_core.run_daily --as-of-date 日 --level 2` | 依赖板块机会、ETF 行情与行业映射，映射可得性待核验 |
| 趋势个股 | `research.stock_alpha.run_trend_daily --as-of-date 日 --level 2` | 依赖板块机会、个股行情和行业成员 |
| 财务与 Repair Alpha | 仅 `--include-financial` 时 `data_ingestion.run_daily_pipeline --as-of-date 日 --mode live_shadow` | 用户确认首期暂不接入；驾驶舱相关位置明确提示不可用 |

非当日目标日时，后三项研究步骤追加 `--mode backfill`；旧代码以本机 `date.today()` 判定。扫描器加载函数未给 `end_date` 时取 qfq 表 `MAX(trade_date)`，因此历史计划的标签不足以证明实际扫描截止日期。旧行情脚本的名单从三行情表中汇总，不能仅凭它保证发现新增上市证券。缺口判断也不能把无响应直接解释为停牌。见 [行情脚本](https://github.com/LLeung49/ai_quant_sys/blob/bb0f96d493f6634a08a21750d96bcdd606231926/src/data_ingestion/8-原始行情与复权数据采集.py#L36-L81)。

## 3. 两个扫描器

两者独立读取 `trade_stock_daily_qfq` 的 `stock_code, trade_date, open_price, high_price, low_price, close_price, volume`，按代码与日期升序批量读取；默认参考最新日期，各自配置 `LOAD_BACK=120`，SQL 自然日查询范围按 1.8 倍预留。字段是**查询证据**，并非已确认类型或索引。

| 功能 | 算法与输出 | 证据及迁移核验 |
| --- | --- | --- |
| 形态选股雷达 | TA-Lib，默认 `LOOKBACK=60`、近期窗口 10；MACD 与 K 线形态；分别输出 `outputs/候选池_股票_日期.csv` 和 `outputs/候选池_ETF基金_日期.csv` | [扫描器](https://github.com/LLeung49/ai_quant_sys/blob/bb0f96d493f6634a08a21750d96bcdd606231926/src/pattern_detection/9-形态选股雷达.py#L18-L73)，[导出](https://github.com/LLeung49/ai_quant_sys/blob/bb0f96d493f6634a08a21750d96bcdd606231926/src/pattern_detection/9-形态选股雷达.py#L467-L584)。需固定样本比对形态、顺序、列及中文编码 |
| MACD 全市场扫描 | MACD 12/26/9、量均线 20、量比阈值 1.5、近 2 日金叉、默认零轴以上；分别输出 `outputs/MACD动能趋势股票池_股票_日期.csv` 和 `outputs/MACD动能趋势股票池_ETF基金_日期.csv`；无命中时跳过 CSV | [参数及读取](https://github.com/LLeung49/ai_quant_sys/blob/bb0f96d493f6634a08a21750d96bcdd606231926/src/pattern_detection/10-MACD全市场扫描选股.py#L34-L76)，[导出](https://github.com/LLeung49/ai_quant_sys/blob/bb0f96d493f6634a08a21750d96bcdd606231926/src/pattern_detection/10-MACD全市场扫描选股.py#L306-L359)。需比较量比、金叉边界、分类和空结果 |

固定输入下对比算法；更换行情源后结果可不同，不能用命中名单完全一致衡量。价格模式 `bfq` 的实际语义和历史刷新仍须以提供方及投影代码核对，不由缩写推断。

## 4. 三个 Web 标签：页面 → API → 数据

[App](https://github.com/LLeung49/ai_quant_sys/blob/bb0f96d493f6634a08a21750d96bcdd606231926/web/src/app/App.tsx#L15-L17) 有三个顶层标签；统一前缀下文简写为 `/api/v1/sector-rotation`。每行是需保留的功能及旧实现依赖，不宣称新项目已实现。

| 页面/子功能 | 旧前端与 API | 旧后端读取/依赖 | 处理 |
| --- | --- | --- | --- |
| MACD 标的池：日期、分类、图及轨迹 | [MacdPoolPage](https://github.com/LLeung49/ai_quant_sys/blob/bb0f96d493f6634a08a21750d96bcdd606231926/web/src/features/sector-rotation/MacdPoolPage.tsx#L82-L148) 调 `/macd-pool-dates`、`/macd-pool`、`/macd-pool-trajectory` | [macd_router](https://github.com/LLeung49/ai_quant_sys/blob/bb0f96d493f6634a08a21750d96bcdd606231926/src/morning_conference/sector_rotation2/api/macd_router.py#L7-L43) → `sector_rotation_macd_pool`、`sector_rotation_macd_entity_daily`；行业详情还请求中短期快照 | 保留接口及池/轨迹，先准备 ETF 和申万数据 |
| 板块轮动：中期、日期、历史轨迹、全市场回放 | [api.ts](https://github.com/LLeung49/ai_quant_sys/blob/bb0f96d493f6634a08a21750d96bcdd606231926/web/src/features/sector-rotation/api.ts#L120-L173) 调 `/available-dates`、`/calendar-availability`、`/snapshot`、`/sector-history`、`/replay` | [repository](https://github.com/LLeung49/ai_quant_sys/blob/bb0f96d493f6634a08a21750d96bcdd606231926/src/morning_conference/sector_rotation2/api/repository.py#L38-L58) → `sector_rotation_sector_daily_snapshot` JOIN `sector_rotation_run_log`；日历还读 `trade_sector_daily` | 保留不同日期、级别、模型及成功状态语义；不能把仅有的最新快照当回放 |
| 板块轮动：短期异动、榜单与历史 | [short_term/api.ts](https://github.com/LLeung49/ai_quant_sys/blob/bb0f96d493f6634a08a21750d96bcdd606231926/web/src/features/sector-rotation/short_term/api.ts#L155-L222)：`/short-term/available-dates`、`/snapshot`、`/history`、`/leaders` | [短期 repository](https://github.com/LLeung49/ai_quant_sys/blob/bb0f96d493f6634a08a21750d96bcdd606231926/src/morning_conference/sector_rotation2/short_term/api/repository.py#L35-L94) → `sector_rotation_short_term_daily_snapshot` JOIN `sector_rotation_run_log` | 保留，与中期分别计算和存储 |
| 行情抽屉：行业 K 线、波段个股及 ETF K 线 | `/sector-kline`、`/etf-kline`；[行业 K 线前端](https://github.com/LLeung49/ai_quant_sys/blob/bb0f96d493f6634a08a21750d96bcdd606231926/web/src/features/sector-rotation/kline/sectorKlineApi.ts#L24-L30) 对 `source=trade_sector_daily` 有字面量校验 | [repository](https://github.com/LLeung49/ai_quant_sys/blob/bb0f96d493f6634a08a21750d96bcdd606231926/src/morning_conference/sector_rotation2/api/repository.py#L60-L125) → `trade_sector_daily`；波段读取 `trade_stock_daily_qfq` JOIN `trade_stock_status`；ETF K 线读 qfq | 保留交互；来源标识与新源语义应同步适配，不能错误声称仍为旧合成指数 |
| 研究驾驶舱：模式、日期、摘要与三类候选 | [research API](https://github.com/LLeung49/ai_quant_sys/blob/bb0f96d493f6634a08a21750d96bcdd606231926/web/src/features/sector-rotation/research-cockpit/api.ts#L36-L45)：`/research/latest-date`、`/today-summary`、`/opportunities`、`/etf-candidates`、`/stock-candidates` | [research_router](https://github.com/LLeung49/ai_quant_sys/blob/bb0f96d493f6634a08a21750d96bcdd606231926/src/morning_conference/sector_rotation2/api/research_router.py#L94-L195) → `research_candidate_snapshot`，关联 `trade_stock_status`、`trade_sector_daily`；候选生成另依赖中短期、ETF 与股票数据 | 保留只读展示和模式，不跨模式伪装回退；`stock_repair` 数据来自可选链路，缺失需可见 |
| 研究驾驶舱：记录 | `/research/watchlist`、`/research/decisions` 的 GET；旧版还支持观察名单 POST/PATCH/DELETE 与决策 POST | [research_router](https://github.com/LLeung49/ai_quant_sys/blob/bb0f96d493f6634a08a21750d96bcdd606231926/src/morning_conference/sector_rotation2/api/research_router.py#L227-L267) → watchlist/decision service → `research_watchlist`、`research_human_decision` | 用户确认首期只读；写入按钮不可用，记录仅在来源可用时读取，不能虚构记录 |

## 5. 旧表、字段和证据等级

以下“需要”是对保留功能的**候选**，不是建表指令。源码中的 SQL 引用和版本化 DDL 可证明代码意图，不证明旧库或新库实际已建。针对行情、状态和板块原始表，本轮未找到并核实完整版本化 DDL，类型、主键、索引、空值约束均标未知。

| 旧名 | 已读字段及类型/键（仅已证实者） | 读写方和建议 |
| --- | --- | --- |
| `trade_stock_daily_qfq` | 查询 `stock_code, trade_date, open_price, high_price, low_price, close_price, volume`；行业合成还读 `amount`；类型/键未知 | 两扫描器、板块波段和 ETF K 线；优先保留字段兼容，[行业合成读取](https://github.com/LLeung49/ai_quant_sys/blob/bb0f96d493f6634a08a21750d96bcdd606231926/src/morning_conference/sector_rotation/sector_index_builder.py#L56-L78) |
| `trade_stock_daily_raw`、`trade_stock_daily_bfq` | 编排器查询 `stock_code, open_price, high_price, low_price, close_price, trade_date`；类型/键未知 | 原行情、三模式检查；是否持久化三张表、哪些下游真正需要，M02 评估 |
| `trade_stock_status` | `stock_code, stock_name, sector_1, sector_2`，类型/键未知 | [industry_meta](https://github.com/LLeung49/ai_quant_sys/blob/bb0f96d493f6634a08a21750d96bcdd606231926/src/morning_conference/sector_rotation/industry_meta.py#L83-L116) 写当前行业、读成员；历史成员需要额外有效期语义，不能用当前值覆盖历史 |
| `trade_sector_daily` | `sector_name, sector_level, trade_date, open_idx, high_idx, low_idx, close_idx, total_volume, total_amount` 等；类型/键未知 | 旧行业合成写入；页面 K 线与中短期读取。优先兼容真实消费字段；[写入字段](https://github.com/LLeung49/ai_quant_sys/blob/bb0f96d493f6634a08a21750d96bcdd606231926/src/morning_conference/sector_rotation/sector_index_builder.py#L187-L224) 和 [中期读取](https://github.com/LLeung49/ai_quant_sys/blob/bb0f96d493f6634a08a21750d96bcdd606231926/src/morning_conference/sector_rotation2/data_loader.py#L75-L108) 包含成员统计，不能只填指数 OHLC |
| `sector_rotation_run_log` | `run_id CHAR(36) NOT NULL` 主键；`as_of_date DATE`、`sector_level TINYINT`、`model_version VARCHAR(32)`、`status VARCHAR(16)` 均非空；日期/层级/版本有索引 | 中短期运行状态被 API JOIN，需保留成功/失败语义；[DDL](https://github.com/LLeung49/ai_quant_sys/blob/bb0f96d493f6634a08a21750d96bcdd606231926/sql/20260804_create_sector_rotation_persistence_tables.sql#L2-L18) |
| `sector_rotation_sector_daily_snapshot` | `as_of_date DATE`、`sector_level TINYINT`、`sector_name VARCHAR(128)`、`model_version VARCHAR(32)`、`run_id CHAR(36)` 非空；前四列唯一；`rs_5/20/60`、广度、评分等 `DECIMAL(18,8) NULL` | 中期、历史和回放；[DDL](https://github.com/LLeung49/ai_quant_sys/blob/bb0f96d493f6634a08a21750d96bcdd606231926/sql/20260804_create_sector_rotation_persistence_tables.sql#L21-L44)；后续增量 DDL 及实际部署状态需另核对 |
| `sector_rotation_short_term_daily_snapshot` | 与中期相同四个身份字段非空并为联合主键；`run_id CHAR(36)` 非空；`ret_1`、广度和评分等 `DECIMAL(18,8) NULL` | 短期页面；[DDL](https://github.com/LLeung49/ai_quant_sys/blob/bb0f96d493f6634a08a21750d96bcdd606231926/sql/20260812_create_sector_rotation_short_term_snapshot.sql#L22-L77)，后续字段变更需另核对 |
| `sector_rotation_macd_pool`、`sector_rotation_macd_entity_daily` | `id BIGINT` 自增主键；`as_of_date DATE, sector_level TINYINT, model_version VARCHAR(32), entity_type VARCHAR(16), stock_code VARCHAR(50)` 非空且五列唯一；`dif/dea/macd_hist DECIMAL(12,4) NULL`、`kama_efficiency DECIMAL(8,4) NULL`；轨迹表有日期索引 | MACD 池及轨迹；[建表源码](https://github.com/LLeung49/ai_quant_sys/blob/bb0f96d493f6634a08a21750d96bcdd606231926/src/morning_conference/sector_rotation2/macd_pool_schema.py#L3-L41) |
| `research_candidate_snapshot` | 源码定义 `id` 主键、候选身份唯一键与排名/执行索引；完整字段及各后续扩展待逐项核验 | 机会、ETF、个股候选共用；[store](https://github.com/LLeung49/ai_quant_sys/blob/bb0f96d493f6634a08a21750d96bcdd606231926/src/morning_conference/sector_rotation2/research/orchestrator/store.py#L23-L56)；不能仅移植一个候选分支 |
| `research_watchlist`、`research_human_decision` | 两表 `id BIGINT` 自增主键；前者 `(user_id, snapshot_id)` 唯一，后者 `(user_id, snapshot_id, created_at)` 索引 | 首期只读，不因旧写入功能自动建表；[名单 DDL](https://github.com/LLeung49/ai_quant_sys/blob/bb0f96d493f6634a08a21750d96bcdd606231926/src/morning_conference/sector_rotation2/research/watchlist/schema.py#L1-L19)、[决策 DDL](https://github.com/LLeung49/ai_quant_sys/blob/bb0f96d493f6634a08a21750d96bcdd606231926/src/morning_conference/sector_rotation2/research/human_decision/schema.py#L1-L18) |
| `sector_rotation_sector_forward_return`、`sector_rotation_backtest_metric` | 分别有 `(as_of_date, sector_level, sector_name, horizon)` 和 `(evaluation_date, sector_level, model_version, horizon, metric_name, window_name)` 唯一键 | [DDL](https://github.com/LLeung49/ai_quant_sys/blob/bb0f96d493f6634a08a21750d96bcdd606231926/sql/20260804_create_sector_rotation_persistence_tables.sql#L46-L73) 属前瞻收益与评估；未证明是首期日常页面必需，不自动搬迁 |

## 6. 直接数据替代与仍需计算

| 旧链路 | TuShare 候选及可精简部分 | 必须保留/待验证 |
| --- | --- | --- |
| `sector_index_builder.py` 使用成员和股票 qfq 算等权合成 OHLC、成交量额，滚动写 `trade_sector_daily`；`2-run_data_daily.py` 默认重算最近 60 个交易日 | [sw_daily](https://tushare.pro/document/2?doc_id=327) 提供申万指数日线，可替代自建指数 OHLC 的成分聚合及递推；旧计算链详见 [builder](https://github.com/LLeung49/ai_quant_sys/blob/bb0f96d493f6634a08a21750d96bcdd606231926/src/morning_conference/sector_rotation/sector_index_builder.py#L87-L181) 和 [每日脚本](https://github.com/LLeung49/ai_quant_sys/blob/bb0f96d493f6634a08a21750d96bcdd606231926/src/morning_conference/sector_rotation/2-run_data_daily.py#L45-L56) | 官方指数不等同等权指数；`open/high/low/close` 对应旧 `*_idx` 仅为候选映射，量额单位、口径、复权、历史及权限待验证。新来源独立标识并重算快照 |
| AKShare 分类及逐行业成分调用，写入 `trade_stock_status.sector_1/sector_2` | [index_classify](https://tushare.pro/document/2?doc_id=181) 提供分类；[index_member_all](https://tushare.pro/document/2?doc_id=335) 提供层级代码、证券及纳入/剔除日期，候选替代旧抓取 | 记录分类版本、成员有效期；历史覆盖、分页/上限、权限和当时可得时间待证，当前成员不可代替历史成员 |
| 成分股参与度、上涨/下跌/平盘、领涨股、短期广度等 | `daily`/`daily_basic` 等提供个股事实，结合目标日有效成员按需计算；涨跌停候选 `stk_limit` | 非 `sw_daily` 直接等价字段；需规定停牌、缺行情、分母、涨跌停和换手率的语义。旧占位 0 不应代表真实值 |
| 市场基准、相对强度、评分、阶段、生命周期与候选 | 在行业日线和必要成员事实齐备后运行旧业务计算 | 依赖来源改变而变化，不承诺排名相等；固定相同输入对照算法，来源变化单独对照 |
| 股票/基金日行情、因子、主数据 | 候选 `daily`、`adj_factor`、`fund_daily`、`fund_adj`、`stock_basic`、`fund_basic`、`trade_cal`，减少逐证券抓取与手工名单 | ETF/股票/申万量额分别核对；复权锚点、分页和上市/退市区间需测试。能否按交易日批量获取取决于接口权限 |

既有 字段映射（重建前参考，已归档） 和 有限能力记录（重建前参考，已归档） 对单样本有所记录，不代表本轮调用、全历史覆盖、数据许可或真实集成已通过。`index_daily` 不能默认替代申万专用 `sw_daily`。

## 7. 新旧存量对照：不以已有表作为需求

| 当前存量 | 用途及使用证据 | 本次取舍 |
| --- | --- | --- |
| `qs_bars`、`qs_batches` | `sql/001` 中前者按批次/代码/日期/模式保存 JSON，后者保存批次与状态；`src/quant_sys/storage.py` 读写 | 和旧 qfq 分列 SQL 不兼容；比较适配或简化成本，行情优先旧字段语义，不强制双写 |
| `qs_exclusions`、`qs_checkpoints` | 批次排除及分片游标；`storage.py` 使用 | 仅在确有无法由行情和运行结果恢复的需求时保留；不得把所有缺口视为停牌 |
| `qs_releases`、`qs_current`、`qs_events` | 发布版本、当前指针、发布/回退事件；`storage.py`、`scanner_cli.py` 使用 | 旧业务按快照/运行状态消费；比较事务保护能否满足需求，避免默认引入整套发布系统 |
| `qs_scanner_gaps`、`qs_scanner_universe` | `sql/002`、`003`，`scanner_market_source.py` 读写缺口与已观察名单 | 对照 `trade_stock_status`、行情和日历能否推导，记录必须保留的例外及测试，不因已有代码就定为必需 |
| B01 worktree 的 `qs_scanner_gap_requests` / 拟议 `004` | `asset_type, target_date, security_code, requested_start_date`；记录补采起点，联合主键前三列；该 worktree 的 source 读写 | **主目录无 004，独立 worktree 未提交，未应用。** 首先评估能否从行情、上市区间和目标窗口推导；无法推导的状态才讨论额外记录，不预设必建表 |
| 当前两个扫描器和数据模块 | `src/quant_sys/pattern_radar.py`、`macd_market_scanner.py`、`scanner_market_data.py`、`scanner_market_source.py` 等及对应 tests；主目录有 B03 未提交修改 | M02/M03 比对既有算法、夹具、接口与旧固定版；本报告未重新执行测试，不将旧测试结论当新路线验收 |
| B01 独立 worktree | `feat/b01-market-data-r2` 有未提交 source、价格投影适配及测试；`adapters/tushare_prices.py` 含投影函数 | 只读比较、保留现有工作；权限、投影及真实 MySQL 成功与否需另行验证，不能直接宣称合入或完成 |

主工作区和 `/Users/liangnuxi/.codex/worktrees/c1e6/ai_quant_sys_tushare` 开始前均有未提交内容；本轮不修改业务代码、旧库或该 worktree。上表 SQL 文件是代码库候选 DDL，不代表独立数据库现状。

## 8. 已确认范围与待核验事项

- **已确认：驾驶舱只读。** 首期不迁移观察名单增删改及决策写入，相关旧按钮明确不可用；已有记录仅在可用来源存在时读取，不虚构记录或连接旧库。
- **已确认：财务和 Repair 暂不接入。** 首期保留相关展示位置或入口并明确提示不可用；板块机会、ETF 和趋势个股候选继续作为目标。ETF 与行业映射、完整候选字段及许可仍需各切片追踪。
- **源与数据：** 核验真实接口权限、分页、历史成员、量额单位、复权和独立新库 DDL；对失败、缺口和历史日期做离线测试，再单列有限真实集成。旧库未连接，旧实际 schema 未验证。
- **许可：** 旧源码复制/分发前确认许可；本报告只给必要的事实与引用。
- **执行顺序：** 根据 路线图（重建前参考，已归档） 编写 M02 原料卡，先核验可复用的 B01–B03 工作，再完成首个扫描闭环；随后 M03–M08 分别恢复第二扫描器、申万/ETF、MACD 池、板块、驾驶舱和每日总入口。

## 9. 固定版本证据索引

| 路径（固定 commit 下） | Git blob SHA |
| --- | --- |
| `scripts/run_daily_once.ps1` | `e9f05dd7b0e164a224d4ef9e25e7721a1a21d9b8` |
| `src/data_ingestion/run_daily_market_pipeline.py` | `648b26e3b42ca881ee075e84e20643f7727bbf2f` |
| `src/data_ingestion/8-原始行情与复权数据采集.py` | `e8b06d69fcee4f6760d237729be41825dd1ed468` |
| `src/pattern_detection/9-形态选股雷达.py` | `f1fd00b1086a10fac0b5d61c430a04979b79fde9` |
| `src/pattern_detection/10-MACD全市场扫描选股.py` | `a242c0561bfc7c867c69aaf090f2d8f9d01fe4b1` |
| `src/morning_conference/sector_rotation/sector_index_builder.py` | `af99be89ead49930cacf3b42e9d5ce45326f958f` |
| `src/morning_conference/sector_rotation/industry_meta.py` | `441e794bd33308aae90c5e5c7e742ba3aec0e9db` |
| `src/morning_conference/sector_rotation/2-run_data_daily.py` | `ba0202ab47c7f6e385db776d7d851754c9ed998f` |
| `src/morning_conference/sector_rotation2/api/repository.py` | `d777520f00859916cae5430a7ac901261f6cb5e2` |
| `src/morning_conference/sector_rotation2/api/macd_router.py` | `5f8fbad5f212ed52e409e88a2a8153d99baa8ec2` |
| `src/morning_conference/sector_rotation2/api/research_router.py` | `67d8f34a10faa87198c4b974916a37e82d6d4967` |
| `src/morning_conference/sector_rotation2/short_term/api/repository.py` | `c12219ec5abd5b78357b19120aea8068f4c3e316` |
| `src/morning_conference/sector_rotation2/macd_pool_schema.py` | `fbc92f0d9139048376992bd422559dcfc6d8c383` |
| `src/morning_conference/sector_rotation2/research/orchestrator/store.py` | `63ca2bea056cf080459c30495493bc6bc3c979f0` |
| `src/morning_conference/sector_rotation2/research/watchlist/schema.py` | `43a2cfeee5eeeebc9efd3d8b5a610c4911c4f62e` |
| `src/morning_conference/sector_rotation2/research/human_decision/schema.py` | `f7f94c2147bd5b916bf0be39b18a3dbb18f8523d` |
| `sql/20260804_create_sector_rotation_persistence_tables.sql` | `fa9a6f485753e92034ea0000c95c081bf84c3c56` |
| `sql/20260812_create_sector_rotation_short_term_snapshot.sql` | `53b3bf7fefc80487a1399b301597c0444c69b461` |
| `web/src/app/App.tsx` | `4c521f05b13afb5fbe814c24e927274ea1d07f55` |
| `web/src/features/sector-rotation/MacdPoolPage.tsx` | `bcf63d1bb879cfea7bcb3ba0f3bfe5007c4b208b` |
| `web/src/features/sector-rotation/api.ts` | `89b978845200782077fd6506a36acc3bd1753cac` |
| `web/src/features/sector-rotation/short_term/api.ts` | `d6e94614bd9c08ec3fa13eff0a72f72fadaba444` |
| `web/src/features/sector-rotation/kline/sectorKlineApi.ts` | `2c28c7512b45a63c4cbfca671e1795b7cf2989ff` |
| `web/src/features/sector-rotation/research-cockpit/api.ts` | `2b6cc24544ff1704462041010e04b2ab35af6ee1` |

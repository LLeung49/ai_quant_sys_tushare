# C10：恢复 MACD 标的池

日期：2026-12-04。状态：**原料卡已审阅；规格、计划和任务待审阅，编码与验收未开始**。

2026-12-05 用户授权只读同日 TuShare 本地名单快照补充 ETF 名称及债券筛选依据；名称无法确认仍跳过。

2026-12-04 用户明确调整验收口径：旧版对照仅使用固定旧纯函数和同输入离线 fixture，不再拉取真实 AKShare 历史；真实验收直接读取正式库现有 TuShare ETF 与行业行情，不联网补数，可建 MACD 结果表并对 2–3 个已有交易日计算落库、回读及浏览器验证。该最新口径取代下文原先涉及有限 AKShare 实测的历史表述。

## 1. 做什么

恢复旧版 MACD 标的池：在选定交易日，查看满足金叉条件的 ETF、申万一级和二级行业，以散点图、排名及短轨迹观察它们的趋势，点击后复用现有行情抽屉。它是行业/ETF 观察工作台，不是 C04 的股票和 ETF 中文扫描器；两个入口均保留。

```mermaid
flowchart LR
  Q["C02 ETF 前复权日线"] --> M["旧 MACD 池计算"]
  S["C06 申万行业日线"] --> M
  M --> P["每日入池与全实体指标"]
  P --> W["日期、散点、排名、轨迹"]
  W --> D["C09 行业 / ETF 行情抽屉"]
  C["C07 / C08 行业快照"] --> D
```

运行入口只处理明确指定的日期和层级；页面只查询本库。已有数据不足时展示真实可用日期、缺失与覆盖，不自动补历史、调用外部行情源或伪造轨迹。

## 2. 旧版事实与选择

固定旧提交 `bb0f96d493f6634a08a21750d96bcdd606231926` 的源码已从只读归档物理核对，未连接旧库：

| 源码及 Git blob | 已核对的行为 |
| --- | --- |
| `src/morning_conference/sector_rotation2/macd_pool.py` `82807faaf1107ec2f405603e52181b6d0c526735` | ETF 与行业读取日线，计算 MACD、金叉、量比及趋势指标；保存触发和未触发的每日指标 |
| `macd_pool_store.py` `0913bac8db1b122e9c5f4b492ca2e99fd449eac0`、`macd_pool_schema.py` `fbc92f0d9139048376992bd422559dcfc6d8c383` | 两张旧消费表；按日期、层级、模型替换，事务中共同写入 |
| `api/macd_router.py` `5f8fbad5f212ed52e409e88a2a8153d99baa8ec2`、`run_macd_daily.py` `4e59e787539658122f681d25a7a2cb09fb9f7f96` | 手动生成及查询池、历史轨迹、可用日期等；旧的空结果和运行成功状态不能直接等同 |
| `web/src/features/sector-rotation/MacdPoolPage.tsx` `bcf63d1bb879cfea7bcb3ba0f3bfe5007c4b208b`、`MacdPoolChart.tsx` `e9f89a4639d313834280da309fd749808687cfc5`、`macdPoolOption.ts` `d5d19f88ec5c520cb6b666277c1886210509772c` | 日期选择、三级分类、散点与轨迹、排名和行业详情；优先复用旧工作台布局与交互，适配新接口 |
| `detail/MarketOnlyDrawer.tsx` `7e70f6d636b031589da71ca7b668b3c24c19c234`、`tests/test_sector_rotation2_macd_pool.py` | 行情抽屉与旧算法测试的基线；实际使用现有 C09 抽屉，不复制第二套行情实现 |

旧工作台横轴 KAMA 效率、纵轴 ADX，点大小反映量比、颜色反映涨跌、形状区分实体、透明度反映金叉距今；排名按 ADX × KAMA 效率。轨迹有 2–5 个真实观察点才画，变化状态按效率 ±0.05、ADX ±2 判断。缺指标不能变成 0 或虚构轨迹。

| 方案 | 保留/放弃 | 原因 |
| --- | --- | --- |
| 直接使用固定旧版源码和现有本地表 | **适配** | 保留算法和工作台，调整数据库、安全配置及已变化的接口 |
| 用 C04 扫描结果代替标的池 | 放弃 | 股票扫描器与这里的行业/ETF 池、阈值和图表不是同一能力 |
| 用 C07/C08 排名替代 | 放弃 | 指标、候选规则与旧 MACD 池不同；它们仅作详情补充 |
| 重建平台、回填全历史或新增调度系统 | 放弃 | 个人本机无此必要；按需手动运行，沿用现有每日入口 |

三个易错处：①旧池 `macd_hist = DIF - DEA`，图表柱线常用两倍值，不能混用；②旧行业查询只提供 close 与 volume，ADX 的高低价回退到 close，擅自加入 OHLC 会改变基线；③旧 ETF 名称可走网络且前端会隐藏无名称项，本项目改为本地名称缺失时显示代码和缺失提示，不因此漏掉候选，也不在页面联网。

## 3. 上游约束与边界

| 约束 | 本卡承接 |
| --- | --- |
| 一次一个能力，先旧版 AKShare 基线再 TuShare | 同输入离线 fixture 对照固定旧函数；不额外拉取 AKShare 历史。正式库只读现有行情，按用户授权建结果表并计算 2–3 日 |
| 不连旧库、不分发旧私有源码 | 只读固定提交和测试；源码仅用于本地适配，凭据只放环境变量或忽略文件 |
| 优先旧消费表及现有后端 | 使用旧两表和已有运行日志、路由及数据库配置；不新增通用平台 |
| 数据来源、时点与覆盖真实可见 | 只读对应来源和目标日以前行情；当前 qfq 基准不冒充历史当时快照，样本不足、过期或来源不明单列 |
| 不扩大 C09 补数范围 | 301661.SZ 相关两行业保持 partial，362 只 pending 保持隔离，不追查、不批量修复，不为了 C10 追补更早短期历史 |
| 日常可用与限流 | 页面只读本库；不引入自动下载或定时，任何后续来源请求遵守共享每分钟 200 次预算和已有实际限流能力，不把文档当运行保证 |
| 现有三个 Web 标签、扫描器和每日入口 | 增加/恢复旧标的池入口，保留既有功能；接入既有手动每日入口，失败显式报告 |
| 财务 / Repair Alpha 暂不接入 | 旧表对应字段保留兼容，值为空；不新接财务数据或算法 |

当前只核对到正式库不存在两张 MACD 池表；这不是对数据充分性或后续写入授权的证明。不得默认现有每个 ETF/行业都有所需 120 根有效行情。

## 4. 输入、输出与消费者

**用户输入：** 交易日期、申万层级 1 或 2、页面选择的 ETF 或行业、可用来源；每日运行显式传入日期和层级。日期缺省策略和 CLI 具体参数交后续任务审查，不能把非交易日偷偷换成其他日。

**系统衍生：** 股票代码、行业代码和名称、MACD/金叉、量比、排名、轨迹、覆盖状态和实际行情末日。只取不晚于目标日的记录；目标日缺行标记过期/跳过，不用最后一条旧行情冒充当天。ETF 使用本地 `trade_stock_daily_qfq` 和 `trade_stock_status`，行业使用 `trade_sector_daily` 与 `trade_sw_industry`；行业代码须按日期和层级唯一可验证地匹配，不能仅凭同名猜测。`total_volume` 为现有行业成员聚合量，缺失或 partial 要披露，不宣称是官方指数成交量。

**输出：** 每日触发池、全实体每日指标、成功运行/来源信息；只读 API 提供目标日结果、实际可用日期与指定实体有界轨迹。有效运行但零入池显示空池；没有成功运行显示尚未生成；数据质量不足、请求错误分别显示。页面展示 ETF、一级、二级三个分组、日历、散点、排名、真实轨迹及抽屉；行业详情尽可能关联当日 C07/C08，缺失只影响附加信息。

## 5. 使用示例及流程

假设测试库 2026-12-01、12-02 的 ETF `510300.SH` 均有合法输入并分别计算过：用户选择 12-02，若符合 ETF 金叉及量比条件，它出现在 ETF 排名和散点中；轨迹仅连接这两次真实指标。点击后 C09 抽屉以 ETF 类型、代码和 12-02 截止日读取 K 线。如果只有一天指标，仅显示单点；12-02 实际没有行情则报告跳过，不能拿 12-01 补充。示例不是对正式库计算结果的断言。

```mermaid
sequenceDiagram
  actor U as 用户
  participant R as 手动每日入口
  participant DB as 项目数据库
  participant W as 标的池页面
  U->>R: 指定日期和层级
  R->>DB: 读取同源、截止目标日的 ETF / 行业行情
  R->>R: 旧算法计算，统计可用与跳过
  R->>DB: 一个事务替换两张结果表并记录成功
  U->>W: 选择已有日期、查看散点和排名
  W->>DB: 仅读成功运行及实体历史
  U->>W: 点击 ETF 或行业
  W->>DB: 经现有 C09 API 读取对应行情
```

## 6. 旧计算与适配口径

- 输入窗口为向前 220 个自然日，排序后取最近最多 120 条有效观察。ETF 代码前缀包括 15、16、50、51、56、58；排除 511 与名称包含债、国债、信用债、短融、货币、现金管理、同业存单的基金。名称缺失需标明筛选证据不足，不能悄悄断言不是债券 ETF；具体归类处理在规格中明确并有测试。
- EMA 使用 pandas `adjust=False`，快 12、慢 26、信号 9 及旧 `min_periods`；金叉回看 7 根。ETF 需要当前及金叉处 DIF/DEA 均在零轴上方，量比阈值 1.5；行业不要求零轴上方，阈值 0.8。量比使用成交量 SMA20 以及当前/金叉位置的旧规则，逐项以固定源码和 fixture 对照。
- ADX14 为旧简单滚动 TR/DM、DX；RSI14 使用简单滚动；Hurst 窗口 60；KAMA 效率使用最近最多 11 个价格；另计算 MA60 上方状态。样本不足或分母无效为缺失，不填零；行业 close/volume 原始输入和旧 high/low 回退语义保持一致。
- 固定旧函数先在同一离线 fixture 对照每个结果和入池布尔值，不再额外拉取真实 AKShare 历史；TuShare 阶段保留算法，明确行情来源、复权与覆盖差异，不要求不同源价格和结果逐值相同。C04 中直接指标优先的选择不证明旧池 MACD 字段和口径等价，不能未经验证替换。
- 不使用未来价格；ETF 只读通过验证且锚点一致的 qfq，pending 隔离。行业 partial 或缺量如实暴露，不能默认为完整。历史轨迹只用已计算的真实日期，不承诺自动获得 11 日或 3 日 MACD 结果。

## 7. 物理数据契约

现有输入表为 `sql/001_market_daily_tables.mysql.sql` 的 `trade_stock_daily_qfq`（价格 `DECIMAL(20,6)`，带来源、复权锚点和校验状态）、`sql/002_sw_industry_members.mysql.sql` 的 `trade_stock_status` / `trade_sw_industry`，以及 `sql/003_sector_daily.mysql.sql` 的 `trade_sector_daily`（`sector_code`、`sector_level`、`trade_date`、`close_idx`、可空 `total_volume`、`data_source`、`coverage_status`）。原始列定义以这些文件为准，不复制成第二份。

拟在 `sql/007_macd_pool.mysql.sql` 延续旧消费表；下面列出完整目标字段。相较旧版，仅扩大名称长度与 `close` 精度以适配现有代码和 ETF 价格，不新增财务来源。两张表在隔离的基线库与项目库分别建，不能将来源混写同一唯一键。

```sql
CREATE TABLE sector_rotation_macd_pool (
 id BIGINT NOT NULL AUTO_INCREMENT,
 as_of_date DATE NOT NULL, sector_level TINYINT NOT NULL,
 model_version VARCHAR(32) NOT NULL, run_id CHAR(36) NOT NULL,
 entity_type VARCHAR(16) NOT NULL DEFAULT 'stock', stock_code VARCHAR(50) NOT NULL,
 stock_name VARCHAR(128) NULL, sector_1 VARCHAR(128) NULL, sector_2 VARCHAR(128) NULL,
 close DECIMAL(20,6) NULL, change_pct DECIMAL(8,2) NULL,
 dif DECIMAL(12,4) NULL, dea DECIMAL(12,4) NULL, macd_hist DECIMAL(12,4) NULL,
 vol_ratio DECIMAL(8,2) NULL, vol_ratio_gc DECIMAL(8,2) NULL, gc_offset TINYINT NULL,
 gc_label VARCHAR(20) NULL, gc_dif DECIMAL(12,4) NULL, gc_dea DECIMAL(12,4) NULL,
 adx_14 DECIMAL(8,2) NULL, rsi_14 DECIMAL(8,2) NULL, hurst_60 DECIMAL(8,4) NULL,
 kama_efficiency DECIMAL(8,4) NULL, above_ma60 TINYINT(1) NULL,
 sector_2_5d_return DECIMAL(8,2) NULL, main_capital_net_inflow_20d DECIMAL(20,2) NULL,
 chan_first_buy TINYINT(1) NULL, created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
 PRIMARY KEY (id), UNIQUE KEY uk_macd_pool_date_level_code
 (as_of_date, sector_level, model_version, entity_type, stock_code),
 KEY idx_macd_pool_sector (sector_level, sector_1, sector_2), KEY idx_macd_pool_run (run_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
CREATE TABLE sector_rotation_macd_entity_daily (
 id BIGINT NOT NULL AUTO_INCREMENT,
 as_of_date DATE NOT NULL, sector_level TINYINT NOT NULL,
 model_version VARCHAR(32) NOT NULL, run_id CHAR(36) NOT NULL,
 entity_type VARCHAR(16) NOT NULL, stock_code VARCHAR(50) NOT NULL,
 stock_name VARCHAR(128) NULL, sector_1 VARCHAR(128) NULL, sector_2 VARCHAR(128) NULL,
 close DECIMAL(20,6) NULL, change_pct DECIMAL(8,2) NULL,
 dif DECIMAL(12,4) NULL, dea DECIMAL(12,4) NULL, macd_hist DECIMAL(12,4) NULL,
 vol_ratio DECIMAL(8,2) NULL, vol_ratio_gc DECIMAL(8,2) NULL, gc_offset TINYINT NULL,
 gc_label VARCHAR(20) NULL, gc_dif DECIMAL(12,4) NULL, gc_dea DECIMAL(12,4) NULL,
 adx_14 DECIMAL(8,2) NULL, rsi_14 DECIMAL(8,2) NULL, hurst_60 DECIMAL(8,4) NULL,
 kama_efficiency DECIMAL(8,4) NULL, above_ma60 TINYINT(1) NULL,
 is_triggered TINYINT(1) NOT NULL DEFAULT 0,
 created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
 PRIMARY KEY (id), UNIQUE KEY uk_macd_entity_daily
 (as_of_date, sector_level, model_version, entity_type, stock_code),
 KEY idx_macd_entity_trajectory (sector_level, model_version, entity_type, stock_code, as_of_date)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
```

复用 `sql/004_sector_rotation_medium_term.mysql.sql` 中的 `sector_rotation_run_log`，以独立 MACD 模型标识避免与中短期运行混淆；结果与成功日志按 `run_id`、日期、层级、模型和 `source_stage` 校验。可用日期来自存在有效全实体指标且关联成功日志的运行，而非仅从触发池取日期，因此零触发可与未运行区分。两表替换和成功日志须在同一事务提交，失败回滚，不覆盖先前成功结果；全无有效实体不得标成功。来源隔离仍由数据库及来源校验共同保证，不能把 `source_stage` 当作旧表唯一键已有的一部分。

## 8. 接口与复用边界

旧 `macd_router.py` 的结果、日期与轨迹接口作为契约参照，沿用现有 FastAPI 挂载方式和参数校验，前端适配实际返回字段；不复制旧项目的配置、全局状态或其他不需要的服务。日期、层级、模型、来源及 `(entity_type, code)` 构成读取上下文；轨迹只返回真实成功运行中的有界日期，不能跨来源拼接。

旧 ETF K 线请求使用 `stock_code`，现有 C09 `/api/v1/sector-rotation/etf-kline` 使用 `code`；行业查询使用 `sector_code`、`level`、`end_date`、`source_stage`。页面适配现有接口，不重复造行情 API；复用 `web/src/features/sector-rotation/MarketDrawer.tsx` 时需允许初始实体为 ETF 或行业，并以选中日期作为截止日。行业代码不可唯一解析时显示不可用；不以名称代替代码猜测。保留实际行情末日、复权来源和质量提示。

```mermaid
flowchart TD
 A["用户选择日期 / 层级"] --> B{"成功运行且有全实体数据?"}
 B -- 否 --> C["未生成或数据不可用"]
 B -- 是 --> D{"触发池是否为空?"}
 D -- 是 --> E["空池及覆盖说明"]
 D -- 否 --> F["分组、散点、排名及真实轨迹"]
 F --> G{"实体身份可验证?"}
 G -- 是 --> H["复用 C09 行情抽屉"]
 G -- 否 --> I["显示原因，不猜代码"]
```

## 9. 实施范围与文件白名单

后续规格可在以下最小集合中按实际需要取舍，不预先创建：

| 范围 | 预期文件 |
| --- | --- |
| 旧算法与存取 | `src/morning_conference/sector_rotation2/macd_pool.py`、`macd_pool_store.py`、`macd_pool_schema.py`、`run_macd_daily.py`；`sql/007_macd_pool.mysql.sql` |
| API | `src/morning_conference/sector_rotation2/api/macd_router.py`、现有 `api/router.py`，必要时复用现有 repository |
| 页面 | `web/src/features/legacy-sector-rotation/MacdPoolPage.tsx`、`MacdPoolChart.tsx`、`macdPoolOption.ts`，现有 `web/src/main.tsx` 和 `web/src/features/sector-rotation/MarketDrawer.tsx`；只迁入必需的旧组件 |
| 手动日常入口 | `scripts/daily_local.py`，复用现有执行次序，行业数据成功后运行 MACD；不创建调度服务 |
| 验证与说明 | 相应算法/API/MySQL/每日入口测试及 Web 必要测试，`README.md`、`docs/STATUS.md`、`docs/reports/C10-macd-pool-acceptance.md`；按项目流程生成一套规格、计划和任务 |

若物理路径与现有代码实际挂载不同，任务审查时明确调整；不复制整个旧仓库、不引入第二套图表或抽屉平台。

## 10. 验收设计（均为 NOT_RUN）

1. 离线同输入对照固定旧算法：金叉边界、零轴、ETF/行业阈值、量比、各趋势指标、缺值与排序；验证名称缺失、债券排除和目标日缺行。
2. 固定测试库事务验证：成功写两表、非触发实体保留、零触发成功可查询、重复运行幂等、途中失败回滚且先前结果完好；不同来源与层级不串数据。
3. API 验证日期、来源、层级、身份及轨迹限制，区别零结果、未运行、质量不足和错误；禁止未来行情和无成功日志结果。
4. 离线旧函数对照后，以允许范围内的 TuShare 本地数据验证，记录来源、差异、数量和跳过原因；缺输入明确标记，不由网络失败推导成功。
5. Web 构建及浏览器实测：三级分组、日期、图例和排名；至少两日真实数据时轨迹可见，单日清楚提示；ETF 与行业抽屉各验证实体、截止日、K 线和来源。C09 中期、短期及股票抽屉不回归。
6. 完整默认离线回归、Web 构建及实际命令和限制写入验收报告；不以本卡或 C09 既有测试数冒充 C10 验收。

## 11. 本轮交付与下一步

原料卡已获审阅；当前按 `numi-slice-dev` 编制规格、计划与任务，审阅通过后再进行一致性分析与实现。没有连接旧库或调用行情源。C10 是否已有足够同源连续行情、部分行业量的可用程度，以及有限来源对照结果，均留待实测，不预先承诺覆盖率。

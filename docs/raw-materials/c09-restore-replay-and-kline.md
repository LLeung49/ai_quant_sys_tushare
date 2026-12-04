# C09：恢复回放、历史轨迹与行情抽屉

日期：2026-12-03。状态：**原料卡已审阅；规格、计划与任务待审阅，实施和真实验收均未开始**。采用个人本机实用尺度，复用已合入主干的 C07/C08；不把此前成功快照视为每日历史已齐全。

## 1. 做什么

C09 像给现有板块看板加一个“时间遥控器”和“行情放大镜”：选一段已经有快照的日期，逐日回看行业轮动；点行业、股票或 ETF，查看截止该日的行情和相关信息。

```mermaid
flowchart LR
  M["C07 中期成功快照"] --> R["回放与行业轨迹"]
  S["C08 短期成功快照"] --> R
  D["C06 申万行业日线"] --> K["行情抽屉与K线"]
  Q["C02 股票 / ETF qfq"] --> K
  H["C05 本地历史成员及边界行情"] --> K
  R --> W["板块轮动页面"]
  K --> W
```

保留中期和短期入口，在现有页面增加历史回放、最多 5 行业轨迹和行情抽屉；时间线、行业、实体身份与来源随选择联动。缺快照、缺行情和真实请求失败分别显示，不虚构中间日期或隐藏入口。

## 2. 为什么这样设计

**旧实现。** 固定旧提交 `bb0f96d493f6634a08a21750d96bcdd606231926` 的源码已只读核验：

| 旧源码 | 实际行为 |
| --- | --- |
| `web/src/features/sector-rotation/replay/MarketReplay.tsx`、`ReplayControls.tsx` | 预加载成功快照后本地逐帧；上一帧、播放/暂停、下一帧、时间轴，0.5×/1×/2×，基准间隔 900ms。播放时不反复请求 |
| `history/SectorTrajectory.tsx`、`useHistoryData.ts`、`useReplayData.ts` | 最多 5 个行业；以 velocity/acceleration 画历史轨迹，缺值断线；仅有一个日期时不假装形成时间序列 |
| `detail/MarketOnlyDrawer.tsx`、`SectorDetailDrawer.tsx` | 详情抽屉读取行业或 ETF K 线，支持关闭、Escape、窗口切换和短期历史；旧卡片也展示中期、短期信息 |
| `api/repository.py`、`api/router.py` | 成功运行日志关联历史快照；`/sector-kline`、`/etf-kline` 最多 350 根、先倒序取最近再升序返回；波段领涨读 qfq 和当前行业映射 |
| `api/sector_waves.py`、`api/kline.py` | 收盘较低点上涨至少 8%，从峰值回撤至少 5% 确认为上涨波段；尾部上涨中波段保持未确认；波段前一日到峰值日的有效股票前复权涨幅排名前三；上海时区零点毫秒时间戳，跳过非法 OHLC、未来行并报告数量 |
| `kline/sectorKlineConfig.ts`、`sectorKlineApi.ts` | 显示窗口 60/120/250，默认120；MA 5/10/20/60、BOLL 20/2、VOL 5/10、MACD 12/26/9；旧响应写死 `equal_weight_composite_index` 和 `trade_sector_daily` |

旧 Git blob 分别为：MarketReplay `afd4224dd20c628ee5e58ccbaafdacf6b689fa9f`、ReplayControls `f4192ffdb45e3f4c80b22be8faa6bb042f43087f`、SectorTrajectory `68543d56ec762cdcefe6bff902fe78bb7c6df0e2`、MarketOnlyDrawer `7e70f6d636b031589da71ca7b668b3c24c19c234`、repository `d777520f00859916cae5430a7ac901261f6cb5e2`、router `8ebb1634e798e2f036383c87446e211260886818`、kline `14fb1b6b4ad751216504e0b2a9f850068641316e`、sector_waves `8678bd9c313c17ce29afdf4d41abc7042d522539`。只读副本在本机 `/tmp/c09_legacy*`，不是运行时依赖，不提交或分发。

**现有实现。** `src/morning_conference/sector_rotation2/api/{router,repository}.py` 已有中期 `/available-dates`、`/calendar-availability`、`/sector-history`、`/replay` 和短期 `/history`，以及对应 `web/src/features/sector-rotation/api.ts` 调用；中期页面目前主要显示排名，短期页仅展示单行业短历史并提示抽屉未接入。C08 对 2026-12-01 的真实验收只有目标日证据，不代表已有足够连续历史供播放。

**仅做必要适配。** 复用已有只读 API/数据库和 React/Vite；补缺少的行情读取与页面交互，不复制旧项目庞大组件树，回放及轨迹用 React/SVG；行情抽屉允许增加旧项目同款 klinecharts，覆盖 K 线及 MA/BOLL/VOL/MACD，不引入其他前端库。申万官方 `tushare_sw_daily_v1` 不能显示为旧等权合成指数；ETF/股票显示实际 qfq 来源与基准。旧波段算法按相同输入保留，历史领涨需按当日有效成员；证据不足则显示不可用，不用当前行业映射冒充历史。

**三个容易踩的坑。**

1. **时点与日期：** 当天没有成功快照时，取最近一条会把旧数据当当天；前端帧只使用真实成功日期，缺日显式标记，任何 K 线行不得晚于请求截止日。
2. **复权与单位：** 行业指数与股票/ETF qfq 不是同一口径；数据库量为手、额为元，行业 `data_source` 与 qfq `rebuild_source/adjustment_asof` 必须展示或保留，不能再次换算或把当前前复权快照宣称为历史当时可得版本。
3. **成员和缺值：** 旧波段领涨依赖当前 `trade_stock_status`，用于历史会引入未来成员；只用 C05 本地成员半开区间核验波段两端成员资格，且两端须有真实有效 qfq 行情；缺成员或价格时不猜测、不补零，标记 `partial/not_available`。两端行情不能证明整个历史区间的上市状态或完整 PIT。

## 3. 执行前提与边界

### 3.1 上游架构约束承接

| 约束 | C09 承接 |
| --- | --- |
| 用户个人本机，轻量和少文件 | 复用 C07/C08 的存取与页面，单进程手动启动，不建平台、队列或定时 |
| 保留回放、历史轨迹、行情抽屉及其可见交互 | 回放逐帧、五行业轨迹、行业/股票/ETF K 线、指标、波段和领涨均列入本卡；功能不可用必须解释原因 |
| 使用实际旧表/字段及官方数据 | 只读 `trade_sector_daily`、`trade_stock_daily_qfq`、C05 成员与 C07/C08 快照及日志；不重建等权行情、不连旧库 |
| 数据来源与历史时点可见 | 快照仅读取成功运行；按来源、模型、层级分组；qfq 为当前数据库保存的复权基准，不冒充历史版本 |
| 行业历史成员不可用当前映射替代 | 仅读本地 C05 半开区间及两端有效 qfq；成员观察或上市历史证据不足时标明局限，行业波段仍可见 |
| 股票与 ETF 均保留 | 分别验证 qfq 的股票与场内 ETF；同代码不能误判类别，不混旧库或 BFQ |
| 中转 200 次/分钟共享 | 本卡抽屉及历史行情只读本库，不发任何实时 TuShare 请求；不调用 `fetch_stock_listing_intervals` |
| 凭据/库边界、离线优先 | 凭据留环境/忽略文件，默认测试不联网；真实读取限定当前独立正式库，只读；不自动下载、建表、提交或发布 |
| 已批准的实用尺度 | 不因 0.5% 内边缘缺口无限追查；整体缺陷、日期错配和混源仍须修复 |

现有行业行情、C07/C08 目标日快照已阶段验收；多日快照是否足够须**实际只读盘点**。没有两日成功快照时播放验收标 `not_available`，不能重复同一天充数；需要生成历史快照时单列范围后执行，不能默认重刷全市场历史。

## 4. 依赖与消费者

| 依赖 | 实际入口/物理表 | 用途 |
| --- | --- | --- |
| C07 | `/calendar-availability`、`/sector-history`、`/replay`；`sector_rotation_sector_daily_snapshot` / `sector_rotation_run_log` | 成功日期、中期轨迹与回放 |
| C08 | `/short-term/available-dates`、`/short-term/history`；`sector_rotation_short_term_daily_snapshot` | 短期历史与详情；不将不同模型快照混为一条曲线 |
| C06 | `trade_sector_daily` | 官方申万行业 OHLC、成交量额与来源 |
| C02 | `trade_stock_daily_qfq` | 股票、ETF 前复权日线及基准 |
| C05/C06 | `trade_sw_member_history`、`trade_sw_industry`、本地 `trade_stock_daily_qfq` | 本地历史成员和边界行情；上市历史未知时如实报告 |
| C09 页面 | `SectorRotationPage.tsx`、`ShortTermPage.tsx`、`api.ts` | 从中期、短期及回放中进入同一详情 |

## 5. 一次具体使用

**示例为测试数据，不是正式库事实。** 选择二级“种植业” `801016.SI`，范围 2026-11-30 至 2026-12-01。若两天都有同源成功中期快照，先预加载两帧，播放时依次显示 11-30、12-01；若只存在 12-01，显示“仅一个可用快照，暂不能播放”，不补造 11-30。选择行业后，最多与另外四个行业对照；某日 velocity 为 NULL，该日轨迹断线。

点击该行业打开抽屉，截止 12-01 查询最近最多 350 根行业日线；例如最后一根日期 11-30 而请求日为 12-01，应显示“请求 12-01，最新 11-30，数据较旧”，不能标成 12-01。行业指数若由 100 涨至 108 后从峰值回撤至 102.6，旧规则应确认上涨波段；某只有效成员边界价格 10→11，其涨幅为 10%。若两端成员资格或有效价格缺失，则剔除并披露；上市历史无法独立证实时标注未知，不用现任成员补位。ETF 例如 `510300.SH` 只读该代码 qfq，不能串到行业指数或其他代码。

```mermaid
sequenceDiagram
  actor U as 用户
  participant W as 板块页面
  participant A as 现有 / 新增只读API
  participant D as 项目数据库
  U->>W: 选择日期范围、行业、层级与来源
  W->>A: 查询成功快照日期及有界历史
  A->>D: 按模型/来源/日期查询成功运行
  D-->>W: 已有帧、缺口与来源
  U->>W: 播放或点行业打开行情
  W->>A: 查询行业/股票/ETF 截止日K线
  A->>D: 限量读取行业日线或qfq及历史成员
  D-->>W: K线、实际末日、质量与波段
  W-->>U: 图形及缺失/过期说明
```

处理顺序：①校验日期/实体/来源并确定可用快照；②按选择读取有限数据、清洗日期和 OHLC、按需计算旧波段与可验证领涨；③组装来源、实际末日和可用性，前端本地播放和绘图，不写业务数据。

## 6. 输入、输出与接口

### 输入 A：用户选择

| 字段 | 类型 | 例子及规则 |
| --- | --- | --- |
| `start_date`, `end_date` | ISO 日期 | 闭区间，start≤end；不默认补历史 |
| `sector_level` | 1 或 2 | 一级/二级，不能合并统计 |
| `source_stage`, `model_version` | 字符串 | 中期 `tushare/v1`；短期 `tushare/v2_short_term_pit_v1`，接口显式带出 |
| `sector_names` | 1–5 个精确名称 | 可比较的中期历史轨迹；第 6 个拒绝 |
| `entity_type`, `entity_code` | 行业/股票/ETF及代码 | 行业带层级与名称/代码；股票/ETF 带完整代码；只读 |
| `end_date` | ISO 日期 | 行情截止日；不读取未来行 |

### 输入 B：系统推导

成功日志关联的可用快照日期、已加载帧、最多 350 根候选行情、最后有效日期、缺失/跳过行、实际来源/复权基准、波段边界及历史成员有效性均由系统计算；用户不填写指纹或数据库细节。

### 输出 A：用户可见

回放帧及日期、播放/步进/速度、五行业轨迹、行业/股票/ETF K 线与 60/120/250 窗口、成交量及 MA/BOLL/MACD、行业波段和最多三只可验证领涨；无数据、仅单日、过期、部分缺失和网络错误可区分。图形中的行业可打开详情；抽屉支持关闭、Escape、切换目标后不显示上一标的残留。

### 输出 B：质量与溯源

`requested_end_date`、`actual_end_date`、`data_source`、`price_basis`、`adjustment_asof`、`coverage_status`、缺口/跳过数、成员时点依据和错误码随数据返回；时间戳为上海时区零点毫秒。历史 qfq 当前基准可能晚于目标日，明确说明而非静默当 PIT。

```python
@dataclass(frozen=True)
class MarketKlineQuery:
    entity_type: Literal["sector", "stock", "etf"]
    entity_code: str
    end_date: date
    sector_level: Literal[1, 2] | None = None
    source_stage: Literal["tushare", "akshare_baseline"] = "tushare"

def load_market_kline(query: MarketKlineQuery) -> MarketKlineResult: ...
```

一行行看：`entity_type` 确定行业或证券；`entity_code` 精确识别对象；`end_date` 是不能越过的时间边界；`sector_level` 只对行业有效；`source_stage` 锁定数据库和数据来源。服务返回数据及真实可用性，不能自动换源。

保留 `/api/v1/sector-rotation/sector-kline`、`/etf-kline`，增加同前缀 `/stock-kline`；现有 C07/C08 历史/回放路径保持兼容。新增查询参数明确日期和来源；失败沿现有 `{error:{code,message,details,request_id}}`，无有效行业/证券行情返回 404 并使用 `SECTOR_KLINE_NOT_FOUND`、`STOCK_KLINE_NOT_FOUND`、`ETF_KLINE_NOT_FOUND`；参数非法 422。输出保留旧 `bars`、`requested_end_date`、`actual_end_date`、`waves` 与 `meta` 的可用字段，并明确新增实际 `data_source/price_basis`；前端同步接受真实来源，不沿用错误的等权字面量。

## 7. 数据与规则

### 7.1 物理结构三方对照

| 角色 | 旧实际使用 | 当前项目真实结构 | C09 目标 |
| --- | --- | --- | --- |
| 行业日线 | `trade_sector_daily`：`sector_name/level/trade_date/open_idx/high_idx/low_idx/close_idx/total_volume/total_amount`，旧称等权指数 | `sql/003_sector_daily.mysql.sql` 同名字段，另有 `sector_code/classification_version/data_source/coverage_status/source_observed_at`；旧与官方数据的生成口径不同 | 只读现有表和标识，不改 DDL、不混不同 `data_source` |
| 股票/ETF | `trade_stock_daily_qfq`：`stock_code/trade_date/open_price/high_price/low_price/close_price/volume/amount` | `sql/001_market_daily_tables.mysql.sql` 同字段，另有 `adjustment_asof/rebuild_source/rebuild_fingerprint/rebuild_validation_status` | 只读实际 qfq 与基准，不重建/追加行情 |
| 回放 | `sector_rotation_sector_daily_snapshot` JOIN `sector_rotation_run_log` 的 succeeded 行 | C07 `sql/004_sector_rotation_medium_term.mysql.sql`，C08 `sql/006_sector_rotation_short_term.mysql.sql` 分表并带 `source_stage` | 延用现有物理表；不新建回放表、不写入日志 |
| 历史成员 | 旧波段用 `trade_stock_status` 当前映射 | `sql/002_sw_industry_members.mysql.sql` 的 `trade_sw_member_history` 和 `trade_sw_industry` | 用本地历史区间及两端有效行情；上市历史未知如实披露，不新增成员表 |

上述引用是仓库 DDL 与源码，非本轮正式库结构或数据的新增核验。真实联调前只读核对对应库、字段与足够快照，不能用对象属性代替物理字段。

### 7.2 核心规则

- 每次只查询一个来源/层级/模型的真实成功快照；先区分快照日期和行业交易日，排序去重。历史可读取中期及短期，但不同版本分别展示，不能合成连续序列。
- 仅有 0/1 个快照日期时，播放不可用并保留说明；正常播放支持暂停、前后步进、拖动和 0.5×/1×/2×，播放期间不逐帧请求来源。
- K 线最多 350 根候选，排序后严格升序；跳过非有限值、价格≤0、量额<0、OHLC 矛盾、重复和未来行，并报告数量。无有效行 404；末日早于请求日明确标记，不能悄悄换日期。
- 单位沿现有表：价格/指数按原表数值、成交量手、成交额元；指标用旧参数；换手/未知值不补 0。股票/ETF 前复权数据可因公司行为重投影，`adjustment_asof > end_date` 或未知时展示当前快照基准，不称历史原始可得值。
- 旧波段：8% 触发、峰值回撤 5% 确认、尾波未确认；边界及领涨涨幅单位为百分数，缺边界价不排名。波段两端日期都要落入本地成员半开区间且均有真实有效行情，缺失者不排名并披露；不推断区间内连续成员或上市历史，不具备充分时点证据时标 partial/unknown。
- 不改变 C04 股票 MACD 扫描器：图表指标属于本地展示计算，来源与价格基准明确；不把它冒充上游静态成品 MACD。

## 8. 验收标准

1. 以同一份至少 2 日期、2 行业合成 fixture，对旧固定纯函数/规则和新读取结果比对；支持播放、暂停、单步和速度，无中间伪帧。
2. 1–5 行业成功、6 个返回 422；缺交易日与 NULL 轨迹断开；来源/模型不同的记录绝不混用，旧失败日志不能生成成功帧。
3. 行业、股票、ETF 各有正例；K 线截至日、升序、至多350、异常行计数、单位、上海时间戳和实际末日均可断言；缺少目标日显示过期，无有效数据返回 404。
4. 固定 8%/5% 波段样本比较旧规则，验证未确认末波、缺边界价、成员半开区间边界、两端有效行情、领涨前 3 和上市历史未知；不以当前成员代表过去。
5. 用户界面可从中期/短期进入详情，完成图表、选择、窗口、播放与退出交互；无快照、单日、空行情和网络错误均可辨认。Web build 与浏览器实际操作分别记录。
6. 真实数据先只读盘点多日成功快照及至少一个行业、股票和 ETF 目标日行情；数据不足时相关真实回放标 NOT_AVAILABLE，不能为凑测试隐式批量补历史。

## 9. 不做

不改 C02 日更、C04 MACD、C07/C08 评分和已有快照；不对少数异常证券逐只修补，不因已有 C08 表存在而新建回放表，不实现 C10 MACD 池或驾驶舱，不引入财务/交易写入。未经明确授权不运行全市场重采、历史补刷、计划任务或写正式库；不自动 commit/merge/push。

## 10. 专属 Harness

先用本地合成 fixture 和固定旧纯函数验证日期、复权身份、波段、成员及接口错误；默认禁止真实网络/数据库。新增 Python 测试覆盖数据清洗/波段、API、历史日期/来源隔离；前端至少构建并进行可复现的组件交互验证，真实浏览器人工核对单列。沿用现有 Python、React/Vite；仅为行情图引入旧项目同款 klinecharts，不新增其他前端库。抽屉接口测试须禁止外部网络及 TuShare 调用。

拟用验证命令，均为待实施的预期，**本轮 NOT_RUN**：

```bash
.venv/bin/pytest -q tests/morning_conference/test_replay_kline.py tests/api/test_sector_rotation_replay_kline.py tests/api/test_sector_rotation_medium_term.py tests/api/test_sector_rotation_short_term.py
.venv/bin/pytest -q
.venv/bin/ruff check src/morning_conference/sector_rotation2/api/router.py src/morning_conference/sector_rotation2/api/repository.py src/morning_conference/sector_rotation2/api/kline.py tests/morning_conference/test_replay_kline.py tests/api/test_sector_rotation_replay_kline.py
npm run build --prefix web
git diff --check
```

## 11. 计划交付物白名单

| 路径 | 职责 |
| --- | --- |
| `src/morning_conference/sector_rotation2/api/kline.py` | 行情清洗、旧波段/领涨纯计算及只读服务 |
| `src/morning_conference/sector_rotation2/api/repository.py`、`api/router.py` | 复用历史 API、增加有限行情查询与接口；保持原 C07/C08 兼容 |
| `web/package.json`、`web/package-lock.json` | 添加并锁定 klinecharts；不增加其他前端库 |
| `web/src/features/sector-rotation/ReplayView.tsx`、`MarketDrawer.tsx` | 轻量回放、轨迹、详情及行情图形；允许同文件内组织小组件 |
| `web/src/features/sector-rotation/SectorRotationPage.tsx`、`ShortTermPage.tsx`、`api.ts`、`web/src/main.tsx` | 接入既有页面、实体交互和 API，不新增页面框架 |
| `tests/morning_conference/test_replay_kline.py`、`tests/api/test_sector_rotation_replay_kline.py`、`tests/fixtures/c09/replay_kline.json` | 固定样本、PIT/缺口及 API 回归 |
| `docs/reports/C09-replay-kline-acceptance.md` | 离线、只读真实数据与人工验收证据 |

本卡已审阅；本轮生成规格、计划和任务供审阅，不实施功能。

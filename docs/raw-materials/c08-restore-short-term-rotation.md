# C08：恢复板块轮动短期（模块原料卡）

日期：2026-11-25；2026-12-02 根据已认可的个人本机尺度修订。模式：numi-atomic-requirements / slice。**2026-12-02 用户确认精简版原料卡；实施、补数及验收均 NOT_RUN。**

C08 是板块的“今日异动看板”：同一个目标日里，看哪些行业突然走强、放量、出现广度变化，并说明哪些指标没有数据。它与 C07 中期体检并列，不把 C07 首日初始化阶段当成短期信号。

## 1. 目标、位置与边界

交付一级/二级的短期特征、评分、标签、独立快照、四个只读 API，以及日期/层级/来源选择、四项 KPI、标签筛选、异动热力图和行业历史信息。保留旧功能语义，只有必要的数据口径、缺失保护和新库适配才修改。

```mermaid
flowchart LR
  F["C06 同源行业日线与统计"] --> S["C08 短期特征、评分与标签"]
  M["C05 历史成员 + 上市有效区间"] --> S
  P["C01/C02 已存 qfq 个股事实"] --> S
  S --> D[("短期快照 + 共用运行日志")]
  D --> A["四个短期只读 API"] --> W["板块轮动 / 短期页面"]
  C07["C07 中期快照"] -. "可选展示，不决定短期评分" .-> W
  D --> R["后续回放与研究输入"]
```

行情/中期统一抽屉仍是 C09 的已规划依赖：C08 保留入口并清楚显示尚未接入原因，提供本切片短期字段与历史读取，不暗删入口，也不借此迁移完整抽屉、回放、驾驶舱或交易功能。异动 heatmap 与 KPI 的点击须能选择行业；不能用普通空列表冒充旧热力图已恢复。

## 2. 固定旧实现、必要修订与三大坑

### 2.1 已物理读取的固定来源

旧仓库固定 commit 为 `bb0f96d493f6634a08a21750d96bcdd606231926`；本轮只读下载到忽略目录 `outputs/c08_legacy_readonly_20261125/`，未导入业务包、未执行旧代码、未连接旧库。完整路径、blob 和 SHA256 清单在本卡第 11 节后续实施的研究报告中固化；当前本地机器清单为 `manifest-verified.json`。

| 固定旧路径（前缀 `src/morning_conference/sector_rotation2/`） | Git blob | 已读事实 |
| --- | --- | --- |
| `short_term/config.py` | `0013e78d3bd05bfe8c4cec7827fdad1dcf243e31` | v2_short_term、截面20、成员5、连续性上限5、最低权重0.60 |
| `short_term/features.py` | `aa488d0e64caf87628d06848b2eae8a288c59e66` | 入口要求70行业日；收益、量能、广度与连续性 |
| `short_term/scoring.py` | `2cbc836632b50a887935f393dc849c1829e8d896` | 五组评分，量能先取对数；旧代码把缺失涨跌停填0 |
| `short_term/labels.py` | `c49673779bd7472eac04e7b3de3aaea09b82d987` | 九标签、四强度；按实际分支，不把注释“两证据”扩大到全部标签 |
| `short_term/run_daily.py` | `74c607440ae15845d218da9fd84e4201b41bc164` | 单日、dry-run、CSV、历史区间入口；旧 coverage 留空 |
| `short_term/snapshot_store.py` | `4230bbb7d0eaaac280044f316dd7a2c1966512f1` | 独立短期表，写入列包含 rs_5，共用运行日志 |
| `short_term/api/repository.py` | `c12219ec5abd5b78357b19120aea8068f4c3e316` | 四类读取、succeeded过滤、history最多5行业 |
| `short_term/api/router.py` | `e7f28f36e438373bee708efe256f3af43d025745` | `/api/v1/sector-rotation/short-term` 下四端点 |
| `short_term/api/schemas.py` | `8578ec5e150bdc0e3c8e615df99945feda4a5e11` | field_version固定v2_short_term，与模型版本区分 |
| `data_loader.py` | `6dabd693a526c7d7f1a2015240dd3f0c7820761b` | 行业基准、行业面板；旧成员按当前status映射 |
| `normalizers.py` | `7766fbaf3fee01666a6a3675b90404ec0a432e36` | 常数截面NULL；百分位端点-1/+1；有效权重归一化 |

另已读固定旧 SQL `sql/20260812_create_sector_rotation_short_term_snapshot.sql`（blob `53b3bf7fefc80487a1399b301597c0444c69b461`），以及 Web `short_term/api.ts`、`ShortTermPage.tsx`、`ShortTermKpi.tsx`、`ShortTermLeaders.tsx`。KPI实际含脉冲上涨、放量、涨停集群、跌停集群；榜单实际是可点击热力图。

### 2.2 四步对比与版本决定

1. **旧版怎么做：** 读取行业70日面板，构建归一化横截面基准，以当前成员拉个股事实，计算五组短期分数和九类标签，写独立短期表/共享日志，API供独立页面读取。
2. **为什么改：** 新项目行业行情已是官方TuShare序列；旧current_mapping、缺失补零和旧写库接口不能直接用于已有正式库。2026-12-01 已核验行业窗口为61–69个交易日，不能误称已经满足旧70日入口。
3. **仅做必要修订：** 保留权重/阈值/标签优先级；改为同源数据、每日历史成员与上市区间、缺失NULL、正确逐证券滚动、事务回读、来源隔离及旧DDL缺列修复。不增加策略、调参、回测或通用平台。
4. **明确记录数值差异：** 固定旧基线仍称 `v2_short_term`；目标TuShare修订模型称 **`v2_short_term_pit_v1`**，避免把成员/缺失修订伪装成旧模型同值输出。API字段形状版本 `field_version="v2_short_term"` 保留；返回的 `model_version` 必须是实际计算版本。两种模型不得自动互相回退。此版本决定属于本卡待审阅方案，不表示用户已经批准实施。

具体修订项：

- 旧成员广度实现先按历史算ret，随后又在当天不同证券之间pct_change/rolling；目标必须按 `(stock_code, trade_date)` 排序，逐证券计算历史特征，再对目标日有效成员聚合。基线记录原结果，目标差异用反例逐项解释。
- 旧limit_score用fillna(0)生成“无涨跌停”信号；目标任一必要比例未知时该合成证据NULL，不能贡献权重，也不触发集群/恐慌。合法且已验证的0可以保留。
- 旧 `_streak` 等缺失转0/False会掩盖未知；目标只有完整必要观察日才给出连续天数，缺失保留NULL及原因，真实首日不满足条件仍可为0。
- 旧成员量能使用名为MA20但min_periods=5的当天横向滚动；目标逐证券MA20要求20个真实有效观察，5–19日不能伪称完整20日。差异在修订模型和独立反例中记录。
- 旧写入rs_5但原始DDL缺rs_5；目标短期表显式增加该可空列。旧日志INSERT缺当前库必填source_stage/input_fingerprint，必须适配当前契约，不能改C07日志结构。
- 旧amount_share_today实际为“行业当日额 / 市场20日均额”，与注释“当日市场份额”不一致。本卡**保留实际公式并明确其基准**；share_impulse_1d才使用当日/昨日市场份额比，不暗改公式。

### 2.3 三大工程陷阱

| 陷阱 | 容易踩坑的原因与危害 | 代码级防范及验收 |
| --- | --- | --- |
| 61日被当成70日，或旧SQL多出未来日期 | 中期已跑通易被误用为短期READY；错位日期使市场基准/行业不在同一截面 | 复用C07读取并按短期需求补充检查，验证同源、目标日终点、70个唯一交易日及一致日期集合；61/69日反例不出正式排名 |
| 当前成员及跨证券滚动 | 旧SQL按status当前行业，旧today面板横向rolling会污染广度 | 行业区间与上市区间逐日求交；逐证券历史滚动后只聚合目标日；换成员、退市边界、打乱证券顺序结果不变 |
| 缺失涨跌停与零额被当0 | 旧fillna(0)使未知也参与limit_score；金额千元/元错配会扭曲量能 | 缺失保持NULL、所有除数验证有限且>0；行业/市场金额同单位；缺失标签KPI显示不可用，不能显示0个 |

## 3. 前置条件与约束承接

### 3.1 上游架构约束承接表

| 来源约束 | 本卡承担与验证方式 | 例外 |
| --- | --- | --- |
| PROJECT_BRIEF：单卡→slice流程，先旧基线后TuShare | 本轮仅卡；固定旧纯函数与同输入70日 fixture逐项对照，再做TuShare目标适配；不拉取真实AKShare历史；网络失败不算PASS | 无 |
| TechnicalSolution §2/§3：优先旧表字段，保护已有正式数据 | 复用run_log，只新增旧名短期快照；完整DDL与真实SHOW CREATE TABLE/旧读取SQL验证 | 无 |
| 官方现成数据优先 | 读取C06官方sw_daily/C05历史成员/C01 qfq，不重新合成指数或复权，不为缺涨停猜±9.9%规则 | 无 |
| 历史成员/上市有效期 | C05半开区间与C06-M02上市区间逐日求交；缺参考证据不准假定在市 | 无 |
| 缺失、停牌、来源可见 | 指标NULL，coverage/availability/原因随快照/API/页面披露；partial不变complete | 无 |
| 三Web标签及子功能保留 | 此卡恢复板块轮动的短期子页，保持C07；抽屉依赖明确显示，不跨卡恢复其他顶层标签 | 无 |
| 固定旧commit只读、本地复用非公开分发授权 | 逐文件hash和必要适配留证；不运行旧库，不提交/推送 | 无 |
| TuShare共享200次/分钟，重试计数 | C08只读已有价格；需要的上市参考同批一次获取并用现有transport、0.4秒时隙与429退避；有限真实调用另留次数 | 无 |
| 默认测试离线，新库边界与凭据保护 | fixture禁止外网；真实源/MySQL显式opt-in；仅环境/忽略配置，日志脱敏 | 无 |
| 每轮STATUS与六证据 | 规划、测试、实跑分开记；C07遗留验收不改成已完成 | 无 |

### 3.2 启动状态和运行门槛

- **可启动本卡及后续规格设计。** 路线图硬依赖是C06，不是C07完整状态轨迹。C07首批正式生成通过，整体验收仍PARTIAL。
- 2026-12-01 只读证据：一级30/31、已发布二级123/124有目标日行业行情；总体69个交易日、各行业实际61–69日。两只缺目标日行业单列为不可用，不把旧行冒充目标日；见 `outputs/c05_c06_coverage_20261201_20261202.json`。
- 旧短期入口要求70个交易日，当前证据不足以发布短期正式排名；实施前重新只读盘点每行业真实窗口，仅对确有必要的范围复用已有 `SectorMarketCommand` 补实际缺口。准确缺口依据交易日历和现有库存，不预设需要补9日，不扩大为全市场历史采集。
- 接受个人本机实用覆盖：少量行业缺失保留partial或not_available并在页面说明；不因0.5%以内边缘异常展开逐行业追查。统一保留70日算法门槛，不用假数据补齐。
- 旧算法对照仅采用固定旧纯函数与同输入70日 fixture逐项比对；不请求70日×20行业真实AKShare行情，不连接旧库，不将fixture称为真实AKShare联调。
- 已有表不兼容、需要白名单之外的公开契约/新数据接口/依赖或需改变上述版本/窗口决定时，先更新卡并审阅，不能直接开工。

## 4. 依赖与被依赖

| 输入/消费者 | 物理接口或表 | C08行为 |
| --- | --- | --- |
| C06 | trade_sector_daily；SectorMarketCommand/prepare_sector_market_data | 消费同源行业日线、涨跌家数及覆盖；有界缺口准备复用既有服务 |
| C05 | trade_sw_industry、trade_sw_member_history | 取SW2021目录和逐日有效成员；目标正式计算不用trade_stock_status当前映射 |
| C01/C02 | trade_stock_daily_qfq | 只读所需成员历史OHLC、volume、amount；不改股票/ETF采集 |
| C06-M02 | StockListingInterval、fetch_stock_listing_intervals、is_listed_on | 正常真实批次一次取得所需上市参考并逐日求交；观察晚于目标仍partial |
| C07公共存储/API应用 | sector_rotation_run_log；api/router.py的app | 复用日志结构；只注册短期路由，不改变中期评分、快照和成功响应 |
| 后续C09/C10/C11 | 短期快照、日期/历史/榜单API | 来源/版本/日期可追溯；不在此卡实施其算法 |

目标依赖方向为输入事实→短期计算→快照/API→页面。C07中期可选展示与行情抽屉不可成为短期计算的反向硬依赖。

## 5. 贯穿业务走查与流转

**以下数值为计划fixture，不是正式库事实。** 目标2026-11-19、二级、TuShare，70日、20个有差异的行业；包含801016.SI“种植业”。该行业目标日应有23名上市有效成员，22名有可验证行情，12涨/10跌/0平；昨日指数100、今日102，市场同期涨1%，当日额为其20日均额的2倍。

应得ret_1=0.02、rs_1=0.01、coverage_ratio=22/23、breadth_up=12/22。上涨广度低于0.55，因此不触发pulse_up；rvol_1_20=2应触发volume_spike。涨跌停未知则比例/limit_score=NULL，集群/恐慌KPI不可用。其余必要截面证据齐备时，可用pulse/volume/momentum权重0.65≥0.60，可评分，但整行仍partial。

```mermaid
sequenceDiagram
  actor U as 操作者
  participant C as 单日短期入口
  participant F as 项目事实与上市参考
  participant E as 短期计算
  participant D as 日志与短期快照
  participant W as API与页面
  U->>C: 目标日、层级、来源；默认dry-run
  C->>F: 推导70交易日，读取同源行情/PIT成员/个股事实
  F-->>C: 已验证输入或明确缺口
  alt 窗口不足
    C-->>U: not_available及缺少的观察日，不写成功快照
  else 输入足够
    C->>E: 构建基准、逐证券特征、评分、标签
    E-->>U: preview、来源/覆盖和必要差异
    opt 显式execute且通过输入漂移检查
      C->>D: running日志；快照与succeeded同事务提交
      D-->>W: 只读成功行
      W-->>U: 排名、KPI、标签、热力图、历史与缺失原因
    end
  end
```

三段式处理：①从显式意图推导70日窗口、目录、来源/模型、参考批次及输入指纹；②验证日期/单位/成员、按证券历史计算，再构建单日横截面，按旧权重/标签输出；③组装可用性、缺口与业务行，preview不写业务表，execute写后完整回读。

参考批次真实请求必须单列实证和预算；dry-run只表示不写库，不冒称其天然无网络。默认离线测试通过注入fixture禁止所有源请求。

## 6. 输入输出与强类型契约

### 6.1 输入单A：操作者业务意图

| 字段 | 类型/必填 | 示例、默认与约束 |
| --- | --- | --- |
| as_of_date | date，是 | 2026-11-19；一个目标交易日贯穿；不隐式今天 |
| sector_level | Literal[1,2]，是 | 2；不隐式两层级或全市场 |
| source_stage | Literal[akshare_baseline,tushare]，是 | 不自动跨源回退；相应物理数据库必须匹配 |
| model_version | str或None，否 | None按来源解析：基线v2_short_term，TuShare为v2_short_term_pit_v1；不匹配组合拒绝 |

CLI执行控制与业务意图分开：必填 `--as-of-date`、`--level`、`--source-stage`，可选 `--model-version`；默认dry-run，`--execute`才写入，`--csv-output`仅有限结果导出。本卡不提供自动多日/全历史入口；既有旧回填能力留给后续有界历史验收，不能偷偷启动。

### 6.2 输入单B：系统衍生上下文

| 字段 | 类型 | 衍生规则与职责 |
| --- | --- | --- |
| trade_dates | tuple[date,...] | 按项目日历推导70个观察日，冻结终点 |
| sector_scope | 目录行集合 | SW2021指定层级；保留无行情目录的解释，不以已读行数替代分母 |
| listed_members | 每证券/日期有效性 | C05区间与上市区间逐日求交；未知不默认为在市 |
| run_id/config_hash/input_fingerprint | UUID/str | 内部生成；指纹覆盖实际行情、成员、参考与配置，不仅行业名称 |
| source_max_trade_date/observed_at | date/datetime | 实际输入终点/观察时间，晚到事实标partial |

### 6.3 输出单A：业务产物

| 字段 | 类型 | 消费保证 |
| --- | --- | --- |
| rows | tuple[dict,...] | 目标日行业短期特征、分组分数、排名、标签及强度；不足项NULL |
| availability | available/partial/not_available | 区分无可评分输入、存在缺口、完整数据；不以空榜代表没有机会 |
| coverage_notes | tuple[str,...] | 窗口、成员、来源、缺指标等稳定原因 |
| eligible/skipped/total_sector_count | int | 行业数量守恒，目录与实际行数分开 |

### 6.4 输出单B：审计与溯源

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| run_id、config_hash、input_fingerprint | str或None | dry-run无持久化run_id；真实execute关联唯一日志 |
| source_stage/data_source/source_observed_at | str/str/datetime | 官方/旧等权严格隔离；保留事实观察时间 |
| membership_asof_mode、coverage_ratio | str/float或None | 目标为pit_listed_intersection；未知分母NULL；基线current_mapping必须披露 |
| request_count/retry_count | int | 本次上市参考等实际源尝试，重试计入；不以逻辑接口数冒充 |

```python
@dataclass(frozen=True)
class ShortTermRotationCommand:
    as_of_date: date
    sector_level: Literal[1, 2]
    source_stage: Literal["akshare_baseline", "tushare"]
    model_version: str | None = None

def run_short_term_rotation(
    command: ShortTermRotationCommand, *, persist: bool = False
) -> ShortTermRotationResult: ...
```

一行行看它在干嘛：`as_of_date`锁定研究时点；`sector_level`限定唯一截面；`source_stage`隔离数据口径和库；`model_version`允许显式选择但只接受冻结组合；服务自动补齐窗口、成员、日志身份；`persist=False`仅preview，显式True才进入事务。结果同时有业务行与缺口，内部指纹无需用户填写。

### 6.5 API字面量

统一前缀 `/api/v1/sector-rotation/short-term`：

| 路径 | 查询输入 | 成功输出/错误 |
| --- | --- | --- |
| `/available-dates` | level/model_version/source_stage | dates；必须JOIN对应成功短期快照，空成功日志不构成可用日期 |
| `/snapshot` | as_of_date及上述三个字段 | sectors/meta/availability/coverage_notes；无成功快照404 SHORT_TERM_SNAPSHOT_NOT_FOUND |
| `/history` | sector_names重复参数1–5项、start_date/end_date及范围字段 | points/meta；空历史404 SHORT_TERM_HISTORY_NOT_FOUND；拒绝倒置日期 |
| `/leaders` | as_of_date/范围、labels、min_intensity | leaders/meta；仅可评分且命中标签或非none强度，标签OR过滤，强度有序过滤 |

meta保留旧run_status/field_version/source_max_trade_date、eligible/skipped、四项KPI及行业名单；新增source_stage/availability/coverage_notes。未知指标对应的KPI与名单为NULL，已证据充分但无人命中才是0与空名单。错误沿项目 `{error:{code,message,details,request_id}}` 信封，不返回原始SQL/凭据；注册短期路由的公共应用改动须回归全部C07端点。

## 7. 计算与物理存储

### 7.1 三方结构对比

| 对象 | 固定旧结构/消费 | 当前新项目证据 | C08目标与必要性 |
| --- | --- | --- | --- |
| trade_sector_daily | 读close_idx/total_amount/涨跌/limit列 | C06正式9455行、来源/覆盖列；上轮已物理回读 | 只读；不在C08重建或修改 |
| trade_stock_status | 旧成员loader按当前sector_1/2 | C05兼容表存在；本轮未连库重核 | 旧基线fixture可模拟该映射；目标不用其反推历史 |
| trade_sw_industry/member_history | 旧短期未使用 | C05新物理表；完整DDL见下 | 只读，分别用于目录身份及PIT成员 |
| trade_stock_daily_qfq | 读价格/额；旧loader未取高低价 | C01/C02已存；调整观察基准仍有历史限制 | 只读OHLC/额/量；不合成复权，不把当前观察称历史当时可得 |
| sector_rotation_run_log | 旧INSERT不含source_stage/输入指纹 | C07已建，有两个succeeded正式运行；两列均NOT NULL | 复用现表；新INSERT填完整必需列，禁止改旧日志/表结构 |
| sector_rotation_short_term_daily_snapshot | 四列主键；旧DDL少rs_5而writer有 | 本轮未查正式库，存在性NOT_VERIFIED | 实施先查表；不存在才建目标旧名表；已存在不兼容停机，不DROP/盲ALTER |

以下完整结构仅是**目标契约与只读表定义参考，不是本轮执行DDL证据**。只读表均引用现有已交付SQL；正式库及使用到的固定测试库分别物理核验，旧算法对照不要求真实AKShare基线库。股票raw/bfq不是C08读取对象，不为此新增副本。上市参考复用现有StockListingInterval内存契约，不新增业务表；source_observed_at与partial限制不能丢失。

#### 旧短期快照原始DDL（只读对照，不作为目标执行脚本）

```sql
CREATE TABLE IF NOT EXISTS sector_rotation_short_term_daily_snapshot (
    as_of_date DATE NOT NULL COMMENT '快照归属交易日',
    sector_level TINYINT NOT NULL COMMENT '申万行业层级：1=一级，2=二级',
    sector_name VARCHAR(128) NOT NULL COMMENT '板块/行业名称',
    model_version VARCHAR(32) NOT NULL COMMENT '短期模型版本，固定为 v2_short_term',
    run_id CHAR(36) NOT NULL COMMENT '关联 sector_rotation_run_log 的运行 UUID',
    coverage_ratio DECIMAL(18,8) NULL COMMENT '与 v1 同口径的成员覆盖率',
    -- 收益与相对强度
    ret_1 DECIMAL(18,8) NULL COMMENT '1 日绝对收益',
    ret_2 DECIMAL(18,8) NULL COMMENT '2 日累计绝对收益',
    ret_3 DECIMAL(18,8) NULL COMMENT '3 日累计绝对收益',
    rs_1 DECIMAL(18,8) NULL COMMENT '1 日相对强度（vs 市场基准）',
    rs_2 DECIMAL(18,8) NULL COMMENT '2 日累计相对强度',
    rs5_accel_1d DECIMAL(18,8) NULL COMMENT '5 日相对强度的 1 日变化',
    ma5_slope DECIMAL(18,8) NULL COMMENT '5 日均线日级斜率',
    -- 量能与份额脉冲
    rvol_1_20 DECIMAL(18,8) NULL COMMENT '当日成交 / 20 日均额',
    rvol_1_60 DECIMAL(18,8) NULL COMMENT '当日成交 / 60 日均额',
    amount_share_today DECIMAL(18,8) NULL COMMENT '当日板块成交额占有效市场总成交额的比例',
    share_impulse_1d DECIMAL(18,8) NULL COMMENT '当日份额相对昨日份额的冲量',
    -- 个股短期广度
    breadth_up DECIMAL(18,8) NULL COMMENT '当日上涨家数占比',
    breadth_above_ma5 DECIMAL(18,8) NULL COMMENT '站上 5 日均线家数占比',
    breadth_new_high_5 DECIMAL(18,8) NULL COMMENT '5 日新高家数占比',
    breadth_strong_1d DECIMAL(18,8) NULL COMMENT '单日涨幅 >5% 个股占比',
    breadth_weak_1d DECIMAL(18,8) NULL COMMENT '单日跌幅 <-5% 个股占比',
    breadth_rvol_1d DECIMAL(18,8) NULL COMMENT '个股 RVOL > 1.5 家数占比',
    limit_up_ratio DECIMAL(18,8) NULL COMMENT '涨停家数占有效家数比例',
    limit_down_ratio DECIMAL(18,8) NULL COMMENT '跌停家数占有效家数比例',
    intraday_range DECIMAL(18,8) NULL COMMENT '个股日内振幅的板块等权均值（待个股 OHLC 接入）',
    ret_dispersion DECIMAL(18,8) NULL COMMENT '个股 ret_1 的横截面标准差',
    -- 连续性轻量指标
    streak_pos_ret INT NULL COMMENT '连续 ret_1 > 0 的天数，上限 5',
    streak_high_breadth INT NULL COMMENT '连续 breadth_up > 0.5 的天数，上限 5',
    streak_top_limit_up INT NULL COMMENT '连续 limit_up >= 1 的天数，上限 5',
    -- 评分
    score_eligible TINYINT(1) NOT NULL DEFAULT 0 COMMENT '可用权重达阈值时为 1',
    pulse_score DECIMAL(18,8) NULL COMMENT 'rs_1/rs_2 截面评分',
    volume_spike_score DECIMAL(18,8) NULL COMMENT 'rvol_1_20/share_impulse_1d 截面评分',
    breadth_spike_score DECIMAL(18,8) NULL COMMENT '短期广度四指标截面评分',
    limit_score DECIMAL(18,8) NULL COMMENT '涨跌停占比截面评分',
    momentum_shift_score DECIMAL(18,8) NULL COMMENT 'rs5_accel_1d/ma5_slope 截面评分',
    short_term_composite DECIMAL(18,8) NULL COMMENT '短期评分按权重合成',
    short_term_composite_rank INT NULL COMMENT '短期综合的横截面名次',
    -- 异动标签
    short_term_labels VARCHAR(255) NULL COMMENT '命中标签集合，逗号分隔',
    short_term_intensity ENUM('intense','moderate','mild','none') NOT NULL DEFAULT 'none' COMMENT '短期异动强度',
    -- 质量
    eligible_member_count INT NULL COMMENT '有效成分股家数',
    valid_member_count INT NULL COMMENT '有完整 OHLCV/成交额数据的成分股家数',
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    PRIMARY KEY (as_of_date, sector_level, sector_name, model_version),
    KEY idx_short_run_id (run_id),
    KEY idx_short_labels (short_term_labels),
    KEY idx_short_intensity (short_term_intensity),
    KEY idx_short_rank (short_term_composite_rank)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='sector_rotation2 短期异动参考快照（v2_short_term）';
```

#### 目标短期快照完整DDL（实施审阅后写入sql/006）

```sql
CREATE TABLE sector_rotation_short_term_daily_snapshot (
    as_of_date DATE NOT NULL COMMENT '快照归属交易日',
    sector_level TINYINT NOT NULL COMMENT '申万行业层级：1=一级，2=二级',
    sector_name VARCHAR(128) NOT NULL COMMENT '板块/行业名称',
    model_version VARCHAR(32) NOT NULL COMMENT '基线v2_short_term或TuShare修订v2_short_term_pit_v1',
    run_id CHAR(36) NOT NULL COMMENT '关联 sector_rotation_run_log 的运行 UUID',
    source_stage VARCHAR(32) NOT NULL,
    data_source VARCHAR(32) NOT NULL,
    source_observed_at DATETIME NULL,
    coverage_status VARCHAR(16) NOT NULL,
    membership_asof_mode VARCHAR(32) NOT NULL,
    coverage_notes JSON NULL,
    coverage_ratio DECIMAL(18,8) NULL COMMENT '与 v1 同口径的成员覆盖率',
    -- 收益与相对强度
    ret_1 DECIMAL(18,8) NULL COMMENT '1 日绝对收益',
    ret_2 DECIMAL(18,8) NULL COMMENT '2 日累计绝对收益',
    ret_3 DECIMAL(18,8) NULL COMMENT '3 日累计绝对收益',
    rs_1 DECIMAL(18,8) NULL COMMENT '1 日相对强度（vs 市场基准）',
    rs_2 DECIMAL(18,8) NULL COMMENT '2 日累计相对强度',
    rs_5 DECIMAL(18,8) NULL,
    rs5_accel_1d DECIMAL(18,8) NULL COMMENT '5 日相对强度的 1 日变化',
    ma5_slope DECIMAL(18,8) NULL COMMENT '5 日均线日级斜率',
    -- 量能与份额脉冲
    rvol_1_20 DECIMAL(18,8) NULL COMMENT '当日成交 / 20 日均额',
    rvol_1_60 DECIMAL(18,8) NULL COMMENT '当日成交 / 60 日均额',
    amount_share_today DECIMAL(18,8) NULL COMMENT '当日板块成交额除市场20日均额；保留旧实际公式',
    share_impulse_1d DECIMAL(18,8) NULL COMMENT '当日份额相对昨日份额的冲量',
    -- 个股短期广度
    breadth_up DECIMAL(18,8) NULL COMMENT '当日上涨家数占比',
    breadth_above_ma5 DECIMAL(18,8) NULL COMMENT '站上 5 日均线家数占比',
    breadth_new_high_5 DECIMAL(18,8) NULL COMMENT '5 日新高家数占比',
    breadth_strong_1d DECIMAL(18,8) NULL COMMENT '单日涨幅 >5% 个股占比',
    breadth_weak_1d DECIMAL(18,8) NULL COMMENT '单日跌幅 <-5% 个股占比',
    breadth_rvol_1d DECIMAL(18,8) NULL COMMENT '个股 RVOL > 1.5 家数占比',
    limit_up_ratio DECIMAL(18,8) NULL COMMENT '涨停家数占有效家数比例',
    limit_down_ratio DECIMAL(18,8) NULL COMMENT '跌停家数占有效家数比例',
    intraday_range DECIMAL(18,8) NULL COMMENT '有效成员(high-low)/close的板块等权均值',
    ret_dispersion DECIMAL(18,8) NULL COMMENT '个股 ret_1 的横截面标准差',
    -- 连续性轻量指标
    streak_pos_ret INT NULL COMMENT '连续 ret_1 > 0 的天数，上限 5',
    streak_high_breadth INT NULL COMMENT '连续 breadth_up > 0.5 的天数，上限 5',
    streak_top_limit_up INT NULL COMMENT '连续 limit_up >= 1 的天数，上限 5',
    -- 评分
    score_eligible TINYINT(1) NOT NULL DEFAULT 0 COMMENT '可用权重达阈值时为 1',
    pulse_score DECIMAL(18,8) NULL COMMENT 'rs_1/rs_2 截面评分',
    volume_spike_score DECIMAL(18,8) NULL COMMENT 'rvol_1_20/share_impulse_1d 截面评分',
    breadth_spike_score DECIMAL(18,8) NULL COMMENT '短期广度四指标截面评分',
    limit_score DECIMAL(18,8) NULL COMMENT '涨跌停占比截面评分',
    momentum_shift_score DECIMAL(18,8) NULL COMMENT 'rs5_accel_1d/ma5_slope 截面评分',
    short_term_composite DECIMAL(18,8) NULL COMMENT '短期评分按权重合成',
    short_term_composite_rank INT NULL COMMENT '短期综合的横截面名次',
    -- 异动标签
    short_term_labels VARCHAR(255) NULL COMMENT '命中标签集合，逗号分隔',
    short_term_intensity ENUM('intense','moderate','mild','none') NOT NULL DEFAULT 'none' COMMENT '短期异动强度',
    -- 质量
    eligible_member_count INT NULL COMMENT '有效成分股家数',
    valid_member_count INT NULL COMMENT '有完整 OHLCV/成交额数据的成分股家数',
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    PRIMARY KEY (as_of_date, sector_level, sector_name, model_version, source_stage),
    KEY idx_short_run_id (run_id),
    KEY idx_short_labels (short_term_labels),
    KEY idx_short_intensity (short_term_intensity),
    KEY idx_short_rank (short_term_composite_rank)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='sector_rotation2 短期异动参考快照（v2_short_term）';
```

#### trade_stock_daily_qfq：已有只读/复用结构

来自 `sql/001_market_daily_tables.mysql.sql`；只核验物理兼容，不执行本段建表：

```sql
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
```

#### trade_stock_status：已有只读/复用结构

来自 `sql/002_sw_industry_members.mysql.sql`；只核验物理兼容，不执行本段建表：

```sql
CREATE TABLE IF NOT EXISTS trade_stock_status (
  stock_code VARCHAR(16) NOT NULL,
  stock_name VARCHAR(128) NULL,
  sector_1 VARCHAR(128) NULL,
  sector_2 VARCHAR(128) NULL,
  PRIMARY KEY (stock_code),
  KEY idx_stock_status_sector_1 (sector_1),
  KEY idx_stock_status_sector_2 (sector_2)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
```

#### trade_sw_industry：已有只读/复用结构

来自 `sql/002_sw_industry_members.mysql.sql`；只核验物理兼容，不执行本段建表：

```sql
CREATE TABLE IF NOT EXISTS trade_sw_industry (
  classification_version VARCHAR(16) NOT NULL,
  industry_code VARCHAR(16) NOT NULL,
  industry_name VARCHAR(128) NOT NULL,
  industry_level TINYINT NOT NULL,
  parent_code VARCHAR(16) NULL,
  is_published BOOLEAN NULL,
  source_observed_at DATETIME NOT NULL,
  PRIMARY KEY (classification_version, industry_code),
  KEY idx_sw_industry_parent (classification_version, industry_level, parent_code)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
```

#### trade_sw_member_history：已有只读/复用结构

来自 `sql/002_sw_industry_members.mysql.sql`；只核验物理兼容，不执行本段建表：

```sql
CREATE TABLE IF NOT EXISTS trade_sw_member_history (
  classification_version VARCHAR(16) NOT NULL,
  stock_code VARCHAR(16) NOT NULL,
  l1_code VARCHAR(16) NOT NULL,
  l2_code VARCHAR(16) NOT NULL,
  in_date DATE NOT NULL,
  out_date DATE NULL,
  source_observed_at DATETIME NOT NULL,
  PRIMARY KEY (classification_version, stock_code, l2_code, in_date),
  KEY idx_sw_member_industry_date (classification_version, l2_code, in_date, out_date),
  KEY idx_sw_member_stock_date (classification_version, stock_code, in_date, out_date)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
```

#### trade_sector_daily：已有只读/复用结构

来自 `sql/003_sector_daily.mysql.sql`；只核验物理兼容，不执行本段建表：

```sql
CREATE TABLE trade_sector_daily (
  sector_name VARCHAR(128) NOT NULL, sector_level TINYINT NOT NULL,
  trade_date DATE NOT NULL, sector_code VARCHAR(16) NOT NULL,
  classification_version VARCHAR(16) NOT NULL, data_source VARCHAR(32) NOT NULL,
  change_pct DECIMAL(18,6) NULL, stock_count INT NULL,
  rise_count INT NULL, fall_count INT NULL, flat_count INT NULL,
  limit_up INT NULL, limit_down INT NULL, top_stock VARCHAR(16) NULL,
  top_stock_name VARCHAR(128) NULL, top_stock_pct DECIMAL(18,6) NULL,
  open_idx DECIMAL(20,6) NOT NULL, high_idx DECIMAL(20,6) NOT NULL,
  low_idx DECIMAL(20,6) NOT NULL, close_idx DECIMAL(20,6) NOT NULL,
  total_volume DECIMAL(24,6) NULL, total_amount DECIMAL(24,4) NULL,
  avg_turnover DECIMAL(18,6) NULL, kline_stock_count INT NULL,
  coverage_status VARCHAR(16) NOT NULL, source_observed_at DATETIME NOT NULL,
  PRIMARY KEY (sector_name,sector_level,trade_date),
  UNIQUE KEY uq_sector_code_day (classification_version,sector_code,trade_date),
  KEY idx_sector_daily_date (sector_level,trade_date)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
```

#### sector_rotation_run_log：已有只读/复用结构

来自 `sql/004_sector_rotation_medium_term.mysql.sql`；只核验物理兼容，不执行本段建表：

```sql
CREATE TABLE sector_rotation_run_log (
  run_id CHAR(36) NOT NULL, as_of_date DATE NOT NULL, sector_level TINYINT NOT NULL,
  model_version VARCHAR(32) NOT NULL, source_stage VARCHAR(32) NOT NULL,
  config_hash CHAR(64) NOT NULL, input_fingerprint CHAR(64) NOT NULL,
  source_max_trade_date DATE NULL, status VARCHAR(16) NOT NULL,
  started_at DATETIME NOT NULL, finished_at DATETIME NULL,
  eligible_sector_count INT NOT NULL DEFAULT 0, skipped_sector_count INT NOT NULL DEFAULT 0,
  error_summary TEXT NULL, created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (run_id), KEY idx_run_lookup (as_of_date,sector_level,model_version,source_stage,status)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
```

### 7.2 字段单位与来源

行业OHLC/金额来自已规范化C06；qfq价格为元、volume为手、amount为元，计算前仍核验批次口径。收益/RS/广度/coverage用小数比例，不把2%存成2；分数在[-1,1]，排名整数允许并列；连续性整数0–5或NULL。所有模型计算缺失写SQL NULL；JSON缺口列是原因数组，不存令牌/数据库URL。

新短期表的身份、来源列由调用上下文填写，run_id关联共享日志；created_at/updated_at由数据库管理。每个可空指标列与下列公式同名，数据库类型/精度/可空性已在完整DDL逐列列明。读表其余审计字段只用于来源/版本验证，不被改写。

### 7.3 固定计算规则

| 字段/组 | 冻结规则 |
| --- | --- |
| ret_1/2/3、rs_1/2/5 | 行业n日收益；RS减同层级同源归一化行业横截面基准收益；至少n+1个对齐价格 |
| rs5_accel_1d、ma5_slope | RS5今日减昨日；MA5今日减昨日（保留旧差值而非擅改百分比） |
| rvol_1_20/60 | 当日行业额 / 最近20/60日行业均额，包含当日；零/未知基数NULL |
| amount_share_today、share_impulse_1d | 前者按旧实际公式除市场20日均额；后者当日市场份额除昨日市场份额 |
| breadth_up | rise/(rise+fall+flat)，三计数都可验证且分母>0；不是stock_count分母 |
| breadth_above_ma5/new_high_5 | 逐证券历史MA5/5日最高；目标日close>MA5、close>=5日最高的比例 |
| breadth_strong_1d/weak_1d/rvol_1d | 逐证券ret>5%/<-5%；当日额/20日均额>1.5；严格不足观察保持NULL |
| intraday_range、ret_dispersion | 目标日可验证(high-low)/close的均值；逐证券1日收益横截面样本标准差 |
| limit_up/down_ratio | C06相应计数/同日可验证涨跌平家数；当前NULL仍NULL，不推测涨跌停制度 |
| streak_pos_ret/high_breadth/top_limit_up | 连续ret>0、breadth_up>0.5、limit_up>=1，上限5；必要证据缺失NULL |
| 成员门槛及coverage | 各成员指标至少5个满足该指标窗口的目标日有效样本；分指标披露分母；coverage=valid_member_count/eligible_member_count，零分母NULL；目标评分另要求coverage≥0.80 |
| 百分位 | 沿旧normalizers：至少20个有效且非常数，2*(rank-1)/(N-1)-1；组内至少两项有效证据，limit合成单项例外 |
| 五组权重 | pulse 0.30、volume_spike 0.20、breadth_spike 0.20、limit 0.15、momentum_shift 0.15；可用权重和≥0.60才评分；量能两输入先log |

成员的eligible分母为目标日PIT且上市有效的全体，缺价不从该分母剔除。valid_member_count只计真实满足所需价格/量额条件的证券；各滚动特征有独立可验证样本分母，不用一个粗略家数假装所有特征覆盖一致。入行业不足预热长度不能借行业外价格拼造“行业内历史”，不满足的特征NULL。

标签保留九种与旧优先级：pulse_up、pulse_down、extreme_up、extreme_down、limit_cluster、limit_panic、volume_spike、short_rebound_candidate、short_breakdown_candidate。门槛原样：pulse RS±0.005与广度≥0.55/≤0.45；极端日涨跌±0.03；量能rvol≥1.8或份额冲量≥1.3；集群up≥0.05且down≤0.01，恐慌反向；反弹RS1≥0.01且RS5<0、走弱反向。集群/恐慌强度intense；其他强度沿旧分支/0.75与0.50阈值，无标签none。未知证据不触发标签，不把未测误写成“无异动”。

### 7.4 写入、恢复与不变量

正式execute前先成功preview并审阅差异，指纹包括真正消费的输入；提交前验证指纹未漂移。running日志先留审计，短期快照批量upsert与succeeded更新同一事务，任何失败整体回滚并标failed；失败不得替换既有成功快照，API只读succeeded关联行。重跑业务键不增加快照，可新增独立运行审计。必须测试不是只检查对象字段。

不能修改C07模型、快照、历史或它的既有两条日志；C08只写自身model_version/source_stage范围。全局前后证据包括C06输入摘要、C07快照与日志摘要、只读表DDL/行数/键。自动测试仅固定测试库，保留运行前已有对象，不使用现有C07测试的无条件DROP方案清理正式或基线库。

## 8. 验收标准与状态

**以下全部NOT_RUN，通过率N/A。** 源码已读/文档检查不是运行验收。

1. 70日×20行业fixture目标日一致、字段齐全；61/69日不得发布正式排名，缺口显示not_available；20行业常数证据不生成虚假分数。
2. 第5节样本严格断言0.02、0.01、22/23、12/22、rvol=2；无pulse_up、含volume_spike、limit_score与未知KPI为NULL；浮点比较按明确精度，不改公差掩盖失败。
3. 逐证券滚动反例中，改变证券排列不改变任何广度；缺价、未上市、调入/调出、退市边界和T前缀身份不混淆；验证合法退市前历史仍保留。
4. 同一固定完整输入与旧纯函数比对；未修改的收益/量能/评分/标签分支一致。必要修订的广度、NULL、PIT、模型版本差异独立列出，不强求两来源排名相等。
5. MySQL实表验证全部列（含rs_5）、五列唯一键、共享日志必填列、失败回滚/保旧、重跑、跨源隔离、输入漂移拒绝；C07业务数据与DDL前后不变。
6. 四API全部真实SQL回读；只有日志无快照不能上available-dates；历史1–5行业与非法第6项、日期范围、模型来源组合、标签/强度白名单及统一错误信封均验证。
7. 页面切日期/一级/二级/来源/标签，KPI缺失显示不可用，热力图正常渲染且点击联动；网络失败/无快照/无标签三种情况分开。保留中期页、短期历史与抽屉依赖提示，不以build代替浏览器实测。
8. 固定旧纯函数与同输入70日 fixture逐项对照；真实验证仅针对按需补齐的TuShare有界70日输入、目标日计算、SQL/API和页面实测分别留证。不足70日时相应项NOT_RUN/PARTIAL，不能补假行或降低70门槛。

## 9. 不做与停止条件

不改策略权重/阈值，不设计新标签；不迁移C09以后算法或完整行情抽屉，不开放驾驶舱写入/财务/Repair Alpha；不创建新通用平台/队列/定时；不连接旧库，不从.restart-backups导入依赖，不发布或自动提交。

不隐式全市场历史下载，不扩大C06窗口命令字面量，不自行采集尚未选型的涨跌停接口。缺指标如实不可用；若要新增直接接口、真实补齐超出实际核验和授权的有限日期及行业范围、或修订版本/公式/70日门槛，先明确更新本卡/任务审查。

## 10. 专属Harness与验证入口

fixture为 `tests/fixtures/c08/short_term_rotation.json`，含70交易日、20个非恒定行业、目标日样本、两来源、缺价/成员边界/零额/未知涨跌停和打乱证券次序反例。固定旧源码只读副本按hash留在忽略证据目录；测试使用已确认数据/独立期望，不在运行时下载或import该目录。

计划命令（全部NOT_RUN）：

```bash
.venv/bin/pytest -q tests/morning_conference/test_short_term_rotation.py tests/api/test_sector_rotation_short_term.py
C01_RUN_MYSQL=1 .venv/bin/pytest -q tests/integration/test_sector_rotation_short_term_mysql.py
.venv/bin/pytest -q
.venv/bin/ruff check src/morning_conference/sector_rotation2/short_term_rotation.py src/morning_conference/sector_rotation2/short_term_store.py src/morning_conference/sector_rotation2/data_loader.py src/morning_conference/sector_rotation2/api/router.py src/morning_conference/sector_rotation2/api/repository.py tests/morning_conference/test_short_term_rotation.py tests/api/test_sector_rotation_short_term.py tests/integration/test_sector_rotation_short_term_mysql.py
npm run build --prefix web
git diff --check
```

补充format check、交付物非空/源hash、C01-C07回归及真实浏览器检查。现有固定builder全局静态遗留问题保留，类型/完整端到端门禁未配置如实记录；不通过删除断言、skip或降低门槛凑绿。Fixture和核心失败测试先于实现排入tasks。

## 11. 交付物白名单与下一停点

以个人本机可维护性为准，复用C07现有数据读取、存取基础、API应用及页面结构；不以复制旧项目的文件数量为目标。以下为精简后明确范围，必要时将逻辑按职责放入既有文件，不引入额外平台。

| 类别 | 路径 | 作用 |
| --- | --- | --- |
| 短期计算与入口 | `src/morning_conference/sector_rotation2/short_term_rotation.py` | 旧短期公式、逐证券特征、评分、标签及日常编排 |
| 短期存取 | `src/morning_conference/sector_rotation2/short_term_store.py` | 复用C07日志、短期快照与查询 |
| 读取复用 | `src/morning_conference/sector_rotation2/data_loader.py` | 复用行业面板并补足短期必要事实 |
| API | `src/morning_conference/sector_rotation2/api/router.py`、`src/morning_conference/sector_rotation2/api/repository.py` | 在现有应用提供短期四只读接口，保持中期兼容 |
| SQL | `sql/006_sector_rotation_short_term.mysql.sql` | 短期快照表；005已用于停牌 |
| 页面 | `web/src/features/sector-rotation/ShortTermPage.tsx`、`web/src/features/sector-rotation/api.ts`、`web/src/main.tsx` | 复用页面和React实现日期/层级、KPI、标签、可点击热力图及历史 |
| 测试 | `tests/morning_conference/test_short_term_rotation.py`、`tests/api/test_sector_rotation_short_term.py`、`tests/integration/test_sector_rotation_short_term_mysql.py`、`tests/fixtures/c08/short_term_rotation.json` | 必要计算、日期、缺失、接口及存取验证 |
| 报告 | `docs/reports/C08-short-term-interface-research.md`、`docs/reports/C08-short-term-acceptance.md` | 旧代码对照与实际验收证据 |

Web优先使用现有React/Vite/TypeScript及原生样式实现热力图，暂不引入ECharts或Zod；确有功能必要时再说明理由。现有C07公共接口只作向后兼容扩展。目标SQL仅新增短期快照表，不重建既有表；C06补数复用现有服务，数据库操作与正式验证按实际授权执行。

既有固定旧代码、70日、权重/标签、逐证券/PIT/NULL口径及四API字面量仍是待规格和任务审阅的业务契约；上面的路径简化不代表功能验收。完成规格/计划/任务后提供范围与任务清单，先审阅再实施。

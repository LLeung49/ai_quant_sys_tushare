# C13：生成只读趋势个股候选

日期：2026-12-05。状态：**原料卡已审阅；规格、计划与任务待审阅，实施和验收未开始**。

用户已明确接受 `alpha_persistence → persistence`、`trend_structure → structure`，以及 `_signed_percentile + 0.5` 后按 `>= 0.70` 计算持续性；旧与修正结果须在离线对照中分别记录，最终分数分母保持固定旧函数。

## 1. 做什么

C13 像在已有板块机会里找“跑得比同行更稳的股票”：先选 C11 同日允许趋势跟随的行业，再用本地行业成员和行情计算个股相对强弱、趋势结构、流动性及风险，按行业给出候选和理由。

```mermaid
flowchart LR
  O["C11 行业机会：trend_follow"] --> T["C13 内存趋势候选"]
  M["C05 同日行业成员"] --> T
  Q["C02 股票 qfq"] --> T
  I["C06 行业日线"] --> T
  S["本地上市/停牌证据"] --> T
  T --> A["趋势个股只读接口"]
  A --> W["C14 研究驾驶舱"]
```

遵照用户指令，沿用 C11/C12 **按请求只读内存组合**：不创建研究快照表、不写库、不提供自选/决策/交易写接口；不调用实时 TuShare，不拉真实 AKShare。输出是基于当前本地数据的研究结果，不是持久化快照或交易建议。

## 2. 固定旧版、选择与关键发现

已物理读取固定旧提交 `bb0f96d493f6634a08a21750d96bcdd606231926` 的源码及趋势测试，未连接旧库：

| 旧文件及 Git blob | 实际行为 |
| --- | --- |
| `research/stock_alpha/config.py` `f036c805318ad3a9a6892743e69a88c18b7cf394` | `stock_trend_v2`；上市年龄 120 自然日、价格历史 60、相对收益窗口 5/10/20 和各项默认权重 |
| `trend.py` `22e869baa864b1b547b08e4b4228c5e5aa656cf5` | `score_trend_candidates` 行业内排名，`classify_candidate` 按风险、热龙头、回踩、突破顺序分类 |
| `trend_features.py` `d7e52ab97cedefba725104125a9dad7da0102e59` | 个股减行业收益、行业内有符号分位数、持续性、KAMA ER 与 ADX；日期对齐后计算 |
| `trend_risk.py` `017202f26a4dcddbbd3964a820dcbc68537e725a`、`trend_structure.py` `9d719c98caee120f884669ee97e72da6f0541523` | 流动性/波动行业内排名、MA20 超涨惩罚、均线/突破/回踩；突破参考先 shift(1) |
| `common.py` `99d3352b41563587460c45adb276f84af3cfb8bd` | 旧成员取当前 `trade_stock_status.sector_1/sector_2`，缺上市/停牌/可交易信息保留为 unknown；其 status SQL 要求的部分列当前表并不存在 |
| `service.py` `7bbc5f8cd00072936b83c10778250eced07fc068`、`run_trend_daily.py` `721ef4f04d60c2e9aeb3694db4ceb8d453b0cca5` | 旧入口筛选 `feature_json.playbook=trend_follow` 的行业，读取行情组装特征并持久化 `stock_trend`；入口含 `force-replace` 删除，不能复制到本卡 |
| `pattern_adapter.py` `a8b5c460b41c63f94cd9ecde1e8b663728a1ef37` | 属于 Repair 链的形态/底背离适配，**不属于** C13 趋势候选依赖，不接入 |

**四种选择。** ①直接搬旧每日入口会复制写表、删除和当前成员映射，放弃；②用 C04 扫描器直接替代会丢失行业相对强度和旧趋势分类，放弃；③使用 C11、C05 历史成员、C02/C06 本地行情与固定旧纯函数，按需只读计算，采用；④为每一边缘缺口联网补齐或恢复 Repair/财务链，放弃。

**旧实现的已核实缺口，不能掩盖：**

- `score_features_frame` 产出 `alpha_persistence`，但最终权重和质量门禁使用 `persistence`；结构产出 `trend_structure`，但最终权重使用 `structure`。旧每日入口又没有传 `alpha_persistence_history`。因此照搬该链会因缺 `persistence` 而将结果质量阻断，不能承诺直接出现有效候选。
- `_signed_percentile` 的范围是 `[-0.5, 0.5]`，而默认 `persistence_top_threshold=0.70`，旧 `calc_alpha_persistence` 直接比较有符号值 `>=0.70`；在有效输入符合该范围时，即使数据足够也不会命中阈值，持久性会为 −1。旧文档注释与实际比较不一致，以实际源码为准。
- 旧 `score_trend_candidates` 在风险惩罚非空时，分母还会加一次完整权重之和；即满权重时是 `(加权和 − 风险惩罚) / 2`，并非简单减罚。必须以固定旧纯函数/fixture 核验，不能私自写成常见公式。

**用户已确认的最小修正：** 完整日线且历史足够时，在本地按历史每个有效日期计算同一行业的相对强度分位数，最多取最近 10 个已观察日期、至少 6 日；将旧有符号分位数加 0.5 变为 `[0,1]` 后，再用既有 `>=0.70` 判前 30% 并计算旧 `2 × 占比 − 1`；把该结果明确映射为评分/门禁的 `persistence`，把已有 `trend_structure` 映射为 `structure`。这些是**相对于固定旧实际输出的行为修正**，不是旧算法等价结论；旧纯函数仍在相同输入上逐项对照并把差异单列。历史输入或质量证据不足时仍应保持不可用，不能默认所有旧结果可用。最终分数分母保持旧函数，不顺带改写。

**三个具体陷阱：**

1. **历史身份/时点：** 当前名称或 `trade_stock_status` 不能证明历史成员，尤其旧 SQL 要求 `listing_date/is_suspended/is_tradable` 但当前状态表只有名称和行业。使用 C05 `trade_sw_member_history` 的半开区间及来源观察时间，同日无法证明成员、上市或停牌时标 unknown/partial；不能以现任成员和当日最新名单冒充历史事实。
2. **相对收益和复权：** 5/10/20 日比较须先对齐真实共同交易日并禁止未来值；qfq 仅用 `valid` 且同源同一 `adjustment_asof`，行业使用真实 `data_source`。当前复权基准可能晚于目标日，必须披露，不能承诺历史时点可得或把缺交易日补零。
3. **字段、分位数与分数：** 上述 `persistence`、`structure` 名称错配和 `0.70` 阈值范围不符会让所有候选被阻断或持久性恒为 −1；须对旧值和已确认的修正值分别留证，历史不足不补造。缺少任一必要输入时显示质量阻断，不能把 NaN 转成中性或直接输出 leader。

## 3. 前提与边界

### 3.1 上游架构约束承接

| 约束 | C13 承接 |
| --- | --- |
| 固定旧源码和实际算法 | 先固定旧纯函数、同输入离线 fixture；上节的字段/阈值修正作为已确认的明确差异，不伪称旧输出相同 |
| 用户已明确纯只读、本机轻量 | 不建研究快照表、不写数据库或运行日志；不复制 `force-replace`、自选/决策/交易写接口 |
| 不发实时 TuShare、不拉真实 AKShare | 使用已有项目库与本地可验证证据，默认离线；不调用 `fetch_stock_listing_intervals` 或补数 |
| C11 机会事实优先 | 仅处理同日同层级同源 `trend_follow` 且可计算的行业；C11 partial 向下传递，缺机会不视为无候选 |
| 历史成员与上市/停牌不猜 | 用 C05 `trade_sw_member_history` 半开区间、已有只读元数据/停牌证据；证据缺失可审计地标 unknown，不把它说成可交易事实 |
| 股票范围和质量 | 仅目标行业可证明的股票，ETF 不混入；pending 继续隔离，不补齐或修复，样本不足标不可用 |
| 用户既定保留边界 | 两行业 301661.SZ 缺口保留 partial，362 pending 隔离；不拓展短期历史或排查边缘异常 |
| 不接财务或 Repair Alpha | 不复制 `repair.py`、`pattern_adapter.py`、财务、实时筛选或新前端依赖；C14 客户端适配不在本卡 |
| 复权、数据库与凭据 | 只连独立项目库，现有数据只读；不输出凭据。用户给出的共享每分钟 200 次额度不是已有实际限流的证明，本卡不发来源请求 |

**已明确例外：** 用户要求离线固定旧纯函数对照，不拉真实 AKShare；用户要求不建研究快照表、不写库。用户已明确确认上节持久性及字段修正。

## 4. 依赖与消费者

| 依赖 | 本地物理来源与用途 |
| --- | --- |
| C11 | `sector_opportunities.py`：同日同层级同源机会及 `feature_json.playbook`、可用性；只取 `trend_follow`，不读旧研究快照表 |
| C05 | `trade_sw_member_history`、`trade_sw_industry`：行业代码/名称和 `in_date <= 目标日 < out_date` 的本地成员；观察时间不足以自动证明历史 PIT 完整 |
| C02 | `trade_stock_daily_qfq`：股票 OHLC、量额、`rebuild_source`、`rebuild_validation_status`、`adjustment_asof`；不混入 ETF |
| C06 | `trade_sector_daily`：同日期层级来源行业 close 和覆盖；申万指数不是旧自建等权指数，来源差异必须标注 |
| C02/C05 本地证据 | `trade_security_daily_suspension` 已确认停牌事实及本地名单中的上市日期；缺证据明确 unknown，不发实时请求 |
| C14 | 消费 `stock_trend` 只读结果；旧客户端要求持久 ID / snapshot_mode，本卡不伪造，客户端适配留 C14 |

## 5. 具体样本与流程

**以下仅为离线 fixture，不是正式库事实。** 2026-12-03 二级 `种植业` 有同日 C11 `trend_follow` 机会，`000001.SZ` 假设有目标日有效成员及价格证据。个股与行业 5 日收益分别为 8%、3%，则 `rr_5=0.08−0.03=0.05`；行业内真实同日比较后得到分位数。若相应 10 日历史中有 6 个有证据日期，确认修正后的 `[0,1]` 分位数中 3 天 ≥0.70，则 persistence = `2×3/6−1=0`。这不意味着真实该股票属于该行业。

假设各六项加权特征均为 0.4、总风险惩罚 0.1，旧最终函数的权重和为 1，非空风险分支分母加 1，故结果 `(0.4−0.1)/2 = 0.15`；低于 leader 0.30 时不会仅凭突破成为 `trend_leader`。若输入历史不足 6 日、成员无法证明或缺同日行情，则返回质量阻断/不可用，不虚构分数。示例用于解释代码，不证明正式库有该数据。

```mermaid
sequenceDiagram
  actor U as 用户或研究客户端
  participant A as 趋势候选只读接口
  participant O as C11 行业机会
  participant D as 本地成员与行情
  participant F as 固定旧函数/适配
  U->>A: 日期、层级、来源、可选行业
  A->>O: 读取同日 trend_follow 及覆盖
  A->>D: 同视图读取成员、上市/停牌与价格
  D-->>A: 时间对齐的数据和证据质量
  A->>F: 可验证输入、历史行业排名
  F-->>A: 旧特征、已确认的持续性修正、排名及原因
  A-->>U: 候选 / partial / 不可用说明
```

流程：①明确目标截面和成功来源；②对已证明的行业成员读取有界历史，校验身份与量价；③旧纯函数对照 + 经审阅的最小字段适配，按行业排名；④只读返回结果、异常和来源，不持久化。

## 6. 用户输入与输出契约

### 输入单 A：用户业务意图

| 字段 | 类型/默认 | 约束 |
| --- | --- | --- |
| `as_of_date` | ISO 日期 / 必填 | 必须请求截面实际可用，不回退到其他日期 |
| `level` | 1/2，默认 2 | 同 C11 和成员层级 |
| `source_stage` | 字符串，默认 `tushare` | 与上游来源一致，不混入旧源 |
| `sector_name` | 可选字符串 | 精确行业名称，未传按 C11 trend_follow 行业处理 |

### 输入单 B：系统派生

| 字段 | 来源和约束 |
| --- | --- |
| 行业机会及运行上下文 | C11 的 C07/C08 成功 run 和同日 `trend_follow`；不需用户填写 run ID |
| 成员与观察时点 | C05 成员半开区间、分类代码与 `source_observed_at`；无法证明时不猜 |
| 上市/停牌/历史价格 | 现有本地可用证据、C02 股票 qfq、C06 指数日线；不自动请求远程或修复 |
| 相对收益、历史分位、权重、质量 | 算法内部计算，随结果返回可审计说明；不要求用户提供 |

### 输出单 A：业务结果

| 字段 | 含义 |
| --- | --- |
| `stock_code`、`stock_name`、`sector_name`、`sector_level` | 股票与可验证行业身份；名称缺失可显示代码，不猜成员 |
| `candidate_status`、`candidate_score`、`rank_in_sector` | `risk_watch/hot_leader/trend_pullback/trend_leader`、可空分数与行业内名次；质量不足状态为不可用，不伪造候选分 |
| `feature_json`、`reasons_json`、`risk_flags_json` | 相对收益、持续性、趋势、结构、风险及原因，保留旧字段语义并标示修正版本 |
| `availability` | `available/partial/not_available`；明确 C11、成员、行情或历史输入受限，不能把不可用当成无机会 |

### 输出单 B：来源与审计

返回请求日期、层级/来源、C11 上游成功运行上下文、行业与个股数据末日、成员观察方式、qfq 基准、跳过/未知数量、模型与规则版本；不产生伪持久 ID、snapshot_mode、可执行时间或历史 PIT 保证。

```python
@dataclass(frozen=True)
class StockTrendQuery:
    as_of_date: date
    sector_level: int = 2
    source_stage: str = "tushare"
    sector_name: str | None = None

def read_stock_trend_candidates(query: StockTrendQuery) -> StockTrendResult:
    """只读组合趋势个股、质量及来源说明。"""
```

一行行看：查询对象只包含日期、行业层级、来源和可选行业；系统自动获取成员、行情、分位和质量，不要求操作者填写内部运行参数；函数只返回内存结果，没有写入参数。

## 7. 规则与物理数据

- **行业和资格：** 旧服务只对 `trend_follow` 行业计算；旧上市年龄阈值为 120 自然日，明确已停牌或不可交易排除，信息未知记录 unknown；价格历史门槛 60 的旧配置在加载器中并未强制执行。本卡不把未知标为已满足，样本不足不能冒充有效评分。
- **收益和行业内排名：** `rr_n = 股票 n 日简单收益 − 行业 n 日简单收益`，n=5/10/20；先按真实共有日期对齐，至少 n+1 根；行业内有符号分位数落在 `[-0.5,0.5]`，相对强度权重 0.50/0.30/0.20，有效权重至少 0.60 才归一。
- **趋势和结构：** KAMA ER 使用最近 11 根；ADX14 由 OHLC 的 TR/DM 和两次 14 日滚动计算；两者行业内分位各 0.50。均线结构权重 MA stack 0.35、20/60 突破 0.25/0.20、强势回踩 0.20；前高必须 shift(1)，强势回踩包含 10 日高点回撤 2%–8%、近三日收盘不低于 MA20 和量比上限 0.80。旧每日入口未提供部分高/量 feed，不能默认为该证据不存在。
- **风险与分类：** 20 日成交额中位数作行业内流动性排名，波动使用 20 日年化；MA20 距离 20% 到 100% 之间线性增加惩罚、最大 0.40；热龙头需可信涨停连续性，缺证据时按旧 bonus 0 并明确 unavailable。最终权重 alpha 0.35、persistence 0.20、quality 0.20、structure 0.10、liquidity 0.10、hot bonus 0.05；风险 >0.40 先 `risk_watch`，其次可信连续涨停 ≥2 且分 ≥0.30/alpha>0 为 `hot_leader`，再回踩、突破，其他为 `risk_watch`。保留第 2 节旧分母行为，不擅自更换。
- **已确认的持续性修正：** 仅按第 2 节已确认方案构造历史分位、转换至 `[0,1]` 并做字段映射；历史不足时质量阻断。与原版实际值不同，必须对照和标注，不能称作旧算法零差异。

### 7.1 物理结构对照

| 项目 | 固定旧版 | 当前存量与 C13 目标 |
| --- | --- | --- |
| `research_candidate_snapshot` | 旧候选共表，包含 ID、模式、feature/reasons/risk JSON；完整 DDL 见 [C11 原料卡](c11-build-sector-opportunities.md) 第 7 节 | 用户明确不建、不写；结果内存返回，不能声称物理兼容或有稳定 ID |
| `trade_stock_status` | 旧 SQL 读取 `listing_date/is_suspended/is_tradable/updated_at` 和当前行业 | 当前 `sql/002_sw_industry_members.mysql.sql` 仅代码、名称、两级行业；不能运行旧 SQL 假装存在上述列 |
| `trade_sw_member_history` / `trade_sw_industry` | 旧趋势入口实际用当前状态表关联 | 当前 C05 表及半开区间定义见 `sql/002_sw_industry_members.mysql.sql`；只读匹配目标日并披露观察限制 |
| `trade_stock_daily_qfq` / `trade_sector_daily` / `trade_security_daily_suspension` | 旧行情用于个股及行业对照 | 当前完整 DDL 分别见 `sql/001_market_daily_tables.mysql.sql`、`sql/003_sector_daily.mysql.sql`、`sql/005_security_daily_suspension.mysql.sql`；只读、筛选合法来源与目标日 |

没有查询正式库是否有足够的 C11 trend_follow 行业、成员历史、上市/停牌事实或 10 日分位历史；本卡不承诺真实候选覆盖。

## 8. 验收标准

1. 固定旧纯函数在相同输入下对照相对收益、分位、趋势、结构、风险、分数、排名和分类；把第 2 节两处字段映射和分位数转换的差异单列。
2. 同一个 fixture 比较旧版无 `persistence` / `structure`、旧有符号 0.70 阈值与修正后的输出；验证修正并非宣称旧结果一致。历史不足 6 日必须质量阻断。
3. 成员半开区间、观察时间、上市/停牌 unknown、目标日缺行情、跨锚/未来数据、未成功 C11 和 partial 分别覆盖；不调用外部来源或执行写 SQL。
4. 只读 GET 按日期/层级/来源及同日 `trend_follow` 隔离；`stock_repair` 不接入；显式旧 `snapshot_mode` 返回 422，不伪造持久 ID。
5. 后续经用户授权只读检查实际本地样本，报告可计算/partial/质量阻断与无法证明的资格；不能用 fixture 充当正式库结果。

## 9. 不做什么

不建表、不写库、不回填研究快照、不补行情/成员、不做实时 TuShare 或真实 AKShare 调用，不做财务、Repair Alpha、形态扫描或自动交易，不迁入旧的 `force-replace`。不以名称猜行业、不用现任映射冒充历史，不将缺失分位、上市/停牌或行情证据默认为正常。C14 页面和持久 ID 适配不在本卡。

## 10. 离线保护网

| 测试 | 预期 |
| --- | --- |
| 旧纯函数同输入 | 5/10/20 日相对收益、组内 percentile、ADX/ER、结构、风险、旧最终分母和所有分类逐项对照 |
| 持续性修正 | 旧 signed 最大 0.5 与旧阈值 0.7 的输出留证；修正 signed+0.5 例子 3/6 天达 0.7 → 0，5 日则阻断；分别验证 `persistence` 和 `structure` 映射 |
| 身份时点 | 退出日排除、目标日外成员不纳入；上市/停牌证据缺失标 unknown；跨源/跨锚/未来行与失效价格拒绝 |
| 只读/API | 严格 fake connection 拒绝写 SQL 与外部请求；`snapshot_mode` 显式传入返回 422，未支持 `stock_repair`，无伪 ID |
| 回归 | C11、C12、C09 原有只读端点及默认 `.venv/bin/pytest -q`；本卡不以旧测试数冒称通过 |

## 11. 后续最小交付物

以下为审阅后的物理文件范围；当前只生成规格文档，业务及测试文件尚未创建：

- `src/morning_conference/sector_rotation2/stock_trend_candidates.py`：按个人本机尺度合并旧纯规则与只读组合，明确旧输出对照和修正版本。
- `src/morning_conference/sector_rotation2/api/repository.py`、`api/research_router.py`：现有只读事务中加载成员/行情并提供 `GET /api/v1/sector-rotation/research/stock-candidates`，只支持 trend，不修改 C11/C12 既有响应。
- `tests/fixtures/c13/legacy_stock_trend.py`、`tests/morning_conference/test_stock_trend_candidates.py`、`tests/api/test_stock_trend_candidates_api.py`：固定旧函数对照、持续性修正、时点和只读边界。
- `docs/reports/C13-stock-candidates-acceptance.md`、`README.md`、`docs/STATUS.md` 及一套 `specs/c13-build-stock-candidates/`；经用户审阅确认后才进入规格/计划/任务。

本轮仅编制规格、计划和任务，未编写业务代码或测试，未连接数据库或请求行情。第 2 节修正已获用户确认；真实输入是否满足条件须后续只读验收。

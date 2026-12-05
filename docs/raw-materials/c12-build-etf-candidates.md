# C12：生成只读 ETF 研究候选

日期：2026-12-05。状态：**原料卡已审阅；规格、计划与任务待审阅，实施和验收未开始**。

用户确认：纯只读内存组合，不建 `trade_sector_etf_map`、不新增映射生成/写入；正式库缺映射表时返回 `not_available`，后续若需真实候选再另卡补映射。显式旧 `snapshot_mode` 返回 422，不伪造持久 ID。

## 1. 做什么

C12 像给已经看到的板块机会找一张“有依据的 ETF 对照表”：先确认 ETF 与该行业的映射有证据，再结合 ETF 本地行情和 MACD，展示旧版候选状态与原因。映射缺失时明确显示不可用，不按基金名称、代码或相似走势猜归属。

```mermaid
flowchart LR
  O["C11 同日行业机会"] --> E["C12 内存候选组合"]
  M["可验证、目标日有效的 ETF 行业映射"] --> E
  Q["C02 ETF 前复权日线"] --> E
  C["C10 ETF MACD 成功结果"] --> E
  E --> A["ETF 候选只读接口"]
  A --> W["C14 研究驾驶舱"]
```

遵照用户指令延续 C11：**只读本地事实并在内存计算**，不建研究快照表、不生成持久化 ID、不提供写接口；不拉真实 AKShare 或联网补数。C12 不是交易指令，也不是 ETF 全市场名单或行情修复。

## 2. 旧版事实、选择与风险

固定旧提交 `bb0f96d493f6634a08a21750d96bcdd606231926` 的源码已物理读取，未连接旧库：

| 旧文件及 Git blob | 实际行为 |
| --- | --- |
| `research/etf_core/run_daily.py` `a13dc0fa40d3c22a0022babc5a221ac3e9ba3aa3` | 从旧 `research_candidate_snapshot` 读取行业机会，读取有效收益回归映射，拼接行情与 MACD 后持久化 ETF 候选；旧回归映射只支持二级 |
| `service.py` `db45dee2767b7589443c70b387a18a96e920783e`、`selector.py` `322690499475bbc98fd19224ebc28bdc9d5591a9` | `build_etf_candidate` 生成 `strategy_type=etf_core`；按映射质量、流动性、行业状态、MACD 和超涨判 blocked/wait_timing/extended/ready，分数为 NULL |
| `execution_evidence.py` `a38dd2f22d66262394b0e4ed5fdfd1ce043895cb` | 读取截止日最近 20 根 qfq：成交额均值至少 1000 万元为 liquid，最新收盘距 MA20 至少 10% 为 extended；行数不够或末日不符返回 None |
| `macd_adapter.py` `9790b964a4325ff423cbf4545dcad12623c570da` | 读 `sector_rotation_macd_entity_daily`；旧 SQL 以 model_version 排序取首行，未充分限定成功 run、来源和层级，需适配 C10 |
| `mapping.py` `579c838f4e790c2d470032ea510a59590ab7788b`、`exposure.py` `d211169fa6def80a2de8049be796d57b23a579ac` | 旧 `trade_sector_etf_map` 保存有效区间、质量和来源；持仓暴露按权重计算 Top3，默认完整度至少 0.80。旧每日入口实际调用收益回归映射，不能误说它使用持仓映射 |
| `providers.py` `129be014dad927dbfb97e08e44dce49dd7621bbe`、`features.py` `bda23382fd63451f817de607d453b5b83e45ba0b` | 旧项目还可采持仓并刷新映射、计算收益关联；这些写入/外部来源链不属于本卡 |
| `api/research_router.py` | 旧 `GET /api/v1/sector-rotation/research/etf-candidates` 从研究快照表读取；含模式/持久 ID 的旧响应不能冒称本卡已实现 |

四种选择：①完整搬迁旧持仓采集、回归刷新和快照存储，超出只读范围；②用 ETF 名称猜板块，无可靠证据；③读取本地已存在、目标日有效且来源质量可核验的映射，再拼 C11/C10/C02，采用；④映射不存在时临时回归或联网补映射，放弃。旧 `return_exposure_derived` 是**统计拟合关系**，即使存在合格行也只能标明方法与限制，不能宣称真实持仓或基金官方行业归属；无合格映射证据不能生成归属。

三个容易踩的坑：

1. **映射时点与事实类型：** 旧有效区间使用 `effective_from <= 目标日` 和 `effective_to IS NULL OR effective_to >= 目标日`；收益回归不等于持仓暴露，后续失败事件也可能使旧映射失效。读取必须检查类型、质量、来源、实际时点和失败事件；缺失、过期、冲突或未来数据不猜测，明确不可用。
2. **价量口径与复权：** 20 日成交额阈值是**元**，不是手或千元；20 行应为同代码、有效、同一复权来源与锚点且末行为目标日。历史 qfq 当前锚点可能晚于目标日，只表示库内当前基准，不证明当时可得；混锚、pending、缺值或不够 20 日不可补零。
3. **缺 MACD 不是未触发：** 旧 `bool(evidence.get(...))` 会把缺行当 False 导致 `wait_timing`。本卡须查同日同层级/来源的 C10 成功运行与实体行，缺行/运行失败标不可用；仅真实 `is_triggered=0` 才进入旧 `wait_timing` 分支。

## 3. 前提与边界

### 3.1 上游架构约束承接

| 约束 | 本卡承接 |
| --- | --- |
| 固定旧版及旧消费字段优先 | 对照实际 `etf_core`、`trade_sector_etf_map` 和旧候选字段；第 7 节明确旧表、当前代码和拟用只读数据的区别 |
| C11 纯只读、个人本机实用尺度 | 只组合现有数据，不创建 `research_candidate_snapshot`、映射表或日志，不提供 POST/PUT/PATCH/DELETE |
| 固定旧纯函数离线对照 | 对 `selector`、20 日证据和有效映射规则做同输入 fixture 比对；不拉真实 AKShare |
| 行业映射不能猜 | 仅消费本地存在且时点、质量、身份和来源可验证的映射；不存在/结构不符/无证据显示 `not_available`，不因空映射说成没有 ETF 机会 |
| C11/C10 质量和来源 | 同日同层级同来源；C11 partial 原样传递；C10 只读取同模型同源成功实体结果，不把缺值变 False |
| 既定补数边界 | 两个行业继续 partial、362 只 pending 隔离；不扩短期历史，不修复行情或批量补数 |
| 非目标与凭据 | 不连旧库、不接财务/Repair Alpha/交易/定时；默认离线，凭据不输出；不发 TuShare 请求 |

C11 的行业机会是内存计算结果，没有持久化 snapshot ID；本卡按同一查询上下文组合，不假造 `snapshot_mode`、执行时间或稳定历史快照。正式库实际是否存在旧映射表及有效数据本轮未查询，不能预先声称能产生候选。

## 4. 依赖与消费者

| 来源/消费者 | 已有物理事实与用途 |
| --- | --- |
| C11 | `sector_opportunities.py`、`api/research_router.py`：同日行业状态与质量；不读取旧研究快照表 |
| 映射 | 固定旧版 `trade_sector_etf_map`；当前仓库 `sql/001`–`007` 未声明该表。若本地确有结构与证据合格的映射，可只读核验；没有则返回不可用，不创建、不迁移 |
| C02 | `trade_stock_daily_qfq`：ETF `trade_date/close_price/amount/rebuild_source/rebuild_validation_status/adjustment_asof`；单位与质量按已交付契约 |
| C10 | `sector_rotation_macd_entity_daily` 与 `sector_rotation_run_log`：按 `etf`、代码、日、层级、模型 `macd_pool_v1`、来源及成功 run 读取实际触发 |
| C14 | 拟消费 ETF 只读候选；旧客户端要求 ID 与 `snapshot_mode`，本卡不伪造；显式旧 `snapshot_mode` 参数应如 C11 返回 422，也不宣称客户端已适配 |

## 5. 使用示例

**仅为离线 fixture，不是正式库事实。** 2026-12-03 二级 `种植业` 有 C11 `trend_reinforced`、覆盖 partial；本地同时存在经过核验且当日有效的映射至 `510300.SH`（此对应关系仅示例，不宣称真实）。该 ETF 最近 20 个有效交易日平均成交额 2000 万元，最新价 / MA20 − 1 = 0.05，C10 同日成功行 `is_triggered=1`。旧选择器输入依次为行业允许、liquid=true、MACD=true、extended=false，结果 `ready`；上游质量仍为 partial。若映射无证据，返回该行业 `mapping_not_available`，不生成该 ETF；若 C10 无行，则 ETF 条目标记不可用，不能代替成 `wait_timing`。

```mermaid
sequenceDiagram
  actor U as 用户或研究客户端
  participant A as ETF 候选只读接口
  participant O as C11 行业机会
  participant D as 本地映射、qfq与C10
  participant F as 固定旧纯规则
  U->>A: 日期、层级、可选行业
  A->>O: 获取同源同日机会与质量
  A->>D: 只读有效映射及ETF行情/MACD
  D-->>A: 映射证据、20日行情及成功运行
  A->>A: 验证时点、来源、身份与缺口
  A->>F: 完整证据输入旧选择器
  F-->>A: blocked / wait_timing / extended / ready
  A-->>U: 内存候选及 partial / 不可用原因
```

处理顺序：①固定请求截面和来源；②读取可证明有效的映射，再验证 ETF 行情与 C10 事实；③仅对证据齐全的候选运行旧规则并返回来源/质量，不写数据库。

## 6. 业务接口与数据字典

### 输入 A：操作者意图

| 字段 | 类型/默认 | 规则 |
| --- | --- | --- |
| `as_of_date` | ISO 日期 / 必填 | 目标日精确匹配，不回退其他日 |
| `level` | 1/2，默认 2 | 沿用 C11；旧回归映射仅二级，一级没有合格映射则不可用 |
| `sector_name` | 可选字符串 | 非空时精确匹配，不跨层级猜名称 |
| `source_stage` | 字符串，默认 `tushare` | 只用同来源事实，禁止混基线 |

### 输入 B：系统派生

| 字段 | 来源和验证 |
| --- | --- |
| 行业状态与可用性 | C11 同日同层级结果及 C07/C08 成功 run；缺失不可假定行业允许 |
| ETF–行业关联 | 本地映射来源、类型、质量、有效起止、版本/方法、证据时点和最新失败事件；缺项/冲突不推断 |
| 行情与 MACD | 最近 20 条通过质量及复权锚点检查的 ETF qfq、同日 C10 成功实体结果；目标日无行不能取旧日冒充 |

### 输出 A：业务结果

| 字段 | 含义 |
| --- | --- |
| `sector_name`、`sector_level`、`etf_code`、`etf_name` | 行业和 ETF 身份；名称缺失可显示代码，不据此推断行业 |
| `candidate_status` | 证据齐全时为 `blocked` / `wait_timing` / `extended` / `ready`；证据不足为 NULL 并附原因 |
| `candidate_score` | 沿旧版为 NULL，不发明综合分 |
| `feature_json`、`reasons_json`、`risk_flags_json` | 行业允许、映射方法/证据、成交额、MA20 距离、MACD 及原因；无效值不补零 |
| `availability` | `available` / `partial` / `not_available`，无映射可按行业报告不可用，不能凭空列 ETF |

### 输出 B：审计信息

返回日期、层级、来源、C11/C10 成功运行上下文、映射实际来源/类型/有效期/质量、行情末日/锚点及跳过原因。内存结果不含伪造的持久 ID、snapshot_mode、可执行时间或历史当时可得声明。

```python
@dataclass(frozen=True)
class EtfCandidateQuery:
    as_of_date: date
    sector_level: int = 2
    source_stage: str = "tushare"
    sector_name: str | None = None

def read_etf_candidates(query: EtfCandidateQuery) -> EtfCandidateResult:
    """只读组合 ETF 候选、行业映射证据与质量说明。"""
```

一行行看：查询对象只承载用户选择的日期、层级、来源与可选行业；映射、20 日价格和运行 ID 由系统读取，不能要求用户每次提供内部派生字段；函数返回候选和质量，不接受写入参数。

## 7. 规则与物理结构

**旧选择器原始顺序：** 低置信映射或 stale 持仓 → `blocked`；liquid/extended 任一缺失 → `blocked`；行业不允许或不流动 → `blocked`；MACD 未触发 → `wait_timing`；超涨 → `extended`；否则 `ready`。旧行业允许条件为机会状态不在 `avoid/risk_reduce`。在调用旧函数之前，本卡先将缺映射、缺 MACD、无成功运行和不可计算数据标不可用，不将其偷偷映射为 False；C11 partial 不升级为完整。

**20 日量价：** `avg_amount_20 = sum(amount)/20`，`liquid = avg_amount_20 >= 10,000,000`；`ma20 = sum(close_price)/20`，`distance = close_today/ma20 - 1`，`extended = distance >= 0.10`。若收盘、成交额非有限、价格非正、金额为负、交易日重复、目标日缺行、锚点/来源不一致或窗口不满 20，证据不可用；amount 为零可按旧规则参与均值，不隐式放大。

**映射证据：** 持仓暴露旧规则按显式 decimal 或 percent 归一，权重不可负、非有限或总计超过 100%；覆盖不足 0.80 或行业暴露为零被排除，按暴露、覆盖、代码排序最多 3 只。旧实际每日链调用 `return_exposure_derived`（`sw2_return_regression_v1`），需保留其真实 `mapping_method`、日期、样本数、拟合质量和 `confidence_status`；只将其称作统计关联，不把关联当基金官方归属。任何一类都须已有合格本地记录且无覆盖其有效性的后续失败事件；不存在则不可用，不计算新的猜测映射。旧持仓 freshness：披露距目标日 ≤90 天 fresh、≤180 天 aging、其余 stale；不可用未来披露。

### 7.1 物理表三方核对

| 表 | 固定旧版 | 当前项目 | 本卡目标 |
| --- | --- | --- | --- |
| `trade_sector_etf_map` | 下列旧 DDL；有效区间、质量和来源为关键 | 仓库未发现对应 SQL migration；未查询正式库，物理存在与内容未知 | 仅在真实存在且结构/证据可核验时只读；缺失/不兼容返回不可用，不建表 |
| `research_candidate_snapshot` | 旧 ETF 候选和行业机会共表；完整旧 DDL 见 [C11 原料卡](c11-build-sector-opportunities.md) 第 7 节 | C11 明确内存输出，不建研究快照表 | 不读来替代 C11，不建、不写，候选仅内存结果 |
| `trade_stock_daily_qfq`、`sector_rotation_macd_entity_daily`、`sector_rotation_run_log` | 旧行情与 MACD 来源 | 当前定义见 `sql/001_market_daily_tables.mysql.sql`、`sql/004_sector_rotation_medium_term.mysql.sql`、`sql/007_macd_pool.mysql.sql` | 只读当前实际字段及成功运行，不复制旧 DDL、不更改 |

旧映射表 DDL（仅物理对照，**本卡不执行**）：

```sql
CREATE TABLE IF NOT EXISTS trade_sector_etf_map (
    id BIGINT NOT NULL AUTO_INCREMENT,
    sector_level TINYINT NOT NULL,
    sector_name VARCHAR(128) NOT NULL,
    etf_code VARCHAR(32) NOT NULL,
    mapping_type VARCHAR(32) NOT NULL,
    mapping_method VARCHAR(64) DEFAULT NULL,
    is_primary TINYINT NOT NULL DEFAULT 0,
    effective_from DATE NOT NULL,
    effective_to DATE DEFAULT NULL,
    source_as_of_date DATE DEFAULT NULL,
    source_provider VARCHAR(64) NOT NULL,
    exposure_weight DECIMAL(18,8) NOT NULL,
    coverage_ratio DECIMAL(18,8) NOT NULL,
    mapping_version VARCHAR(64) NOT NULL,
    config_hash VARCHAR(128) NOT NULL,
    rank_no TINYINT NOT NULL,
    weight_unit ENUM('decimal', 'percent') DEFAULT NULL,
    membership_asof_mode VARCHAR(32) NOT NULL,
    membership_as_of_date DATE DEFAULT NULL,
    constituent_as_of_date DATE DEFAULT NULL,
    quality_status ENUM('qualified', 'failed') NOT NULL,
    failure_reason VARCHAR(255) DEFAULT NULL,
    mapping_note VARCHAR(255) DEFAULT NULL,
    source_reference VARCHAR(255) DEFAULT NULL,
    constituent_reported_date DATE DEFAULT NULL,
    holdings_age_days SMALLINT DEFAULT NULL,
    freshness_status ENUM('fresh', 'aging', 'stale') DEFAULT NULL,
    freshness_confidence DECIMAL(18,8) DEFAULT NULL,
    basket_source_priority VARCHAR(64) DEFAULT NULL,
    cross_check_status VARCHAR(32) DEFAULT NULL,
    cross_check_detail VARCHAR(1024) DEFAULT NULL,
    lookback_trading_days SMALLINT DEFAULT NULL,
    window_start_date DATE DEFAULT NULL,
    window_end_date DATE DEFAULT NULL,
    sample_count SMALLINT DEFAULT NULL,
    corr DECIMAL(24,12) DEFAULT NULL,
    beta DECIMAL(24,12) DEFAULT NULL,
    r_squared DECIMAL(24,12) DEFAULT NULL,
    residual_vol DECIMAL(24,12) DEFAULT NULL,
    sector_fit_score DECIMAL(24,12) DEFAULT NULL,
    confidence_status VARCHAR(32) DEFAULT NULL,
    price_source VARCHAR(64) DEFAULT NULL,
    price_as_of_date DATE DEFAULT NULL,
    universe_source VARCHAR(64) DEFAULT NULL,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    PRIMARY KEY (id),
    UNIQUE KEY uk_sector_etf_map (sector_level, sector_name, etf_code, mapping_type, effective_from),
    KEY idx_sector_etf_effective (sector_level, sector_name, effective_from, effective_to)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
```

## 8. 验收标准

1. 固定旧 `selector` 和 20 日证据按同输入离线逐项对照；阈值等于 1000 万/10% 时、blocked 优先级及 stale/low_confidence 均有测试。
2. 映射缺表、无有效行、未来/过期、来源缺失、质量失败/后续失败、一级无支持、重复冲突分别显示不可用，不按名称或收益重新猜归属。
3. C11 不可用、partial、C10 缺运行/缺实体/真实未触发、20 日数据不足/混锚/目标日缺行分开测试；返回质量与原因，不伪造历史身份。
4. 后续用户授权的真实本地验收仅只读盘点 C11、映射、C02 和 C10 已有数据；报告存在性/覆盖与失败原因。若没有可用映射，验收结果如实受限，不能编造候选或联网采集。
5. 只读接口没有写路由；测试断言无 INSERT/UPDATE/DELETE/DDL、无网络来源请求；默认全量离线回归和相关 C11/C10 测试通过。

## 9. 不做什么

不建 `research_candidate_snapshot` 或映射表、不刷新/写入映射、不接自选/决策/交易写接口，不补行情、不联网拉 AKShare、TuShare 持仓或实时报价，不按名字猜行业、不将收益关联冒称真实持仓，不创建候选综合分，不接财务、Repair Alpha、定时或完整 C14 页面。缺映射和历史证据不足不能被包装成正常空结果。

## 10. 专属离线保护网

| 项 | 样例与可判定预期 |
| --- | --- |
| 旧规则 | liquid=true、MACD=true、extended=false、行业允许 → ready；未触发 → wait_timing；stale/low_confidence → blocked，逐项比对固定旧纯函数 |
| 单位及边界 | 20 日成交额均值 10,000,000 元和距 MA20 0.10 精确命中；少一日、金额负数、价格非有限或目标日无行 → 证据不可用 |
| 映射 | 无表/行、质量失败、未来来源、有效期外、后续失败事件或证据缺失 → not_available；不按名称猜；合格回归映射仍标统计方法 |
| 数据隔离 | 不同层级/来源/模型/成功 run、不同 qfq 锚点不混用；C11 partial 必须保留，C10 无记录不能作为未触发 |
| 只读约束 | fake connection 拒绝所有写 SQL，mock 网络调用立即失败；旧持久 ID 和 snapshot_mode 不在结果中伪造 |

默认使用 `.venv/bin/pytest -q` 和项目既有离线测试设施；固定测试样本和真实本机只读证据分开记录。

## 11. 后续最小交付物

以下路径是审阅后的最小实施范围；当前仅生成规格文档，不创建业务或测试文件：

- `src/morning_conference/sector_rotation2/etf_candidates.py`：旧 selector、20 日证据与只读内存组合，适当合并，不复制旧刷新/写入模块。
- `src/morning_conference/sector_rotation2/api/repository.py`、`api/research_router.py`：仅补映射存在性和合法数据的只读查询、`GET /api/v1/sector-rotation/research/etf-candidates`；不修改 C11 机会接口语义。
- `tests/fixtures/c12/legacy_etf_rules.py`、`tests/morning_conference/test_etf_candidates.py`、`tests/api/test_etf_candidates_api.py`：固定旧纯函数对照、映射时点、质量隔离和不写库测试。
- `docs/reports/C12-etf-candidates-acceptance.md`、`docs/STATUS.md`、`README.md` 及一套 `specs/c12-build-etf-candidates/` 规格、计划和任务；用户审阅后才进入相应阶段。

本轮只生成规格、计划与任务，未编写业务代码，未连接数据库、请求行情或运行候选。若真实映射不存在，能诚实返回不可用即为本卡质量边界，不能宣称已恢复真实 ETF 候选覆盖。

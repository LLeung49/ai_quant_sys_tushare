# C06 行业日行情及必要成员统计输入

> **状态：原料卡，未实施、未验收。** 固定旧仓库 `ai_quant_sys@bb0f96d493f6634a08a21750d96bcdd606231926` 只读；旧源码仅为本地迁移使用。
>
> **前置事实：** C01 行情可用但覆盖部分；C05 功能有限验收通过，目录一级 31、二级 134 已入库。130 个行业的成员批次通过校验；航运港口 `801992.SI` 经用户确认排除异常代码后仅部分写入，历史查询不可用；三个未发布行业 Y/N 为空但零成员未证。两只上市股票成员接口无记录，部分源 Y 成员不在上市名单。数据覆盖与功能验收分开。

## 1. 这一节做什么

C06 像给板块轮动准备一张“日行情和成员统计的工作台”：先复现旧等权合成做对照，再取 TuShare 申万日线；涨跌家数等必须用有日期的个股和成员事实另算。

```mermaid
flowchart LR
    A["C01 个股日线"] --> D["C06 行业日行情及统计"]
    B["C05 目录与时点成员"] --> D
    C["AKShare 旧基线 / TuShare sw_daily"] --> D
    D --> E["trade_sector_daily 兼容读取"]
    E --> F["C07 中期 / C08 短期"]
    E --> G["后续行业 K 线与研究"]
```

本卡承担行业日线、旧消费者所需成员统计和可读的物理表；不实现评分、排名、页面或每日总编排。先固定旧版 AKShare 成员及 qfq 个股数据的有限基线，再切换 TuShare 行情；两条序列不能拼为同一历史。

## 2. 为什么这样设计

### 2.1 固定旧版的真实行为

已物理读取 [sector_index_builder.py](https://github.com/LLeung49/ai_quant_sys/blob/bb0f96d493f6634a08a21750d96bcdd606231926/src/morning_conference/sector_rotation/sector_index_builder.py)（blob `af99be89ead49930cacf3b42e9d5ce45326f958f`）、[2-run_data_daily.py](https://github.com/LLeung49/ai_quant_sys/blob/bb0f96d493f6634a08a21750d96bcdd606231926/src/morning_conference/sector_rotation/2-run_data_daily.py)（`ba0202ab47c7f6e385db776d7d851754c9ed998f`）、[data_loader.py](https://github.com/LLeung49/ai_quant_sys/blob/bb0f96d493f6634a08a21750d96bcdd606231926/src/morning_conference/sector_rotation2/data_loader.py)（`6dabd693a526c7d7f1a2015240dd3f0c7820761b`）及 [repository.py](https://github.com/LLeung49/ai_quant_sys/blob/bb0f96d493f6634a08a21750d96bcdd606231926/src/morning_conference/sector_rotation2/api/repository.py)（`d777520f00859916cae5430a7ac901261f6cb5e2`）。未连接旧库。

旧 `rebuild_one_sector` 先按名称取得**当前**成员，再用 `trade_stock_daily_qfq` 取目标日与前一交易日。`aggregate_sector_one_day` 对每只股票计算相对前收收益率并求平均，以前一期指数点位累乘，首值 `BASE_INDEX=1000`；无有效收盘返回 `None`。涨跌阈值为 ±0.0001，涨跌停旧近似为 ±9.7%，无前收时旧代码填 0；`avg_turnover` 旧代码固定 0。`save_sector_rows` UPSERT `trade_sector_daily` 的 21 列。每日脚本默认 `--level 2 --days 60`，仅 `--refresh-meta` 才刷新分类。

旧 `load_sector_panel` 读收盘、金额和涨跌家数，默认至少 60 行；`load_sector_kline` 截止指定日期取最近 350 根，按名称和层级查询。旧历史个股加载器明确标记 `current_mapping`，不能把它误称目标日成员。

### 2.2 改造理由与必要变化

项目要求官方申万日线能直接取得时优先直取。官方 [sw_daily](https://tushare.pro/document/2?doc_id=327) 文档称默认 2021 版、单次最多 4000 行、字段有 `ts_code, trade_date, name, open, high, low, close, change, pct_change, vol, amount, pe, pb, float_mv, total_mv`；文档将 `vol` 标为万股、`amount` 标为万元。**这是候选文档契约，并非本中转权限、单位、历史或分页已实测。**

只做三项必要变化：保留旧函数及其有限基线供对照；正式行情直接接 `sw_daily`，按行业代码、日期验证并映射旧表字段；成员统计单独用 C05 目标日成员与 C01 日线计算，覆盖不足就记录原因和 NULL。旧合成点位与申万官方点位口径不同，不拼接、不按比例伪装相等。

### 2.3 三个工程陷阱

1. **量额单位错位。** 固定旧版把个股 qfq 成交量直接汇总为 `total_volume`；C01 当前 qfq `volume` 为手、`amount` 为元。`sw_daily` 文档称万股/万元，因此候选转换是万股×100→手、万元×10000→元；须再实测中转字段与单位，用 Decimal 校验，未知时不得发布数值。
2. **历史成员穿越。** 旧代码拿当前成员重算过去，C05 的两只缺失股票、部分航运港口和三个空行业让这个问题更明显。正式按目标日取成员；不可用或覆盖未证则统计 NULL/partial，禁止用当前映射冒充历史。
3. **断档重算与假零。** 缺交易日、缺前收、零成交或接口满页，旧实现可能填 0 或用 1000 重启指数。按交易日核对请求范围及唯一键，缺口/满页/除零标 partial 或失败保旧；涨跌停和换手率没有可信事实时为 NULL，不把旧占位 0 当真实值。

## 3. 前置条件与停止准则

### 3.1 上游架构约束承接表

| 来源 | 强约束 | 本卡承接与证据 |
| --- | --- | --- |
| `PROJECT_BRIEF.md` | 固定旧源码→有限 AKShare 基线→TuShare 对照 | 固定 blob、隔离基线库、有限两源实跑与差异说明 |
| `TechnicalSolution.md` §2、§5 | 优先 TuShare `sw_daily`；两种指数不混 | 单独来源标识、范围校验及序列不拼接测试 |
| 旧数据消费者 | 优先 `trade_sector_daily` 及实际 SQL；统计字段不能遗漏 | §7 全列 DDL、旧 loader/K 线 SQL 在独立测试库实跑 |
| C05 与用户决定 | 成员以 TuShare 返回为准，退出日按半开；异常范围 partial | 目标日 L2 查询、L1 由同版子行业汇总去重；无法核实不产完整广度 |
| 项目数据库安全 | 仅独立正式/测试/临时基线库；凭据不输出 | 物理库名、DDL 和索引只读核验，测试前确认测试库名 |
| 用户中转限制 | 全接口和并发保守共享 200 次/分钟，重试计数 | 复用现有共享锁和退避；跨 checkout/机器未证，记录限制 |

### 3.2 进入和停止

编码前核验 `trade_sector_daily` 正式物理结构/已有行、C01 的实际量额单位、C05 代码与覆盖门禁、`sw_daily` 本地传输白名单及中转字段/权限/限额。现有 `TushareTransport` 未放行 `sw_daily`；后续实施须经本卡明确授权，范围仅限新增该接口名及回归。若旧兼容表已存在且字段/索引冲突，先审查迁移，不覆盖。源空、满 4000 行、代码冲突、未知单位或写入失败均不得当成功；不因文档而声称真实联调通过。

## 4. 依赖与被依赖

- 上游：C01 `trade_stock_daily_qfq` 与交易日历，C05 `trade_sw_industry`、`trade_sw_member_history`、`list_sw_members_as_of`；C05 当前 API 返回代码元组而非覆盖证明，C06 必须显式承接本卡列明的 partial 范围。
- 下游：C07/C08 的行业历史面板、涨跌家数、领涨股及 K 线消费者。C06 给出可用事实和缺口，不生成评分与页面。
- 基线只写 `ai_quant_sys_tushare_akshare_baseline`，正式写 `ai_quant_sys_tushare`；隔离测试为 `ai_quant_sys_tushare_test`。

## 5. 功能与交互

### 5.1 贯穿示例（合成 fixture）

目标日 `2026-11-19`，二级 `801016.SI`；目标日前一交易日各有两只股票 qfq 前收 10、20 元，目标日收盘 11、19 元，成交额分别 100 万、200 万元。成员均有效时旧等权平均收益 `(10% - 5%)/2 = 2.5%`，前指数 1000 时旧合成收盘 1025；上涨 1、下跌 1、平盘 0，领涨第一只、金额合计 300 万元。正式 `sw_daily` fixture 收盘设为 1234 点且成交额 300 万元；直接保留 1234，不伪装成 1025。若第二只缺前收，则统计分母和缺口明确显示，不把它填成平盘。

```mermaid
sequenceDiagram
    actor U as 调用方
    participant S as C06 服务
    participant M as C05 成员
    participant P as AKShare基线 / TuShare
    participant DB as 独立项目库
    U->>S: 日期与有限行业
    S->>M: 按目标日查有效成员及覆盖
    S->>P: 取行业日线或旧基线输入
    S->>DB: 读取目标日及前交易日个股行情
    S->>S: 核实单位、日期、分母和来源
    alt 可发布
        S->>DB: 事务写旧兼容表并回读
        S-->>U: 行情、统计、来源与覆盖
    else 缺字段 / 成员或行情缺口
        S-->>U: partial 或 failed，说明原因
    end
```

伪代码：`scope = resolve_codes_dates(command, calendar, C05)` → `bars = fetch_validate_source(scope)`；`members = get_asof_members(scope)` → `stats = compute_only_verified_members(members, qfq)` → `persist_atomically(bars, stats)` → `audit_by_industry_date()`。允许行情可用而成员统计 partial；不以行情齐全替代成员统计已验。

## 6. 接口与契约

### 输入 A：调用方业务意图

| 字段 | 类型/必填 | 示例与规则 |
| --- | --- | --- |
| `start_date`、`end_date` | `date`/是 | `2026-11-19` 至 `2026-11-19`；起点不晚于终点 |
| `industry_codes` | `tuple[str,...]`/是 | `('801016.SI',)`；有限明确代码，禁止隐式全市场 |
| `source_stage` | `Literal['akshare_baseline','tushare']`/是 | 两阶段；前者旧等权，后者 TuShare |

### 输入 B：系统衍生

| 字段 | 类型 | 取得方式与意义 |
| --- | --- | --- |
| `trade_dates` | `tuple[date,...]` | 交易日历裁剪范围，含统计所需前一交易日 |
| `classification_version` | `str` | `SW2021`，基线版本未知时单独披露 |
| `membership_coverage` | `dict[str,str]` | C05 批次及已知缺口；不足不得标完整 |
| `request_slices` | `tuple` | 行业与日期分片，单页达到 4000 即疑似截断 |

### 输出 A：业务数据；输出 B：审计

| 字段 | 类型 | 示例与保证 |
| --- | --- | --- |
| `bars` | `tuple[SectorDailyBar,...]` | `801016.SI/2026-11-19/close=1234`，来源、单位确定 |
| `statistics` | `tuple[SectorDailyStats,...]` | 上涨 1、下跌 1；缺失数值为 NULL |
| `coverage_status` | `complete/partial/failed` | 按行业、日期及行情/成员分别判断 |
| `coverage_counts` | `dict[str,int]` | 成员分母、有效行情、缺口及成功行业数 |
| `source_provenance` | `str` | 基线或 `TuShare sw_daily/SW2021`，附观察时间与缺口 |

```python
@dataclass(frozen=True)
class SectorMarketCommand:
    start_date: date
    end_date: date
    industry_codes: tuple[str, ...]
    source_stage: Literal['akshare_baseline', 'tushare']

def prepare_sector_market_data(command: SectorMarketCommand) -> SectorMarketResult: ...
```

**一行行看它在干嘛：** 日期确定分析窗口；行业代码明确范围；阶段选择旧基线或 TuShare；返回值同时含行情、成员统计和缺口审计。L1 的统计须覆盖其 C05 所有 L2 子行业并去重，有任一子行业未证则标 partial。此处签名是待实施契约，不代表已有代码。

## 7. 字段、规则与完整表设计

### 7.1 旧结构、当前存量与目标物理表

| 对比 | 固定旧源码 | 当前仓库 | C06 目标 |
| --- | --- | --- | --- |
| `trade_sector_daily` | 旧写 21 列，旧消费者按名称/层级/日期读；旧物理 DDL 与键未证 | 未发现 C06 DDL；正式库实况实施前核验 | 保留旧 21 列及 SQL；行业代码、来源和覆盖列可审计 |
| C01 个股三轨 | 旧读取 qfq 价格、量额 | `sql/001_market_daily_tables.mysql.sql` 已定义 raw/qfq/bfq | 只读 C01 事实，不改变既有物理表 |
| C05 成员 | 旧只读当前 `trade_stock_status` | 已有行业目录及历史表，部分范围不可用 | 按目标日使用；未知覆盖不能转成完整 |

拟建目标（若已存在先核验并设计非破坏兼容迁移；不以 `CREATE IF NOT EXISTS` 代替检查）：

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

名称唯一性/改名与官方源替换策略须在实施前以现存数据和消费者复核；若不能安全满足，停止并修订卡片，不覆盖旧序列。来源列识别来源，基线与正式库物理隔离；禁止同一表中把旧等权段和官方段串成一条序列。真实量额小数范围、空值及现有 DDL 冲突均以物理核验为准。

### 7.2 映射与统计

`open/high/low/close` → `open_idx/high_idx/low_idx/close_idx`；`pct_change` → `change_pct`，仅在字段及百分数语义实测后执行。固定旧版从 qfq `volume` 求和写 `total_volume`、K 线消费者原样读取；C01 qfq 口径为手/元。因此，若中转响应遵循官方文档的万股/万元，`vol*100` → `total_volume`（手），`amount*10000` → `total_amount`（元）；真实响应单位待 T014 核验，未证不得写入。价格有效、日期唯一、OHLC 顺序及有限数值校验；非交易日和来源缺口单列，不能补 0。

`stock_count` 为目标日成员数，`kline_stock_count` 为当日有有效收盘的成员数；涨跌按旧相对前收 ±0.0001 阈值，`rise+fall+flat` 等于同时有有效前收与当日收盘的股票数。旧 ±9.7% 涨跌停只是近似，正式语义未证时 `limit_up/down=NULL`；`avg_turnover` 无可证明来源时 NULL。成员未证、航运港口部分历史不可用或股票行情缺失时，标 `partial`，不得将缺失统计伪装为 0。当前 C05 查询本身不返回历史完整度，调用方必须结合已记录缺口和审计；不能仅凭非空元组标 complete。

## 8. 验收标准与必须测试

以下为实施计划，均为 **NOT_RUN**：

```bash
.venv/bin/pytest -q tests/morning_conference/test_sector_market_data.py tests/data_ingestion/test_sw_daily_source.py
C01_RUN_MYSQL=1 .venv/bin/pytest -q tests/integration/test_sector_daily_mysql.py
.venv/bin/pytest -q
.venv/bin/ruff check src tests
.venv/bin/ruff format --check src tests
git diff --check
```

旧 fixture 要算出 1025、1 涨 1 跌、300 万元；新源取 1234 且来源不同。测试成员变动日前后、L1 子行业缺口、未发布空行业、`801992.SI` 部分覆盖、2 只源无成员、缺前收、停牌、单位转换、源字段缺失、重复日期、4000 行满页、429 退避、写入回滚及重跑幂等。独立 MySQL 中真实执行旧 21 列写入、`load_sector_panel` 和 350 根 K 线 SQL；网络实测分别记录旧 AKShare 基线、TuShare 有限样本、日期、单位和覆盖，失败不是成功。正式库写入须先核对物理结构；未经另行授权不跑全量历史。

## 9. 不做清单

- 不实现 C07/C08 模型、排名、Web 页面、C15 总编排或定时。
- 不连接旧库、修改旧仓库、不提交推送部署；不把 ETF 当申万股票成员。
- 不把旧合成指数与申万官方行情拼接，不以今日成员代替历史；不把缺口填 0。
- 不自动全量下载历史；未证接口权限、单位或结构时不写正式数据。

## 10. 专属 Inner Harness

`tests/fixtures/c06/sector_market.json` 固定两股、前后两交易日、成员变动和官方/旧两种不同点位；再包含停牌、缺前收、空行业、部分成员、4000 行满页与非法单位。离线 fake 拒绝实际网络；单独 marker 启用独立测试库与有限真实源。C01/C02 行情写入和 C03/C04 扫描器为受保护路径，C05 公开成员语义不随意修改，复跑相关回归。

## 11. 交付物白名单

- `src/morning_conference/sector_rotation/sector_index_builder.py`：固定旧源码及基线兼容；
- `src/data_ingestion/sw_daily_source.py`：`sw_daily` 有界取数与字段、日期、单位校验；
- `src/morning_conference/sector_rotation/sector_market_data.py`：分阶段服务、统计与审计；
- `src/data_ingestion/tushare_transport.py`、`tests/data_ingestion/test_tushare_market_provider.py`：仅添加 `sw_daily` 白名单及传输回归；
- `sql/003_sector_daily.mysql.sql`：旧字段兼容及来源/覆盖 DDL；
- `tests/morning_conference/test_sector_market_data.py`、`tests/data_ingestion/test_sw_daily_source.py`、`tests/integration/test_sector_daily_mysql.py`、`tests/fixtures/c06/sector_market.json`：离线及独立库验证；
- `docs/reports/C06-sector-interface-research.md`、`docs/reports/C06-sector-market-acceptance.md`：接口研究与六项验收记录。

以上为后续实施的明确文件清单；本轮只编卡。SpecKit 规格/计划/任务和 `docs/STATUS.md` 属于流程记录。

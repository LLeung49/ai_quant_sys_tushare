# B02｜迁移形态选股雷达

> 状态：需求草案，未实施或验收。依赖 [B01](b01-prepare-scanner-market-data.md) 提供的可用前复权行情；B01 读取接口尚未冻结。本卡保留旧算法及中文入口，不要求不同数据源产生相同候选。旧版固定 commit：`bb0f96d493f6634a08a21750d96bcdd606231926`。

## 1. 这一节做什么

对目标日已准备的股票和场内 ETF 行情运行旧形态雷达，输出底背离、看涨 K 线形态、双重共振，以及按旧规则过滤的股票/基金候选 CSV；无行情和预热不足应可辨认。

本卡负责读取行情、复用旧算法、分类显示及导出；不负责向 TuShare 抓数、板块 MACD 标的池、策略优化或交易。

## 2. 为什么这么设计

实际读取旧版 `src/pattern_detection/9-形态选股雷达.py`：`batch_load_recent(days_back=120,end_date=None)` 读取 `trade_stock_daily_qfq` 的日期及 OHLCV，最多 120 根，至少 60 根且最后日期为目标日；未传日期时旧版取数据库最大日期。`scan_one(df,lookback=60)` 使用 TA-Lib MACD 12/26/9，调用 `detect_bottom_divergence` 和 `scan_bullish_patterns`，同时计算当日量/MA20。

`detect_bottom_divergence` 将 60 根分成前 50、近 10 根，各找收盘最低点；近低价不高于前低价，DIF 改善 `(近DIF-前DIF)/abs(前DIF)` 必须严格大于 5%，近段 DIF 小于 0，非有限值或前 DIF 绝对值 ≤1e-8 不判定。函数自身 `require_prev_downtrend=True`，但实际 `scan_one` 显式传全局 `REQUIRE_PREV_DOWNTREND=False`：应以运行入口为基线。`scan_bullish_patterns` 只检查最后一根的 10 种 TA-Lib 看涨形态，信号 ≥100。

陷阱：① 上游 B01 只有准备结果，旧表读取适配尚未实现；② 算法结果列表与最终 CSV 过滤规则不同；③ 旧版按代码前缀分类基金及 ±9.9% 过滤只是历史近似，不应称为交易所真实涨跌停判断。

## 3. 前置条件与停机准则

- 使用 B01 同一目标日已准备的前复权行情；缺日期、复权口径不一致或窗口不可读取的证券分别跳过并报告，不借旧库补数。
- 旧源码许可按项目已确认边界复用；TA-Lib 在 Mac 安装与运行需在实施期验证。默认测试全离线，不读 `.env`。
- B01 的稳定读取入口、证券名称及分类映射尚未实现，本卡是目标契约草案；实现前先解决这几个依赖，不能宣称端到端已经打通。

## 4. 依赖与被依赖

| 依赖 / 产物 | 用途 | 消费方 |
| --- | --- | --- |
| B01 qfq OHLCV 与日期、证券名称 | 算法输入、名称展示 | B02 |
| 证券类别资料 | 股票与场内 ETF 分类；不明类别单列 | B02 导出 |
| 扫描结果、候选 CSV、缺失清单 | 人工研究和每日运行状态 | 用户、B10 |

## 5. 功能与交互

### 5.1 合成例子

操作者请求 `2025-10-30`，系统从 B01 取 `600000.SH` 的 120 根 qfq 行情。以下是注入算法测试桩的**合成中间值**，不是实测 TA-Lib 输出：前段最低收盘 10.00、对应 DIF -1.00；近 10 根最低收盘 9.80、对应 DIF -0.80；最新日命中看涨吞没信号 100，最新量比 1.20。`9-形态选股雷达.py::detect_bottom_divergence` 的改善为 20%，大于 5%，近低价更低、DIF 在零轴下；`scan_one` 双重共振成立（背离 + 形态 + 量比 ≥1）。若名称非 ST、当日涨跌幅为 2%，旧 `export_candidate_pool` 导出 `A-双重共振`。

另一只 `000001.SZ` 仅 45 根则报告预热不足；它不会被说成“没有命中”。输出示意：`scan_date=2025-10-30`、`candidates=[('600000.SH','A-双重共振')]`、`skipped=[('000001.SZ','insufficient_history')]`。此例只固定逻辑分支，真实 120 根样本与 TA-Lib 对照由验收测试生成并记录。

### 5.2 处理顺序

```text
# 业务意图 → 上下文
固定显式目标日、证券范围；按旧默认获得最多120根前复权 OHLCV
# 计算
逐证券检查至少60根且末日为目标日；调用旧 MACD、底背离与形态算法
分类为双重共振、底背离、形态；获取名称与可确认的证券类别
沿用旧 CSV 筛选和排序，保留无命中与无法计算的区别
# 结果及溯源
返回扫描结果、候选及跳过原因；记录目标日、范围和输入来源
```

## 6. 接口与契约

### 输入 A：业务意图

| 字段 | 类型 / 必填 | 示例 | 约束与默认 |
| --- | --- | --- | --- |
| `target_date` | `date` / 是 | `2025-10-30` | 每次显式传入；每日入口自动传递目标日。 |
| `security_codes` | `tuple[str, ...]` / 是 | `('600000.SH','000001.SZ')` | B10 或本地入口决定范围；有限样本不可称全市场。 |

### 输入 B：系统派生

| 字段 | 类型 | 规则 |
| --- | --- | --- |
| `lookback_bars` | `int` | 旧入口默认 120；只取不晚于目标日的数据。 |
| `minimum_bars` | `int` | 默认 60；不足单列跳过。 |
| `price_mode` | `str` | 固定 `qfq`，由 B01 数据访问层保证来源及日期一致。 |

### 输出 A：业务结果

| 字段 | 类型 | 示例与规则 |
| --- | --- | --- |
| `candidates` | `tuple[PatternCandidate, ...]` | `600000.SH / A-双重共振 / 1.20`；按等级升序、量比降序。 |
| `skipped` | `tuple[SkippedSecurity, ...]` | `000001.SZ / insufficient_history`；与未命中区分。 |
| `scanned_count` | `int` | 实际进入算法的证券数；不冒称全市场覆盖。 |
| `csv_paths` | `tuple[str, ...]` | 非空类别写 `outputs/候选池_股票_YYYY-MM-DD.csv` 或 `outputs/候选池_ETF基金_YYYY-MM-DD.csv`，UTF-8 BOM；无候选不新建文件。 |

### 输出 B：来源信息

| 字段 | 类型 | 示例与规则 |
| --- | --- | --- |
| `target_date` | `date` | `2025-10-30`；不得混用其他日期。 |
| `input_scope` | `str` | `explicit_subset` 或 `local_universe`；说明分母。 |

### 强类型目标接口

```python
@dataclass(frozen=True)
class PatternRadarRequest:
    target_date: date
    security_codes: tuple[str, ...]

@dataclass(frozen=True)
class SkippedSecurity:
    security_code: str
    reason: Literal['missing_history', 'insufficient_history', 'missing_target_day',
                    'unknown_asset_type', 'invalid_history']

@dataclass(frozen=True)
class PatternCandidate:
    security_code: str
    name: str
    asset_type: Literal['a_share', 'exchange_etf']
    signal_level: Literal['A-双重共振', 'B-底背离放量', 'C-形态放量']
    close: float
    change_pct: float
    volume_ratio: float
    bullish_patterns: tuple[str, ...]
    macd: float
    divergence: DivergenceDetail | None

@dataclass(frozen=True)
class DivergenceDetail:
    previous_price: float
    recent_price: float
    previous_dif: float
    recent_dif: float
    days_apart: int

@dataclass(frozen=True)
class PatternRadarResult:
    target_date: date
    input_scope: Literal['explicit_subset', 'local_universe']
    scanned_count: int
    candidates: tuple[PatternCandidate, ...]
    skipped: tuple[SkippedSecurity, ...]
    csv_paths: tuple[str, ...]

def scan_pattern_radar(request: PatternRadarRequest) -> PatternRadarResult: ...
```

这是新项目目标，不声称原脚本已提供此签名。底背离/形态中间列表和旧终端展示亦需保留；固定旧输出结构以旧 `run_radar` 字段为回归基线。

## 7. 字段与规则

- 双重共振为背离且至少一个看涨形态，并满足量比 ≥1 或有强形态信号 ≥200；导出等级 A。
- 未列为双重共振的背离且量比 ≥1 导出 B；未列为双重共振的形态且量比 ≥1.5 导出 C；按旧代码两类循环分别处理，不擅自去重。
- CSV 导出过滤名称含 `ST`/`st`、绝对涨跌幅 ≥9.9%、量比 <0.3；显示结果与最终导出不等同。证券类别优先由 B01 的可信资料判定；对旧前缀分类差异另出对照，未知类别不得静默归类。
- CSV 旧列：`信号等级,代码,名称,类型,收盘价,涨跌幅%,量比,K线形态,MACD,背离前价,背离近价,背离前MACD,背离近MACD,背离间距日`；无背离字段留空。

## 8. 验收标准和必须测试

实施后运行 `.venv/bin/pytest -q tests/test_pattern_radar.py`、`.venv/bin/pytest -q`、`.venv/bin/ruff check src tests`、`.venv/bin/ruff format --check src tests`。

1. 固定输入对照旧 `detect_bottom_divergence`、`scan_bullish_patterns`、`scan_one`；恰好 5% 不通过，略高于 5% 可通过；近零/非有限 DIF 不通过。
2. 至少 60 根且末日匹配才进入算法；不足、缺目标日、无行情分别报告；第 5 节合成桩测得到 A 与跳过，不宣称真实数据结果。
3. A/B/C 量比边界、ST/±9.9%/0.3 过滤及 CSV 旧字段、BOM、排序、空结果均对照旧实现。
4. 使用固定 OHLCV 样本实际运行 TA-Lib 并与固定旧脚本对照；依赖缺失应报告而非把测试跳过当通过。

## 9. 不做清单

不接真实交易、自动下单、新策略、参数优化、TuShare 直接请求或旧库写入；不把旧分类近似说成官方交易规则。有限样本不当全市场。

## 10. 专属 Harness

`tests/fixtures/pattern_radar_bars.json` 为合成价格窗口和预期结果，另提供指标桩校验边界；B01 读取、名称和分类使用离线假对象，禁止网络/真实数据库。保留现有测试及旧算法固定输入回归；受保护路径改变须先审查兼容影响。

## 11. 交付物清单

- [ ] `src/quant_sys/pattern_radar.py`：旧算法和扫描服务。
- [ ] `src/pattern_detection/9-形态选股雷达.py`：兼容入口。
- [ ] `tests/test_pattern_radar.py`、`tests/fixtures/pattern_radar_bars.json`：离线与固定输入对照。
- [ ] `docs/reports/B02-pattern-radar-acceptance.md`：命令、结果和未核验项。
- [ ] `docs/STATUS.md`、`docs/session-handoff.md`：进度及交接。

若依赖 TA-Lib、名称适配或 B01 读取需要修改 `pyproject.toml`、`uv.lock` 或既有存储，实施任务必须先列明具体修改并审查兼容；本卡不表示这些文件已改变。

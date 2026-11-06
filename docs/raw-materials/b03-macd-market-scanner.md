# B03｜迁移 MACD 全市场扫描选股

> 状态：需求草案，未实施或验收。依赖 [B01](b01-prepare-scanner-market-data.md) 的前复权行情，读取契约尚未落地。固定旧 commit `bb0f96d493f6634a08a21750d96bcdd606231926`；此扫描器与 B07 MACD 标的池是独立功能。

## 1. 这一节做什么

对目标日可用股票和场内 ETF 前复权日线运行旧 MACD 动能趋势扫描，展示筛选结果并分别导出股票、基金 CSV；输出真实扫描范围及缺失原因。

本卡不采集行情、不计算板块 MACD 标的池、不调参优化或执行交易。

## 2. 为什么这么设计

已读取旧 `src/pattern_detection/10-MACD全市场扫描选股.py`。`batch_load_recent(days_back=120,end_date=None)` 从 `trade_stock_daily_qfq` 读取 OHLCV，最多 120 根，至少 `26+9+20=55` 根且最后日期为目标日。`step1_filter_macd_momentum_trend` 用 TA-Lib MACD 12/26/9、量均线 20、阈值 1.5、金叉回看 2 根；金叉日及最新日 DIF/DEA 均须严格大于 0，最新日**或金叉日**量比 ≥1.5 即通过。

`run_macd_pool_scanner(end_date=None)` 按最新量比降序展示，`export_macd_pool_csv` 为每条命中记录标记 `交易过滤`，并不删除 ST、±9.9% 或低量比证券；这一点不同于 B02 的候选 CSV 过滤。旧 `_is_stock` 使用代码前缀近似分类，`_is_tradable` 的 ±9.9% 亦只是近似。

陷阱：① B01 尚无扫描读取接口；② 量比计算含当日成交量，金叉日/最新日两者取 OR；③ CSV 过滤是状态标记，不是将候选剔除。

## 3. 前置条件与停机准则

消费 B01 可用 qfq 行情和证券资料；缺数据、类别不明、末日不匹配或不足 55 根分别报告。默认离线测试不访问网络/MySQL/`.env`；TA-Lib Mac 可用性及 B01 读取入口实施时验证，未完成不宣称集成通过。

## 4. 依赖与被依赖

| 依赖 / 产物 | 用途 | 消费者 |
| --- | --- | --- |
| B01 的 qfq OHLCV、证券名称/类别 | 时间窗口及输出分类 | B03 |
| 筛选列表、CSV、跳过清单 | 人工查看和每日运行 | 用户、B10 |
| B07 MACD 池 | 无依赖 | 与 B03 相互独立 |

## 5. 功能与交互

### 5.1 合成例子

对 `2025-10-30` 扫描 `600000.SH` 与 `000001.SZ`。以下是 `10-MACD全市场扫描选股.py::step1_filter_macd_momentum_trend` 的**合成指标桩**，非真实 TA-Lib 数据：前一交易日金叉，前值 DIF 0.10 ≤ DEA 0.10、金叉日 DIF 0.20 > DEA 0.15；最新 DIF 0.30、DEA 0.20；金叉日 DIF/DEA 均大于 0，金叉日成交量 150、MA20 100，最新成交量 90、MA20 100。金叉日量比 1.50，最新量比 0.90：依据旧 OR 规则通过，输出 `gc_offset=1, vol_ratio=0.90, vol_ratio_gc=1.50`。

假设名称 `示例ST` 且涨跌幅为 2%，CSV **仍保留该行**，`交易过滤=ST/涨跌停/流动性不足`。`000001.SZ` 只有 40 根时进入 `insufficient_history`，不会被误算为未命中。实际 55 根以上 OHLCV 与 TA-Lib 固定输入对照须由实施测试提供。

### 5.2 三段式数据流

```text
# 业务意图 → 系统上下文
固定目标日、证券范围，读取至多120根 qfq OHLCV
# 执行
逐证券校验55根及最后日期；用 TA-Lib 计算 MACD 与 MA20
检查近2根金叉、金叉日和最新日零轴、金叉日或最新日量比
命中项按最新量比降序；查询名称及证券类别，计算旧版交易过滤标签
# 结果与溯源
输出命中、跳过、扫描数量及股票/ETF CSV；附目标日和范围
```

## 6. 接口与契约

### 输入 A：业务意图

| 字段 | 类型 / 必填 | 示例 | 约束与默认 |
| --- | --- | --- | --- |
| `target_date` | `date` / 是 | `2025-10-30` | 由手动入口或每日任务传递，不能隐式换成当前日期。 |
| `security_codes` | `tuple[str, ...]` / 是 | `('600000.SH','000001.SZ')` | 显式扫描范围，有限样本不得标记为全市场。 |

### 输入 B：系统派生

| 字段 | 类型 | 规则 |
| --- | --- | --- |
| `lookback_bars` | `int` | 旧默认 120 根，末日必须等于目标日。 |
| `minimum_bars` | `int` | 55；不足单列跳过。 |
| `price_mode` | `str` | `qfq`；来源与复权口径由 B01 确保。 |
| `macd_parameters` | `tuple[int,int,int]` | `(12,26,9)`；旧固定默认。 |

### 输出 A：业务结果

| 字段 | 类型 | 示例与规则 |
| --- | --- | --- |
| `candidates` | `tuple[MacdCandidate, ...]` | 命中证券按最新量比降序；交易过滤只标记。 |
| `skipped` | `tuple[SkippedSecurity, ...]` | `000001.SZ / insufficient_history`；不与未命中混淆。 |
| `scanned_count` | `int` | 参与算法的数量，须同时说明范围。 |
| `csv_paths` | `tuple[str, ...]` | 非空分类分别写 `outputs/MACD动能趋势股票池_股票_YYYY-MM-DD.csv` 和 `outputs/MACD动能趋势股票池_ETF基金_YYYY-MM-DD.csv`，UTF-8 BOM；无命中不新建。 |

### 输出 B：来源信息

| 字段 | 类型 | 示例与规则 |
| --- | --- | --- |
| `target_date` | `date` | `2025-10-30`；与输入日期一致。 |
| `input_scope` | `str` | `explicit_subset` 或 `local_universe`；不可冒称全市场。 |

### 强类型目标接口

```python
@dataclass(frozen=True)
class MacdScannerRequest:
    target_date: date
    security_codes: tuple[str, ...]

@dataclass(frozen=True)
class SkippedSecurity:
    security_code: str
    reason: Literal['missing_history', 'insufficient_history', 'missing_target_day',
                    'unknown_asset_type', 'invalid_history']

@dataclass(frozen=True)
class MacdCandidate:
    security_code: str
    name: str
    asset_type: Literal['a_share', 'exchange_etf']
    tradable_label: Literal['正常', 'ST/涨跌停/流动性不足']
    close: float
    change_pct: float
    dif: float
    dea: float
    macd_histogram: float
    latest_volume_ratio: float
    crossover_volume_ratio: float
    crossover_offset: Literal[0, 1]
    crossover_dif: float
    crossover_dea: float

@dataclass(frozen=True)
class MacdScannerResult:
    target_date: date
    input_scope: Literal['explicit_subset', 'local_universe']
    scanned_count: int
    candidates: tuple[MacdCandidate, ...]
    skipped: tuple[SkippedSecurity, ...]
    csv_paths: tuple[str, ...]

def scan_macd_momentum(request: MacdScannerRequest) -> MacdScannerResult: ...
```

该签名为目标，不是现有代码。B01 可读行情、类别和名称接口的具体适配须在实施前与旧消费路径对照；证券资料不足时不得静默将未知归类为股票。

## 7. 字段与规则

- 金叉：前一根 DIF ≤ DEA，当前根 DIF > DEA；从最新日向前查两根，先命中的最近金叉优先；金叉日及最新日 DIF、DEA 严格大于 0。
- 量比为当日成交量除以包含当日的 MA20；最新日或金叉日任一量比 ≥1.5 通过。零/无效均量对应旧计算为 0。涨跌幅按最近两根前复权收盘计算。
- 旧交易标签：名称包含 `ST`/`st`、绝对涨跌幅 ≥9.9%、最新量比 <0.3 任一成立则标记 `ST/涨跌停/流动性不足`，其余 `正常`；这些是旧近似，不表示真实交易状态。
- CSV 旧列：`代码,名称,标的类型,交易过滤,收盘价,涨跌幅%,DIF,DEA,MACD柱,最新量比(MA20),金叉日量比,金叉时点,金叉日DIF,金叉日DEA`。类别优先使用可靠资料，对旧前缀分类差异作报告。

## 8. 验收标准和必须测试

实施后运行 `.venv/bin/pytest -q tests/test_macd_market_scanner.py`、`.venv/bin/pytest -q`、`.venv/bin/ruff check src tests`、`.venv/bin/ruff format --check src tests`。

1. 合成指标桩覆盖金叉日量比 1.50、最新 0.90 仍通过；仅最新日达到阈值也通过，两者均不足则不通过。
2. DIF/DEA 为零不通过；金叉前值相等允许、金叉当日必须严格上穿；非近两日金叉不通过。
3. 55 根及末日匹配进入算法，54 根/缺目标日分别跳过；真实 TA-Lib 固定 OHLCV 与固定旧函数逐字段对照。
4. ST、±9.9%、量比边界仅影响 CSV 交易过滤标签，候选仍保留；验证列、股票/ETF 拆分、BOM、排序与无命中行为。

## 9. 不做清单

不修改 B07 标的池算法，不执行交易、不直接请求 TuShare、不进行策略调参或修改旧库；真实样本与全市场覆盖另行验收。

## 10. 专属 Harness

`tests/fixtures/macd_market_scanner_bars.json` 保存合成 OHLCV 及预期；指标桩覆盖边界，TA-Lib 固定输入回归验证实际算法，不能用桩替代。行情读取、证券资料和导出目录使用离线替身或临时目录；不读取 `.env`。

## 11. 交付物清单

- [ ] `src/quant_sys/macd_market_scanner.py`：旧算法与扫描服务。
- [ ] `src/pattern_detection/10-MACD全市场扫描选股.py`：兼容入口。
- [ ] `tests/test_macd_market_scanner.py`、`tests/fixtures/macd_market_scanner_bars.json`：规则与旧实现回归。
- [ ] `docs/reports/B03-macd-market-scanner-acceptance.md`：离线/真实验证证据与限制。
- [ ] `docs/STATUS.md`、`docs/session-handoff.md`：进度及交接。

如引入 TA-Lib 或调整 B01 的读取、分类及受保护存储契约，应在实施任务先列明 `pyproject.toml`、`uv.lock` 和实际受影响文件并审查兼容；本卡不声明其已修改。

# 第 M1-03 节：单交易日股票受控发布（模块原料卡）

> **切片标识：** M1-03 | **所属阶段：** M1 数据契约与小样本接入  
> **上游依据：** `docs/DemandAnalysis.md`（可信数据准备）| `docs/TechnicalSolution.md`（INV-01 至 INV-04）  
> **下游消费：** M3 扫描器与 MACD 标的池读取已发布 qfq 窗口  
> **待决事项：** 真实运行时由操作者显式提供交易日、有限证券集合与期望当前 release；不默认推导全市场范围。

## 1. 这一节做什么

交付一个显式命令入口：对有限股票集合的一个交易日读取 `daily`、`daily_basic`、`adj_factor`，规范化、合并换手率、投影 raw/qfq/hfq，经既有质量门禁后才发布到注入的独立 Store。

## 2. 为什么这么设计

日期和证券集合均由操作者提供，避免把当前 `stock_basic` 快照伪装成历史全市场分母；复用既有发布/回退契约而不新建旁路写表。

## 3. 它和 Loop 的关系

前置：有界 transport、适配器、投影和 Store 均可用。遇到任一接口空缺、换手率质量问题、因子缺失、目标日不一致或 current CAS 冲突立即停止，绝不切换发布指针。

## 4. 依赖与被依赖

依赖 `TushareTransport`、股票/因子/daily_basic 适配器、`publish_projected` 和 Store 契约；下游仅消费返回的 release，不可直接访问 transport。

## 5. 功能与交互

主路径：验证输入 → 请求三个接口 → 严格规范化 → 合并换手率 → 因子投影/quality → 发布。任何缺失、重复、非有限值或版本冲突返回安全错误且保持旧发布。

## 6. 接口与契约

```text
publish_stock_day(transport, store, trade_date: date, codes: tuple[str, ...],
                  request_key: str, expected_current: str | None) -> Release
```

`codes` 非空、去重、带交易所后缀；所有子请求使用同一 `trade_date`；`request_key` 由调用者固定。

## 7. 字段与规则

raw 金额只对股票按千元转元；换手率仅同日同代码附加，null 保持 null；同一输入必须产出 raw/qfq/hfq 三轨，缺任一因子阻止发布。

## 8. 验收标准和必须测试

```sh
.venv/bin/pytest tests/test_stock_publish.py -q
.venv/bin/pytest -q
.venv/bin/ruff check src tests
```

断言：Mock 三接口完整时生成一个 release 且三轨可读；daily_basic 缺失、因子缺失和目标日错位均不发布；默认测试无网络/数据库。

## 9. 边界与停止条件

不做全市场推导、全量历史下载、调度、页面 API、扫描策略或真实命令自动执行；真实运行必须由操作者显式调用且使用独立库。

## 10. 专属 Harness

`tests/test_stock_publish.py` 使用 MockTransport、临时 SQLite Store 和固定两证券样本；真实 MySQL/端点只作为后续显式 integration 命令，不纳入默认套件。

## 11. 交付物清单

- `src/quant_sys/stock_publish.py`
- `tests/test_stock_publish.py`
- `docs/reports/M1-03-stock-publish-acceptance-plan.md`
- `docs/STATUS.md`

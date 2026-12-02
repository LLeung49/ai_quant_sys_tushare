# C02-M02 数据与状态设计

**状态：** 待实施；以[原料卡§6–7](../../docs/raw-materials/c02-m02-verify-market-increments.md)为唯一业务契约。无DDL变更。本文件不再沿用上一稿已撤回的三类公共证据对象或旧目标自动写入设计。

## 物理存储及取数

| 投影 | 既有表 | 股票来源 | ETF来源/处理 |
|---|---|---|---|
| raw | `trade_stock_daily_raw` | `stk_factor_pro`原始字段 | `fund_daily` |
| qfq | `trade_stock_daily_qfq` | `stk_factor_pro`前复权成品 | `fund_daily` + `fund_adj`既有适配 |
| hfq（既有bfq表） | `trade_stock_daily_bfq` | `stk_factor_pro`后复权成品 | `fund_daily` + `fund_adj`既有适配 |

完整DDL和列字典逐字沿用原料卡§7.1及`sql/001_market_daily_tables.mysql.sql`；不增表列索引。股票量价、金额单位及一次转换规则也沿用原料卡。接口字段/覆盖的实际可用性仍未由本文证明。

复用现有`MarketBatch`、`MarketUpdateRequest`及普通writer公共签名。不给公共入口新增证据类型、命令或配置。实现内私有状态只服务一次运行，报告仅输出白名单字段与脱敏计数。

## 决策状态

每证券的增量判定沿用原料卡字面量：

| `refresh_decision` | 含义 | 是否允许本次qfq增量 |
|---|---|---|
| `not_required` | `increment_window`的证据充分且无已知反证；事件可以仍未知 | 是，仍需锁内复核并成功提交 |
| `required` | 有已证事件影响、因子/重叠/基准冲突或正向历史修订证据 | 否；先安排必要qfq修复 |
| `unknown` | 必要证据缺失、不完整或互相不能解释 | 否；报告缺项，不视为无事件 |

决策范围明确为`increment_window`，不代表全历史未修订。股票或ETF的事件接口未请求、请求失败与成功空结果分别记录；只有真实成功且满足既有schema的空响应才可表示该查询区间无可见事件。不得把查询失败折叠成空。

## 阶段事实及兼容报告

- `increment_execution`: `written | verified_existing | blocked | no_valid_bar | failed`
- `refresh_execution`: `not_needed | deferred | succeeded | failed`
- `reconciliation_execution`: `not_due | deferred | succeeded | failed`
- `c03_input` / `c04_input`: `ready | not_ready | not_evaluated`

沿用旧证券状态、原因、审计及整体状态字面量。新字段表达阶段事实，不让后段对账失败抹除此前commit。例行延期列维护积压；必要日更证据不足、已知冲突或required修复未完列必要unfinished。各主状态计数和为名单数N；阶段计数按各自证券分母守恒；证券日覆盖按`(code,date,projection)`统计。`verified_existing`只表示其明示的目标库存范围已核验，不表示整个历史一致。

完整报告字段和4证券示例引用原料卡§6.4–6.6，避免维护两份重复JSON契约。历史报告缺少新证据时标为`legacy_evidence_incomplete`，不把旧missing字段提升为当前来源证明。

## 写入范围与事务

1. 普通新增日期继续使用既有单证券三轨事务。锁内复核日期、来源、锚、获取时刻和参与判定的重叠内容；变化则零写入；任一轨失败全回滚，重复运行幂等。
2. qfq历史修复仅在有证据及允许范围内重算完整qfq范围。raw/hfq只写新日期，锁内保证所有旧raw/hfq键及业务/审计字段保持原样。qfq历史与三轨新日同一事务；任一校验或写入失败全部回滚。
3. raw/hfq旧历史如有独立来源修订证据，qfq专用路径不得修改；仅报告受影响轨与建议范围，沿既有显式完整刷新保护处理。
4. 较旧目标日先核验现存目标行。缺轨/缺行精确报告并指向已有显式修复路径；本切片不新增旧日期自动INSERT，不扩大操作者目标日。

不通过普通UPSERT守卫放宽、对象字段检查或文档DDL推断物理兼容。实现与MySQL实测分开报告。

## 请求和诊断事实

诊断至少保留脱敏接口名、阶段、日期范围、返回/选中行数、投影覆盖、logical/attempt/retry、缓存命中、回退、分页、耗时及错误类别。敏感配置、headers、完整响应和原异常字符串不落报告。源端响应多次读取不是原子快照，`source_snapshot_atomic=false`。

200次/分钟是用户给定共享预算的保守设计目标，重试计次；本机协调不证明外部进程或其他机器共享了同一锁。只有运行统计可以说明实际频率与覆盖，本文不作性能结论。

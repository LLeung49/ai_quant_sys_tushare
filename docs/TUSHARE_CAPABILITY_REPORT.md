# TuShare 第三方端点小样本能力报告

日期：2026-10-30。此报告记录项目本机 `.env` 中**新凭据**对配置端点的只读小样本结果。端点是用户配置的第三方服务，不因返回兼容 TuShare 协议就被视为 TuShare 官方服务；本报告不包含 token、URL、原始响应或证券价格。

## 范围与方法

- 仅使用单证券或单交易日请求，未执行历史回补、全市场下载、数据库写入或策略计算。
- transport 强制 HTTPS、禁重定向、响应上限、请求预算、超时和脱敏错误；每项成功均为一次请求、一次响应。
- 用 `2025-10-30` 的股票和 ETF 样本；另查 2026-10 日历。该日期选择只为已知可返回历史样本，不代表任何数据截止日承诺。
- 输出只记录字段、行数、行形状和本地规范化结果；没有将原始供应商响应持久化。

## 实测矩阵

| 接口 | 小样本结果 | 字段/行数证据 | 当前结论 |
| --- | --- | --- | --- |
| `trade_cal` | 成功 | `exchange,cal_date,is_open,pretrade_date`；2026-10 有 17 行；`is_open` 在响应中为整数 | 日历规范化接受整数/字符串 0/1，已通过 |
| `daily` | 成功 | 八个 raw OHLCVA 字段；2025-10-30 返回 5,431 行；同年后日期的空集未误报成功 | 股票 raw 日线可用；空集仍只能表示无返回，不能推断停牌 |
| `daily_basic` | 成功 | `ts_code,trade_date,turnover_rate`；单股票 1 行 | 换手率字段可取得；新增离线规范化，缺失保持 `None` |
| `adj_factor` | 成功 | `ts_code,trade_date,adj_factor`；单股票 1 行 | 股票因子可取得并通过现有 factor parser |
| `fund_daily` | 成功 | 八个 raw OHLCVA 字段；单 ETF 1 行 | ETF raw 日线可取得并通过 fund parser |
| `fund_adj` | 成功 | `ts_code,trade_date,adj_factor`；单 ETF 1 行 | ETF 因子可取得并通过 factor parser |
| `stock_basic` | 成功 | `ts_code,name,list_date,delist_date`；正常上市范围 5,576 行；单股票也通过 parser | 当前主数据快照可取得，历史变更尚未证明 |
| `fund_basic` | 成功 | 同上四字段；场内范围 3,010 行；单 ETF 通过 parser | 场内基金主数据快照可取得，ETF/LOF 分类字段尚未接入 |
| `index_classify` | 成功 | `index_code,industry_name,level,industry_code,is_pub,parent_code`；`SW2021` 511 行 | 申万分类快照可取得；版本与历史变更待持久化设计 |
| `index_member_all` | 成功 | `l1_code,l2_code,l3_code,ts_code,in_date,out_date`；单股票 1 行 | 层级成员区间字段可取得并通过 L1 parser；跨期覆盖待验证 |
| `sw_daily` | 成功 | `ts_code,trade_date,open,high,low,close,vol,amount,pct_change`；单行业/日 1 行 | 申万日线字段可取得；单位和历史连续性尚未验收 |

对股票与 ETF 各一个样本，按“`amount × 1000 / (vol × 100)`”计算的隐含均价均落在当日 OHLC 包络内。这与 `vol=手`、`amount=千元` 的候选映射相容，但只是样本合理性检验，不能替代接口文档或跨证券单位审计。`sw_daily` 的量额单位未以该规则推断。

## 官方资料与边界

- [股票日线官方文档](https://tushare.pro/document/2?doc_id=27) 明确 `daily` 的 `vol` 为手、`amount` 为千元，并说明停牌期间不提供数据；项目股票适配器的手/元转换与之相符。
- [股票复权因子官方文档](https://tushare.pro/document/2?doc_id=28) 列出 `ts_code/trade_date/adj_factor`，并说明接口积分要求；本地样本能访问并不推广为所有历史、频率或额度均已授权。
- [TuShare 基金能力清单](https://tushare.pro/document/1?doc_id=108) 将 `fund_daily` 与 `fund_adj` 列为不同权限项目；第三方端点样本成功不能替代官方权限、许可或服务等级核验。

## 已落盘的最小实现

`quant_sys.adapters.daily_basic.normalize_daily_basic` 接受严格三字段响应，拒绝重复、日期错位、非有限值和负换手率，保留供应商 `null` 为 `None`，并单独报告预期证券缺失。`merge_turnover_rates` 只在 raw 日线与换手率结果的预期证券集合一致时附加同日值；换手率缺失或质量问题会使合并结果不完整，但不会改写 OHLCVA。它尚未接入发布 pipeline：当前发布仍要求调用方明确供应商批次、预期集合和因子覆盖。

## 仍未验收 / 下一步

1. 对股票/基金因子做多日连续性、缺因子、公司行为或分红变化的投影回归；不下载全历史。
2. 用多个 ETF、多个申万层级和跨期成员样本核验基金/申万量额单位、成员有效期和可得时间。
3. 接入并测试 `daily_basic` 与 raw bar 的同日对齐，再决定是否作为正式发布门槛；当前不能把缺换手率当 0。
4. 测试日期参数上限、每分钟频率、满页、业务限流码和权限不足的稳定分类；当前仅观察到成功响应。
5. 根据许可和保留期决定原始响应归档；此前不落原始生产响应。

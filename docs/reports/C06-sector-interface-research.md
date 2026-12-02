# C06 行业行情接口与兼容性研究

日期：2026-11-25。本文记录 C06 实施前事实核验；接口成功与数据覆盖分别判断。

## 固定旧版与消费契约

固定仓库 `ai_quant_sys@bb0f96d493f6634a08a21750d96bcdd606231926` 只读取得下列文件，并用 `git hash-object` 核对 Git blob：

| 文件 | blob | 关键行为 |
| --- | --- | --- |
| `sector_rotation/sector_index_builder.py` | `af99be89ead49930cacf3b42e9d5ce45326f958f` | `aggregate_sector_one_day` 从 qfq 个股行直接求和 `volume/amount`；`save_sector_rows` 写旧 21 列；默认基点 1000 |
| `sector_rotation/2-run_data_daily.py` | `ba0202ab47c7f6e385db776d7d851754c9ed998f` | 默认二级、最近 60 日；仅显式 `--refresh-meta` 刷新分类 |
| `sector_rotation2/data_loader.py` | `6dabd693a526c7d7f1a2015240dd3f0c7820761b` | 中期面板实际读取 `close_idx`、`total_amount` 及成员统计；最少 60 行 |
| `sector_rotation2/api/repository.py` | `d777520f00859916cae5430a7ac901261f6cb5e2` | 行业 K 线读取最近 350 根，`total_volume/total_amount` 原样暴露为 `volume/amount` |

旧 builder 的最小直接依赖为 NumPy、Pandas、项目 `db_config` 与 `industry_meta`。旧算法使用当时的当前成员映射，不具备历史 PIT 保证，仅作隔离 AKShare 基线。未连接旧库。

## 物理表与量额单位

正式配置连接名先断言为 `ai_quant_sys_tushare`。2026-11-25 只读 `SHOW TABLES LIKE 'trade_sector_daily'` 返回不存在，因此当前没有需迁移的同名表或存量；建表前仍须在执行事务中再次检查。

C01 `trade_stock_daily_qfq.volume` 为手、`amount` 为元；`TushareMarketProvider` 对股票 `vol` 原样保存并记录 `volume_unit=lot`，对 `amount` 乘 1000 后记录 `amount_unit=yuan`。固定旧 builder 将这些 qfq 值直接相加写入 `total_volume/total_amount`，下游不再换算。因此 C06 兼容表目标口径为：

- `total_volume`：手；若真实 `sw_daily.vol` 与官方文档一致为万股，则乘 100。
- `total_amount`：元；若真实 `sw_daily.amount` 与官方文档一致为万元，则乘 10000。

以上源侧倍率仍须由有限真实响应与同源/合理性证据验证；未证不得写表。

## C05 成员覆盖边界

`list_sw_members_as_of` 按项目确认的半开规则读取最近观察批次，并拒绝未知行业、无观察批次及未来日期。API 只返回代码元组，不携带完整性或当时可得性证明。

正式库只读物理范围：SW2021 一级目录 31、二级目录 134；成员历史涉及 131 个二级行业、共 7,927 行。`801992.SI` 有 51 行部分记录；`801217.SI`、`801768.SI`、`801786.SI` 只有目录而无成员记录，空响应不证明零成员。目录 `source_observed_at` 为本次同步观察时间，不能冒充更早历史时点已知事实。C06 对这些范围以及无法证明全体 L2 子行业的 L1 汇总必须标 partial。

## 传输与并发边界

当前 `TushareTransport` 以本 checkout 的 `data/.tushare_request_rate.lock` 串行请求，最短间隔 0.4 秒，约 150 次/分钟；每次重试重新占请求槽。HTTP 429/5xx 与传输异常最多三次，业务码 429 等待 60 秒后重试。跨 checkout、机器或绕过此传输层的进程不受该锁约束。

实施前进程快照发现同 checkout 仍有目标日 2026-11-24 的 `market_update --execute` 进程运行。`sw_daily` 尚未加入类型及运行白名单，真实接口探测应在 T012 放行后并避开并发请求；本节未发送 TuShare 请求。

## 2026-11-25 续接实证

上次工具 cell 31 在续接环境不存在，未恢复结果，不将其计为成功。本次重新核查 PID 15922 仍运行 2026-11-24 日更；没有启动、终止或重启该任务。有限 sw_daily 请求继续使用同 checkout 共享限流。

本次沙箱内请求 provider_failed；经权限批准在沙箱外使用同一 transport 请求 801016.SI、20261119 一天，成功返回一行：字段 ts_code/trade_date/name/open/high/low/close/pct_change/vol/amount；代码日期正确，名称种植业，OHLC 2089.82/2104.24/2038.98/2050.39，pct_change -2.33，vol 37895，amount 212051。接口可用与结构得到有限实证；单位尚未独立对照，因此仍禁止正式发布。不能从一次成功推出历史或分页完整。

AKShare index_second_info_sw 当前返回 131 行目录，index_component_sw('801016') 返回 19 行，字段序号/证券代码/证券名称/最新权重/计入日期。当前观察不能充当历史 PIT。

独立临时基线库只读检查：qfq 只有 600519.SH、510300.SH，各 1211 行，范围 2021-09-22 至 2026-09-18。因此以 801125.SI 白酒Ⅱ、2026-09-18 一天运行旧 aggregate_sector_one_day，当前 AKShare 成员 19，只匹配 600519.SH 一只目标日及前日行情。旧基点 1000 得 close_idx=992.2177，1 跌，成交量 24891 手，金额 3135849108 元；覆盖 PARTIAL，18 个成员目标价缺失，历史成员可得性未证。只读计算成功，尚未持久化，不算 T011 完成。复用的是 C01 临时库原有 AKShare 数据，本次没有新增行情下载。

新增 sql/003_sector_daily.mysql.sql 与卡片 DDL 一致。独立空 ai_quant_sys_tushare_test 实跑 1 passed，验证 26 列表中旧 21 列投影、350 条限制查询、未知统计 NULL、重复写入及 rollback。该测试尚未调用正式持久化服务，也未覆盖故障注入及逐字固定旧 loader SQL；T009 仍开放。固定旧 builder fixture 真实运行得到 1025、1 涨 1 跌、300 万元，原文件未修改。

独立申万官网有限对照：AKShare index_analysis_daily_sw(symbol='二级行业',start_date='20261119',end_date='20261119') 共 131 行，种植业收盘 2050.39、涨跌幅 -2.33 与中转一致；展示成交量 3.79（该响应未携带单位）、均价 6.55、成交额占比 0.16。3.79 与中转 37895 可与不同展示量纲及舍入兼容，但不能单独证明成交额单位；不使用均价推算替代单位契约。T014 单位仍未验收。最终本轮默认离线 414 passed、43 deselected；本轮五个新增/修改 Python 文件 Ruff 与格式通过，固定 builder blob 仍为 af99be89ead49930cacf3b42e9d5ce45326f958f。

## 2026-11-25 单位闭环与有限正式联调

正式库按 C05 目标日成员规则读取 801016.SI 在 2026-11-19 的 23 个成员，其中 22 只存在 qfq 行情，合计成交量 3,932,767.26 手、成交额 2,258,053,380 元。同期 sw_daily 返回 vol=37,895 万股、amount=212,051 万元；按官方单位转换后为 3,789,500 手、2,120,510,000 元。考虑一只成员缺价以及指数与成员口径差异，两项均为同一数量级；结合官方字段单位、相同收盘和涨跌幅，有限样本的 vol×100、amount×10000 映射通过发布门禁。该证据不外推为全行业或全部历史完整性。

正式库写入前 trade_sector_daily 不存在；服务在同一事务内创建目标 DDL、核对 26 列和索引、写入并回读。801016.SI/2026-11-19 回读 close=2050.39、volume=3789500 手、amount=2120510000 元、stock_count=23、kline_stock_count=22、coverage=partial、data_source=tushare_sw_daily_v1；正式表总计一行。partial 原因为成员批次观察时间晚于目标日以及一只缺目标日行情。未写其他行业或历史。

AKShare 临时对照库随后实际写入并回读 801125.SI/2026-09-18 一行：当前成员 19、有效个股 1、close_idx=992.2177、total_volume=24891 手、total_amount=3135849108 元、coverage=partial、data_source=akshare_legacy_equal_weight_v1。该行与正式 TuShare 表物理分库，未拼接；partial 明确表示当前成员回算历史且行情只覆盖一只。

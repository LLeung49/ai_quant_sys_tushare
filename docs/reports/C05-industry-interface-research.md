# C05 申万分类与成员接口核验

状态：有限接口核验完成；历史全集和 `out_date` 边界语义仍未证。

## T001 固定旧版与最小依赖

固定 commit `bb0f96d493f6634a08a21750d96bcdd606231926`，仅只读；以下文件已通过 GitHub 连接物理读取，未连接旧库：

| 路径 | blob SHA | 与 C05 关系 |
| --- | --- | --- |
| `src/morning_conference/sector_rotation/industry_meta.py` | `441e794bd33308aae90c5e5c7e742ba3aec0e9db` | `sw_index_second_info()` 拉二级目录，逐二级 `index_component_sw()`；写 `trade_stock_status` 四列，四个当前读取函数 |
| `tests/test_industry_meta_akshare.py` | `1dbec775f93b01048ee5b05185b0d2d5ca6ea1d7` | 固定四股 fixture、缺列失败和无 xtquant 导入 |
| `src/morning_conference/sector_rotation/sector_index_builder.py` | `af99be89ead49930cacf3b42e9d5ce45326f958f` | `get_sector_member_codes` 按当前名称读取成员，旧行业构造会用当前成员重算历史 |
| `src/morning_conference/sector_rotation/2-run_data_daily.py` | `ba0202ab47c7f6e385db776d7d851754c9ed998f` | 仅 `--refresh-meta` 时同步；`--level` 为 1/2，默认 2；无目标日期传参 |

原运行入口：`industry_meta.py` 无 `--show` 时同步 AKShare 分类，`--show --level 1|2` 只读展示；`2-run_data_daily.py --refresh-meta --level 2` 才触发元数据刷新。固定旧代码依赖 AKShare、Pandas DataFrame、`data_ingestion.db_config.execute_query/execute_many`；不因 `sector_index_builder.py` 被消费就复制其 NumPy/合成指数逻辑。旧 `industry_meta.py` 的六位码交易所推断、同股冲突拒绝及四类 SQL 是本卡基线契约。旧仓库未证物理 DDL，只能证实 SQL 消费列。

## T002 正式库物理结构

2026-11-24 只读查询独立正式库 `SHOW TABLES LIKE 'trade_stock_status'`：`trade_stock_status_exists=False`，数据库名通过白名单断言，未读取行内容。第一次命令缺 `PYTHONPATH=src` 报模块导入失败；补足路径后沙箱内报脱敏 `database_connection_failed`，按环境权限要求获批在沙箱外重试，退出码 0。因正式表不存在，无现存行/字段/主键需要迁移；C05 可在独立测试库验证最小兼容定义，正式创建仍须在 T007/T008 之后按计划进行。当前行情三轨表未动。

## T003 服务契约与限流

已静态核实当前 `TushareTransport.request()` 的 0.4 秒全请求共享锁位于当前 checkout 的 `data/.tushare_request_rate.lock`，同 checkout 进程约 150 次/分钟；每次重试重新占位，HTTP 429/5xx 指数退避，业务码 429 最多三次且重试前等待 60 秒。锁不证明跨 checkout 或机器共享。原白名单未含 `index_classify/index_member_all`，用户已明确确认 C05 仅增这两个接口及对应回归。

有限只读中转探测（每请求独立占共享锁，未写库；沙箱连接失败后按环境权限获批在沙箱外重试）：`index_classify(level=L1,src=SW2021,index_code=801010.SI)` 返回 HTTP 200/业务码 0、1 行；对应 L2 `801016.SI` 同状态 1 行，两个响应字段均为 `index_code,industry_name,parent_code,level,industry_code,is_pub,src`。`index_member_all(l2_code=801016.SI,is_new=Y)` 返回 23 行，`is_new=N` 返回 14 行，字段均为 `l1_code,l1_name,l2_code,l2_name,l3_code,l3_name,ts_code,name,in_date,out_date,is_new`。这证明本中转对这四个有限请求可用，不证明其它行业、分页/满页、历史全集或 `out_date` 边界语义。探测未输出凭据或完整行内容。

## AKShare 有限基线

本地已装 `akshare==1.20.45`。`index_component_sw(symbol)` 存在，但固定旧代码所调用的 `sw_index_second_info()` **不存在**；本地候选 `index_second_info_sw()` 无参数，其函数源码给出与旧代码要求相同的 `行业代码/行业名称/上级行业` 列。用户已确认只在 C05 的 `sw_industry_source.py` 增加同名兼容包装，旧算法与 SQL 不变，不修改依赖版本。

有限 AKShare 真实只读请求：沙箱内因 DNS 不通失败，按环境权限要求获批沙箱外重试；`index_second_info_sw()` 返回 131 行、含旧版要求的三列，`801016.SI` 对应“种植业/农林牧渔”；`index_component_sw(symbol='801016')` 返回 19 行、含旧版要求的“证券代码/证券名称”。目录+单行业成员源调用成功，**尚未复制旧版运行并落临时基线库，不是 AKShare 基线验收**。该 AKShare 接口提供当前观察值，不得写成 2026-11-19 历史成员。库内部发出未验证 HTTPS 证书警告，本项目未改库代码或降低自身传输校验。

## TuShare 有限核验及 A/B 对照

上述有限 TuShare 接口探测已完成。真实 L2 `801016.SI` 的 `parent_code=110000` 是申万行业编码，L1 `801010.SI` 的 `industry_code=110000`；成员行 `l1_code=801010.SI` 才是指数代码。源适配先以 L1 目录的 `industry_code` 解父级，再存指数代码父键；原来把 `parent_code` 直接当指数代码的校验在真实响应中失败，修正后四请求通过。该范围 Y=23、N=14，共 37 条，最早 `in_date=1996-10-25`；两次重跑历史行数仍 37。官方候选文档：[申万分类](https://tushare.pro/document/2?doc_id=181)、[申万分级成员](https://tushare.pro/document/2?doc_id=335)。这不证明 `is_new=N` 覆盖历史全集或 `out_date` 边界语义。

AKShare 有限真实基线在隔离库 `ai_quant_sys_tushare_akshare_baseline` 仅新建 `trade_stock_status` 并同步 `801016.SI`，旧 SQL 回读当前 19 只。TuShare 同一 L2 在独立正式库新建 C05 三表并同步，旧 SQL 回读当前 23 只、目录父键为 `801010.SI`；当前成员数量相差 4，只归因于不同来源当前观察值，未经逐股/同一抓取时刻核对，不推断哪一方错误。历史响应保存为可审计的部分事实，`IndustrySyncResult.coverage_status=partial`，`members_as_of=()`，公开时点查询报 `history_coverage_unverified`（争议调出日先报 `history_boundary_unverified`）。不将当日 23 只写成 2026-11-19 的历史成员。

## 历史覆盖续查

官方 [index_member_all 文档](https://tushare.pro/document/2?doc_id=335) 列出纳入、剔除日期，未给出剔除日当天的包含规则或中转历史完整性保证。[TuShare 开放问题 1924](https://github.com/waditu/tushare/issues/1924) 报告 `000506.SZ` 2018-06-15 至 2022-07-29 两记录之间存在空档并请求维护方解释。对本用户中转做该证券 Y/N 两次只读请求，复现 N 的 2015-07-01 至 2018-06-15 和 Y 的 2022-07-29 至今记录，以及另一条更早记录；响应本身不能判断中间空档的真实业务原因。该事实不能证明其他证券必有同样缺口，却足以否定“只要返回未满页就能证明历史完整”的假设。沙箱内请求失败，获权限后重试成功；未写库。须取得中转服务方的覆盖、版本及边界承诺或具备授权的独立历史时点数据对照，才能建立可证明的覆盖区间。

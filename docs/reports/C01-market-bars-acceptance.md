# C01股票/ETF有限行情采集：六证据验收报告

2026-11-17；结论 **PASS（仅C01已批准有限范围）**。分支`reinit/legacy-akshare-baseline`，基础HEAD`dac8970`，本地未提交，无远端/push。对应[原料卡](../raw-materials/c01-collect-market-bars.md)、[任务清单](../../specs/001-collect-market-bars/tasks.md)。用户确认任务后先A真实AKShare基线，再B TuShare实施及实测，29项任务完成。

范围：显式股票/场内ETF、≤10只/≤365自然日、旧三表raw/qfq/bfq。真实样本600519.SH、510300.SH各2026-09-17/18两日；不代表全市场日更、扫描器或点时回测已验收。自动名单/日历/增量/补采属于C02，未实施。

## 1. 外层适用门禁

| 实际命令 | 最终结果 |
| --- | --- |
| `UV_CACHE_DIR=/private/tmp/c01-uv-cache uv sync --frozen --offline` | 退出0，Checked37packages |
| `.venv/bin/pytest -q` | 退出0，163 passed, 14 deselected |
| `.venv/bin/ruff check src tests` | 退出0，All checks passed |
| `.venv/bin/ruff format --check src tests` | 退出0，22 files already formatted |
| `git diff --check` | 退出0 |

Python3.11.5–3.11.x、AKShare固定1.20.45（用户确认；六个原接口实际签名匹配），其余依赖按uv.lock。类型检查NOT_CONFIGURED，不伪报绿色。旧`quant-sys`/API及前端构建不是本卡交付物，不用已归档命令证明本能力完成。默认测试禁外部IO，无需token/DB；deselected的14项不是默认PASS，已按下一节分组显式实测。

## 2. Inner Harness与显式真实验收

| 测试组/实际命令 | 结果 | 核验内容 |
| --- | --- | --- |
| 原四份provider/CLI/行校验/存储测试 | 62 passed（包含在163项内） | 原事务、负qfq/现金仿射、停牌/并发内部行为等保留，未改原断言 |
| 新DB安全、CLI、TuShare离线组 | 101 passed（包含在163项内） | 数据库完整名白名单/角色、防误清理、显式范围、pending/partial、接口/精度/字段/分页/超时/泄密反例 |
| `.venv/bin/python /private/tmp/c01_mysql_check.py` | 退出0，8 passed | 真实三表全部字段/NULL/PK/日期索引、旧SELECT、Decimal、幂等、股票NULL基准、窗口/换锚/历史覆盖、服务器真故障及混合失败/恢复 |
| `C01_RUN_AKSHARE=1 .venv/bin/pytest -q tests/integration/test_c01_sources.py -k primary --tb=short` | 退出0，2 passed, 4 deselected | 两只证券两日三轨主接口，只读、无回退/DB |
| `.venv/bin/python /private/tmp/c01_live_run.py akshare` | 退出0，2 passed, 4 deselected | A临时对照库分别真实落库、旧SQL回读 |
| `.venv/bin/python /private/tmp/c01_live_run.py tushare` | 退出0，2 passed, 4 deselected | B正式库分别真实落库、旧SQL/NULL源基准/来源标签回读 |

临时执行器只从忽略本地配置取现有凭据，在进程内将DATABASE_URL路径切到已批准目标库并开启相应开关，绝不输出连接串。可复用操作见[quickstart](../../specs/001-collect-market-bars/quickstart.md)与[README](../../README.md)；这些/tmp脚本是本轮本地执行证据，不是产品新增CLI。最终真实回归由`/private/tmp/c01_final_live_checks.py`顺序执行MySQL→A→B→只读对照，所有退出0；日志在`/private/tmp/c01_final_{mysql,akshare,tushare,compare}.log`，没有凭据/真实响应正文。

关键独立期望：股票成品close三轨10/5/20直接映射；ETF raw4、factor1.2/目标1.5得到4/3.2/4.8，后复权不以窗口首日归一；量123.45手/额6.789千元精确回读为123.450000手/6789.0000元。HALF_UP六位价格、量额非零超精度/溢出、零量化、缺因子/重复/非正、满页10000/5000/2000、重复页/单日饱和均有反例，不填0或因子1。

故障测试由真实MySQL `SIGNAL SQLSTATE '45000'`返回1644，在第二/第三表写入处触发，失败证券三轨旧内容保持；另一证券可提交，整轮为partial/非零。修复故障后同证券可重跑恢复。未知/旧库、正式库误作清理库均连接前拒绝。

独立审查发现一项Important：TuShare Decimal大值第六位转float导致OHLC漏检。新增provider与writer连接前拒绝两项反例先2失败，再改为TuShare全程Decimal比较，A原浮点行为保留；全量163项通过，独立复核确认关闭，无剩余Critical/Important。其他修复包括测试SQL头注释分号解析、fixture列表隔离，未改DDL/黄金期望、未加skip放过失败。

## 3. 全部交付物与真实物理存储

用户已执行并复核`quant_app@localhost`对三个目标库的CRUD/CREATE授权，固定测试库另有DROP，无GRANT OPTION。现已完成真实核验；之前1044不再是阻断。未选择旧项目库或既有dev库查询/写入业务数据，原qs和已有行情不作依赖或删除对象。

| 实际数据库 | raw/qfq/bfq | 引擎/字符集 | 实际列数 | 有限样本行数 |
| --- | --- | --- | --- | --- |
| ai_quant_sys_tushare_akshare_baseline | 均BASE TABLE | InnoDB / utf8mb4_0900_ai_ci | 18/16/16 | 各4，合计12 |
| ai_quant_sys_tushare | 均BASE TABLE | InnoDB / utf8mb4_0900_ai_ci | 18/16/16 | 各4，合计12 |

真实全部列类型/NULL及PK(stock_code,trade_date)、idx_raw/qfq/bfq_trade_date已由information_schema断言逐一核对。完整DDL/逐列含义见[SQL](../../sql/001_market_daily_tables.mysql.sql)、[数据字典](../DATA_DICTIONARY.md)，与确认卡三段DDL一致；旧库raw部署未调查，不冒称旧库实况。

旧七列查询实际成功：

```sql
SELECT stock_code,trade_date,open_price,high_price,low_price,close_price,volume
FROM trade_stock_daily_qfq
WHERE stock_code=%s AND trade_date>=%s AND trade_date<=%s
ORDER BY trade_date ASC;
```

A真实raw来源为akshare/akshare_daily，沿原实际传参基准2026-09-18；B股票为tushare/ts_stk_factor_pro_v1、adjustment_asof=NULL，ETF为tushare/ts_fund_ratio_v1、基准2026-09-18。实际引擎/字段/索引与来源元数据证据取自只读`/private/tmp/c01_physical_evidence.py`，脱敏结果在同名json，无价格/凭据。

A/B真实对照：证券/日期集合完全相同；raw与qfq价格本次四行均相同，bfq四行有来源口径差异，未重锚或强行归一。四行成交量均不同（B−A为ETF+0.02/+0.23手、股票−0.20/−0.13手，A保留原整数量行为）；股票金额B−A为−3/+2元，ETF金额相同。B四个样本的金额/(量×100)均在原始日内高低价之间，未发现单位倍数错误。不同源的精度/价格基准不可混作同一历史序列。

重复真实A/B输入后，每表业务主键仍4个；排除批次/抓取时刻等运行元数据的规范业务SHA256与初次对照一致：A raw/qfq `9fde2234364a555ada6d068ed89a20827debb030a377ac125fd78e123d9fb3a3`、bfq `5afda1003b74e128f34d64175530d8ef808d21e4820baea10bcaed30f81fba25`；B raw/qfq `cd94d85ec69b305bb42cd2662a53cba55f0d67fed71610e31df03f99ea05d334`、bfq `41430cd72be430d68e76720998df6643201483fd3569415a9a00112d36e4f65f`。不以驱动written_rows证明逻辑新增数。

## 4. 旧回归与来源保真

固定旧commit `bb0f96d493f6634a08a21750d96bcdd606231926`逐文件blob/SHA256及A/B差异详见[导入清单](C01-source-import-manifest.md)。原四份测试AST/断言保留，实际62项通过；旧AKShare算法保留，B只改必要provider/存储/安全边界。原内部missing-only/停牌测试不等于C02入口开放。没有继承旧339等已归档测试计数。

## 5. 不变量、上游约束和12项AC

| 约束 / AC | 达成证据 |
| --- | --- |
| FLOW-01 / AC-01 | 固定源/hash→A真实通过→B开始，T014/T015先于T016执行；未以Fake替代真实基线 |
| MIG-01 / AC-02 | 三张旧名BASE TABLE/全部旧列、真实旧SELECT与Decimal回读；volume唯一必要类型扩展；无qs平台 |
| MIG-02 / AC-11 | 仅必要闭包/三目标表，A临时与B正式隔离；自动测试清理只允许固定测试库，已有库/数据保留 |
| ASSET-01、META-01 / AC-03 | 股票/ETF正向和失败、显式类别、OF拒绝不改后缀，无上市日/中文名硬前提 |
| DATA-01 / AC-04 | 独立量额/价格fixture、真实Decimal、溢出/零量化/非法OHLC反例；大值六位边界保持Decimal |
| DATE-01 / AC-06 | 股票NULL源基准/非点时审计、完整静态窗口；ETF双锚完整重投影/部分覆盖拒绝；历史不得覆盖更新目标 |
| SAFE-01 / AC-05、AC-10 | 真实第2/3轨SQL故障三表rollback、混合成功/失败与恢复、pending非零；合成及真实重跑业务值/主键不变 |
| SEC-01 / AC-07 | 默认禁IO、import/help零网络/DB、库角色白名单、含敏感串异常只安全码；凭据只本地忽略配置 |
| LIMIT-01 / AC-08 | 显式范围1–10/≤365自然日、未来/反向/超限拒绝、无默认名单/自动missing-only；dry-run取数但零写 |
| DATA-01、SEC-01 / AC-09 | 三API白名单，30秒/最多3次、无重定向/暗切源，满页日期拆分有界、重复/单日饱和失败 |
| DIRECT-01 / AC-03、AC-12 | 开发前调查与有限字段探测/三表完整设计在先；股票stk_factor_pro直接三轨，ETF仅已核实缺口内必要适配 |

没有新业务表、发布指针或不可变档案平台；业务幂等依代码/日期主键与规范内容，运行摘要不冒充版本系统。静态股票源基准未知不伪造end_date；完整窗口核对与写入在同一单证券事务。

## 6. 人工剩余项与交付边界

C01已批准范围内无待人工放行的必需验收项。真实接口、项目凭据和MySQL已通过有限实测，非持续权限/全市场历史覆盖保证。

明确边界：当前三表仅最新可用快照，股票历史行不证明历史当时可得；不直接用于点时回测。自动名单/日历/全市场日更/补缺、扫描器/CSV、申万、Web和策略不属C01，未实施。下一步先审查本地代码，再按numi-atomic-requirements编制C02；本轮不自动commit/push或启动后续切片。

高风险Review位置：tushare_market_provider的直接/因子分流和Decimal边界；price_projection_store的固定锁查询/窗口拒绝/三轨事务；原中文入口的来源基准传递和安全摘要。独立审查已完成并关闭唯一Important。

## 附：42项白名单物理清单

| 路径 | 物理状态 | 行数 | 字节 |
| --- | --- | --- | --- |
| `src/data_ingestion/__init__.py` | 存在（原空包） | 0 | 0 |
| `src/data_ingestion/8-原始行情与复权数据采集.py` | 存在且非空 | 440 | 16249 |
| `src/data_ingestion/market_provider.py` | 存在且非空 | 34 | 986 |
| `src/data_ingestion/akshare_market_provider.py` | 存在且非空 | 394 | 16384 |
| `src/data_ingestion/market_row_validation.py` | 存在且非空 | 278 | 9028 |
| `src/data_ingestion/price_projection_store.py` | 存在且非空 | 427 | 16582 |
| `src/data_ingestion/db_config.py` | 存在且非空 | 98 | 2642 |
| `src/data_ingestion/market_gap.py` | 存在且非空 | 110 | 4004 |
| `src/data_ingestion/akshare_market_fallback.py` | 存在且非空 | 219 | 6795 |
| `src/data_ingestion/price_projection_integrity.py` | 存在且非空 | 108 | 3725 |
| `src/data_ingestion/tushare_market_provider.py` | 存在且非空 | 248 | 10231 |
| `src/data_ingestion/tushare_transport.py` | 存在且非空 | 75 | 2944 |
| `sql/001_market_daily_tables.mysql.sql` | 存在且非空 | 71 | 2787 |
| `tests/data_ingestion/test_akshare_market_provider.py` | 存在且非空 | 314 | 9768 |
| `tests/data_ingestion/test_market_collection_cli.py` | 存在且非空 | 330 | 8462 |
| `tests/data_ingestion/test_market_row_validation.py` | 存在且非空 | 143 | 3926 |
| `tests/test_price_projection_store.py` | 存在且非空 | 397 | 10988 |
| `tests/conftest.py` | 存在且非空 | 50 | 1518 |
| `tests/data_ingestion/test_tushare_market_provider.py` | 存在且非空 | 377 | 12633 |
| `tests/data_ingestion/test_c01_collection.py` | 存在且非空 | 379 | 11362 |
| `tests/data_ingestion/test_db_config.py` | 存在且非空 | 126 | 4367 |
| `tests/integration/test_c01_mysql.py` | 存在且非空 | 360 | 14066 |
| `tests/integration/test_c01_sources.py` | 存在且非空 | 265 | 10827 |
| `pyproject.toml` | 存在且非空 | 20 | 590 |
| `uv.lock` | 存在且非空 | 582 | 71098 |
| `.env.example` | 存在且非空 | 11 | 484 |
| `.gitignore` | 存在且非空 | 21 | 237 |
| `docs/DATA_DICTIONARY.md` | 存在且非空 | 148 | 10004 |
| `docs/reports/C01-tushare-interface-research.md` | 存在且非空 | 69 | 8777 |
| `docs/reports/C01-source-import-manifest.md` | 存在且非空 | 69 | 8701 |
| `docs/reports/C01-market-bars-acceptance.md` | 存在且非空 | 139 | 13459 |
| `README.md` | 存在且非空 | 88 | 6687 |
| `docs/STATUS.md` | 存在且非空 | 167 | 27670 |
| `docs/raw-materials/README.md` | 存在且非空 | 142 | 16912 |
| `specs/001-collect-market-bars/spec.md` | 存在且非空 | 97 | 9618 |
| `specs/001-collect-market-bars/plan.md` | 存在且非空 | 93 | 8793 |
| `specs/001-collect-market-bars/tasks.md` | 存在且非空 | 157 | 18968 |
| `specs/001-collect-market-bars/research.md` | 存在且非空 | 28 | 2997 |
| `specs/001-collect-market-bars/data-model.md` | 存在且非空 | 152 | 10325 |
| `specs/001-collect-market-bars/quickstart.md` | 存在且非空 | 74 | 5398 |
| `specs/001-collect-market-bars/contracts/market-collection.md` | 存在且非空 | 60 | 4062 |
| `specs/001-collect-market-bars/checklists/requirements.md` | 存在且非空 | 26 | 1604 |

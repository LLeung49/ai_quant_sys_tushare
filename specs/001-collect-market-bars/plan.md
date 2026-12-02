# Implementation Plan: C01 股票与ETF有限行情采集

**Branch**: `reinit/legacy-akshare-baseline` | **Date**: 2026-11-17 | **Spec**: [spec.md](spec.md)
**Input**: [确认原料卡](../../docs/raw-materials/c01-collect-market-bars.md)，独立复核任务书、TechnicalSolution最新要求。
**状态**: A→B按顺序完成，163项离线、8项MySQL、A/B各2项真实落库及2项主接口专项通过；详见验收报告。

## Summary

保留旧MarketBatch、run_collection和单证券三轨事务。先复制固定commit最小依赖闭包，完成安全适配及AKShare有限真实落库；A通过才实施B。股票stk_factor_pro直接三轨，ETF fund_daily/fund_adj必要适配。只有三张旧命名物理表，不恢复qs平台。

## Technical Context

**Language/Version**: Python3.11.5–3.11.x（AKShare1.20.45最低要求）；新建清单/锁，不把残留.venv当新环境验收。
**Primary Dependencies**: akshare、pandas、pymysql、python-dotenv、httpx；pytest、ruff。版本在T002实际解析锁定，调用前核对安装环境真实签名；不引TuShare SDK、API/TA-Lib/Backtrader/前端。
**Storage**: 独立MySQL/InnoDB，卡§7.2完整三表DDL；同名表先核对，冲突停止，不ALTER/DROP/TRUNCATE。
**Testing**: 原四份测试、新离线Harness、显式MySQL/行情集成；默认禁外部IO、无凭据。
**Target Platform**: Mac本机手动CLI。
**Project Type**: 单Python采集能力，直接执行原中文脚本，不恢复quant-sys。
**Performance Goals**: ≤10证券/≤365自然日，workers默认1最大2、真实首次1；B单HTTP30秒/最多3次。无未经测量的吞吐SLA。
**Constraints**: 范围、精度、来源和事务遵守卡；密钥环境变量/忽略配置，不commit/push/部署。
**Scale/Scope**: A/B各一股票一ETF两日，不证明全市场覆盖、扫描预热或点时回测。

## Constitution Check

旧constitution已归档，当前不存在（NOT_CONFIGURED），不恢复旧政策。治理使用PROJECT_BRIEF、TechnicalSolution开篇及§2.1/3.1/5/6、卡§3.1和用户指令。

H0：C01无前置切片；开工时src/tests/sql不存在是重建事实，不是前序依赖缺失。11节原料卡具备分层输入、源码hash、完整DDL、样本、约束和白名单；独立回查承接旧表字段、股票/ETF、直接取数、安全及先A后B。开发前调查/有限字段探测已留证，不等于业务验收。

沿用户已建分支。127项工作区状态包含已授权清理/重建内容，保留，不用提交/重置强求clean。实施按白名单核对增量。.specify/feature.json仅更新工具上下文指向001-collect-market-bars，SpecKit输出的逻辑BRANCH不是Git切换；真实分支不变。不存在extensions.yml，无hook。设计前/后无拟议架构例外；阶段五任务必须审查。

## Project Structure

### Documentation (this feature)

本目录spec.md、plan.md、tasks.md、research.md、data-model.md、quickstart.md、contracts/market-collection.md、checklists/requirements.md；docs另有数据字典、来源清单和验收报告。精确文件闭环见[tasks.md](tasks.md)。

### Source Code (repository root)

| 职责 | 落点/方式 |
| --- | --- |
| 原批次/provider | src/data_ingestion/market_provider.py及空__init__.py |
| 参数升格、主流程、结果安全边界 | src/data_ingestion/8-原始行情与复权数据采集.py；不额外造Command/Context公共类 |
| A来源及依赖闭包 | akshare_market_provider.py、market_row_validation.py、market_gap.py、akshare_market_fallback.py、price_projection_integrity.py；不开放C02 |
| 安全新库连接 | src/data_ingestion/db_config.py，保留函数签名、去旧默认值 |
| 原三轨事务/SQL | src/data_ingestion/price_projection_store.py，无新repository平台 |
| B来源与HTTP | src/data_ingestion/tushare_market_provider.py、tushare_transport.py |
| DDL及字典 | sql/001_market_daily_tables.mysql.sql、docs/DATA_DICTIONARY.md |
| 测试 | tests/conftest.py、tests/data_ingestion/、tests/test_price_projection_store.py、tests/integration/；只卡内文件 |
| 最小环境 | pyproject.toml、uv.lock、.env.example、.gitignore及README.md |

## Phase 0: Research

[research.md](research.md)复用已完成调查，记录决定、理由及排除方案，无新待答技术选择，不重复带凭据请求。本轮未派研究任务。安装签名、物理MySQL及真实A仍须实际执行，不写成研究已通过。

## Phase 1: Design

### A基线

复制固定commit的10个生产文件（含空包）和4份原测试，先记录blob/内容hash，再做差异。db_config任何运行前去旧配置/default，保留签名；原AKShare算法不改。CLI最小包装显式范围、开关及安全摘要，禁止自动名单/missing-only、历史停牌提前接受，传空accepted_suspended_codes；内部原分支/测试保留。import/--help零IO，dry-run仍取数但零写，不查库补停牌。

A仅临时对照库ai_quant_sys_tushare_akshare_baseline，B使用长期正式库ai_quant_sys_tushare，自动测试仅固定ai_quant_sys_tushare_test。正式/测试库按用途命名、跨切片复用，不含切片编号/日期；已有正式库保留，不重建或清空。连接前验证DATABASE_URL；不扫描其他库、不连旧库。目标库不存在才由管理员按新语句创建；已有正式库直接保留，其他历史表不作本功能依赖或删除对象。

原回归、新范围/安全测试、真实MySQL结构/旧SELECT及股票/ETF真实A均通过，报告记录后才开始B生产代码。A失败不切源。A整数量行为照实保留，不能冒充B精度已达成。

### B直接映射与必要适配

股票请求stk_factor_pro的代码/日期、普通及qfq/hfq四价格、vol/amount。逐值映射，不重算/重锚，不消费附带技术指标。source_adjustment_reference_date=None、adjustment_asof=NULL、price_acquisition=direct，snapshot_observed_at为抓取时间。

ETF按显式asset_types选择fund_daily/fund_adj，因子日期匹配、唯一且正。qfq=raw*f(day)/f(target)，hfq=raw*f(day)，Decimal工作精度50，不首日归一；记录factor_hash/公式/目标基准。两类量手不取整，额千元乘1000一次；价HALF_UP六位，量额精确容纳6/4位，溢出或价格量化为零拒绝。股票fixture采用独立成品三轨值，防测试与实现共同误算。

HTTP仅三个API、不重定向、30秒/3次，异常/响应原文不输出。provider校验列/行长/代码/范围/重复/非有限/OHLC，不补0或因子1。满页10000/5000/2000采用日期二分，避免假设服务支持offset：拆到单日仍饱和则失败；重复页/忽略日期的重复响应失败。≤365天，拆分最多2D-1节点，每节点≤3次，不无限分页。

### 事务、窗口及三个陷阱

保留原writer调用形状，adjustment_asof类型扩date|None；补Decimal绑定、来源/指纹和UTC时间。单证券事务内核对已存窗口/最新目标并必要锁定，防检查和写入脱节，不新建锁表。股票每次覆盖现存全部qfq日期窗口；ETF基准变化覆盖全部受影响窗口；历史不覆盖更新目标，否则requires_full_reprojection/安全失败，三轨不写。CLI拒绝重复/冲突代码。第2/3表故障rollback本证券，其他成功者可保留但整轮partial。

| 陷阱 | 防御 | 必须验证 |
| --- | --- | --- |
| 量额截断/双换算 | B全程Decimal、不取整数、一次换算、写前精度界限 | provider fixture及MySQL Decimal真实回读 |
| 混快照/锚点 | 股票NULL/完整窗口、ETF目标锚明确、历史/部分覆盖拒绝 | collection及MySQL双锚点/部分覆盖反例 |
| 三表半写/泄密/误连 | 连接前schema白名单、原事务、安全码 | db_config零IO/拒绝、collection混合结果、MySQL第二/三表故障 |

## 验证与完成定义

Harness先于或伴随实现；保留原负qfq/现金仿射/事务断言。默认禁socket/HTTP/DB，Fake fetcher/transport。真实开关未开为NOT_RUN，不计PASS；无已配置类型工具记NOT_CONFIGURED，不自动引新依赖。

顺序：锁/签名 → 原回归及安全Harness → MySQL结构/旧SQL/事务 → 真实A门禁 → B离线 → 真实B/对照 → 全量pytest与ruff/格式/diff → 六证据。完整命令见[quickstart.md](quickstart.md)。

六证据记录外层门禁、专属Harness、全部文件/真实三表/旧SQL、原回归、11约束/12AC、人工剩余项。真实A/B/MySQL任一未过则整卡PARTIAL，不能以HTTP200、旧测试计数或离线全绿替代。

## Complexity Tracking

不引新公共抽象/业务表/发布平台。必要差异只有已批准卡内volume BIGINT→DECIMAL(24,6)、writer日期可None及环境/安全边界；无架构例外申请。

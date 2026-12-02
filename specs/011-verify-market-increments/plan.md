# Implementation Plan: C02-M02 轻量化行情增量与前复权维护

**状态：** 待审阅。本文按[原料卡](../../docs/raw-materials/c02-m02-verify-market-increments.md)与[规格](spec.md)编制；不代表已获实施、真实接口或数据库操作授权。

## 方案摘要

沿用每日入口和既有三表。把普通流程收敛为一次批量取数、一次分组库存读取、候选验证与必要判定；事件查询不作普通证券的先决步骤，未查询仍是unknown。股票因子和ETF适配因子直接复用已取数据。raw/qfq/hfq都做基本覆盖及数值检查，额外的复权衔接门集中在qfq。

普通增量继续用现有三轨单证券事务。若有证据要重修qfq历史，私有路径在同一事务内重写该证券受影响qfq历史，并仅新增raw/hfq日期；其既有raw/hfq行及审计字段不变。事务前锁内复核状态与证明所用重叠，漂移时全回滚。旧目标缺行只报告精确缺口并指向既有显式修复入口，不增加自动倒写模式。

全名单日更结束后，有限历史阶段先处理必要qfq修复，余额用于例行对账。60秒为软启动额度，`ceil(N/20)`为证券数上限，轮转目标无完成保证。分别报告必要未完成与例行积压。

## 技术约束与上游检查

- 使用当前项目Python和依赖，不升级或新增依赖；凭据只从既有环境配置读取，不输出。
- 保留旧物理表/字段和股票、ETF覆盖；股票使用TuShare `stk_factor_pro`三轨成品，ETF使用`fund_daily`与既有`fund_adj`适配。源端具体覆盖仍需另行有限实证。
- 默认离线；旧库禁连。测试库、来源只读探测、正式写入、全市场运行分属独立范围。
- 200次/分钟作为全部接口及并发调用共享的保守预算，重试计次；本机锁不代表多机或外部调用已协调。
- 不改扫描器/API/Web/每日入口/C08，不新增表/字段、公共证据类型、独立事件平台或自动旧日期INSERT。
- `.specify/feature.json`继续指向008；不切分支，不清理/覆盖工作区其他任务。

## 文件与责任

实施文件严格限于原料卡§11列出的11个文件：

| 文件 | 责任 |
|---|---|
| `src/data_ingestion/market_update.py` | 批读复用、日更判定、历史阶段、旧目标分类和报告 |
| `src/data_ingestion/market_daily_batch.py` | 复用因子，保留分轨覆盖与错误事实，沿用分页 |
| `src/data_ingestion/price_projection_store.py` | 原普通writer不变；新增最小私有qfq混合范围原子路径与漂移保护 |
| `src/data_ingestion/tushare_transport.py` | 仅必要的本机共享限流、429共用冷却、尝试计数、脱敏及软预算 |
| `tests/data_ingestion/test_market_update.py` | 流程/判定/调度/旧目标/报告/请求与SQL计数 |
| `tests/data_ingestion/test_market_daily_batch.py` | 覆盖、因子复用、单位、ETF分页和失败保留 |
| `tests/data_ingestion/test_tushare_market_provider.py` | transport与现有provider契约回归 |
| `tests/test_price_projection_store.py` | 普通与混合范围事务的回滚、幂等、漂移和旧行保护 |
| `tests/integration/test_c02_mysql.py` | 固定测试库事务与双连接保护用例 |
| `tests/fixtures/c02/increment_evidence.json` | 正常、unknown、变化、ETF、旧目标、舍入、事务样本 |
| `docs/reports/C02-M02-market-increments-acceptance.md` | 本切片实际验收证据与剩余限制 |

不新建`market_increment_evidence.py`或独立事件模块；纯判定放入现有编排文件的私有函数并复用已有对象。若实施发现必须改变公共签名、DDL或白名单，触发软门禁并先回到用户审阅。

## 实施阶段

1. 完成T001/T002的离线准备并核对受保护工作区；随后按T003单独申请并完成目标TuShare服务的小样本只读契约核验。未经该核验，不修改行情业务模块；若响应与卡片不符，先停下修订方案。
2. 先写批量取数及transport测试，再做最小改动；测试覆盖缓存因子复用、分页边界、真实attempt计数、限流和错误脱敏。
3. 先写store测试，再实现qfq混合范围事务；证明qfq历史更新、raw/hfq旧行全列保护、三轨新增同行事务、回滚/幂等/漂移。
4. 先写编排测试，再实现一条日更路径：分组库存读取、候选检查、qfq限定判定；未知或冲突零写，充分证据方进入既有普通writer。
5. 先写历史调度和报告测试，再实现required优先、轮转预算、旧目标分类、计数守恒和下游not_evaluated。
6. 执行离线专项/全回归/白名单静态检查。固定测试库、后续来源探测和正式执行仍是独立、有界授权门；未经授权保持NOT_RUN。无授权不做正式写、全市场补跑、部署或定时。

## 关键设计决定

| 决定 | 原因与边界 |
|---|---|
| 事件不作为日常必查接口 | 可复用批量因子、真实重叠和可信库存已能提供独立证据；未查询仍为unknown，不能推导无事件 |
| 重点维护qfq | 最新分母基准主要改变qfq旧值；raw/hfq只在自身历史确有修订证据时另行处理 |
| 保留单证券三轨原子提交 | 避免消费者看到缺qfq的新日期；qfq修复与raw/hfq新增同事务 |
| 不自动写旧目标缺行 | 避免扩大执行范围或碰较新历史；报告精确缺口并使用既有显式修复入口 |
| 使用软预算和可见积压 | 请求/事务可能越过启动预算；不承诺硬结束或20日完成 |

详细实证依据见[研究记录](research.md)。

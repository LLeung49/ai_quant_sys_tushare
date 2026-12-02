# Implementation Plan: C02-M03 每日停牌事实

**Branch**: `reinit/legacy-akshare-baseline`（当前目录文档例外获用户确认）
**Date**: 2026-11-26；**Spec**: [spec.md](spec.md)
**Input**: 已确认[C02-M03原料卡](../../docs/raw-materials/c02-m03-persist-daily-suspensions.md)。状态：计划完成，任务待审，未实施。

## Summary

增加一张稀疏停牌事实表；日更在已有正向证据验证后保存，后续日更及补缺按准确日期读取。普通日不写、无基线不追溯、价格不占位、历史修订不自动扩大采集。保留M02实现及其未通过验收事实。

## Technical Context

- **Language/Version**: Python >=3.11.5,<3.12，沿pyproject.toml。
- **Primary Dependencies**: 现有pymysql、python-dotenv、pytest、ruff和TuShareTransport；不加依赖。
- **Storage**: MySQL/InnoDB；新表`trade_security_daily_suspension`，DDL及内部契约见[data-model.md](data-model.md)和[contracts](contracts/daily-suspensions.md)。
- **Testing**: pytest默认禁IO，mysql/tushare分开显式选择；当前不运行真实测试。
- **Target Platform / Project Type**: 现有本地Python采集CLI；无新服务、页面、API或CLI选项。
- **Performance Goals**: 同日已取证据不再逐只请求；读SQL最多100证券/组、必须有日期范围。性能只以调用计数和实际结果证明，不承诺提速倍数。
- **Constraints**: 同证券三轨MIN一致且非空，证据日期在该起点到target内；股票来源已验证，ETF空无价不确认；新建只有confirmed。
- **Scale/Scope**: 一只证券一天最多一条曾确认事实，不为正常日建状态；不启动全市场历史停牌回填。

## Constitution Check

`.specify/memory/constitution.md`不存在，未生成或恢复归档宪章。直接回查AGENTS、任务书、TechnicalSolution及原料卡约束；不得把文件缺失写成宪章检查通过。

| 检查 | 计划落实 | 状态 |
| --- | --- | --- |
| 旧表与旧算法保护 | 三轨DDL、price writer、扫描、行业统计不改；新表满足新日期事实需求 | 设计符合，实施待验 |
| 稀疏与范围 | 正向确认新建，三轨MIN范围校验，其他状态只更正已有键 | 设计符合 |
| 默认离线与安全库 | 复用配置，固定测试库前后断言，不清已有对象 | 设计符合，物理NOT_RUN |
| 来源/请求预算 | 沿transport与既有有限证据请求，空/429不撤销 | 设计符合，真实NOT_RUN |
| 共享工作区 | 用户明确允许本轮规格/计划/任务留在当前分支，C02收口后再审查合主干 | 已批准的文档范围例外 |
| 规格定位 | 每条脚本使用SPECIFY_FEATURE_DIRECTORY和SPECIFY_FEATURE_NO_PERSIST=1；共享指针不改 | 已采用；2026-11-27只读复核当前为`specs/008-backfill-sector-windows` |
| 外部执行 | MySQL、来源、正式建表、全市场/扫描各自范围门 | 未授权项保持NOT_RUN |

Phase 1设计后复核：无新的架构例外；实施前仍须对任务和当前工作区状态复查，本文不自动扩大文档例外为业务实施授权。

## Project Structure

### Documentation

```text
specs/012-persist-daily-suspensions/
  spec.md
  plan.md
  research.md
  data-model.md
  quickstart.md
  tasks.md
  contracts/daily-suspensions.md
  checklists/requirements.md
```

### Source Code

```text
src/data_ingestion/
  market_suspension_store.py                  # 新增，一个最小模块
  market_update.py                            # 改造既有停牌分支
  market_gap.py                               # 改造准确日期缺口排除
  8-原始行情与复权数据采集.py                   # 内部传end_date
sql/005_security_daily_suspension.mysql.sql
tests/data_ingestion/
  test_market_suspension_store.py
  test_market_update.py
  test_market_gap.py
  test_c01_collection.py
  test_market_collection_cli.py
tests/integration/test_market_suspension_mysql.py
tests/fixtures/c02/daily_suspensions.json
```

不拆额外models/service/repository层；契约、少量私有核验与SQL放同一新模块。使用`db_config`既有连接；不修改该连接层、market_universe公共接口或三轨writer。

## Phase 0: Research

读取当前源码与源端已取得公开文档，结果见[research.md](research.md)。无需引入新技术或外部依赖，无未解决技术选型。没有启动调研子代理或真实来源请求。

## Phase 1: Design

### 1. 证据取得与完整性

保留`market_universe`既有代码不动。新模块中的私有证据适配函数复用`_reference_rows`及TuShareTransport；由market_update替换对应停牌调用点，保持同样按日/有限证券日期参数、页满拒绝和原有预算，取得同一份响应后分别产生正向事实或既有记录更正，不为更正重复请求。原有bool/set帮助函数仍供原调用方使用。

按日路径的`suspend_type=S`不会取得R，因此只能处理其中明确日内证据；有界单证券既有不带类型过滤的路径可消费准确当日R。未返回某证券、被S过滤掉或空结果不构成撤销。不新增历史更正扫描。原缓存和单证券核验的所有正向返回点统一收口登记，不只改目标日快路径。

调用方复用现有已校验交易日历筛选证据；`ConfirmedSuspension`仅是内部验证后事实，不能直接当作用户输入。持久化模块再次核对代码、source、目标上界、UTC时间及库内下界，不自行新增日历网络请求。日期验证失败不构造事实；所有非交易日负例在观察/编排边界验证。

### 2. 库内范围与写入

每次保存按代码排序分组，同证券按日期排序。锁定状态既有键之前按raw→qfq→bfq稳定顺序读取同证券行情起点和相关日期，事务内再次核对起点；起点缺失/不一致按证券拒绝。只更新新状态表；价格表仅查询。

新confirmed发生价格冲突则不INSERT；已有confirmed出现明确更正或冲突才UPDATE。first_confirmed_at不变；last_observed_at仅接受更晚证据，同时间相同内容不变、矛盾拒绝。单证券失败回滚该证券状态，其他证券独立；完整提交前不报告已落库。计数按已提交的新建/确实变化/不变键计，禁止用MySQL affected-row倍率充当业务计数。

保存内部可分多证券事务，但生产编排按证券消费结果；原料卡结果类型仅有日期集合，多证券调用的集合是日期并集、计数是总数，不能用它归属某证券成功。需要逐证券结果时由调用方逐证券保存并保留代码关联；分组读取仍100只一组。

### 3. 读取与冲突

统一`read_confirmed_suspension_dates`为只读，返回准确日期、有效confirmed且不与三轨任一有效价冲突的集合；同时按当前有效下界裁定范围。缺表、查询失败显式抛脱敏错误，不能返回空集合。实际同日有效价格按既有验证契约判断，不能仅凭某个日期行存在当作有效。

只读接口不写冲突；下一次有写授权且处理该键时将既有确认标为conflict。读取侧始终排除当前已见价格的键，兜底独立writer在确认提交后写入价格的情形；不承诺跨所有writer全局串行或绝对并发快照。必要一致性读取在单连接事务内完成。

### 4. 接入日更、缺口和有限采集

- C02读取库存时分组加载准确日期事实，价格日期集合保持原样。已存证据可解释缺日并跳过相同日期重复证据请求，但不得覆盖本轮已取得的新冲突。
- 已确认来源证据保存失败，证券状态pending，审计标明suspension_store_failed，不用报告替代持久化。
- 当日无价确认但其他缺日未解释仍pending；不因一个目标日确认清空全区间缺口。
- `market_gap.find_missing_market_codes(target)`用准确target集合替换旧raw末行排除；读取失败上抛，不报告“无待补”。
- `get_latest_suspended_codes(stock_codes, target_date=None)`作为原料卡已列改造点，保留一参兼容：无日期返回空集合；main显式传end_date，无新CLI选项。异常按原失败出口脱敏处理。
- 普通有效行情、preview及ETF无证据路径不新增写状态或停牌查询。不得把停牌行计入价格覆盖、三轨一致、扫描预热或cursor。

### 5. MySQL与真实访问

集成fixture连接前强制测试配置、连接后SELECT DATABASE断言；只创建缺失的本测试对象，对已有同名表拒绝接管；仅清理确由本次创建的对象，保留行业表。证据包括7列/PK/索引/UTC/幂等/回滚/旧价格全列摘要及双连接后到行情冲突。前序MySQL失败仍独立报告。

真实来源有限核验留作授权步骤，不写临时采集程序、不添加来源自动探测。正式DDL应用前查同名对象结构和备份/回滚安排，授权后才执行；不自动应用测试或正式迁移。

## Complexity Tracking

| 项目 | 原因 | 更小替代的局限 |
| --- | --- | --- |
| 一张稀疏事实表 | 停牌日无价格行，raw.suspend_flag无处承载；维表无日期 | 改三轨NULL语义会扩散到扫描、统计和覆盖判定 |
| 同目录文档例外 | 前序成果未提交、依赖在当前工作区；用户要求C02收口统一合主干 | 从main建工作区会缺当前业务依赖；本轮不自行commit |

不存在其他批准例外；新模块数量1、表数量1、外部新依赖0。任务测试先行，具体执行顺序见tasks.md。

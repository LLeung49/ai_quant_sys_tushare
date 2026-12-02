# C05 实施计划：申万一二级分类与成员

**Branch**: `reinit/legacy-akshare-baseline` | **Date**: 2026-11-24 | **Spec**: [spec.md](spec.md)  
**Clarify**: 无待用户决定的产品歧义。中转字段、历史覆盖及 `out_date` 边界必须有限实测；未证时历史读取不可用。

## Summary

固定旧 `industry_meta.py` 作 AKShare 当前分类基线，临时对照库验证旧四类读取 SQL；正式阶段以 TuShare `index_classify`/`index_member_all` 直接取 `SW2021` 一级、二级与股票成员。完整性核验后原子写旧表当前投影及最小目录/有效期表。历史查询仅在覆盖和退出边界可信时可用。

## Technical Context

| 项 | 决定 |
| --- | --- |
| 语言与依赖 | Python `>=3.11.5,<3.12`；现有 `akshare`、`pandas`、`pymysql`、`httpx`，不增第三方依赖 |
| 数据库 | 正式 `ai_quant_sys_tushare`、测试 `ai_quant_sys_tushare_test`、AKShare 临时基线 `ai_quant_sys_tushare_akshare_baseline` |
| 测试 | pytest 默认离线；`mysql`、`akshare`、`tushare` marker 单列；Ruff 与 `git diff --check` |
| 平台 | Mac 本地人工运行，无定时或远端部署 |
| 性能/安全 | 显式有限行业；中转按全接口及并发进程共享 200 次/分钟，重试计入；凭据只在环境或忽略文件 |

## Constitution Check

`.specify/memory/constitution.md` 不存在；以 `AGENTS.md`、`PROJECT_BRIEF.md`、`TechnicalSolution.md` 和原料卡 3.1 为硬约束。C01 `market_provider.py`、`db_config.py`、`tushare_transport.py`、行情 DDL 均已物理检查存在。工作区有前序未提交改动，保留当前分支，不切换或清理。

| 强约束 | 承接 | 放行证据 |
| --- | --- | --- |
| 固定旧版→AKShare→TuShare | 固定 blob、有限基线、正式接口分阶段 | 两源报告及对照 |
| 旧物理表和读取 SQL | `trade_stock_status` 四列原语义，正式库只读 DDL 预检 | 独立测试库旧 SQL 实读 |
| 申万直接数据 | `index_classify`、`index_member_all` | 有限中转契约报告 |
| 历史不可穿越 | 版本、代码、有效期与覆盖门禁 | 日期边界和缺口测试 |
| 安全与限流 | 复用现有传输，核实全接口/进程及业务码 429 的真实行为 | 离线控制与有限真实日志 |

## Phase 0: Research

1. 复核固定旧 blob、旧单测及行业消费者，记录最小源码哈希；核实当前正式库 `trade_stock_status` 的真实 DDL，若与拟议结构冲突先回卡片审查。
2. 本地 `akshare==1.20.45` 无旧 `sw_index_second_info()`；按用户确认在 C05 适配文件中仅用 `index_second_info_sw()` 做旧方法名包装，保留旧算法与 SQL。再用有限行业样本验证目录、成员和旧读取 SQL；网络失败明确失败。
3. 有界验证 TuShare 的 `SW2021` L1/L2、`is_new=Y/N`、字段、单页 2000 饱和、历史调出日和中转权限；429 后停止额外探测并退避。官方文档仅是候选契约。
4. 研究结果更新 [research.md](research.md) 与 `docs/reports/C05-industry-interface-research.md`，未证能力不得宣称可用。

## Phase 1: Design and contracts

- `src/morning_conference/sector_rotation/industry_meta.py`：保留旧函数及当前 SQL；落 `IndustrySyncCommand`、`sync_sw_industry_members`、`list_sw_members_as_of`。数据库事务与查询留在此文件，不加公共框架。
- `src/data_ingestion/sw_industry_source.py`：两阶段数据源适配，字段、层级、版本、日期、唯一性与页满校验；复用并实际检查 `TushareTransport` 的共享节流和脱敏。
- `src/data_ingestion/tushare_transport.py`：仅扩充 `index_classify`、`index_member_all` 的类型及运行白名单；保留原节流、429 退避和脱敏。由 `tests/data_ingestion/test_tushare_market_provider.py` 回归验证。
- `sql/002_sw_industry_members.mysql.sql`：旧状态表缺失时的最小兼容定义，以及目录和历史成员两张表；正式库已有表不覆盖。
- `tests/fixtures/c05/sw_industry.json` 与三份专属测试先于对应逻辑；验证旧 fixture、边界、冲突保旧、物理 SQL 和限流。
- 两份报告分别记录有限接口契约和六项 DoD。

详见 [data-model.md](data-model.md)、[contracts/industry-members.md](contracts/industry-members.md)、[quickstart.md](quickstart.md)。

## 三个关键防护及验证

1. 成员接口默认最新：显式区分当前/历史请求，历史未证时不发布时点查询，测试旧当前列不可回退。
2. 名称/版本会变：`SW2021 + index_code` 稳定身份，父子码交叉校验，旧名称列仅作当前兼容。
3. 满页/空字段：按显式 L2 分片，先核验响应及逐行业对账再事务写入；不能证明完整时失败保旧。

先红后绿运行专属离线测试，再跑独立测试库物理 SQL、有限两源验证、全量离线回归、Ruff 和 diff 检查。单样本不等于全市场 PASS。任务清单审阅前不写业务代码。

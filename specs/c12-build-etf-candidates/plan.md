# C12 实施计划：只读 ETF 候选

## 范围和工程约束

延续 C11：`etf_candidates.py` 合并旧选择器、20 日证据和内存组合；已有 `api/research_router.py` 增加 ETF 候选 GET，沿用 `api/repository.py` 的只读一致事务模式。无新表、迁移、写入接口、调度、实时请求或前端依赖。用户已明确：缺映射表 `not_available`，映射生成需未来另卡；不拉真实 AKShare，固定旧纯函数离线对照。

C11 现有 `OpportunityRepository` 会自行开启事务；C12 需在一个只读、repeatable-read 一致视图内读取 C07/C08、映射、qfq、C10，以免各查询观察到不同版本。通过最小内部复用或抽取接受同一只读 cursor 的查询逻辑，保持现有 C11 对外路由与结果不变并做回归；禁止为此创建共享平台或修改公共接口语义。

## 具体步骤

1. 固定旧 `selector.py`、`execution_evidence.py` 纯逻辑为可审计 fixture，以相同输入先写逐分支和边界对照；缺失门禁单独测试，不能用旧函数 `bool(None)` 掩盖。
2. 用 `sector_opportunities.py` 的 C11 规则和现有来源快照，在只读事务内组合行业；读取映射前通过 `information_schema` 仅对当前连接数据库做只读存在性/必要字段检查。表缺失或字段不兼容返回明确原因；权限、断连、SQL 失败不归类为缺表。不得建/迁移/修复 `trade_sector_etf_map`。
3. 合格映射须限定 `sector_level/sector_name/etf_code`、有效日期、`quality_status`、来源和方法及证据时点；旧有效期 `effective_to` 含结束日。关注后续失败事件，重复/矛盾记录拒绝，回归映射标统计关联，禁止临时回归或名称推断。
4. C02 ETF qfq 确认 20 个不同有效交易日、最新目标日、数值和 `ts_fund_ratio_v1/valid/adjustment_asof` 一致；展示锚点但不当历史 PIT。C10 以 `macd_pool_v1` 的同日期/层级/来源和成功 run 验证真实 ETF 日行；只允许 0/1，不把 NULL 当 0。
5. 旧阈值和候选状态按原料卡第 7 节实现；对缺映射/短期机会不可用/行情或 MACD 缺失返回可用性和原因，不生成假 ID、分数、快照模式或执行时间。C11 partial 只能维持 partial 或降低可用性。
6. 只读 API 接受 `as_of_date`、`level`、`source_stage`、可选 `sector_name`；显式 `snapshot_mode` 422。旧路径不意味着兼容旧持久 ID 客户端，C14 适配不在本卡。
7. 默认 mock 单测、API 测试及 C11/C10 回归通过后，仅以只读事务盘点正式库已有日期、映射表及接口；缺表或不满足映射条件如实记 `not_available`，不在验收时补数据或建表。运行完整离线回归及适用 Ruff，记录范围与限制。

## 路径

- `src/morning_conference/sector_rotation2/etf_candidates.py`；现有 `api/repository.py`、`api/research_router.py`。
- `tests/fixtures/c12/legacy_etf_rules.py`、`tests/morning_conference/test_etf_candidates.py`、`tests/api/test_etf_candidates_api.py`。
- `docs/reports/C12-etf-candidates-acceptance.md`、`README.md`、`docs/STATUS.md`；本套 `specs/c12-build-etf-candidates/`。

## 配置与门禁

Python 3.11、现有 FastAPI/MySQL 及离线测试设施；凭据不输出。SpecKit 使用显式 `SPECIFY_FEATURE_DIRECTORY=specs/c12-build-etf-candidates` 和 `SPECIFY_FEATURE_NO_PERSIST=1`。`.specify/extensions.yml`、项目 constitution 文件未发现；用户明确覆盖历史真实 AKShare 基线与旧持久写入。此计划不是代码或验收。

# C12-M01 实施计划：ETF 与申万二级行业统计关联

**分支** `codex/c12-etf-sector-map`；**状态** 任务待审，未实施。Python 3.11、现有 pandas/PyMySQL、既有 React/Web，无新增依赖。依赖代码已物理核对：`etf_candidates.valid_mapping`、`api/repository.py`、C02/C06 日线和 C10/C11 输入。固定旧版 return_exposure blob `517b0bbe93db291cd5ff0390a828461925fb6e52`、mapping blob `579c838f4e790c2d470032ea510a59590ab7788b`。

## 技术方案与宪章检查

使用固定旧回归纯函数和当前本地行情；沿用旧物理表 DDL、C12 消费和低置信语义。只提供单日 CLI：默认只读预演，显式执行且正式范围另行授权。无网络调用、旧库连接、新前端依赖、写 API、研究持久快照、daily_local 改动；严格固定测试库与正式库边界。ETF、行业、名单来源和锚点是事实而非可由标识推断的字段。无新增架构例外。

## 分层与文件

| 路径 | 职责 |
| --- | --- |
| `sql/008_sector_etf_map.mysql.sql` | 从 C12 原料卡旧 DDL 精确复制列、类型、键与索引；发现现有不兼容表停机，不 ALTER |
| `src/morning_conference/sector_rotation2/sector_etf_mapping.py` | 本地数据校验、连续收益拟合、旧排序、预演审计、按行业事务及幂等有效期 |
| `scripts/build_sector_etf_map.py` | 单日 CLI，默认 preview，显式 execute；输出结构化质量、物理来源和锚点 |
| `tests/fixtures/c12_m01/legacy_return_exposure.py` | 固定旧纯函数原文及来源标识，离线对照 |
| `tests/morning_conference/test_sector_etf_mapping.py` | 回归边界、来源与锚点、预演零写、范围变化与回滚逻辑 |
| `tests/integration/test_sector_etf_mapping_mysql.py` | 固定测试库 guard、DDL/事务、有效期及 C12 实际读取 |
| `docs/reports/C12-M01-sector-etf-map-acceptance.md`、`README.md`、`docs/STATUS.md` | 记录验证、操作方式、限制及授权节点 |

## 输入与持久化契约

只读预演使用一致性事务：ETF qfq 行要求目标日、有效质量、`rebuild_source=ts_fund_ratio_v1` 和窗口内同一非空 `adjustment_asof`；行业使用同身份、层级二、`tushare_sw_daily_v1`，价格有效且目标日存在。ETF 在名单/日更报告中 pending 或无法确认可用时排除并报告，排除口径及报告缺失状态应记录。对两个来源各自完整披露其物理源，ETF 逐代码/窗口披露锚点；行业确实没有锚点概念标 `not_applicable`，适用但未知标 `unknown`；不凭空写入日期。连续共同日按行业交易日序列，最多 61 根收盘/60 个收益，最近连续收益不足 50 跳过。

映射字段 `source_provider=price_source=tushare_local_sw2_etf_v1`，该值仅指本地组合数据集。它不声称两个原始来源相同；C12 消费逻辑及相等判断保持不变。预演和执行报告分别包含 `ts_fund_ratio_v1`、`tushare_sw_daily_v1` 与实际锚点。旧表不承载所有物理源与锚点，故本卡报告是这些事实的可审阅证据，缺失时不能假称表行本身证明。每条映射保留 source/price 日期、窗口、样本、版本、config_hash、评分、rank、quality 和 confidence，低置信依旧可存储但下游 blocked。

预演同时列出将被替换的目标事件及有效期变更，执行前重新只读核验输入与既有事件；范围发生实质变化则拒绝并要求重新预演。每行业同日替换/失败事件/前后事件有效期更新一事务；异常回滚本行业并如实报告先前已提交范围。现有不兼容表立即停止，不自动迁移。生成历史目标日期使用目标日前数据，披露前复权可能晚于目标日，不声明 PIT。

## 工作顺序与门禁

1. 固定旧纯函数 fixture 与同输入测试先行；设计 50/49、空值、错日、连续性、零方差和置信度例子。
2. 先有只读预演及来源/锚点测试，再实现最小计算和 CLI；模拟网络及写 SQL 禁用。
3. 先有固定测试库安全守卫及故障回滚测试，再实现 DDL/事务与 C12 对接验证；不得改现有 C12 校验。
4. 离线全量回归、Ruff、Web 测试/构建；只读正式库预演单个已完成且数据可用的交易日。报告计算预计影响、不调用外部来源、不建表写库。
5. 等用户单独确认正式库日期和影响范围；仅获授权后执行 DDL/映射事务、API 回读、驾驶舱只读抽验及最终报告。

旧函数一致性必须以同输入对照结果为准；本实现额外拒绝非正价格、混锚、不受信来源和目标日缺失是数据安全边界，应单列差异，不把它们说成旧函数已具备。默认自动化不联网、不连接正式库；固定测试库需明确独立开关及精确库名 guard，账号配置不输出。数据库、限流、未知错误停止而非包装成功。

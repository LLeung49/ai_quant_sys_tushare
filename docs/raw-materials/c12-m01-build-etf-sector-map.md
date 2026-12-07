# C12-M01：补齐 ETF 与行业的统计映射

状态：原料卡待审阅；尚未生成规格、实现、建表或写入。建议先把驾驶舱缺的“行业到 ETF 的对照表”补上，来源和算法都写清楚，让用户知道它是一种**收益走势关联**。

## 1. 做什么

只用本机已有的 ETF 前复权日线和申万二级行业日线，按旧版收益回归规则计算行业关联 ETF；经审阅和单独授权后写入旧消费表，让 C12/C14 读取。一级行业没有旧回归映射时继续显示不可用。

```mermaid
flowchart LR
  E["本地 ETF qfq"] --> R["旧版二级行业收益回归"]
  S["本地申万二级行业日线"] --> R
  U["本地 ETF 名单与质量"] --> R
  R --> P["只读预演与质量检查"]
  P -->|"另行授权"| M["trade_sector_etf_map"]
  M --> C["C12 ETF 候选"] --> W["C14 研究驾驶舱"]
```

不把统计关联称为真实持仓或官方行业归属。结果可用与候选状态是两件事：C12 还会检查行业机会、20 日成交额和 C10 MACD；映射有行不保证一定有 ready 候选。

## 2. 旧版、取舍和三个坑

固定旧提交 `bb0f96d493f6634a08a21750d96bcdd606231926`：已读取 `src/morning_conference/sector_rotation2/research/etf_core/return_exposure.py`（blob `517b0bbe93db291cd5ff0390a828461925fb6e52`）、`mapping.py`（`579c838f4e790c2d470032ea510a59590ab7788b`）和 `run_daily.py`（`a13dc0fa40d3c22a0022babc5a221ac3e9ba3aa3`）；未连接旧库。旧每日候选读取二级收益回归映射，持仓暴露是另一条独立方法，并非该每日入口的真实选择。当前 `etf_candidates.valid_mapping` 和 `EtfCandidateRepository.read_etf_inputs` 已接受带完整证据的旧回归类型。

建议复用旧收益回归纯函数与有效期语义，使用已迁移的 TuShare 本地行情，不拉 AKShare、不按基金名称猜归属。收益回归适合恢复旧界面中的统计关联，不证明真实成分；若你希望只有基金官方或持仓归属，须另选来源，本方案不冒称满足。

1. **窗口与缺行**：错位交易日、停牌或缺行情不能拼成连续样本。按行业日历对齐，沿用旧函数末尾连续公共收盘窗口，至少 50 个连续收益样本；目标日缺行、非法/非正价格或方差为零均拒绝，不向前取旧日冒充目标日。
2. **相关不等于归属**：宽基 ETF 也可能与某个行业相似。沿用旧分数及置信度并在界面/接口保留“统计关联，非持仓或官方归属”；低置信保留旧 blocked 语义，不能自动升级为高质量行业归属。
3. **日期与污染**：行情当前复权锚点可能晚于目标日，计算不证明历史当时可得；预演和结果披露锚点、来源及有效期。每行业每日期事务替换、失败事件及有效区间必须一致；未授权、上游不完整或执行中断不能把旧映射误标新鲜成功。

## 3. 前提与停止条件

### 3.1 约束承接

| 上游约束 | 本卡处理 |
| --- | --- |
| 固定旧版表和算法优先 | 完整保留旧表字段、索引及 `sw2_return_regression_v1`；纯函数同输入离线对照 |
| 优先本地 TuShare 数据 | ETF 用现有 `trade_stock_daily_qfq`，行业用 `trade_sector_daily`；不访问旧库、不联网补行情 |
| 小范围、可审阅 | 明确单日命令和只读预演；正式 DDL/写入由用户在预演后另行授权，不自动接入每日流程 |
| 真实质量优先 | 目标日、来源、有效性、复权锚点与名单可追溯；空/无证据/不兼容继续 unavailable |
| 已接受的缺口 | 两个已隔离行业和 pending 证券不排查、不补行情；输入不足时报告跳过 |
| 驾驶舱只读 | 只增加离线/本机 CLI 的映射构建；不增加研究快照、自选、决策、交易或财务接口 |

旧消费 `source_provider == price_source` 为字符串一致性要求，不代表 ETF 和行业物理表的来源相同；本卡将统一研究数据集标签与实际各自来源分别披露，不能伪装均为同一原始接口。若不能保持现有 C12 校验且真实表达来源，则停止并报告契约冲突，不直接放宽校验。

## 4. 依赖和消费者

- ETF 日线、名单和 pending：C02 已有数据及日更报告；申万二级日线：C06；行业机会：C11；MACD 证据：C10。
- 下游：C12 现有只读 API 和 C14 页面；一级不生成回归映射，不改选择器、机会计算或只读边界。
- 现有正式库 2026-12-01～12-03 缺该表的事实来自 C12 验收记录，本轮未重新连接库。目标日和可用样本覆盖须在未来只读预演确认。

## 5. 使用方式与例子

例子仅为合成 fixture：2026-12-04，二级“示例行业”与 510300.SH 有 60 个连续共同收益样本，`corr=0.8`、`beta=1.0`、`r_squared=0.64`、年化残差波动 `0.1`，分数 `1×0.8×0.64/1.1≈0.46545`；这不是该 ETF 的实际行业归属。排序前 3 的样本满足旧规则时写 `return_exposure_derived`，真实日期及样本区间原样记录。50 以下、缺目标日或输入异常不生成该 ETF 的合格映射；某行业全无合格结果时记录失败事件，不造候选。

```mermaid
sequenceDiagram
  actor U as 操作者
  participant T as 映射命令
  participant D as 本机数据
  participant C as C12/C14
  U->>T: 指定目标日，默认预演
  T->>D: 只读名单、行业和 ETF 价格
  T->>T: 连续收益回归、质量检查、行业排序
  T-->>U: 预计写入与跳过、来源及锚点
  U->>T: 单独授权执行同一已审阅范围
  T->>D: 每行业事务写映射或失败事件
  C->>D: 只读有效映射并保留质量提示
```

## 6. 接口与数据字典

输入 A（操作者意图）：

| 字段 | 类型 | 约束 |
| --- | --- | --- |
| `as_of_date` | ISO 日期，必填 | 单个已完成交易日，不自动补历史 |
| `execute` | 布尔，默认 false | false 只读预演；true 才写入，正式库另行授权 |

输入 B（系统衍生）：ETF 名单及其观察日、pending/有效价格、二级行业身份、目标日及之前最多 61 根对齐收盘、价格来源与锚点、计算版本与配置摘要。缺失时报告，不让用户手工填写内部变量。

输出 A（业务结果）：目标日、行业、ETF 代码、排序、拟合分数与置信度、统计关联说明；无合格关联的行业标不可用。输出 B（审计）：输入日期范围、样本数、corr/beta/R²/残差波动、两种物理来源、锚点、失败原因、计划/实际行数和执行模式。

```python
@dataclass(frozen=True)
class SectorEtfMappingCommand:
    as_of_date: date
    execute: bool = False

def build_sector_etf_mapping(command: SectorEtfMappingCommand) -> MappingRunResult:
    """预演或在获授权后为申万二级行业生成 ETF 统计关联。"""
```

一行行看：命令只需要业务日期和是否执行；计算所需行情、名单和上下文由系统本地读取；结果返回预演/写入数量与各行业质量，调用本身不是授权。

## 7. 字段和规则

旧函数默认 `window=60`，强制 `min_samples>=50`；同日期连续收盘算收益，`beta=cov(行业收益, ETF收益)/var(行业收益)`，`corr` 为相关系数，`R²=corr²`，`residual_vol=std(残差, ddof=0)×sqrt(252)`，`score=max(beta,0)×max(corr,0)×R²/(1+residual_vol)`。`beta>0 and corr>0 and R²>=0.25` 才是 `qualified` 置信度，否则 `low_confidence`；按分数降序、R²降序、ETF代码升序取最多 3 条。旧持久化将低置信纳入映射、C12 将其标 blocked；不得将映射行的 `quality_status=qualified` 混同 `confidence_status=qualified`。

### 7.1 物理表三方核对

| 对照 | 物理事实 |
| --- | --- |
| 旧版 | `trade_sector_etf_map` 完整原始 DDL 与字段定义见 [C12 原料卡第 7.1 节](c12-build-etf-candidates.md)，本卡拟采用相同物理结构与唯一键；回归行的持仓权重和覆盖字段按旧版为 0，不能解释为真实持仓权重 |
| 当前 | `sql/001`–`007` 没有该表的建表文件；C12 验收时正式库缺表。当前 C12 必须检查完整字段集合，不能用 Python 对象冒充物理表 |
| 拟实施 | 新增 `sql/008_sector_etf_map.mysql.sql`，复制上面引用的完整旧 DDL；保留唯一键 `(sector_level, sector_name, etf_code, mapping_type, effective_from)` 及有效期索引。建表前检查已存在结构，冲突则停止，不自动 ALTER 或覆盖 |

有效区间沿用旧事件语义：按行业/映射类型锁定，在同一事务替换同日事件并根据下一事件重建 `effective_to=下一日期-1天`；失败事件阻断此前映射。事件必须可幂等重跑；不为个别 ETF 失败覆盖整行业成功结果。

## 8. 验收标准

1. 固定旧回归纯函数及同输入 fixture 逐项对照：分数、排序、50 样本边界、低置信；不联网拉真实 AKShare。
2. 离线验证缺目标日、非连续、零方差、无效价、混锚、失败事件遮挡、历史日期顺序和相同日重跑；preview 不发写 SQL 或网络请求。
3. 固定测试库 `ai_quant_sys_tushare_test` 验证建表、事务提交/故障回滚及现有 C12 `valid_mapping`/repository 实际读取；不得使用正式库进行自动化测试。
4. 只读正式库预演报告目标日、ETF/行业输入数、跳过与原因、可写映射和失败事件数量、有效期影响及数据集来源/锚点；结果不能保证覆盖率或 ready 数。
5. 预演后另行授权时才对约定日期正式建表与写入，并实际回读 API、驾驶舱二级结果；若证据不足仍为 unavailable，不能把空数据算通过。

## 9. 不做

不使用 ETF 名称猜归属、不声称持仓事实、不联网补行情或连接旧库、不生成一级回归、不自动历史补数或配置定时、不改 C15 默认每日链、不引入研究快照和写 API、不对 pending/隔离行业做修复。是否采用持仓/官方分类是另一个产品口径，不在本卡假定实现。

## 10. 离线保护网

用固定旧纯函数复制样本；以 fake DB 严格区分只读和事务写、模拟中途失败；MySQL 仅固定测试库。`.venv/bin/pytest -q`、适用 Ruff、`npm test --prefix web` 与 `npm run build --prefix web` 记录实际退出码。若无前端修改，页面仍需本地只读抽验；网络调用测试中一律禁用。

## 11. 拟交付物

- `sql/008_sector_etf_map.mysql.sql`：旧表完整 DDL。
- `src/morning_conference/sector_rotation2/sector_etf_mapping.py`、`scripts/build_sector_etf_map.py`：最小本地计算、预演和显式执行。
- `tests/fixtures/c12_m01/legacy_return_exposure.py`、`tests/morning_conference/test_sector_etf_mapping.py`、`tests/integration/test_sector_etf_mapping_mysql.py`：旧规则对照、只读及事务保护。
- `docs/reports/C12-M01-sector-etf-map-acceptance.md`、`docs/STATUS.md`、`README.md` 和 `specs/c12-m01-build-etf-sector-map/`：验收记录、用法与规格。

本次只交付原料卡供审阅；不生成规格、不实施、不建表、不写库，也不自动 commit/merge/push。

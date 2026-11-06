# B01｜准备扫描所需行情

> **状态：** 2026-11-07 已完成本卡有限范围实现及六项证据 DoD（工作区交付，待代码 Review/提交）；真实全市场、点时覆盖和外部准入不在通过结论内。旧版依据固定 commit `bb0f96d493f6634a08a21750d96bcdd606231926`。这是行情准备切片；B02/B03 承接扫描，B10 承接每日总编排。
>
> **待核验：** 场内 ETF 的单位、因子、历史覆盖与权限；停复牌及证券历史范围接口的实际可用性；第三方端点留存/展示许可；旧新复权差异与历史修订范围。缺少证据时标明未核验，不推断停牌或完整。

## 1. 这一节做什么

在个人 Mac 上为某个交易日准备股票或场内 ETF 的扫描行情：日常运行自动确定证券范围和近日期间；也能指定有限证券和历史范围做核验或补数。结果告诉使用者哪些证券已准备、哪些缺目标日、哪些发生错误；成功的数据可供后续扫描读取，失败不污染已有可用数据。

本卡负责范围确定、受控获取、日线/因子检查、所需复权、安全保存、目标日缺口与有限范围补采。它不计算选股信号、不迁移页面、不自行执行下游每日任务、不自动下载全市场历史。日常目标覆盖沪深北 A 股和场内 ETF，但本轮开发和真实验证只授权有限证券与日期。

## 2. 为什么这么设计

**旧代码实证：**

- `src/data_ingestion/8-原始行情数据采集...` 的实际路径是 `src/data_ingestion/8-原始行情与复权数据采集.py`；`build_parser()` 的 `--stock-code` 可重复、默认起日为当天前 10 自然日，`--end-date` 默认当天；`get_code_universe()` 从旧库三张行情表代码并集获取范围。新项目不能连接旧库，需以新库和可核验的 TuShare 证券资料建立本地范围。
- 同文件 `run_collection()` 对每只证券获取 `none/front/back` 三轨并校验，全部满足后才写入；缺目标日记录为 `pending`，其他供应商/校验/写入问题记为 `failures`。这不是“任一证券缺口就清空所有成功结果”。
- `src/data_ingestion/run_daily_market_pipeline.py::build_market_step()` 传入目标日前 10 自然日至目标日；`main()` 在采集步骤返回错误时停止，随后检查缺口并提示补采、只让有目标日行情的证券进入下游，`market_date_issue()` 对全局三轨集合及 OHLC 再检查。B01 提供结果，B10 定义整体每日编排，不在此虚构所有错误均可继续。
- `src/pattern_detection/9-形态选股雷达.py::batch_load_recent(days_back=120, end_date=None)` 使用前复权 OHLCV，最多 120 根，至少 60 根且末日为目标日；`10-MACD全市场扫描选股.py` 同名加载器最少 55 根。日常 10 自然日更新与首次准备 120 根窗口是不同事情。

**现状与风险：** 本项目 `src/quant_sys/stock_publish.py::publish_stock_day` 仅处理一天，`pipeline.py::ingest_price_window` 可处理多日但使用批次全量质量门禁，`projection.py::project_prices` 需要逐日和锚点因子；不能假设它们已实现本卡的逐证券部分成功。旧三轨、已有 release 不变量与本卡的逐证券保存需在实现前做兼容测试，不能覆盖已发布数据或通过删测试绕过。ETF 单位不能复制股票；日历开市不意味着某证券在市或交易；调整因子变化可能影响窗口内更早数据。

## 3. 前置条件与停机准则

- 离线测试使用合成行情、可控日历/证券事实及临时存储，不加载 `.env`。真实验证仅有限证券和日期，并使用独立新库；凭据只通过环境变量或忽略的本地文件提供。
- 日常范围来自独立新库中由 TuShare 证券资料建立的本地名单；若名单不存在或无法判断资产类别，返回 `universe_unavailable`，提示先准备名单或显式传入有限证券，不能静默把空名单当成功。名单的完整性与点时状态不能由当日行情响应反推。
- 日期无法判定为交易日、供应商权限失败、数据契约漂移或无法证明范围时报告失败/未核验；空响应不自动判定停牌。潜在凭据泄露或误指旧库立即停机。

## 4. 依赖与被依赖

| 依赖或产物 | 来源 | 本卡处理 / 消费方 |
| --- | --- | --- |
| 股票/ETF 资料、交易日历、日线及复权因子 | TuShare 兼容服务与独立新库 | 品种分别核验权限、单位与历史；既有资料不可用时说明原因 |
| 已有可用行情 | 独立新库 | 作为增量更新、读取窗口和缺口补采依据，不访问旧库 |
| 前复权历史、准备状态与缺口 | B01 | B02/B03；板块与 MACD 池是否能直接复用须另查消费者 |

## 5. 功能与交互

### 5.1 从日常更新到补采：合成例子

假设新库内 A 股名单含 `600000.SH`、`000001.SZ`，操作者指定目标日 `2025-10-30` 并运行日常更新，不填代码和起始日。按旧 `8-原始行情与复权数据采集.py::build_parser()` 与 `run_daily_market_pipeline.py::build_market_step()` 的默认回看，系统计划范围为 `2025-10-20` 至 `2025-10-30`。下表仅展示两根合成数据，不代表完整期间和真实行情：

| 证券 | 日期 | 原始开/高/低/收 | 成交量（手） | 成交额（千元） | 复权因子 |
| --- | --- | --- | --- | --- | --- |
| `600000.SH` | 2025-10-29 | 10/11/9/10 | 100 | 100 | 1 |
| `600000.SH` | 2025-10-30 | 20/22/18/20 | 200 | 400 | 2 |
| `000001.SZ` | 2025-10-30 | 无返回 | — | — | — |

假设交易日历/证券状态与其余日期事实均已验证，首只证券窗口有效，目标日因子为 2，则两日 qfq 收盘分别为 `10×1/2=5`、`20×2/2=20`，金额分别为 `100000`、`400000` 元。`000001.SZ` 只因目标日无返回列入“待补”，**不能判为停牌**。返回示意：`status='partial'`、`prepared_codes=('600000.SH',)`、`missing_target_codes=('000001.SZ',)`、`coverage_complete=False`。有效证券可在通过每证券校验和全局一致性检查后供下游使用；B01 不运行扫描，也不假定两根演示数据足够 60/55 根预热。

稍后对相同目标日选择“补采缺口”，仅重新请求 `000001.SZ`；若取得有效数据则写入并更新缺口，已有 `600000.SH` 不重写成重复记录。首次历史准备需要显式设定有限日期及证券范围；10 天增量不保证自动填满 120 根。

```text
操作者 → 日常更新（目标日可选）→ 新库证券名单 + 交易日历 + 近10自然日
       → TuShare日线/因子 → 逐证券检查与保存 → 已准备 / 待补 / 错误
       → 操作者稍后补采待补证券；下游扫描由其他切片执行
```

### 5.2 三段式处理

```text
# 业务意图 → 系统上下文
target = 指定目标日，否则上海时区当天；确认该日为交易日
codes = 显式证券或独立新库的同类证券名单；补采时取目标日缺口清单
start = 显式起日或 target 前 10 个自然日；检查授权范围
# 处理
按品种获取日线与因子；逐证券验证日期、字段、OHLC、单位和复权
目标日无行 → 待补（有独立停牌证据另附说明）；单证券错误 → 错误清单
只对完整可用的单证券数据执行原子保存；全局结构错误/权限失败 → 失败并保留旧数据
因子或基准变化 → 检查此前受影响窗口，未完成一致刷新时不将混合口径窗口供扫描
# 输出与溯源
返回完整 / 部分 / 失败、逐证券准备/待补/错误、范围和覆盖是否可确认
记录目标日、实际日期范围、数据源与复权基准；不泄露凭据
```

单证券事务或等价安全边界保护该证券的旧可用数据；全局错误不能将新批次冒充完整。对于部分成功，可用证券与失败清单同时可见；下游是否继续由 B10 的旧流程兼容规则决定。状态 `partial` 不等于全市场成功。

## 6. 接口与契约

以下是目标业务契约，非当前已实现 API。用户不填写内部标识、因子锚点或发布指针。

### 输入 A：操作者业务选择

| 字段 | 类型 | 必填 | 例子与含义 | 默认与约束 |
| --- | --- | :---: | --- | --- |
| `asset_type` | `Literal['a_share','exchange_etf']` | 是 | `a_share`；指定本次类别 | 一次一种；ETF 不是全部基金。 |
| `operation` | `Literal['daily_update','retry_missing','bounded_history']` | 否 | `daily_update` 日常更新 | 默认 `daily_update`；首次历史使用 `bounded_history`，补缺使用 `retry_missing`。 |
| `target_date` | `Optional[date]` | 否 | `2025-10-30` | 缺省为上海时区当天，需验证为交易日；非交易日明确失败，不悄悄换日。 |
| `security_codes` | `Optional[tuple[str, ...]]` | 否 | `('600000.SH',)` | 日常缺省使用新库同类名单；有值为显式有限范围；补采由缺口清单决定，不能与显式代码同时给定。 |
| `history_start_date` | `Optional[date]` | 否 | `2025-10-01` | 日常/补采缺省为目标日前 10 自然日；`bounded_history` 必填且必须同时指定有限代码，不能晚于目标日。 |

### 输入 B：系统自动衍生的执行信息

| 字段 | 类型 | 来源与例子 | 规则 |
| --- | --- | --- | --- |
| `resolved_target_date` | `date` | 输入日期或上海时区当天 | 明确传给每一步；不得以旧库最大日期隐式替换。 |
| `selected_codes` | `tuple[str, ...]` | 显式代码、新库名单或目标日缺口 | 非空、去重、带交易所后缀；空的补采清单为无需补采而非失败。 |
| `start_date` | `date` | 操作者起始日或目标日前 10 自然日 | 不得凭返回数据扩大范围；实际请求须有界。 |
| `adjustment_reference_date` | `date` | `resolved_target_date` | qfq 基准，缺因子或无法证明旧窗口一致时不可供扫描。 |
| `coverage_basis` | `Literal['verified','unverified']` | 日历与独立证券状态证据 | 状态不可证实时明确 `unverified`，不得标全市场完整；不强求每一开市日均为交易。 |
| `run_id` | `str` | 系统生成 | 仅供定位运行；用户不输入。 |

### 输出 A：行情准备结果

| 字段 | 类型 | 示例 | 业务保证 |
| --- | --- | --- | --- |
| `status` | `Literal['success','partial','failed','nothing_to_retry']` | `partial` | 成功指所选范围无已知缺口且覆盖已核验；部分指有可用证券及未完成项；失败指无可用新结果或全局门禁失败。 |
| `prepared_codes` | `tuple[str, ...]` | `('600000.SH',)` | 本次安全保存且目标日可读取的证券；全局失败时为空。 |
| `missing_target_codes` | `tuple[str, ...]` | `('000001.SZ',)` | 目标日未得到有效行情；不自动解释为停牌。 |
| `errors` | `tuple[SecurityProblem, ...]` | `SecurityProblem('000002.SZ','invalid_bar')` | 逐证券稳定错误代码；全局问题使用 `security_code=None`；不含供应商原文或凭据。 |
| `coverage_complete` | `bool` | `False` | 仅当范围和状态证据充分且无未解释缺口时为真；有限范围完整不等于全市场完整。 |
| `confirmed_suspensions` | `tuple[tuple[str, str], ...]` | `(('000001.SZ', 'tushare_compatible:suspend_d'),)` | 用户确认新增的可空字段；只列有独立全天停牌证据的证券和来源，仍保留待补记录；未知、权限不足或日内停牌不得推断为全天停牌。 |

### 输出 B：可追溯信息

| 字段 | 类型 | 示例 | 约束 |
| --- | --- | --- | --- |
| `target_date`, `start_date` | `date` | `2025-10-30`, `2025-10-20` | 实际处理日期；调用与输出一致。 |
| `asset_type`, `scope` | 枚举 | `a_share`, `local_universe` | `scope` 为 `local_universe`、`explicit_subset` 或 `missing_subset`，不冒称全市场。 |
| `data_source`, `run_id` | `str` | `tushare_compatible`, `run-001` | 不包含凭据或完整认证 URL。 |

### 强类型目标签名

```python
from dataclasses import dataclass
from datetime import date
from typing import Literal

AssetType = Literal['a_share', 'exchange_etf']
Operation = Literal['daily_update', 'retry_missing', 'bounded_history']
Scope = Literal['local_universe', 'explicit_subset', 'missing_subset']
Status = Literal['success', 'partial', 'failed', 'nothing_to_retry']
ProblemCode = Literal['universe_unavailable', 'non_trading_day', 'permission_denied',
                      'schema_mismatch', 'invalid_bar', 'missing_factor',
                      'truncated_response', 'storage_failure', 'coverage_unverified',
                      'source_failure']

@dataclass(frozen=True)
class PrepareMarketHistory:
    asset_type: AssetType
    operation: Operation = 'daily_update'
    target_date: date | None = None
    security_codes: tuple[str, ...] | None = None
    history_start_date: date | None = None

@dataclass(frozen=True)
class SecurityProblem:
    security_code: str | None
    code: ProblemCode

@dataclass(frozen=True)
class MarketPreparationResult:
    status: Status
    prepared_codes: tuple[str, ...]
    missing_target_codes: tuple[str, ...]
    errors: tuple[SecurityProblem, ...]
    coverage_complete: bool
    target_date: date
    start_date: date
    asset_type: AssetType
    scope: Scope
    data_source: str
    run_id: str
    confirmed_suspensions: tuple[tuple[str, str], ...] = ()

def prepare_market_history(
    request: PrepareMarketHistory, source: MarketHistorySource
) -> MarketPreparationResult: ...
```

`source: MarketHistorySource` 是由 CLI/应用装配的内部数据访问依赖（协议见 `src/quant_sys/scanner_market_data.py`），不属于操作者输入。此处同步已经使用和测试的依赖注入签名，不新增用户参数。

扫描器通过既有数据访问入口读取已保存的前复权 OHLCV；其固定签名和表映射须与 B02/B03 旧消费者共同核验，本卡不虚构已实现读取接口。目标日期无法解析时可抛 `ValueError('invalid_request')`，不写入数据；其余可判定业务失败使用结果中的稳定代码。

`source_failure` 表示无法可靠细分的供应商或网络失败；不能在缺乏证据时将其归类为 `permission_denied`，也不得返回供应商原始报错。

## 7. 字段与规则

- 股票 `daily` 成交量以手、成交额由千元转元；ETF 和申万单位分别核验。输入非法代码、倒序日期、`bounded_history` 缺代码或起日均拒绝，不产生网络/写入。
- 以前复权为例，`qfq(d)=raw(d)×factor(d)/factor(target)`，使用 Decimal；使用 SDK 复权或已有投影时，必须按样本对照锚点与算法，不能假定等价。前复权因子变化时旧窗口需要一致更新，不能拼混不同基准。
- 重复请求相同证券、日期和口径不重复新增；已修订数据仅在校验完整后以兼容已有存储不变量的方式更新可读结果，失败仍能读取此前数据。是否复用不可变 release 由实现兼容审查决定。
- `success` 要求本次所选范围无未解释缺口且 `coverage_basis='verified'`；有已确认停牌时应保留独立证据并注明，不构成目标日可扫描证券。证券状态/日历证据不足：有可用证券时 `partial` 且 `coverage_complete=False`，无可用证券时 `failed`。`nothing_to_retry` 只用于已有可靠缺口清单为空；清单不可得返回失败。
- 相同请求若部分证券缺日，保留已通过证券；权限、响应结构整体漂移、日历不可得、存储全局故障或全局一致性失败为 `failed`。成功证券的保存隔离与全局读取安全均须离线测试。

## 8. 验收标准和必须测试

实施时执行 `.venv/bin/pytest -q tests/test_scanner_market_data.py`、`.venv/bin/pytest -q`、`.venv/bin/ruff check src tests` 和 `.venv/bin/ruff format --check src tests`。

1. 给定第 5 节的两证券合成数据，第一只成功、第二只缺目标日 → `partial`，两者分别在已准备/待补清单；前复权收盘 5、20，金额 100000、400000 元，旧数据不污染。
2. 给定上述缺口 → 补采只请求待补证券；无缺口返回 `nothing_to_retry`；补采失败不删除既有有效记录。
3. 给定空响应、缺因子、错误 OHLC、重复或满页截断 → 明确对应缺失或错误，不能默认为停牌；全局结构、权限和存储失败不伪报成功。
4. 给定因子修订或基准变更 → 不可读取跨基准混合的完整窗口；重跑无重复，更新失败保留上一可用数据。
5. 给定上市前、确证停牌和状态不可证实的样本 → 分别报告证据/待补/覆盖未核验，不用当日行情反推历史完整；目标日停牌不产生当日可扫描窗口。
6. 证据不足、空名单、非交易日及无凭据的离线测试分别有明确结果；真实接口、MySQL 和全市场能力另列，不能由 Mock 代替。

## 9. 边界与停止条件

不实现扫描算法、板块页面、每日总编排或定时任务，不全量历史回补，不写旧库，不引入交易策略。有限验证可用显式证券和日期；日常目标支持新库证券名单，但不声称名单或历史已真实验收。用户不输入任务键、发布指针或复权因子。

## 10. 需求内专属 Harness

`tests/fixtures/scanner_market_data.json` 使用第 5 节合成数据；Mock 日历、名单、日线/因子、缺口与存储失败，临时 SQLite 或等价测试适配验证逐证券保存及全局一致性。保护 `tests/test_storage.py`、`tests/test_projection.py` 的既有断言；真实接口和 MySQL opt-in 分开记录。执行实施指引第 4.3 节适用且已配置的门禁；Python 类型检查、自动分层及完整业务端到端未配置时标注 NOT_CONFIGURED，不作为本卡交付前置条件。

## 11. 交付物清单

2026-11-07 收尾核对：以下补全已授权且已落盘的 B01 实施范围，不新增业务能力，不修改第 8 节断言；对应 tasks 已在此前持续实施时记录。迁移仅用于独立新库，用户已应用；既有公共存储、投影、黄金测试和依赖锁仍是保护基线。

| 交付文件（逐路径白名单） | 职责 | 对应任务 |
| --- | --- | --- |
| `src/quant_sys/scanner_market_data.py` | 请求、结果、逐证券编排和失败处理 | T003–T005、T008、T011 |
| `src/quant_sys/scanner_market_source.py` | 日线/因子、三轨发布、持久缺口与本地名单 | T006、T008、T011 |
| `src/quant_sys/market_prepare_cli.py` | 名单刷新、有限历史、日常更新与补采 | T006 |
| `src/quant_sys/cli.py` | 注册行情准备与名单命令 | T006 |
| `src/quant_sys/transport.py` | 请求计数及重试预算 | T006 |
| `src/quant_sys/scanner_cli.py` | 消费端兼容：只扫描已准备证券，不误用参考名单 | T006 |
| `sql/002_scanner_gaps.mysql.sql` | 新增独立缺口迁移 | T008 |
| `sql/003_scanner_universe.mysql.sql` | 新增独立证券名单迁移 | T006 |
| `tests/test_scanner_market_data.py` | 请求、部分成功、补采、全局错误 | T003、T004、T007、T009 |
| `tests/test_scanner_market_source.py` | 三轨、事务、缺口、历史修订、证券状态与跨连接补采 | T009、T010、T015 |
| `tests/test_market_prepare_cli.py` | 入口、名单分区、资源预算与大名单模拟 | T006、T013 |
| `tests/test_mysql_scanner_source_integration.py` | 独立 MySQL opt-in 事务、缺口和名单验证 | T013 |
| `tests/fixtures/scanner_market_data.json` | 原料卡两证券合成行情和因子 | T002 |
| `README.md` | 本地运行、名单和部分覆盖说明 | T006 |
| `specs/001-prepare-scanner-market-data/spec.md` | 用户场景、澄清和可观察验收 | T001 |
| `specs/001-prepare-scanner-market-data/plan.md` | 实施边界和依赖 | T001 |
| `specs/001-prepare-scanner-market-data/research.md` | 设计依据 | T001 |
| `specs/001-prepare-scanner-market-data/data-model.md` | 模型与字段 | T003 |
| `specs/001-prepare-scanner-market-data/contracts/prepare-market.md` | 切片契约 | T003 |
| `specs/001-prepare-scanner-market-data/quickstart.md` | 可执行验证命令 | T013 |
| `specs/001-prepare-scanner-market-data/checklists/requirements.md` | 规格自检 | T001 |
| `specs/001-prepare-scanner-market-data/tasks.md` | 串行任务及本表映射 | T016 |
| `docs/raw-materials/b01-prepare-scanner-market-data.md` | 本卡清单校准及交付状态 | T016 |
| `docs/raw-materials/README.md` | 路线图中的 B01 状态和下游入口 | T016 |
| `docs/reports/B01-acceptance-report.md` | 当前六项证据及原有验收历史 | T012、T016 |
| `docs/STATUS.md` | 实测进度、限制和下一步 | T014、T016 |
| `docs/session-handoff.md` | 会话交接及下一条安全动作 | T014、T016 |

`tests/test_scanner_end_to_end.py` 是复用的下游消费回归，不作为本次新增产物；`tests/test_mysql_integration.py` 等保护测试仅执行，不修改。上述清单不授权修改 `storage.py`、`storage_mysql.py`、`projection.py`、已有 `sql/001*`、公共契约、CI 或依赖锁；后续确需修改时仍按实施指引说明影响并取得授权。

# Implementation Plan: C06-M02 按每日上市区间校正成员统计

**Branch**: `reinit/legacy-akshare-baseline` | **Date**: 2026-11-25 | **Spec**: [spec.md](spec.md)
**Input**: [原料卡](../../docs/raw-materials/c06-m02-reconcile-listed-sector-members.md)。状态：用户任务审阅后已完成analyze、实施和验收；功能PASS、数据覆盖PARTIAL。

## Summary

读取C05行业区间与一次批量上市证据，按每个交易日求交；复用现有成员统计，缺行情仍保留分母。修复默认preview；显式execute验证成功预览与当前数据一致后，仅对现有同源行进行8列UPDATE，单事务完整回读。两条正常TuShare执行入口共享过滤，AKShare基线保持。

## Technical Context

**Language/Version**: Python >=3.11.5,<3.12，来自pyproject.toml；实施前核实.venv实际版本。
**Primary Dependencies**: 既有httpx/PyMySQL/python-dotenv与stdlib dataclasses/date/Decimal/json/hashlib；不新增依赖或修改锁。
**Storage**: 四张既有MySQL业务表，DDL沿卡§7.1；本地忽略outputs冻结证据和运行审计。
**Testing**: pytest离线默认、显式mysql marker/C01_RUN_MYSQL、Ruff check/format与diff检查；不复用历史通过数。
**Target Platform**: 本机macOS手工CLI。
**Project Type**: Python业务服务及CLI维护切片。
**Performance Goals**: 上市参考每批最多9逻辑请求/27实际尝试，preview/修复execute为0源请求；无逐证券日网络请求，不承诺未经实测的运行时长。
**Constraints**: 共享200次/分钟，现transport本地文件锁0.4s、业务429退避60s、最多3次尝试；日志脱敏，配置只读忽略文件/环境，不输出值。
**Scale/Scope**: 固定2026-11-19及61交易日、31+134目录，目录日上限10065；实际既有行执行前核对，不硬编码9455为成功数。

## Constitution Check

`.specify/memory/constitution.md`在重初始化中已删除，不恢复旧治理。采用AGENTS、PROJECT_BRIEF、TechnicalSolution§2/3/4/5/6和原卡§3.1。H0实读现有源码和SQL：_members_for_industry、_window_members、_load_sector_window_inputs、_prepare_tushare、_collect_sector_window_rows、compute_member_statistics、SectorWindowBackfillCommand与TushareTransport.request均存在。物理存在不证明运行通过。

设计前后均核对：旧表/字段优先、直接源、逐日历史成员、缺失不补0、失败保旧/幂等、固定库隔离、共享预算、股票/ETF/三轨及页面不删、默认离线、固定有限范围、凭据/用户工作区保护；全部有tasks覆盖，无拟调整架构决定或申请例外。

保留既有脏分支是用户保护规则的落实，禁止清理/切换。显式 `SPECIFY_FEATURE_DIRECTORY=specs/009-reconcile-listed-sector-members SPECIFY_FEATURE_NO_PERSIST=1` 调用流程；保持feature.json指向008。SpecKit JSON的BRANCH为feature回退标识，并非实际git切换。extensions.yml缺失，无注册钩子。

## Project Structure

流程文档位于本目录：spec.md、plan.md、research.md、data-model.md、contracts/stock-listing-and-recalculation.md、quickstart.md、checklists/requirements.md、tasks.md。另更新docs/STATUS.md。

### Source Code (repository root)

| 层/职责 | 白名单文件 |
|---|---|
| 上市事实模型、批量参考适配、纯日期判断 | src/data_ingestion/stock_listing_source.py |
| 内部参数推导、共享过滤、预览/重算/事务、异常审计 | src/morning_conference/sector_rotation/sector_market_data.py |
| 操作者三模式CLI | scripts/recalculate_c06_sector_members.py |
| 真实加载的61日和66只回归样本 | tests/fixtures/c06/listed_membership_intervals.json |
| 参考/纯日期Harness | tests/data_ingestion/test_stock_listing_source.py |
| 重算/CLI/失败Harness | tests/morning_conference/test_sector_member_recalculation.py |
| 普通正式入口回归 | tests/morning_conference/test_sector_market_data.py |
| 窗口正式入口回归 | tests/morning_conference/test_sector_windows.py |
| 隔离MySQL物理SQL验证 | tests/integration/test_sector_member_recalculation_mysql.py |
| 六证据与差异/限制报告 | docs/reports/C06-M02-listed-members-acceptance.md |

### Phase 0: 来源实施前门禁

先只读核实全部实际使用的stock_basic请求形式、字段/交易所/日期/空响应和页满边界。6个L/D逻辑请求，只有缺代码时对相关交易所补P，最多9/27。必须取得delist_date为停止上市生效日的明确说明与真实边界样本证据，行情空缺不能代替。若不成立停止正式写；未验证服务契约时只可做调研/文档，不编业务adapter。不能从已有D清单推论L/P能力。该门禁规划时NOT_RUN；当前已完成实际所需L/D及日期语义样本核验，P未使用，详见验收报告。

### Phase 1: 参数升格与一致的有效成员

Command只接操作者目标日和execute；内部推导两层目录、61个qfq交易日/必要前一日、最新每L2源观察批次、窗口相交历史成员、全部相关证券、冻结上市证据与输入指纹。验证31/134与固定日期、现存同源完整窗口、无键/来源冲突；10个无行业行情目录留缺口。qfq读取参与统计和质量检查所需列，不因旧loader当前仅选价格就忽略质量元数据。

先按原行业区间取当日候选，一级并集去重，再调用共享is_listed_on过滤。正常TuShare与窗口执行均按整批所需代码获取一次证据；所有未知区间先于任何业务写入失败。现preview不加来源IO。AKShare不接adapter。

### Phase 2: 冻结证据与默认preview

刷新按卡§6.3验证完整参考，保存原始事实、观察时间、请求计数与指纹；成功刷新使旧preview失效。preview只读一致SQL快照和冻结证据，按逐行业日复算旧/新8列，保存逐证券区间/排除/缺行情审计和所有输入指纹。指纹须确定性序列化NULL、Decimal、日期、排序及规则版本，覆盖目录、最新成员批次及源观察、全部使用qfq字段/质量、行业26列/键、上市证据内容；不只存行数。

保留missing previous close、membership_observed_after_target、801992等partial理由；零成员计数0、领涨NULL、ratio NULL/partial。不得只因涨到100%升级完整。readiness复用旧算法，另报告完整目录分母，不顺带修算法。

### Phase 3: 锁定、8列更新与全量回读

execute必须读取成功preview；建立明确隔离级别与事务，锁目标行及计算涉及的源范围/快照，校验全部指纹与实际行键集合一致。目录/成员/qfq并发变化也必须可检测或被锁阻止，不能只锁目标行后使用不可重复读源。按稳定锁序避免相互锁等待；证据文件在写前再校验冻结内容。

预检top_stock_name非空且top_stock代码变化时失败。构造只有8个SET列的显式UPDATE，WHERE绑定完整原身份/分类/来源/日期并限制现有行；禁止调用_persist_rows或插入。完整26列逐键回读，对8列验证目标值，对18列验证原值，验证键集合、行数与源表事实保持。任何异常rollback；幂等时影响行数0允许，以回读证明成功。成功commit后才报written；输出审计若失败不得误报数据库未提交，须明确提交与审计状态供复核。

### Phase 4: Harness与DoD

测试先行：完整fixture与来源/区间负例 → adapter；预览/统计负例 → 服务；MySQL/事务负例 → narrow UPDATE；两个入口回归 → 接入。fixture必须真的被测试读取，含61日历、两层例、当前D的窗口内有效期和66只日期对照。默认IO拦截；显式MySQL测试物理断言ai_quant_sys_tushare_test，只清本测试对象，已有对象不得误删。

按原卡§8执行专项、固定测试库真实SQL、全部默认离线、8个Python白名单文件Ruff与format、diff检查。全局已知旧builder lint/format问题单列，不改固定blob、不伪称全局绿；适用门禁失败不能宣称完成。无配置类型/构建门禁标NOT_CONFIGURED。正式有限步骤为核实来源→冻结→preview→审阅差异→显式execute→完整回读，具体授权与环境审批在执行阶段落实。六证据报告分别判功能和数据覆盖，不预设124全合格；无C07动作。

## Complexity Tracking

无新增依赖、业务表、平台层或架构例外。维护沿现有服务落位；完整四表DDL/字段字典以原卡§7.1与现SQL为物理验收契约，不在本阶段应用DDL。

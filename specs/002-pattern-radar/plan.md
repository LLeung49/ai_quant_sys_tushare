# Implementation Plan: B02 迁移形态选股雷达

**Branch**: `feat/b02-pattern-radar` | **Date**: 2026-11-07 | **Spec**: [spec.md](spec.md)
**Input**: 已确认 B02 卡及固定旧版，只补现有实现缺口。

## Summary

复用现有 `pattern_radar.py` 的计算与候选组装，依赖 B01 的目标日 qfq 窗口；补足独立 fixture、边界矩阵、兼容名称过滤和终端明细。先测试后修复，不新建行情体系或重写旧算法。当前约 200 组合成摘要回归已存在，保持不变。

## Technical Context

**Language/Version**: Python 3.11（uv 锁定）。
**Primary Dependencies**: 已有 NumPy 2.4.6 / TA-Lib 0.6.8，CSV 使用标准库；不新增依赖。
**Storage**: 读取 B01 新库；默认临时 SQLite/假源；只写用户指定目录的候选 CSV。
**Testing**: pytest、Ruff；原料卡专属 fixture 和新增 CLI 测试，加既有算法摘要/扫描消费者回归。
**Target Platform**: Mac arm64，本地中文 CLI。
**Project Type**: 库服务 + 中文兼容入口。
**Performance Goals**: 每证券最多读取 120 根；不虚构全市场耗时或吞吐承诺。
**Constraints**: 默认离线无凭据；保护既有黄金摘要、B01 存储/投影/公共模型、CI 和依赖；本卡不直接请求 TuShare。
**Scale/Scope**: 有限股票/场内 ETF 扫描，读取本地已准备范围；真实全市场和历史状态未验。

## Constitution Check

设计前：保留旧工作流、代码只读核验、独立新库、安全失败、离线证据、uv 和个人本机尺度均符合宪章；无新增基础设施。开始本轮已建立项目基线 `6646539`，业务目录跟踪后干净；工具目录未纳入。

设计后：变更限制在卡片第 11 节；共有窗口/CLI 同时被 B03 消费，必须运行 B01–B03 已有全部测试，不修改保护存储或摘要。后续若必需修改保护基线则停受影响工作。无业务澄清问题；新任务清单按 numi-slice-dev 阶段五等待审核，不提前编码。

## Phase 0: Research Decisions

固定旧源码 commit `bb0f96d493f6634a08a21750d96bcdd606231926`，本轮重新只读取得，SHA-256 `177aec1acb0bf5b209e5bc83d40faca0cdd6894ab5d1de3cd8e2c8908c018407`。完整决策、差异、限制见 [research.md](research.md)。没有待选框架/新技术或需研究代理解决的未知，不生成额外并行工作。

## Phase 1: Design & Contracts

- [data-model.md](data-model.md)：保留现有请求/结果；补记中间信号的价格与展示字段，用户输入不包含 source、内部发布键或因子。
- [contracts/pattern-radar.md](contracts/pattern-radar.md)：实际服务、中文命令、文件和读取协议；无供应商调用。
- [quickstart.md](quickstart.md)：离线验证命令与期望行为；未执行的新验收一律 NOT_RUN。

## Project Structure

### Documentation (this feature)

`specs/002-pattern-radar/{spec,plan,research,data-model,quickstart,tasks}.md`、`checklists/requirements.md`、`contracts/pattern-radar.md`。

### Source Code (repository root)

- `src/quant_sys/pattern_radar.py`：保留 MACD/背离/形态；对照旧 `_is_tradable` 只过滤 `ST`/`st`，不要用 lower() 扩大混合大小写匹配；补必要的显示字段和类型约束。
- `src/quant_sys/scanner_windows.py`：复用 60/120 根、目标日、类别和名称检查，仅修复有失败证据的窗口问题；B03 兼容验证必需。
- `src/quant_sys/scanner_cli.py`：pattern 分支恢复旧分组、明细及统计；保持 macd 分支；文件写入失败安全报错。
- `src/pattern_detection/9-形态选股雷达.py`：保持薄入口、运行 installed package；不得加入 sys.path 注入。
- `tests/test_pattern_radar.py`、`tests/test_pattern_radar_cli.py`、`tests/fixtures/pattern_radar_bars.json`：新边界/fixture/终端测试；旧黄金摘要只运行。

**Structure Decision**: 保持当前 src 布局和统一读取，新增测试文件而不另建计算服务或采集层；若抽出原 `scan_bullish_patterns`，其签名与默认阈值按旧函数，不增加无业务用途的类型。

## Implementation & Review

先 US1 算法/数据边界，再 US2 CSV，最后 US3 中文展示；任务明细由 tasks.md 承接。重点核对：5% 的严格边界、未命中/不能计算区分、ST/st 语义、A/B/C 过滤和排序、显示统计不被 CSV 过滤篡改、共享 CLI 不回归 B03。

## Complexity Tracking

无宪章例外，无新增依赖/数据库表/框架。真实大范围、权限和数据许可只列外部未验，不能由 B02 自动化宣称已通过。

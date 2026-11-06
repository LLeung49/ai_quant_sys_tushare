# Implementation Plan: B01 准备扫描所需行情

**Branch**: `feat/b01-scanner-market-data` | **Date**: 2026-11-06 | **Spec**: [spec.md](spec.md)

## Summary

以已确认的 B01 原料卡为依据，核对现有数据准备编排、TuShare 适配和存储实现，补齐离线验收缺口。有限真实验证与全市场目标分开，不能因有限样本成功而标记覆盖完整。

## Technical Context

**Language/Version**: Python 3.11；**Primary Dependencies**: uv 锁定依赖；**Storage**: 独立 MySQL，测试用 SQLite/Mock；**Testing**: pytest、Ruff；**Target Platform**: Mac；**Project Type**: 手动 CLI 与本地服务。

**Performance Goals**: 不虚构吞吐量目标；日常范围应支持本地名单，真实规模和权限待有限实证。**Constraints**: 默认离线，无全量历史下载，受保护契约不擅改。**Scale/Scope**: A 股与场内 ETF；实际授权验证为有限证券和日期。

## Constitution Check

已核对旧版迁移、数据口径、安全、离线测试和简洁性。原料卡不授予修改保护文件；测试不得削弱。ETF 单位与授权、覆盖及停牌事实无法假定，需标记未核验。设计后重新核对同样成立。

## Project Structure

### Documentation (this feature)

`spec.md`、`research.md`、`data-model.md`、`contracts/`、`quickstart.md`、`tasks.md`。

### Source Code (repository root)

`src/quant_sys/scanner_market_data.py`、现有 `scanner_market_source.py` 与 `market_prepare_cli.py`；测试位于 `tests/`。原料卡第 11 节已逐项列出源码、入口适配、独立迁移、测试、Spec Kit 文档及六项证据报告；与 tasks 对齐。受保护存储、投影及公共契约不列为默认修改对象。

**Structure Decision**: 复用现有分层及服务，不引入额外基础设施。

## Complexity Tracking

无拟新增基础设施。已有发布事务与既有下游兼容须通过测试审查，未证明通过前不得宣称交付。

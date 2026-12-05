# C11 只读板块机会实施计划

## 概述

在已有 C07/C08 成功截面上按需计算机会，并由旧 `/api/v1/sector-rotation/research/opportunities` 路径提供 GET 查询。用户明确取消研究快照表和任何写接口，允许合并规则模块；正式验收仅只读 2026-12-01 至 12-03 的现有数据。

## 技术上下文与门禁

Python 使用现有 `.venv`、FastAPI、PyMySQL 及已有快照 repository；无新增外部依赖或前端包。固定旧提交 `bb0f96d493f6634a08a21750d96bcdd606231926` 的 `labels.py`、`rules.py`、`confidence.py` 为离线基准，不读取旧数据库、不拉真实 AKShare。仅查询同源、同日期和层级的成功运行；测试默认 mock，真实只读连接的正式库用途明确为有限验收，不执行任何写语句。

显式 `SPECIFY_FEATURE_DIRECTORY=specs/c11-build-sector-opportunities`、`SPECIFY_FEATURE_NO_PERSIST=1`；无 `.specify/extensions.yml` 或项目 constitution 文件。C07/C08 的代码、DDL 和仓库接口已物理核对；现有中期 repository 以 run_id 成功关联，实施时须附加日期、层级、模型与来源的一致性核验，不能单凭 run_id 推测。

## 落位

1. `tests/fixtures/c11/legacy_rules.py` 固定旧纯函数及来源标识，编写旧/新同输入对照先行；`src/morning_conference/sector_rotation2/sector_opportunities.py` 集中有限枚举、旧纯规则和只读组合，避免七个小模块。
2. 在 `src/morning_conference/sector_rotation2/api/repository.py` 复用/扩展只读查询；单次计算使用一致读取边界，按日期、层级、来源、模型及成功日志核验各行。C07 v1 与 C08 TuShare `v2_short_term_pit_v1` / 基线 `v2_short_term` 严格隔离。
3. 在 `api/research_router.py` 和 `api/router.py` 仅挂机会 GET，使用已有错误处理；没有事务写入、schema、CLI 调度、POST 或持久化 ID。返回项目级和逐行业可用性、来源模型及 run ID，缺数不是 none。
4. API 不伪造旧实体 `id`、`snapshot_mode` 等字段。当前 `web/src/features/legacy-sector-rotation/research-cockpit/api.ts` 需要这些字段，不能当成现成兼容客户端；不改页面、不宣布 C14 已交付。
5. 单测/接口 mock 验证风险优先、真实空标签、未运行/无行/不合格、partial、非有限与重复身份；只读测试拒绝写 SQL 和未授权 POST，数据库异常与业务空结果分开。
6. 后续实施时，对正式库仅以只读方式检查 2026-12-01–03、层级 1/2 的既有事实与 API 结果，记录数量和限制；不得建表、写日志、修改数据、联网或补数。缺失则记录受限，不合成数据。

## 质量门禁与验收

固定旧纯函数同输入逐项比较，先测试再实现；按数据量纲、无效输入、时点错配和旧短期模型变化设计反例。默认 `.venv/bin/pytest -q`；真实数据验收与离线成绩分开记录。相应材料见 `research.md`、`data-model.md`、`contracts/api.md`、`quickstart.md`。计划阶段未运行实现或验收。

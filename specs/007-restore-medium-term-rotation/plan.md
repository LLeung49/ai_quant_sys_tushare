# C07 实施计划

## 技术栈与前置

Python 3.11、Pandas、PyMySQL、pytest/Ruff；拟增加 FastAPI/uvicorn 以承载固定旧 REST 契约。Web 使用最小 React 19 + TypeScript + Vite，不恢复旧页面中属于 C08-C10 的依赖。凭据只读环境变量/忽略配置。当前分支保留既有重初始化改动，不切换或清理工作树。

## 模块落位

- medium_term_rotation.py：集中固定旧 v1 配置、特征、评分、阶段、Lifecycle 和单日编排，避免无授权复制整套旧模块。
- data_loader.py：按来源和日期读取 C06 行业事实，PIT 成员/覆盖 fail closed，禁止 current_mapping 历史回算。
- api/repository.py：只读取 succeeded 快照，提供五个查询。
- api/router.py：FastAPI app/router、响应模型、参数校验和统一错误信封。
- 004 SQL：旧 run_log/snapshot 完整列与来源隔离审计。
- Web：最小中期页面、日期/层级/来源过滤、排名与 Lifecycle 展示；不导入短期、回放播放器或 K 线抽屉。

## 顺序

1. 固定旧 blob、函数、DDL、API 字面量和依赖差异，物理核对正式库表实况。
2. Harness 先行：60 日、多行业、两来源、成员变化、窗口不足、三日两次阶段、Lifecycle、失败保旧。
3. 落 DDL 和数据加载；先 AKShare 隔离基线，再 TuShare 同输入对照。
4. 实现固定 v1 算法、事务快照和运行日志。
5. 实现五个只读 API；再实现最小可构建 Web 页面。
6. 专项、MySQL、全量回归、Ruff/格式、前端 build 和六证据验收。

## Top Gotchas 防护

- 成员时点漂移：查询 PIT 成员；无法证明完整时 coverage_status 非 complete 且不参与排名。
- 来源拼接：所有读取、唯一键、历史和 API 查询都携带 source_stage；跨源请求拒绝。
- 窗口缺行/零值：按有效交易日计数，非有限值和零分母转 NULL/not_available；不填 0。

## 已批准调整

A. 原料卡默认 model_version 已从 medium_term_v1 校正为固定旧版 v1。B. 白名单已增加 pyproject.toml、uv.lock 与最小 Web 构建入口，以提供真实 API 和可构建页面。用户在任务软停点回复“继续”批准这两项调整。


# 项目入口

先完整读取 docs/PROJECT_BRIEF.md，再读 docs/STATUS.md、docs/LEGACY_INVENTORY.md。
范围与安全以任务书为准；进度声明必须有命令与实际结果。

- 第一阶段：MACD 标的池、板块轮动（中期/短期/回放/研究驾驶舱需逐项保留或显式说明依赖），两个中文扫描器。优先复用算法。
- 第二阶段仅预留数据与回测基础，不设计策略。
- 旧仓库固定 commit，只读；不得连接修改旧库。许可确认前不复制分发旧源码。
- 新凭据仅环境变量或忽略的本地文件，禁止复用已泄露 token，禁止输出配置值。
- 默认测试完全离线，无 token/数据库，不得把网络失败当测试成功。
- 未授权不得建远程仓库、push、部署或全量历史下载。

验证：`uv sync --frozen --extra api`；`.venv/bin/pytest -q`；
`.venv/bin/ruff check src tests`；`.venv/bin/ruff format --check src tests`。
CLI：`.venv/bin/quant-sys config-check`；API：`.venv/bin/uvicorn quant_sys.api:app`。
每轮结束更新 docs/STATUS.md 的证据、限制与下一步。

初始化文档链：docs/IndustryResearch.md → docs/DemandAnalysis.md → docs/TechnicalSolution.md → docs/AiProgrammingGuide.md。
任务书定义范围，STATUS记录事实；技术方案的候选接口须在对应切片实现并测试，不视为已有代码。

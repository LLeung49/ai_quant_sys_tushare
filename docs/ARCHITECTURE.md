# 架构与 M0 边界

运行时：Mac arm64 / CPython 3.11.15。src/quant_sys 可安装包，不修改 sys.path。
核心仅标准库；api extra 为 Uvicorn；开发组 pytest/ruff/httpx，精确版本及传递依赖见 uv.lock。
数据依赖 NumPy/Pandas/TA-Lib、MySQL 驱动，回测 Backtrader 均待迁移时单独评估锁定；不装 QMT。
FastAPI 目标保留，但当前缓存缺 cp311 Pydantic Core，M0 用独立 ASGI /health。

目标数据流：受控 HTTP transport → 股票/基金/指数 adapter → canonical → staging/校验 →
版本化价格投影/板块序列 → 指标/扫描/快照 → API → React/TypeScript/Vite。
计算只读统一 repository，指定上海交易日 as-of 逐层传递，不使用主机今日替代交易日。
当前只有 canonical 合成样例、配置 CLI、健康端点；其余均未实现。

未来存储使用独立 MySQL schema，原始响应与批次可追踪；质量门通过后原子发布，失败保留上一版本。
板块自建聚合指数与申万官方指数使用不同 series/version，不拼接。前端保留日期、缺失、失败、过期状态。
前端 M0 仅占位，不提供扫描或轮动假数据。业务迁移 M3–M5。

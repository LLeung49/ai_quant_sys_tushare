# 项目入口

先完整读取docs/PROJECT_BRIEF.md，再读docs/STATUS.md、docs/LEGACY_INVENTORY.md。
用户2026-11-17要求重新初始化，最新任务书优先于保留文档中的历史实现段落。

- 一次一个原子能力：固定旧版源码与最小依赖 → AKShare基线跑通 → TuShare改造与对照验证。
- 必须走numi-atomic-requirements路线图/单卡，再由numi-slice-dev规格、计划、任务审查、实施和验收。不得直接复制开工。
- 保留三个Web标签及其子功能、两个中文扫描器（股票/ETF）、每日入口；驾驶舱只读，财务/Repair Alpha暂不接入。
- 优先旧实际消费表/字段和算法，避免多表平台；TuShare直接数据优先，申万自算链按需替换。
- 旧仓库固定commit只读；用户明确要求本地源码复用，不自动许可公开分发。绝不连接旧库。
- 凭据仅环境变量/忽略本地文件，不输出配置值，不复用泄露token。
- TuShare 中转服务用户提供的限制为每分钟 200 次；在计数口径未确认前，按所有接口和并发进程共享预算保守设计，重试计入次数，遇限流退避，不按官方 500 次/分钟估算。检查实际限流是否已实现，不得把文档要求当作运行保证。
- 默认测试离线，网络失败不是成功；未授权不建远端、push、部署、定时或全量历史下载。
- .restart-backups是已忽略的本地恢复材料，不导入为业务依赖，不提交或分发。

当前无业务代码/新工具链。首卡确定工具链后记录实际验证命令，不运行已归档的quant-sys命令或引用旧测试通过数。
每轮更新docs/STATUS.md的证据、限制与下一步。

初始化文档链：docs/IndustryResearch.md → docs/DemandAnalysis.md → docs/TechnicalSolution.md → docs/AiProgrammingGuide.md。

> 2026-11-17：本文件及M01报告保留为固定旧版功能/依赖事实索引，不是重初始化后的实现或验收。用户已明确要求本地选择性复制；导入须在新原料卡和实施任务审查后按原子能力进行，公开分发权限不作推断。

# 旧项目只读清点

2026-10-29 通过连接的 GitHub fetch 读取 HEAD commit，再使用固定版本 blob URL。
commit：`bb0f96d493f6634a08a21750d96bcdd606231926`（Fix MACD bottom divergence direction）。
tree：`5bf45384f5909c6c7d43326c8fdc83eadf781d66`。二者不同。
[固定版本](https://github.com/LLeung49/ai_quant_sys/tree/bb0f96d493f6634a08a21750d96bcdd606231926)。
命令行 git ls-remote DNS 失败，连接工具成功。未克隆、运行或修改旧项目，未连接数据库。
递归 tree 无 LICENSE 路径；不等于已取得复制分发许可。本轮仅清点，没有复制旧源码。

| 固定版本已读取路径 | 确认的行为 | 建议/尚未验证 |
| --- | --- | --- |
| pyproject.toml | 仅 FastAPI/Uvicorn | 不代表完整依赖 |
| web/package.json | React19、TS5、Vite6、TanStack Query5、ECharts6、klinecharts10、Zod3、lucide、Vitest3 | 沿用 React/Vite 体系，M0 不安装完整业务依赖 |
| src/data_ingestion/market_provider.py | MarketBatch 有 rows_by_mode/provenance/failures/quarantines/gaps；is_complete 仅无 failures、none/front/back 三非空 | 建议强化日期集合、因子与缺口发布检查 |
| src/data_ingestion/market_volume_contract.py | 手=100股，量价关系估计单位，share 转手 HALF_UP 整数 | 新接口不可据此猜单位；保留 Decimal 精度 |
| tests/test_market_volume_contract.py | 手/股转换、100050股取1001手、不可分类抛错 | 已读未运行；不能直接沿用舍入 |
| src/pattern_detection/9-形态选股雷达.py | TA-Lib/NumPy/Pandas、qfq 批量加载、形态与底背离、候选 CSV | M3 复用，默认约120根，需验证预热/as-of |
| src/pattern_detection/10-MACD全市场扫描选股.py | 12/26/9 MACD，MA20量比1.5，近2日金叉，最新/金叉日零轴；qfq SQL、指定end_date；加载至少55根且最新日匹配 | 保留参数；代码前缀分类及9.9%过滤不能代表所有品种规则 |
| src/pattern_detection/data_loader.py | qfq SQL 与 Backtrader 顶层导入混合，绘图内部导入 matplotlib | 建议拆离扫描加载器与回测依赖 |
| sql/2026-09-21-qfq-integrity-audit.sql | 独立 audit 表，证券/日期/check_code 唯一键，状态/severity/last_verified_at 索引 | 只读DDL不等于实际库已应用；全库结构未核验 |
| web/src/features/sector-rotation/api.ts | Zod 检查 snapshot/history/replay/calendar；运行与字段版本元数据、错误信封 | 保留响应语义，源变化需版本化 |
| web/src/features/sector-rotation/short_term/api.ts | v2_short_term 快照/轨迹/榜单/日期、量脉冲/广度/涨跌停标签、历史最多5行业 | 指标输入需金额、成员、涨跌停数据，后端链路尚未逐项追踪 |
| web/src/features/sector-rotation/research-cockpit/api.ts | ETF/个股/opportunities、summary/latest-date、watchlist CRUD、decision，availability/quality/config_hash | UI 保留；不自动开启策略或财务采集；完整后端依赖待核验 |

## 页面保留对照（目录确认，未运行 UI）

| 功能/目录（均在 web/src/features/sector-rotation/ 下） | 处置 | 依赖/下一步 |
| --- | --- | --- |
| MacdPoolPage.tsx、MacdPoolChart.tsx、summary/MacdPoolPanel.tsx | 保留，M3–M5迁移 | macd_pool/store/schema、macd_router（tree确认，正文未读），qfq/证券名称 |
| SectorRotationPage.tsx、chart/、ranking/、lifecycle/、detail/、filters/ | 中期保留，M4 | snapshot/history/calendar、行业成员和版本化序列；页面正文待读 |
| short_term/ShortTermPage.tsx、Anomaly/Kpi/Leaders/NextDayWatch | 短期保留，M4 | short-term API 已读，后端指标/存储待追踪 |
| replay/MarketReplay.tsx、ReplayControls.tsx、history/ | 回放保留，M4 | replay points、历史轨迹、日历、模型版本 |
| kline/、detail/MarketOnlyDrawer.tsx | 图表/行情抽屉保留，M4 | klinecharts、K线接口/指标一致性待读 |
| research-cockpit/SectorResearchCockpit.tsx、TodaysOpportunities.tsx、ResearchRecords.tsx | UI保留，依赖待确认 | 候选/可得性/研究记录契约；无真实数据时显示不可用，不伪装成功 |

已确认 tree 包含页面测试、api.test.ts、tests/test_pattern_bottom_divergence.py、
tests/test_sector_rotation2_macd_api.py、tests/test_macd_market_drawer_api.py 等；多数正文未读未运行。
HEAD commit 的底背离测试补丁已读：用前期 DIF 绝对值作相对改善分母，拒绝非有限/近零值，严格大于5%阈值。
M3 应固定相同输入复用这些回归，不将本次清点当作算法迁移验收。

## 待核验

全量 DDL/索引/行数/来源、raw/qfq/bfq 含义；申万自建指数编制；pipeline 日期传递；
端点权限/速率/许可/基金与申万单位；TA-Lib 安装；旧代码许可；页面运行截图及后端完整依赖图。

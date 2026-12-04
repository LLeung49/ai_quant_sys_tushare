# C09 实施计划（待审阅）

## 2026-12-03 用户确认的前端调整

用户确认将固定旧版板块轮动工作台适配进项目作为交付界面，取代此前的 React/SVG 自制工作台安排。复用旧前端必需的 ECharts、React Query、Zod、lucide 和既有 klinecharts；仅迁入所需模块及样式，记录原始文件哈希。保留现有只读 API、真实来源与复权口径；研究候选只能读取，写操作移除。旧界面与当前接口存在差异，须做显式兼容及测试；此次授权不包含连接旧库、补历史、发布或分发源码。

## 路线

以 C07/C08 的 router/repository、页面、快照和日志为基础；新增小型 `api/kline.py` 承担行情清洗、旧波段纯计算与只读组装。扩展现有 repository/router，不引入平台层、定时器或表。回放/轨迹用 React/SVG，抽屉引入 klinecharts；先核对旧项目锁定版本及其指标 API，选择与当前 React/Vite 兼容的版本并写入 package-lock，仅添加这一直接前端依赖。既有行情表中股票与 ETF 均按代码读取 qfq；来源、基准不混用。

## 数据与时间边界

快照按成功日志、来源、版本和层级过滤；本地价格限定截止日。行业波段领涨只使用本地成员半开区间及两端有效 qfq，识别缺失与复权基准不一致；不调用 `fetch_stock_listing_intervals`、TuShare 或其他网络。两端有效不代表整段上市或 PIT：返回证据局限及 partial/unknown。保持行业来源真实，价格/成交量/成交额单位不改；当前 qfq 锚可能晚于请求日期。

## 测试先行与验证

先固定旧纯函数和合成 fixture，再伴随实现编写数据、API 和 UI 测试；覆盖 8%/5%、边界缺价、半开区间调入调出、上市未知、单日播放、5/6 行业、空值、未来行、源基准及禁网。真实验收仅读正式库现有快照和行情、API 及浏览器，不补多日历史；不足标 NOT_AVAILABLE。运行项目离线全量 pytest、适用 Ruff、Web build、diff check；记录真实结果，不将构建视为浏览器交互通过。

## 计划改动

限原料卡第 11 节：`api/kline.py`、`api/repository.py`、`api/router.py`；`ReplayView.tsx`、`MarketDrawer.tsx`、现有两个页面及 `api.ts`、`web/src/main.tsx`；`web/package.json` 与 lockfile；两个测试、fixture 和验收报告。必要文件可不改，不新增其他依赖。规格和文档使用本目录。用户确认前不编码，随后先做一致性分析。

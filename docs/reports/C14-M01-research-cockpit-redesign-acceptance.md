# C14-M01 研究驾驶舱：阶段验收记录

2026-12-09。状态：**实施及本轮验证完成，待用户验收**。浏览器为有限样本，ETF 行业关联仍待人工核验。

一致性检查核对 spec/plan/tasks、原料卡与用户补充：未发现阻断；ETF 非冲突的单行业 unverified 展示以用户补充为准，旧 C12 代码和表保留。项目无 constitution 文件。API 测试文件因 pytest 同名模块冲突使用 `tests/api/test_etf_references_api.py`，仅为测试文件名调整。

Excel 归一化 34 行、65 次代码提及、64 个代码；`561170`、`561860` 及新增发现的 `159837` 名称或方向冲突隔离，第29–32行合并行业隔离。与 2026-12-08 本地行业快照只读对照：航空装备唯一匹配航空装备Ⅱ；银行Ⅱ、自动化设备在该快照未能唯一确认，暂隔离。身份核验不证明基金跟踪指数或行业关联，所有清单记录未做联网官方核验。原始文件不提交；JSON 在被忽略目录，待用户授权提交时只针对该文件 `git add -f`。

后端默认离线 pytest：1147 passed、62 deselected、1 条既有 Starlette/httpx 警告；新增 ETF 专项 5 passed；适用 Ruff 通过。Web Vitest 29 passed，`VITE_API_BASE_URL='' npm run build --prefix web` 通过，保留 Vite 大包警告。实际浏览器通过本机同源只读服务查看 2026-12-08 二级半导体，ETF 512480.SH 和股票 688041.SH 侧栏显示名称、代码、K 线；两者放大图可见，Escape 返回侧栏。三标签导航抽查，行业/个股完整覆盖及所有异常路径未逐项实测。

截图：`outputs/c14-m01-final-sector.png`、`outputs/c14-m01-etf-drawer.png`、`outputs/c14-m01-etf-expanded.png`、`outputs/c14-m01-stock-drawer.png`、`outputs/c14-m01-stock-expanded.png`。早期放大截图暴露白底标题对比度不足；修正后已重新截图并目视核验，见下方最终截图。旧 `outputs/c14-m01-initial.png` 为跨域失败试验，不属于成功验收证据。

复验：冲突区搜索 561860 保留原文；12-07 延迟响应确实触发一次，在切回12-08后未污染页面；股票分页从排名1到21；换码清除旧名；ETF 放大前后请求均1次，Escape仅关闭放大并恢复焦点；浏览器注入股票K线404后列表和行业仍存在。航空装备Ⅱ详情锁定行业，两个待核验ETF正常显示；误开放全部行业已用失败测试修复。最终截图：`outputs/c14-m01-acceptance-overview.png`、`outputs/c14-m01-acceptance-zoom.png`、`outputs/c14-m01-review-conflicts.png`、`outputs/c14-m01-review-sector-detail-final.png`。行情组件离线自动测试覆盖身份渲染，换码、放大请求、焦点和404由浏览器实测覆盖，非全部自动化 DOM 测试；浏览器为有限样本。未连接旧库、未写正式库、未联网补数、未修改 .gitignore、共享指针、C12 回归代码或表，未暂存/提交/合并/推送。

最终离线门禁：pytest **1148 passed、62 deselected、1 既有警告**；Web **35 passed**，适用 Ruff 与构建通过，保留大包警告。

## 2026-12-09：Master–Detail 用户蓝图复验

用户授权替换旧布局；规格和任务新增确认蓝图。桌面左栏机会聚焦/全部行业、搜索和选中高亮，右栏行业说明与趋势个股/ETF子页签；嵌入行业详情仅显示锁定行业右栏。质量与时点说明合并，顶部可查看所选行业中期快照覆盖率与覆盖状态。截图基于本机 2026-12-08 数据：`outputs/c14-master-default.png`、`outputs/c14-master-etf-conflicts.png`、`outputs/c14-master-embedded.png`。

浏览器：机会聚焦36条、全部行业123条，选中半导体后ETF参考3条、趋势个股178条；搜索561860显示隔离资料，切页签及两种行业视图保留选中行业。航空装备Ⅱ嵌入视图没有行业队列、双页签分别为0和2；默认状态以实际响应为准。黑色家电中期覆盖率100.0%而覆盖状态partial，页面保留两者并不推断全链完整。实际浏览器为样本抽验，ETF关联未官方核验。

默认离线 pytest 1148 passed、62 deselected、1条既有警告；Web 38 passed；适用 Ruff 和 Web build 通过，保留 Vite 大包与动态导入提示。缺少浏览器DOM测试依赖的交互以本机浏览器实测补充。MarketDrawer、etf_references.py 与清单文件变更前后 SHA256 一致；未联网、写库或提交/合并/推送。

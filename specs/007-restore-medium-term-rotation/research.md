# C07 旧版接口与算法研究

固定提交：bb0f96d493f6634a08a21750d96bcdd606231926。以下文件通过 GitHub Git blob API 只读取得并核对 SHA：config 0726427、data_loader 6dabd69、sector_features fa7c1c4、normalizers 7766fba、scoring e20bc62、lifecycle 11c511b、run_daily da51ead、snapshot_store e1be034、API repository d777520、router 8ebb163、schemas c757c8c、DDL fa9a6f4、Web api 89b9788、Page b0331a4、ranking d96b2fc、lifecycle derive e2d9d3c/meta 0487a25。

## 已冻结算法

- ModelConfig 默认 v1，min_cross_section=20、min_coverage_ratio=0.80、phase enter/hold=0.25/0.10、score_minimum_weight=0.60。
- 权重：trend_level 0.45、velocity 0.25、acceleration 0.15、participation 0.15；volume_score 计算但不进入 v1 主评分。
- 指标组至少两个有效原始指标；横截面 signed percentile 输出 [-1,1]；排名 method=min。
- phase 候选：accel_up、decel_up、accel_down、bottoming_candidate、neutral；最近三日两次确认，满足反转证据时 reversal_confirmed。
- Lifecycle V0：exit、divergence、crowded、trending、emerging、repair、neutral；只提供研究状态和人工动作，不改变排名。
- API 路径固定为 /api/v1/sector-rotation 下五个中期只读端点；成功数据只 JOIN status=succeeded 的 run_log。

## 必要迁移差异

旧 data_loader 的 current_mapping 会产生历史未来函数，目标必须改用 C05 PIT 成员或在无法证明时 partial/not_available。旧 trade_sector_daily 未带来源隔离，目标派生表必须保存 source_stage/data_source/coverage。旧 Web 同时耦合短期、回放和行情抽屉；C07 只迁移中期所需最小页面组件。

## 环境事实

当前 Python 依赖没有 FastAPI/uvicorn；web 目录已从工作树删除，但 HEAD 中有一个仅 React/Vite 的旧骨架，固定旧 Web 需要更多依赖。C07 计划采用最小 React/Vite 页面，不恢复短期、抽屉或研究功能；真实 FastAPI 和前端构建要求调整 pyproject/uv.lock 与最小 web 构建文件，需在任务软停点批准。


# C07 中期接口与固定旧版研究

日期：2026-11-25。固定提交：bb0f96d493f6634a08a21750d96bcdd606231926。通过 GitHub Git blob API 只读取得并核对：config 0726427、data_loader 6dabd69、sector_features fa7c1c4、normalizers 7766fba、scoring e20bc62、lifecycle 11c511b、run_daily da51ead、snapshot_store e1be034、repository d777520、router 8ebb163、schemas c757c8c、DDL fa9a6f4、Web api 89b9788、Page b0331a4、ranking d96b2fc、lifecycle derive e2d9d3c/meta 0487a25。

固定 v1：最少 20 个行业、成员覆盖 0.80、评分最低权重 0.60；趋势/速度/加速度/参与度权重 0.45/0.25/0.15/0.15；阶段进入/保持阈值 0.25/0.10，最近三日两次确认；Lifecycle V0 为 exit/divergence/crowded/trending/emerging/repair/neutral。旧 current_mapping 会产生历史未来函数，目标改用 C05 PIT，未证时不排名。

正式库只读实况：sector_rotation_run_log 与 sector_rotation_sector_daily_snapshot 均不存在；trade_sector_daily 存在 26 列、一行 801016.SI/2026-11-19 partial 数据。故 C07 两张派生表可按固定旧 DDL最小扩展创建，不能把单行 C06 数据包装成排名。

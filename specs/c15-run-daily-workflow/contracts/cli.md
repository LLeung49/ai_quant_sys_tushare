# C15 本机 CLI 契约

- `.venv/bin/python scripts/daily_local.py --date YYYY-MM-DD`：纯计划，无 DB、来源、扫描或写入。默认 all 不含 members。
- `--step all --refresh-members`：计划中 C05 在 industry 前；如加 `--execute`，才实际同步。`--step members` 是显式单步；`--refresh-members` 与非 all 组合拒绝，避免歧义。
- `--step all|industry --inventory-preview`：只读本地库计划，列隔离、成员观察、同级同源库存、闭区间窗口、超 62 日范围及请求估算/未知；不发来源、不写库。不能与 `--execute` 一起使用。
- `--execute`：明确执行既有步骤；真实正式库验收须在本规格审核后另对具体日期、请求和写入范围取得授权；非交易日、整体故障等如实失败。

输出至少包括目标日、步骤、是否刷新成员、只读盘点是否执行、窗口与已知缺口、每步状态/耗时、原始报告或运行 ID 和异常；每个 C06 调用独立提交或回滚。`801890.SI` 和 `801078.SI` 是 301661.SZ 影响的同一对隔离行业，不额外引入另一组。缺请求实测计数标未知；不以 partial 宣称全部行业成功。

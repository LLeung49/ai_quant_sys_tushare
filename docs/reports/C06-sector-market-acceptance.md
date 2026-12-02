# C06 行业日行情及必要成员统计验收

日期：2026-11-25。结论：功能链路有限范围 PASS，数据覆盖 PARTIAL；切片整体 PARTIAL。

## 1. 外层门禁

- 全量离线回归：424 passed、43 deselected。
- C06 专项与传输回归：88 passed。
- Ruff：C06 新增/修改文件通过；固定旧 builder 保持原 blob af99be89ead49930cacf3b42e9d5ce45326f958f，未格式化以保留固定源码证据。
- git diff --check：通过。

## 2. Inner Harness

- 固定旧等权 fixture：1025 点、1 涨、1 跌、300 万元。
- sw_daily fixture：官方收盘 1234；万股乘 100 转手，万元乘 10000 转元。
- 缺前收、空收盘、重复行情、字段/日期/OHLC/数值错误、空响应、4000 行饱和、运输错误均有失败闭环。
- C05 L1 子行业缺口、801992.SI 部分行业、未发布行业、事后观察批次均保持 partial。

## 3. 物理交付与存储

- sql/003_sector_daily.mysql.sql 已通过独立空测试库物理测试：旧 21 列可读，扩展列存在，NULL、350 根查询、幂等和 rollback 通过。
- 正式库有限写入回读一行：801016.SI / 2026-11-19 / close=2050.39 / volume=3789500 手 / amount=2120510000 元 / stock_count=23 / kline_stock_count=22 / coverage=partial。
- 事务失败会 rollback；来源阶段按正式库与 AKShare 临时库隔离。
- AKShare 临时库实际写入回读 801125.SI/2026-09-18：close_idx=992.2177、19 成员中 1 只有行情、coverage=partial、data_source=akshare_legacy_equal_weight_v1。

## 4. 前序回归

全量测试 424 passed；C01 qfq、C05 行业目录/成员查询及传输白名单回归通过。

## 5. 不变量与架构约束

- 直接使用 TuShare sw_daily，未把旧等权序列拼入正式 TuShare 序列。
- 个股量额沿 C01 qfq 手/元口径；未将缺失量额填零。
- 当前成员与历史成员分开；C05 观察批次晚于目标日时标记 partial。
- 未连接旧库，未全量下载，未部署、定时、提交或推送。

## 6. 剩余人工与数据项

- C06 只完成一个行业、一天的有限正式联调；全行业与历史覆盖未运行。
- 801992.SI 仍为部分覆盖；三个未发布行业空响应不证明零成员。
- 申万源历史完整性、跨机器共享限流和未来日期覆盖仍需人工或后续批次核验。
- 固定旧 builder 的 Ruff 格式门禁保留为已知边界。

验收状态：功能有限范围 PASS；数据覆盖 PARTIAL；不得将切片标记为完整完成。

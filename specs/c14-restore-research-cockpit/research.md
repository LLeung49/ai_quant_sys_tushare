# C14 源码核对与设计决定

- `research-cockpit/api.ts` 旧 schema 要求 `id/snapshot_mode` 等并发送旧参数；`SectorResearchCockpit.tsx` 还请求 stock_repair 和全局聚合错误。C11/C12/C13 当前只读路由明确拒绝显式 mode；选择三个独立适配器与独立状态，不伪造旧字段。
- C11 数组 `opportunities` 且无行业代码；C12/C13 数组 `candidates`，代码字段分别为 `etf_code`、`stock_code`。C12 counts 的单位为行业，C13 为候选；不相加。C13 上游缺失时没有 counts，必须接受早退响应。
- 行业行情不由名称猜代码：使用现有 `fetchSnapshot(as_of_date, level, "v1", "tushare")` 所返回的同名行，只有当前响应唯一且有代码才启用。该限制仅能说明返回数据可唯一解析，不能证明数据库实际名称唯一或消除旧快照内部 LIMIT 1 的歧义。
- `MarketDrawer` 本身支持 sector/stock/etf 和日期、层级、来源；打开后展示请求/实际日期、复权锚点及错误。不能把另一来源的行业快照或候选代码混入。
- 既有 `fetchAvailableDates` 以级别和 v1/tushare 读取；独立页面使用可用日期中最新日期，并在层级变化时校验当前选择。历史截面是当前证据重算，无历史快照保证。
- `web/package.json` 已有 Vitest、React/React DOM、React Query、Zod，没有 DOM 测试环境依赖；采用纯函数/请求 mock 与现有 server 渲染能力，交互由浏览器或人工补证，不引入依赖。
- 最新用户授权只生成规格和任务，正式数据查询、服务运行与浏览器检查均为未来任务，当前 NOT_RUN。

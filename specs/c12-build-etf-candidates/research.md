# C12 决策与依据

1. 旧 `run_daily.py` 实际调用 `load_effective_return_etfs`，即收益回归而非持仓映射；只可消费既有有效且完整来源的映射，统计关联须如实标示，缺映射不能重新回归或按名称猜。
2. 旧 `selector.py` 的 blocked/wait_timing/extended/ready 优先级与旧 20 日计算通过固定纯函数和同输入离线 fixture 对照；用户明确不拉真实 AKShare。缺 MACD 被旧函数转为 False 属不安全默认，新的质量门禁在进入旧规则前标不可用。
3. 旧 `trade_sector_etf_map` 定义和唯一键见 C12 原料卡；当前项目没有对应 migration，正式库是否存在尚未查询。用户确认不建表、不生成或写映射，缺表即 not_available；不得吞掉权限或连接故障。
4. C11 是按请求计算并无持久 ID 的机会；C10 用成功日志约束 `macd_pool_v1`；C02 qfq 是当前复权基准，不能称历史时点可得。
5. 接口保留旧 ETF 候选路径，但响应不伪造旧 `id/snapshot_mode`。显式 `snapshot_mode` 422 由用户明确确认；C14 客户端适配留后续。

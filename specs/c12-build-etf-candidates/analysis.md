# C12 一致性分析

2026-12-05：核对已审阅 C12 原料卡、spec、plan、tasks、固定旧版规则与当前 C02/C10/C11 数据契约。FR01–FR10 均有相应任务；缺映射表 `not_available`、旧 `snapshot_mode` 422、不能生成映射、同一只读一致事务和固定旧纯函数对照与用户授权一致。SpecKit prerequisites 指向显式 C12 目录；项目 `.specify/memory/constitution.md` 与 extensions.yml 不存在。未发现阻断性契约冲突。

旧 MACD 适配把缺失转为未触发，本次按照已批准的质量门禁在进入旧 selector 之前标不可用；收益回归映射只称统计关联，不等同持仓事实。C11 原查询开启独立事务，因此抽取内部 cursor 读取函数，在不改变 C11 路由的前提下与 C12 共用同一只读视图。

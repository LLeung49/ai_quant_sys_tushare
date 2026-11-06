# 行情准备契约

以 `docs/raw-materials/b01-prepare-scanner-market-data.md` 第 6、7 节为业务事实源：操作者选择类别、操作、日期和可选范围；系统衍生运行编号及复权锚点。调用结果区分成功、部分、失败及无需补采，不暴露凭据。

当前实现与原料卡一致：`prepare_market_history(request, source)` 采用依赖注入；`source` 为应用内部装配的 `MarketHistorySource`，操作者不提供。B02/B03 的窗口读取应按实际消费接口检验。

用户确认结果新增可为空的 `confirmed_suspensions`，每项为证券代码和独立证据来源；仅确认全天停牌，未知或仅日内停牌不填入。原缺口记录保留。

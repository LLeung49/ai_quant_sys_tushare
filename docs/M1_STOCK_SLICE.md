# M1 股票日线首切片

实现入口：`quant_sys.adapters.stock.fetch_stock_day(transport, target_date, expected, source=...)`。
expected由调用方给出明确证券集合；目前不自行推断上市/停牌或交易日。
安装：`uv sync --frozen --extra api --extra data`。
离线演示/验证：`.venv/bin/pytest tests/test_stock_slice.py -q`。

TushareTransport需要显式token和HTTPS端点，支持context manager关闭客户端。
使用HTTPX0.28.1，关闭redirect与环境代理；timeout为HTTPX各网络阶段超时，**并非整个作业绝对deadline**。
重试仅网络异常、HTTP429和5xx，最多max_retries+1次，指数退避封顶8秒。
业务非零code统一安全失败；具体业务限流码尚未核验，不猜测可重试码。
异常仅稳定安全代码，不输出供应商msg或HTTP请求；调用方同样不得打印请求对象或token。
当前只允许daily接口；请求与响应结构参照TuShare官方SDK客户端：
https://raw.githubusercontent.com/waditu/tushare/master/tushare/pro/client.py
本轮只读核验协议，没有复制源码；第三方端点尚无真实探测。
HTTPX注入与MockTransport参考：https://www.python-httpx.org/advanced/transports/ 。

StockDayResult包含bars/expected/missing/issues；complete只代表本次raw股票响应满足给定集合，
不代表三轨行情齐全、交易日有效、全市场扫描完成或可正式发布。
股票amount千元转元，volume保留手，Decimal保留精度；缺换手率为None。
精确校验请求fields；多余/重复/缺失字段、非法行情、日期错位、重复证券阻断完整性。
接口空返回保留missing，绝不标为停牌。行数达到row_limit（默认6000）阻断，
不假设daily支持offset；后续需要核验分片/续取方式后才实现多页获取。

真实小样本的字段/权限证据见 [TuShare 能力报告](TUSHARE_CAPABILITY_REPORT.md)。`daily_basic` 换手率
已增加独立严格规范化：供应商 null 保持 None，不能填 0；尚未接入发布 pipeline。

剩余M1：逐项审计metadata/batch/fetched_at、分片与检查点、作业deadline及响应大小限制、
因子投影、多日真实样本、基金/申万单位、交易日历与主数据的持久化与历史可得性。
本切片不提供数据库发布、不接实时服务、不改已有算法与页面。

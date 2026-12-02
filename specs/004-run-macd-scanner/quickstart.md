# C04 有限验证与运行

C04 的正式入口是 `scan_macd_market(MacdScannerRequest(...))`，脚本直接执行时默认读取 qfq 表最新交易日及该日观察名单；状态为 `partial` 或 `failed` 时退出码为 1。它会只读请求 `stk_factor_pro` 的股票前复权指标，ETF 使用本地 qfq 行情和 TA-Lib。运行前须有项目本地安全配置、同目标日名单和有效前复权行情；不能把有限范围 `complete` 当成全市场验收。

默认离线测试：

```bash
/private/tmp/c03-radar-verify/bin/python -m pytest -q -m 'not mysql and not akshare and not tushare'
.venv/bin/ruff check src tests
.venv/bin/ruff format --check src tests
git diff --check
```

独立 MySQL 测试仅用明确为空的 `ai_quant_sys_tushare_test`；显式设置 `C01_RUN_MYSQL=1` 和指向该测试库的本地 `DATABASE_URL` 后，单独运行 `tests/integration/test_c04_sources.py` 的实表用例。AKShare/TuShare 两源有限只读对照还需显式开启对应标记；不向旧库连接。测试库实表前次运行过旧版加载用例，新增正式扫描链尚未完成真实库复核。

真实运行只在确认 C02 进度、共享接口频次和所用目标日后进行。当前接口覆盖、复权锚点、ETF 其他成品能力与 C02 全市场补数仍未闭合；遇到返回业务码 429 应停止并记录，不把网络失败视为成功。

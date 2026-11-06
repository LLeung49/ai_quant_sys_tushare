# B02 离线验证入口

2026-11-07 已实际执行下列命令且退出 0；专属 80 passed，全量 218 passed、2 skipped，详见 `docs/reports/B02-acceptance-report.md`。仅证明有限范围开发 DoD。

```bash
uv sync --frozen --extra api
.venv/bin/pytest -q tests/test_pattern_radar.py tests/test_pattern_radar_cli.py
.venv/bin/pytest -q tests/test_legacy_scanner_regression.py tests/test_scanner_services.py tests/test_scanner_end_to_end.py
.venv/bin/pytest -q
.venv/bin/ruff check src tests
.venv/bin/ruff format --check src tests
.venv/bin/quant-sys config-check
.venv/bin/quant-sys data-demo
npm run build --prefix web
```

专属测试与 fixture 已落盘；以上不读 `.env`。fixture 使用固定旧版生成的合成窗口，验证 60/120 根、日期、严格 5%、形态与 CSV；CLI 测试使用临时 SQLite 和输出目录，不要求操作者真实数据库或 token。实际结果以断言与退出码判定。

已存在的 200 组合成摘要及消费者冒烟继续全量运行，不更换摘要。真实 TuShare 和全市场表现、真实名称/证券历史、数据许可另列 NOT VERIFIED；本卡不授权额外数据下载。

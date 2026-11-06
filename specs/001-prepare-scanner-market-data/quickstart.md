# 离线验证

```bash
uv sync --frozen --extra api
.venv/bin/pytest -q tests/test_scanner_market_data.py tests/test_scanner_market_source.py
.venv/bin/pytest -q
.venv/bin/ruff check src tests
.venv/bin/ruff format --check src tests
```

以上离线命令不加载 `.env`。真实 MySQL 和服务端点仅在独立环境、明确授权和有限样本下单独验证；尚未验证的覆盖与权限不得标为通过。

# 离线验证指南

先运行 C03 与每日入口专项 pytest；再运行完整 `.venv/bin/pytest -q`、适用 Ruff、`npm test --prefix web` 和 `npm run build --prefix web`。用 fake TTY/non-TTY、时钟和服务测试 292 候选、31 批、复试/异常/中断、输出守恒、CSV 一致性及库存 JSON 兼容。默认测试禁止访问网络和正式库；不以自动化通过冒充真实日更验收。

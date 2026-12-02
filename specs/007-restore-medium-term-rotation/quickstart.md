# C07 验证入口（计划，NOT_RUN）

专项离线：.venv/bin/pytest -q tests/morning_conference/test_medium_term_rotation.py tests/api/test_sector_rotation_medium_term.py

显式 MySQL：C01_RUN_MYSQL=1 .venv/bin/pytest -q tests/integration/test_sector_rotation_medium_term_mysql.py

全量与静态：.venv/bin/pytest -q；.venv/bin/ruff check src tests；.venv/bin/ruff format --check src tests；git diff --check

前端：npm ci --prefix web；npm run build --prefix web。依赖安装与网络访问按环境授权执行，失败不算通过。


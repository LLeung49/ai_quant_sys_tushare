# 实施后验证（本轮未执行）

```bash
.venv/bin/pytest -q tests/morning_conference/test_replay_kline.py tests/api/test_sector_rotation_replay_kline.py tests/api/test_sector_rotation_medium_term.py tests/api/test_sector_rotation_short_term.py
.venv/bin/pytest -q
.venv/bin/ruff check src/morning_conference/sector_rotation2/api/router.py src/morning_conference/sector_rotation2/api/repository.py src/morning_conference/sector_rotation2/api/kline.py tests/morning_conference/test_replay_kline.py tests/api/test_sector_rotation_replay_kline.py
npm run build --prefix web
git diff --check
```
真实数据只读盘点已有快照及行情；无多日快照标 NOT_AVAILABLE；浏览器手动检查另行记录。禁止隐式补历史。

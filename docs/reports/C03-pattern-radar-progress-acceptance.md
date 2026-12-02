# C03-M01 形态雷达进度与日志降噪验收报告

- **切片名称：** C03 形态雷达扫描进度与日志降噪
- **执行分支：** `reinit/legacy-akshare-baseline`
- **对应原料卡：** `docs/raw-materials/c03-improve-pattern-radar-progress.md`
- **验收结论：** PASS（离线功能与安全）；真实 TTY 全市场肉眼观察保留为人工项

## 1. 外层适用门禁

```text
.venv/bin/ruff check src/pattern_detection/'9-形态选股雷达.py' tests/pattern_detection/test_pattern_radar_io.py
All checks passed!

.venv/bin/ruff format --check src/pattern_detection/'9-形态选股雷达.py' tests/pattern_detection/test_pattern_radar_io.py
2 files already formatted

git diff --check -- <C03-M01 白名单文件>
退出码 0
```

项目未配置独立 mypy 门禁，本卡不虚构类型检查结果。

## 2. Inner Harness 与 TDD 证据

首次 RED：

```text
.venv/bin/pytest -q tests/pattern_detection/test_pattern_radar_io.py -k progress
3 failed, 23 deselected

失败原因：scan_pattern_radar 不接受 progress；_TextPatternRadarProgress 不存在。
```

实现后专项：

```text
.venv/bin/pytest -q tests/pattern_detection/test_pattern_radar_io.py
28 passed in 0.22s
```

测试覆盖每证券单终态、非 TTY 每 100 只/60 秒快照、无回车/ANSI、TTY 单实例与幂等关闭、原因聚合、报告明细和既有入口退出语义。

## 3. 交付物与物理边界

| 路径 | 状态 | 说明 |
| --- | --- | --- |
| `src/pattern_detection/9-形态选股雷达.py` | 存在，1240 行 | 私有观察器及入口分流；算法、SQL、结果模型不改 |
| `tests/pattern_detection/test_pattern_radar_io.py` | 存在，1140 行 | C03 I/O 与进度专属 Harness |
| `README.md` | 已追加 | TTY/非 TTY 使用和 100% 语义 |
| `specs/003-run-pattern-radar/` | 已追加维护章节 | spec/plan/research/tasks |
| 本报告 | 存在 | 六证据验收 |

本卡不新增或修改数据库表。`.specify/feature.json` 仍指向 `specs/008-backfill-sector-windows`，没有扰动 C06-M01/C07。

## 4. 全量离线回归

```text
.venv/bin/pytest -q
463 passed, 45 deselected, 1 warning in 22.25s
```

唯一 warning 来自现有 FastAPI/Starlette 测试依赖弃用提示，不是本卡新增失败。45 项显式真实环境测试未运行，不计为通过。

## 5. 不变量与上游约束

- 一个冻结 selected code 只产生一次 `scanned`、`skipped` 或 `failed` 终态；测试验证 `selected = scanned + skipped + failed`。
- 交互 stderr 使用单个 tqdm；非交互 stderr 只写稳定低频 `radar_progress`。
- stdout 不再逐代码展开跳过/失败，只按 reason 聚合；JSON 报告继续保存逐证券完整映射。
- `progress=None` 的库调用仍静默；没有改 `scan_one`、TA-Lib 参数、名单规则、qfq SQL、CSV schema、报告 schema 或退出码。
- 没有网络请求、MySQL 写入、正式全市场运行、进程控制、提交、推送、部署或定时。

## 6. 剩余人工项

- [ ] 下一次正常启动的真实 C03 交互终端运行中，肉眼确认动态行在实际终端宽度下无抖动。
- [ ] C03 原业务数据覆盖仍可能为 `partial`；进度 100% 不替代名单完整性、行情覆盖或业务状态验收。
- [ ] C04、C05、C06 的降噪维护须分别编卡和验收；本卡没有修改这些模块。

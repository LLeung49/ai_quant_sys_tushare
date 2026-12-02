# C04-M01 进度与日志降噪验收

状态：实现与离线验证已完成；真实终端人工观察、真实 TuShare/MySQL/全市场运行未执行。

## 已完成

- `scan_macd_market` 支持可选私有进度观察器，默认行为保持静默。
- TTY 使用单个 `tqdm`，非 TTY 使用 `macd_progress` 低频快照。
- 最终证券状态按 scanned/skipped/failed 一次性归类，结果守恒不变。
- CLI 根据 stderr TTY 状态选择显示后端；stdout 业务摘要、CSV、JSON 和退出码保持原契约。

## 验证证据

| 项目 | 结果 |
| --- | --- |
| C04 进度专项 | `2 passed` |
| C04 算法与 I/O 回归 | `33 passed` |
| `git diff --check` | 通过 |
| feature 指针 | 保持 `specs/008-backfill-sector-windows` |
| 默认离线全量 | `466 passed, 45 deselected, 1 warning` |

## 剩余人工项

- 在真实交互式终端启动 C04，观察单行 tqdm 的视觉效果。
- 不运行真实 TuShare、MySQL 或全市场任务，除非另行授权。

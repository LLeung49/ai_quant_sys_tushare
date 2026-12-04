# C09 任务清单（收口记录：PARTIAL）

## 基线及测试先行

- [x] T001 核查 C07/C08 现有历史接口、数据表字段、页面与旧固定提交纯函数；固定来源及必要版权边界，不访问旧库。
- [x] T002 在 `tests/fixtures/c09/replay_kline.json` 准备至少两日两行业的同输入合成 fixture，覆盖成功/失败快照、缺值、8%/5% 波段和未确认尾波；固定旧纯函数结果，禁止真实 AKShare 请求。
- [x] T003 在 `tests/morning_conference/test_replay_kline.py` 编写清洗及旧算法对照测试：350 上限、未来行、重复、OHLC、时间戳、量额、基准、缺边界价和排名。
- [x] T004 在上述测试编写本地成员半开边界、两端有效 qfq、不可比基准和未知上市/观察时点的 partial 测试，不用现任成员推断历史。
- [x] T005 在 `tests/api/test_sector_rotation_replay_kline.py` 编写三种实体及 404/422、隔离、过期和网络禁用测试，令 TuShare transport 和 `fetch_stock_listing_intervals` 调用立即失败。

## 回放与抽屉实现

- [x] T006 修改 `api/repository.py`，复用成功快照查询并有界只读行业、qfq 和历史成员，隔离模型、层级及来源，不新建表。
- [x] T007 实现 `api/kline.py` 清洗、旧波段及领涨；两端日期均需有效成员与真实有效且基准可比的价格；披露缺失与历史证据局限。
- [x] T008 修改 `api/router.py` 接入三个行情接口及错误响应，保持 C07/C08 历史路径兼容，确保请求不发网络。
- [x] T009 固定测试覆盖回放零/单日、多日、5/6 行业、空值断线、日期和来源隔离；按需调整已有历史接口。
- [x] T010 （已按用户确认调整为迁入固定旧版板块轮动工作台 `web/src/features/legacy-sector-rotation/`，替代原 React/SVG `ReplayView.tsx` 方案）实现预加载、步进、播放/末帧回首帧、倍速与最多五行业轨迹及缺值断线；无多日数据时显示原因。
- [x] T011 核对旧项目 `klinecharts@10.0.0` 锁定版本与兼容 API，在 `web/package.json` 及 lockfile 增加已确认依赖；在迁入工作台行情放大图与证券抽屉中实现三类行情、60/120/250、MA/BOLL/VOL/MACD 和关闭/Escape/实体切换。
- [x] T012 在 `web/src/features/legacy-sector-rotation/` 与 `web/src/main.tsx` 接线只读 API，移除研究候选写操作，显示真实来源、日期、数据缺失和复权基准，切换实体时清空旧响应防污染。

## 验证及收口

- [x] T013 执行完整默认离线 pytest（749 passed / 57 deselected / 1 既有警告）、前端离线测试（4 files / 8 passed）、适用 Ruff（All checks passed）、Web build（退出 0）和 `git diff --check`（退出 0）；固定旧函数对照不联网。
- [x] T014 只读盘点本地正式库既有多日成功快照与行业、股票、ETF 行情，记录范围和数据可用性（中期两级各 2 日、短期两级各 1 日不足以验证多日播放；ETF `510300.SH` 350 行分 9 个 `adjustment_asof` 锚点，保守单锚点过滤保留 1 根跳过 349 根）；未补历史或写库。
- [x] T015 以本地已有数据验证只读 API 和桌面浏览器样本中的回放、倍速、轨迹断线、五行业上限、抽屉、指标、60 日窗口、Escape、实体切换清旧数据及无行情提示；受现有库存限制无法验证的短期多日播放与 ETF 完整连续历史如实列为限制（未扩大为通过，截图未落盘保存）。
- [x] T016 在 `docs/reports/C09-replay-kline-acceptance.md` 和 `docs/STATUS.md` 记录最新离线回归、ETF 锚点代码契约核查结论、实际限制与后续候选；不自动 commit/merge/push。

依赖顺序：T001–T005 → T006–T012 → T013 → T014–T016。

## 交付物与约束核对

原规划 `ReplayView.tsx` / `MarketDrawer.tsx` 及依赖约束已由用户明确批准变更为迁入固定旧版板块轮动工作台（源码及原始 SHA-256 见 `docs/reports/C09-legacy-frontend-provenance.md`），并移除写操作保持驾驶舱只读。只读及不访问外部来源由 T005–T008 验证；真实多日与 ETF 多锚点隔离限制由 T014–T016 如实披露；不新增表、不连接旧库、不补历史、不自动提交/合并/推送。C09 整体验收结论为 **PARTIAL（功能与离线回归齐备，数据/写入侧限制单列，待用户审阅决定接受）**。

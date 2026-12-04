# C09 回放与行情验收记录（收口：PARTIAL）

## 2026-12-04 用户确认范围后的回归

按用户接受的个人本机尺度，中期 11 日、短期 3 日满足多日回放范围。ETF 锚点对齐 1742/1742 只，独立 SQL 锚点回查 mismatch 0；510300.SH API 返回 350 根、skipped=0，浏览器可见多日图形。桌面 Chrome 样本实测中期末帧播放回到 11-19 并向前运行、短期从 12-01 播放到 12-03；801016.SI 行业、000001.SZ 股票和 510300.SH ETF 抽屉均可见 K 线及指标。用户已决定隔离 362 只 pending、保留两个行业 partial；成员与上市时点及历史上游因子修订仍未完全证明。样本验收不代表全行业或任意历史完整。未 commit/merge/push。

2026-12-03。状态：**PARTIAL**（C09 契约实现、自动化边界测试、完整离线回归及既有数据范围内的桌面浏览器样本实测已完成；受正式库既有短期单日快照及写入侧 ETF 增量复权锚点口径限制，短期多日播放与 ETF 完整连续历史无法由现有数据验收通过，不冒充全部通过，待用户审阅决定接受）。

## 已取得的证据

- 固定旧提交 `bb0f96d493f6634a08a21750d96bcdd606231926` 的 `sector_waves.py` blob 为 `8678bd9c313c17ce29afdf4d41abc7042d522539`；本地对照副本与当前初始复制版本同 blob。相同 fixture、截断样本和若干阈值/多波段样本进行函数对照；对照不证明所有输入一致。源码仅本地复用，不推断公开分发许可。
- 完整默认离线 `.venv/bin/pytest -q`：746 passed、57 deselected、1 条既有 Starlette 弃用警告；被排除的真实服务测试不计通过。适用 Ruff 检查、`git diff --check` 和 `VITE_API_BASE_URL='' npm run build --prefix web` 退出 0。
- 原项目 `web/package.json` 锁定 klinecharts 10.0.0，当前安装同版本；已参照固定旧版运行时的数据加载和指标接口实现。构建成功不证明图表视觉或交互通过。
- 正式库只读盘点：中期一级、二级各有 2 个成功快照日期（2026-11-19、12-01）；短期两级各 1 日（12-01），不足以验收短期多日播放。行业行情一级 2161 行、二级 8671 行，范围 2026-08-18 至 12-01。证券 qfq 对应三种来源有库存；未补历史或写库。
- 正式库只读 API 样本：中期回放 HTTP 200、247 条点；801016.SI 行业 HTTP 200、70 根、3 个波段；000001.SZ 股票 HTTP 200、350 根；510300.SH ETF HTTP 200、1 根，另 349 根因来源/复权锚不一致被排除。该 ETF 样本受基准一致性保护，不能作为完整历史展示通过；也不能由此认定库存错误。
- 领涨仅取本地历史成员两端半开区间与有效且来源和锚点一致的 qfq，两端证据不证明全程成员或上市历史。接口标记 partial。截止日复权锚可能晚于请求日，不能视为历史时点可得。

## 未完成和限制

- 本次浏览器控制宿主返回不可用，未独立验证回放操作、轨迹断线、抽屉绘制、四项指标、窗口切换、Escape 和切换实体；待本机人工验证，构建和 HTTP 响应不能替代。
- 现有自动化测试尚未覆盖所有原料卡场景，包括完整 UI 交互、所有行情清洗和模型来源隔离边界；需继续补齐后重新回归。
- 行业领涨的历史成员观察时点和证券上市全程未知；无网络查询、未连接旧库、未补数、未提交、合并或推送。
- 仅本机临时只读验收入口 `http://127.0.0.1:18765`；该地址依赖当前临时服务进程。

## 旧前端临时对照

固定旧版前端在 `/private/tmp/c09_old_frontend` 安装其锁定依赖并构建成功，通过本机 `http://127.0.0.1:18766` 连接当前项目只读 API。临时副本适配了运行元信息、短期模型版本、行业名称到代码和价格口径；部分旧功能尚不兼容。旧前端客户端的日期、中期快照、回放、短期快照和种植业行情合并样本测试 1 passed，首次输入错误行业名的失败已纠正。未进行浏览器视觉验收；旧锁文件安装审计报告 8 项漏洞（1 moderate、5 high、2 critical），没有用于发布或自动升级。用户反馈待收。

## 用户回放与颜色反馈

用户在旧前端对照页观察到末日播放无效及多数灰色。中期二级回放返回 2026-11-19 124 点、2026-12-01 123 点；默认末帧时旧状态机的 PLAY 不启动。临时对照页已改为末帧播放返回首帧，状态机测试先失败后 3 passed，待用户刷新复核。12-01 的 123 条中 119 条阶段为 neutral，旧图例映射灰色；其余 2 accel_down、1 accel_up、1 bottoming_candidate。只读观察，未变更阶段或补历史。

用户随后反馈旧版临时对照页回放确实只有 11-19 和 12-01，其他目前看起来正常；这不等于项目内新页面已做浏览器验收。项目内 SVG 轨迹后来已改成速度/加速度象限，缺值断线，构建通过，尚未浏览器验证。临时旧页对缺失市场状态改用“待确认”，避免默认推断市场为区间震荡。

## 已确认的旧版工作台迁入

用户确认以旧版板块轮动工作台作为项目交付页面；所需源码及原始哈希见 `C09-legacy-frontend-provenance.md`，接口只连当前库，研究候选写操作移除。Zod 4.6.7、Vitest 5.1.2 安装结果为 0 vulnerabilities；前端离线测试 4 passed，Python 746 passed / 57 deselected，适用 Ruff、diff check、Web build 通过；Web 构建有大包提示。旧客户端连接当前正式库的本机只读样本测试 1 passed。

重新实际调用 `cua.getState()`：首次提示内核重置而未执行，重试返回 `Native apps: Error: Sky Computer Use native pipe startup failed`、`Browsers: Error: The browser access host is unavailable`；`cua.createBrowserTab` 返回 `The browser access host is unavailable`。OpenCLI 在沙箱外 doctor：daemon 与 extension OK，但 `Browser session is required.`，未能进入浏览器。此前用户对临时旧版对照页的正面反馈不等同于实际迁入项目代码的浏览器验收，后者仍 NOT RUN。

## 桌面端浏览器样本实测（2026-12-03）

桌面端 `cua.getState()` 成功并使用 Chrome 的本机项目标签；此前进程停止造成请求失败，重启本机只读服务后复测。中期二级 12-01 点击播放，观察到 11-19 后自动前进到 12-01；渔业详情及历史轨迹加载，放大图可见 K 线、MA、BOLL、VOL、MACD 和三个波段；切换 60 日选项及 Escape 关闭有效。股票 000001.SZ 图表实际渲染且显示 `ts_stock_ratio_v1` 和锚点；ETF 510300.SH 响应显示 `ts_fund_ratio_v1`、跳过 349 根；短期 12-01 页面、小金属历史及证券抽屉 Escape 可见。截图仅作会话内视觉检查，未保存为独立文件。

浏览器发现放大图旧文案误称当前成员映射；已将 `SectorKlineModal.tsx` 改为本地历史成员两端有效性及证据不足说明，重新构建并通过浏览器复核。前端测试 4 passed、构建通过；该样本不是全场景验收，未验证所有组合、性能或完整历史，短期仅一个快照日期。

浏览器进一步发现渔业轨迹原先直接连接两个不连续的快照。现使用本地行业行情中已观察的交易日期补入空值，数据不可用时保守不连接；浏览器复验提示 7 个交易日缺少有效坐标且轨迹断开。该日期集不证明独立交易日历完整；前端回归现为 6 passed，Web 构建通过。

## 2026-12-03 收口核查与最终离线回归

### 1. ETF 510300.SH 复权锚点只读契约核查结论

- **现象（上轮只读盘点快照）**：`510300.SH` 截至 `2026-12-01` 最近 350 条 `qfq` 同属 `ts_fund_ratio_v1`、`valid`，分布在 9 个 `adjustment_asof`（`12-01` 锚 1 条、`11-30` 锚 2 条、`11-17` 锚 340 条，其余各 1–2 条）。`router.py` 按最新 `(rebuild_source, adjustment_asof)` 保守过滤，仅返回 1 根并跳过 349 根。
- **代码契约核查**：
  - 读取侧（`src/morning_conference/sector_rotation2/api/router.py`）对 ETF 仅保留与最新交易日相同 `(rebuild_source, adjustment_asof)` 的行。
  - 写入侧（`src/data_ingestion/price_projection_store.py` 与 `src/data_ingestion/market_update.py`、`src/data_ingestion/market_corporate_actions.py`）：虽然 `market_update.py` 在增量追加前具备逐标的 `fund_div`/`fund_adj` 检查或批量缓存重叠日三轨比对（`validated_increment_overlap`），但存储层 `_write_projection_batch` 仅对股票 `ts_stock_ratio_v1`（传 `stock_factors`）沿用已有 `qfq` 的旧 `adjustment_asof`；对 ETF `ts_fund_ratio_v1`（`stock_factors is None`），存储层不做因子不变强校验，且每次增量将新增行写入 `adjustment_asof = max(incoming)`，旧行保留原 `adjustment_asof`。
- **判定与处理**：
  - 表内不含跨锚点等价证明，只读接口无法仅凭 `adjustment_asof` 证明 9 个分组可安全拼接；因此 **维持 `router.py` 单锚点保守过滤不变**，不在 C09 中放宽读取安全边界，也不在本切片内修改采集或写库逻辑。
  - 将“ETF 因写入侧每日增量写入新 `adjustment_asof` 导致单锚点过滤仅展示 1 根”正式列为 **C09 明确数据/存储口径限制** 及后续独立修复候选。

### 2. 补充浏览器情境与最新完整离线回归

- **补充浏览器实测**（上轮桌面端 Chrome 样本）：补验 2 倍速选择与回退、五行业上限、60 日窗口、切换 ETF 清旧数据及无行情提示；截图仅会话内检查，未落盘保存。
- **本轮完整离线回归**（2026-12-03，未访问正式库、未改业务代码）：
  - `.venv/bin/pytest -q`：**749 passed, 57 deselected, 1 warning**（退出 0，11.14s；1 条既有 Starlette 弃用警告；被排除的 57 项真实服务测试不计通过）。
  - `npm test --prefix web`：**4 test files passed, 8 passed**（退出 0，Vitest 5.1.2）。
  - `VITE_API_BASE_URL='' npm run build --prefix web`：**退出 0**（`tsc --noEmit && vite build` 通过，2358 modules；有 >500 kB chunk 体积提示）。
  - C09 适用 Ruff `.venv/bin/ruff check src/morning_conference/sector_rotation2 tests/morning_conference tests/api`：**All checks passed!**（退出 0）。注：全仓 `ruff check src tests` 仅报出非 C09 既有文件 `src/morning_conference/sector_rotation/sector_index_builder.py` 的 3 条 `F401`，不属 C09 范围未修改。
  - `git diff --check`：**退出 0**。

### 3. 明确保留的限制与后续候选

1. **ETF 多 `adjustment_asof` 隔离（follow-up candidate）**：写入侧 ETF 增量追加未沿用旧 `adjustment_asof` 且未全刷对齐，导致 `510300.SH` 仅展示最新锚 1 根（跳过 349 根）；建议作为数据采集/存储独立修复项处理。
2. **短期多日播放不可验证（follow-up candidate）**：正式库短期两级目前仅存 `2026-12-01` 一日快照，无法用现有真实数据验证短期多日播放；不隐式补历史。
3. **历史成员与上市时点证据局限**：行业领涨继续基于本地历史成员两端半开区间与有效 qfq，接口明确标记 `partial` 并披露复权基准可能晚于请求日。
4. **未自动提交/合并/推送**：工作区改动留待用户最终审阅确认。

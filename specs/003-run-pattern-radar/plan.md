# C03 实施计划

Python 3.11、现有 pandas/PyMySQL；TA-Lib 在隔离环境核验后加入依赖和锁。凭据仅本地忽略配置或环境变量；不回显。已有主分支工作区包含用户的重初始化及正在运行回填的未提交材料，不清理、不切换破坏其状态。

## 顺序

1. 固定旧仓库 commit，核验雷达和名称源码哈希，最小复制并记录；先使用独立 AKShare 对照库和隔离样本跑旧基线。
2. 先编写冻结 OHLCV、真实 TA-Lib 算法及 CSV 回归测试，再适配目标日、范围、名称与旧 SQL；验证相同冻结输入的新旧算法一致。
3. 研究并验证 ETF 分类依据，再在既有 C02 `market_universe.py` / `market_update.py` 中增加内部名单文件保存、读取和清理；不修改原有公共接口。雷达复用文件，显式样本可独立验证。名单格式见 data-model；未证明完整或类别时不宣称全市场。
4. 实测独立测试库 SQL、有限 AKShare/TuShare 数据和故障行为；C02 全市场数据和每日实跑完成后另执行全市场验收。每个阶段有证据，不干扰活动回填。

## 防护

- 216 自然日不保证 120 根：验证 59/60/120、停牌和目标日缺失，数量守恒。
- `trade_date <= target_date`；冻结同一输入比较，复权锚点未知不假装历史点时可得。
- DIF 近零/NaN、均量为零、缺名及 ST、异常脱敏逐项断言。
- 名单先全量获取校验，再临时文件原子替换；旧文件、当前使用文件不被清理。失败或名单不完整状态可见。
- 沿旧表与字段，SQL 物理验证；不建立新的元数据表。全市场目标不能从部分报告推断。

## 限制

ETF 可可靠分类的字段与服务契约尚无证据，必须在实施该部分前调查验证；TA-Lib 版本同理。C02 共享限频及全市场覆盖是未完成前置条件，不把有限样本验收升级成最终验收。

## C03-M01：进度降噪维护实施计划

### 技术落位

- 只在 `src/pattern_detection/9-形态选股雷达.py` 内增加私有观察器协议、TTY `tqdm` 后端、非 TTY 文本后端与原因聚合辅助逻辑；不建立公共框架。
- `scan_pattern_radar` 仅新增关键字可选参数 `progress=None`。入口根据 `sys.stderr.isatty()` 选择后端，进度始终写 stderr；现有业务摘要、候选展示和报告路径继续写 stdout。
- `tests/pattern_detection/test_pattern_radar_io.py` 使用 FakeTqdm、FakeTextStream 与 FakeClock，先写失败测试并确认 RED，再实现最小生产变更。
- README 只更新人类运行说明；验收报告和 STATUS 记录真实命令、退出码及限制。

### 守恒与异常设计

1. 冻结 `codes` 后启动观察器；预筛产生终态的代码立即完成一次，eligible 代码只在第二循环的每个 continue、成功或异常分支完成一次。
2. 批量数据库读取失败时，为全部 eligible 代码补 `database_read_failed` 终态；已预筛跳过的代码不重复推进。
3. 只有扫描业务结果完成且入口的既有报告写入成功后才发送 finished；任意 `BaseException` 路径只执行幂等 close，`KeyboardInterrupt` 不转换。
4. `tqdm` 单实例使用 `mininterval >= 0.5`；文本后端用注入的 `time.monotonic` 执行“100 只或 60 秒”节流，不真实 sleep。
5. reason 聚合按 reason 字符串排序，控制台不再展开代码；JSON 报告结构与逐代码映射不变。

### 回归与防蔓延

- 对照静默/观察器两次运行，验证业务结果、报告 JSON、候选 CSV、SQL 参数与算法调用一致。
- 覆盖 category_unknown、not_yet_listed、target_date_missing、warmup_insufficient、data_invalid、scan_failed 和 database_read_failed。
- 运行 C03 专项测试、全量离线 pytest、目标文件 Ruff/格式与 `git diff --check`；全项目既有非本切片静态缺口单独如实记录。
- 不修改 `.specify/feature.json`，它继续指向 `specs/008-backfill-sector-windows/`，避免扰动 C06-M01；所有 C03 检查显式指定 `specs/003-run-pattern-radar/`。

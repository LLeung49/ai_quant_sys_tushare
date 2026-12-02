# C06-M01 需求规格：一、二级行业 61 日正式窗口

**状态：任务审查前。** 本切片为 C06 的有限回填子切片，目标是为 C07 提供同源、可审计的一、二级申万行业窗口，不运行 C07 排名。

## 用户场景

### US1：预览目标窗口

Given 目标日 `2026-11-19`、层级 `(1,2)`、观察数 61、来源 `tushare`；When 执行 preview；Then 从正式 qfq 日历推导 `2026-08-19..2026-11-19`，冻结 31 个一级和 134 个二级目录，最大审计键为 10,065，且不发请求、不写库。

### US2：有限取得并发布行业行情

Given preview 已通过；When 按目录请求 `sw_daily` 并读取 C05 PIT 成员/C01 qfq 事实；Then 每个取得完整 61 日序列的行业写入 `trade_sector_daily`，来源为 `tushare_sw_daily_v1`，成员缺口保持 partial/NULL；未发布或空源目录记录不可用，不创建假行情。

### US3：分层判断 C07 输入就绪

Given 发布和回读完成；When 审计每层行业的日期数、来源和目标日 coverage；Then 一级、二级分别统计候选，某层至少 20 个行业满足 61 日同源行情且目标日 `coverage_ratio >= 0.80` 才标该层 `READY`，否则为 `PARTIAL`。

## 外部业务意图输入

- `target_date`: `date`，本卡实际值 `2026-11-19`。
- `sector_levels`: `(1, 2)`，固定同时覆盖一级和二级。
- `observations`: `61`，固定满足 RS60。
- `source_stage`: `tushare`，禁止回退 AKShare。
- `execute`: `false/true`，preview 与真实发布使用同一校验路径。

系统自动推导交易日、行业目录、审计分母、请求预算和输入指纹，调用方不直接填写。

## 交付物验收期望

- 分层 preview：日期范围、目录数量、预期键数和请求预算。
- 行业日行情：已取得行业每个恰有 61 个唯一日期，字段和来源可审计。
- 成员统计：成员数、有效行情数、有效前收分母、涨跌平、量额及 partial 原因；缺失不填 0。
- 分层 readiness：一级、二级各自的合格行业、不可用目录和缺口原因。
- 物理写入继续使用 `trade_sector_daily`，不得创建新业务表。

## 功能需求

- **FR-001** 从正式 qfq 交易日历推导目标日前最近 61 个有效交易日；不足时拒绝发布。
- **FR-002** 冻结 SW2021 一级 31 个、二级 134 个目录；未发布目录进入审计分母，不静默过滤。
- **FR-003** `sw_daily` 逐行业有限请求，校验代码、日期、字段、OHLC、数值、重复和 4000 行饱和；网络/业务限流失败不可降级。
- **FR-004** 所有完整 61 日序列写入同一 `trade_sector_daily` 兼容表，`data_source=tushare_sw_daily_v1`，范围外数据不变。
- **FR-005** 成员按 C05 半开规则 `in_date <= d < out_date`，按日使用 C01 qfq；观察时间晚于目标日、无成员历史、缺行情均显式 partial/NULL。
- **FR-006** 统计守恒：涨+跌+平等于有效前收数；缺前收不计平盘。
- **FR-007** 单行业 61 日不完整时该行业不可发布；结构冲突、身份冲突或事务失败时整批回滚。
- **FR-008** 一级、二级分别计算 C07 readiness，每层至少 20 个候选才 READY。
- **FR-009** preview 零网络、零写库；execute 才允许正式库事务写入。
- **FR-010** 不运行 C07 排名，不补 2026-11-20 后日期，不做全历史或三级分类。

## 明确不做

不运行或持久化 C07 的 RS、评分、phase、Lifecycle；不使用 AKShare 正式数据；不改 C01/C05 公共接口；不人工补成员；不创建调度平台或新表；不连接旧库、提交、push、部署或定时。

## 验收标准

Preview 得到 61 日、31+134 目录、最大 10,065 键且零 IO；fixture 覆盖两层完整行业、缺日、重复、空源、成员 partial 和错误来源；独立测试库验证旧字段可读、幂等、回滚、NULL 和范围外保留；真实执行证据与功能证据分开。

## 上游依赖

依赖 C01 `trade_stock_daily_qfq`、C05 `trade_sw_industry/trade_sw_member_history`、C06 `fetch_sw_daily`、成员统计与持久化、统一 `TushareTransport`。正式库必须为 `ai_quant_sys_tushare`，测试库固定为 `ai_quant_sys_tushare_test`。

# Feature Specification: C01 股票与ETF有限行情采集

**Feature Branch**: `reinit/legacy-akshare-baseline`
**Created**: 2026-11-17
**Status**: C01已通过有限范围DoD；本地未提交，验收证据见docs/reports/C01-market-bars-acceptance.md
**Input**: 用户已确认[原料卡](../../docs/raw-materials/c01-collect-market-bars.md)。先复制固定旧版最小源码，用AKShare跑通，再切换TuShare；旧物理表优先，现成数据必须直接取。

## User Scenarios & Testing

### User Story 1 - 搬入旧采集器并跑通有限基线 (Priority: P1)

操作者明确选择一只股票或ETF及日期，用原采集逻辑把三轨写入独立新库，并用旧查询读取。先确认搬来的能力能运行，再换数据来源。

**Why this priority**: 这是后续来源迁移的可核对基线，不能用新实现替代旧基线。
**Independent Test**: 600519.SH、510300.SH分别采集2026-09-17至18，在A专用库实际检查三表结构、行数、来源和旧SELECT；真实失败如实记录。

**Acceptance Scenarios**:

1. **Given** 固定commit源码和明确范围，**When** 复制、记录hash并完成必要安全适配后运行AKShare，**Then** 两类证券各有完整三轨，同证券三表日期集合一致；可查原样来源和适配diff（AC-01、AC-02、AC-11）。
2. **Given** 相同输入，**When** dry-run或重复采集，**Then** 前者取数但零写入，后者不增加业务主键；不得把驱动影响行数当新增数（AC-08、AC-10）。
3. **Given** 没有显式证券、范围过大或目标日没有行，**When** 请求采集，**Then** 无效范围在取数前拒绝，缺目标日为pending且不写该证券、不报完整成功（AC-05、AC-08）。

### User Story 2 - 切换TuShare且保持旧消费契约 (Priority: P2)

操作者在A真实基线通过后，以相同日期采集股票和ETF到正式业务库`ai_quant_sys_tushare`。股票直接取得成品三轨，ETF仅在已核实能力缺口内适配复权因子，旧业务查询继续使用。

**Why this priority**: 完成数据源迁移，同时避免复制不必要的自算链。
**Independent Test**: 合成股票close三轨10/5/20必须逐值映射；ETF前日raw=4、factor=1.2、目标factor=1.5得到4/3.2/4.8；随后B有限真实采集及SQL回读单独验收。

**Acceptance Scenarios**:

1. **Given** 股票成品三轨及ETF日线/因子，**When** 接入TuShare，**Then** 股票只用stk_factor_pro，ETF用fund_daily/fund_adj；股票不请求daily/adj_factor、不自算；.OF不转换后缀（AC-03、AC-12）。
2. **Given** vol=123.45手、amount=6.789千元，**When** 入库回读，**Then** 得123.450000手、6789.0000元；价格六位规则明确，非法/溢出/不可精确容纳量额拒绝（AC-04）。
3. **Given** 静态股票源基准未知或ETF目标基准变化，**When** 更新已有窗口，**Then** 股票基准保持NULL且标明非点时历史；不完整覆盖或历史请求覆盖更新目标日被拒绝，失败三轨保持原值（AC-06）。

### User Story 3 - 失败时保留已有数据并给出可信结果 (Priority: P3)

操作者能辨认成功、partial、failed和pending，不会因一个接口/一次写入失败得到半套行情，也不会在错误文本中看到凭据。

**Why this priority**: 失败保护贯穿US1/US2；此故事验收混合请求和恢复，不推迟基础安全到最后。
**Independent Test**: 注入第二/第三表SQL失败，三表旧hash保持；另一证券可提交，整轮仍非success。默认测试、import和--help均零外部IO。

**Acceptance Scenarios**:

1. **Given** 两只证券且一只写入失败，**When** 执行单证券三轨事务，**Then** 失败者rollback、成功者单列；退出码1，不声称全请求原子（AC-05）。
2. **Given** 旧库URL、未知schema或含凭据异常，**When** 配置/请求失败，**Then** 连接前拒绝不允许的库；输出仅安全错误码，无配置值（AC-07）。
3. **Given** 满页、重复页、单日饱和、限流或超时，**When** 获取行情，**Then** 翻页/拆日有界，重复/无法证明完整则失败；最多3次尝试，无暗切来源（AC-09）。

### Edge Cases

- 证券数1/10/11、日期区间1/365/366自然日、反向/未来日期；ETF不得BJ或.OF，类别冲突拒绝。
- 空响应不是停牌；不使用历史最后一行推断当前停牌，C01传空accepted_suspended_codes。
- 缺三轨、目标日、因子；因子重复/非正；重复日期/越界代码日期、非有限值、OHLC包络错误、量化后价格为零均不能入库。
- 量额负数或超过物理精度；股票三轨价格不满足某个假定因子公式时仍按成品值映射，保留真正的原校验，不为过测放宽断言。
- 原main可能pending退出0，安全包装按结果修正；存在pending退出2，有失败且无pending退出1，全部成功才0。

## Requirements

### Functional Requirements

- **FR-001**: 必须逐文件保留固定旧commit `bb0f96d493f6634a08a21750d96bcdd606231926` 的来源/hash和安全适配差异；A真实股票/ETF及新库基线通过，才开始B业务改造（FLOW-01；AC-01）。
- **FR-002**: 必须沿用trade_stock_daily_raw、trade_stock_daily_qfq、trade_stock_daily_bfq三张物理BASE TABLE和旧七列SELECT，hfq映射旧bfq；按卡§7完整DDL实施，raw18/qfq16/bfq16列，量必要扩为DECIMAL(24,6)，不新增业务表（MIG-01；AC-02）。
- **FR-003**: 只引入所需源码/测试依赖，不恢复qs平台，不读写旧库和现存qs/行情；A只用临时对照库ai_quant_sys_tushare_akshare_baseline，B使用长期正式库ai_quant_sys_tushare，自动测试只用ai_quant_sys_tushare_test；正式/测试库跨切片复用、不含编号/日期（MIG-02；AC-11）。
- **FR-004**: 两类资产均须正向/失败验证；B显式股票/ETF分类，.OF拒绝、不改后缀；上市日/中文名不是有限取数前提（ASSET-01、META-01；AC-03）。
- **FR-005**: 必须区分手/元和三种价格；B量保留六位、金额千元只乘1000一次并精确容纳四位，溢出拒绝；价格ROUND_HALF_UP六位，误差≤0.0000005，量化为零拒绝（DATA-01；AC-04）。
- **FR-006**: 股票源静态基准未知时保持None/NULL并记录snapshot_observed_at，不冒充请求截止日或历史当时可得；ETF目标基准明确。不允许混快照/锚点的部分覆盖或历史覆盖更新目标日（DATE-01；AC-06）。
- **FR-007**: 每证券三轨同事务；第2/3轨失败rollback，其他证券可成功但整轮不得报success；重跑主键/业务值不变（SAFE-01；AC-05、AC-10）。
- **FR-008**: 默认离线且无需token/DB，import/--help零IO；明确DATABASE_URL、连接前校验专用schema，忽略的本地配置或环境变量存密钥，只输出安全码（SEC-01；AC-07）。
- **FR-009**: 必须显式证券/起止日、≤10只/≤365自然日、workers默认1最大2；不默认当天/名单，不开放missing-only；dry-run真实取数但零写（LIMIT-01；AC-08）。
- **FR-010**: 业务复制/编码前接口调查与有限契约探测、完整三表设计必须齐备；股票stk_factor_pro直接三轨，无自动因子回退；ETF仅按已调查缺口用fund_daily/fund_adj（DIRECT-01；AC-03、AC-12）。
- **FR-011**: 必须验证10000/5000/2000行上限、重复页/截断/代码日期完整性；受控请求无重定向、30秒/最多3次、无暗切源，缺因子不填1（DATA-01、SEC-01；AC-09）。
- **FR-012**: 结果保留逐证券失败/pending和真实来源；0仅全部完成，失败1，参数错误或pending2；不得输出内部details或把written_rows当新增数（SAFE-01；AC-05、AC-10）。

### Key Entities

- 证券日期行情：同一证券/日期分别有raw/qfq/hfq价格，量额保持一致；主键证券+交易日。
- 采集结果：逐证券成功、失败、pending及安全原因，来源/抓取时间/指纹；不新增任务实体表。
- 来源基准：股票成品基准可未知，ETF必要适配基准为目标日，抓取时间不等于历史可得时间。

## Success Criteria

### Measurable Outcomes

- **SC-001**: A/B各自完成股票及ETF两个有限真实样本，所有成功证券三轨日期集合100%相同，旧读取结果可核对。
- **SC-002**: 合成样本两证券×两日×三轨共12条业务行；重跑主键数及业务值不变；量额逐值正确、价格符合已定精度。
- **SC-003**: 故障注入后失败证券三轨旧内容100%保持；默认离线和安全输入验证零意外外部访问、零凭据输出。
- **SC-004**: 12项AC、11条上游约束及六项交付证据全部有实测结论；真实服务未通过则整卡不能标完成。

## Assumptions

无前置切片；C01开工时源码/测试/SQL尚不存在，现已按白名单交付。独立MySQL和安全凭据需实际核实，先前有限HTTP200只证明字段/可调用性，不等于业务通过。来源价格可不同，对照解释差异，不强求两供应商逐值相同。

不做：C02自动名单/日历/日更/缺口补采；扫描/CSV、申万、页面、研究、回测、财务、交易；不动旧库/qs/既有行情，不新建发布/补采/审计表或快照平台，不push/部署/定时/全量历史。

## Clarifications

2026-11-17结构化检查：范围、字段、身份键、错误/空结果、安全、性能边界、来源语义、外部依赖均已由确认卡限定；消歧通过，无未决歧义，未新增用户决策。CLI而非UI，无障碍/多角色不适用。本轮只生成设计与任务，不声称运行质量达标。

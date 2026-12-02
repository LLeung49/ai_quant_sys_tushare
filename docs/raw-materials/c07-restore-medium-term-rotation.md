# C07 板块轮动中期：原料卡

C07 是板块轮动的“中期体检单”：用户选日期和一级/二级行业，系统把目标日前确实可用的行业行情、成员统计和历史窗口交给中期模型，返回排名、阶段和生命周期；数据不足时明确说明，不能用空榜单表示“没有机会”。本轮只写原料卡，不进入 spec、plan、tasks、编码或实施。

## 1. 位置与边界

```mermaid
flowchart LR
  C05["C05 成员历史"] --> C07["C07 中期计算"]
  C06["C06 行业日线与覆盖"] --> C07
  Q["C01/C02 个股事实"] --> C07
  C07 --> DB[("run_log + 中期快照")]
  DB --> API["日期/快照/历史/回放 API"]
  API --> UI["中期排名/生命周期页面"]
```

负责一级/二级中期计算、结果快照、运行状态、日期可用性、历史轨迹读取和只读页面闭环。不负责 C08 短期、C09 回放算法、C10 行情抽屉、MACD 池、研究候选、财务、Repair Alpha、全量历史下载和策略调参。

## 2. 固定旧实现与四步对比

固定旧提交：ai_quant_sys@bb0f96d493f6634a08a21750d96bcdd606231926。已物理记录的固定 blob 和报告证据如下；本轮 GitHub 原始文件请求因 DNS 失败，未把网络失败当成源码读取成功。

| 路径/表 | 固定证据 | 已确认契约 |
| --- | --- | --- |
| sector_rotation2.run_daily | 固定提交，M01 清点 | --as-of-date 日期、--level 2/1；保留评分、生命周期、历史快照 |
| sector_rotation2/data_loader.py | 6dabd693a526c7d7f1a2015240dd3f0c7820761b | 读取 close_idx、total_amount、成员统计，历史窗口至少 60 行 |
| sector_rotation2/api/repository.py | d777520f00859916cae5430a7ac901261f6cb5e2 | 行业 K 线最多 350 根，量额对外映射为 volume/amount |
| sector_rotation_sector_daily_snapshot | M01 固定 DDL 记录 | as_of_date/sector_level/sector_name/model_version/run_id 身份；rs_5/20/60、广度、评分可空 |
| sector_rotation_run_log | M01 固定 DDL 记录 | run_id 主键；日期、层级、版本、status 非空；API 保留成功/失败语义 |
| Web api.ts | M01 固定链接 L120-L173 | /available-dates、/calendar-availability、/snapshot、/sector-history、/replay |

四步：①旧版按显式日期和级别读取行业日线/成员统计，计算 RS（5/20/60）、广度、评分、阶段/生命周期并写日志和快照；②改用 C06 已隔离的 TuShare sw_daily 与 index_member_all，避免旧等权指数拼接；③只增加来源、覆盖、可用性、输入指纹和缺口门禁，保留旧表名、字段语义和 API；④三大坑是成员时点漂移、官方/旧自建序列拼接、窗口缺行填零。代码级防范是按 in/out date 取 PIT 成员、每次运行锁定 source_stage、有效观察日计数且缺失保持 NULL。

评分公式、阶段枚举、生命周期阈值和默认模型版本仍须在实施前从固定提交逐函数核对，不能凭空发明。

## 3. 约束承接

### 3.1 上游架构约束承接表

| 上游约束 | C07 落实 |
| --- | --- |
| 固定旧源码只读，先 AKShare 后 TuShare | 先隔离基线复现最小样例，再 TuShare 对照；不连接旧库 |
| 旧实际表/字段优先 | 物理核对 run_log、sector_daily_snapshot、trade_sector_daily；不以 Python 对象属性代替兼容 |
| 直接数据优先 | C06 sw_daily、index_member_all；只有无成品的广度/生命周期才最小派生 |
| 缺失不填 0、来源可见 | 返回 availability、coverage_status、data_source、source_observed_at |
| 历史成员不能被当前成员替代 | 按目标日有效期过滤；未知历史返回 partial/NOT_AVAILABLE |
| 官方与旧序列不拼接 | 基线库与 TuShare 数据隔离，输入带 source_stage |
| 中转共享 200 次/分钟 | 统一 transport，重试计数，HTTP/业务 429 退避，不绕过锁 |
| 三标签、驾驶舱只读 | 只恢复中期页面/API，不实现后续候选写入 |

无批准例外。C06 正式库目前只有 801016.SI/2026-11-19 一行、23 个成员中 22 个有行情、coverage=partial，不能包装成中期排名。

## 4. 具象业务走查

用户选择 2026-11-19、二级、tushare。服务检查 PIT 成员与历史窗口；当前正式库只有一天行业行情，返回“数据不足，不能生成 5/20/60 日排名”，并显示来源、22/23 覆盖和缺口。具备 60 个有效交易日的 fixture 中，才计算 rs_5/20/60、广度和排序；缺成员的涨跌停/换手率保持 NULL。

时序：页面请求 snapshot → API 校验交易日和窗口 → 读取 C05/C06 → 校验来源、日期、覆盖 → 中期计算 → 事务写 run_log 与快照；足够则返回排名/阶段/生命周期，不足则返回 NOT_AVAILABLE/partial 和缺口。

```mermaid
sequenceDiagram
  actor U as 研究者
  participant W as 中期页面
  participant A as C07 API
  participant F as C05/C06 事实
  participant E as 中期计算
  participant D as 项目数据库
  U->>W: 选择日期、级别和来源
  W->>A: 请求目标日快照
  A->>F: 读取 PIT 成员、历史窗口和覆盖
  A->>E: 仅提交同源且已验证的输入
  alt 窗口和输入足够
    E->>D: 事务写运行日志与快照
    A-->>W: 排名、阶段、生命周期和来源
  else 输入不足或来源混用
    A-->>W: partial/not_available 与缺口
  end
```

## 5. 处理规则与契约

输入意图：as_of_date、sector_level（1/2）、source_stage（akshare_baseline/tushare）、model_version（固定旧版默认 v1）。系统衍生：交易日窗口、PIT 成员、必需字段、run_id、input_fingerprint。流程为 resolve_window → load_pit_inputs → validate_coverage → compute_verified_metrics → persist → read API。

RS 仅在 5/20/60 个有效交易日满足门槛时计算；广度分母为同日有可验证收盘的成员数，零分母为 NULL；缺涨跌停、换手率或生命周期输入时为 NULL/不可用；不把停牌、未上市、空响应合并为零。

```python
@dataclass(frozen=True)
class MediumTermRotationQuery:
    as_of_date: date
    sector_level: Literal[1, 2]
    source_stage: Literal["akshare_baseline", "tushare"]
    model_version: str = "v1"

def load_medium_term_rotation(
    query: MediumTermRotationQuery,
) -> MediumTermRotationResult: ...
```

一行行看：日期由调用方明确传入；级别只允许一级或二级；来源阶段阻止两种指数串线；模型版本进入快照身份；返回结果必须同时含业务排名和可用性审计。

## 6. 输入输出字典

| 层级 | 字段 | 类型 | 示例/约束 |
| --- | --- | --- | --- |
| 意图 | as_of_date | date | 2026-11-19，调用方显式传入 |
| 意图 | sector_level | Literal[1,2] | 2，不隐式全层级 |
| 意图 | source_stage | 枚举 | tushare，与基线隔离 |
| 意图 | model_version | str | v1；固定旧版默认值，参数变化必须升版本 |
| 衍生 | trade_dates | tuple[date,...] | 交易日历推导 5/20/60 日 |
| 衍生 | pit_members | 成员快照 | C05 in/out date 查询 |
| 衍生 | run_id/input_fingerprint | UUID/str | 内部生成和审计 |
| 结果 | rs_5/20/60、breadth、score | Decimal 或 NULL | 输入不足不得填 0 |
| 结果 | phase/lifecycle/rank | 枚举/int 或 NULL | 旧源码核验后发布 |
| 审计 | availability | available/partial/not_available | 页面必须展示 |
| 审计 | coverage_counts、data_source、source_observed_at | 结构化/datetime | 例 23/22、tushare_sw_daily_v1 |

## 7. 物理存储

### 7.1 旧结构、当前存量与目标结构三方对比

| 对比 | 固定旧结构 | 当前存量 | C07 目标 |
| --- | --- | --- | --- |
| sector_rotation_run_log | run_id CHAR(36) 主键；日期/层级/版本/status 非空 | 正式新库未证明存在 | 先 SHOW CREATE TABLE，再按旧成功/失败语义最小兼容 |
| sector_rotation_sector_daily_snapshot | 五个身份字段；RS/广度/评分可空；前四项唯一 | 正式新库未证明存在 | 保留身份和可空指标，来源/覆盖列须做兼容设计 |
| trade_sector_daily | 行业 OHLC、量额、成员统计 | C06 已在正式库创建目标表并写入 801016.SI/2026-11-19 一行 partial 数据 | 只读 C06，不在 C07 重建行业日线 |

同一日期、层级、行业、模型版本只能有一个成功快照；失败运行保留日志且不覆盖旧成功结果；相同输入指纹重跑幂等。

## 8. 验收与 Inner Harness

均为 NOT_RUN。离线 fixture 固定两行业、60 个交易日、成员调入/调出、停牌、缺前收、两种来源不同点位；断言 RS 周期、广度分母、NULL、排序、来源隔离。独立 ai_quant_sys_tushare_test 物理验证 DDL、唯一键、成功/失败日志、快照回读、回滚和幂等。API 断言日期、级别、版本、可用性、错误信封；页面断言排名、阶段/生命周期、来源和不可用原因可见。

## 9. 不做清单

不实现 C08、C09 算法、C10 抽屉、C11-C14 候选和驾驶舱写入；不拼接官方与旧等权序列；不用今天成员替代历史；不猜评分/阶段/生命周期/涨跌停/换手率；不建通用平台、不连旧库、不全量下载、不远端/push/部署/定时；不把 C06 一行业一天包装成排名。

## 10. 专属 Inner Harness 断言

fixture 路径拟为 tests/fixtures/c07/medium_term_rotation.json，目标日 2026-11-19，包含 60 日窗口、23/22 覆盖、成员变更和两来源。断言目标日贯穿日志/快照/API；同来源可幂等重跑；窗口不足使 rs_60/score/phase/lifecycle 为 NULL 或不可用；22/23 显示 partial；来源切换被拒绝；失败不覆盖成功快照。

## 11. 交付物白名单

实施获确认后才允许触及：src/morning_conference/sector_rotation2/medium_term_rotation.py、data_loader.py、api/repository.py、api/router.py；sql/004_sector_rotation_medium_term.mysql.sql；web/src/features/sector-rotation/SectorRotationPage.tsx、api.ts 及实际调用的 chart/ranking/lifecycle/detail/filters 文件；tests/fixtures/c07/medium_term_rotation.json、tests/morning_conference/test_medium_term_rotation.py、tests/integration/test_sector_rotation_medium_term_mysql.py、tests/api/test_sector_rotation_medium_term.py；docs/reports/C07-medium-term-interface-research.md 和 C07-medium-term-acceptance.md。本轮不创建代码、测试或规格计划文件。

经任务审查软停点批准，为提供真实后端 API 依赖和可构建页面，白名单增加 pyproject.toml、uv.lock、web/package.json、web/package-lock.json、web/index.html、web/tsconfig.json、web/vite.config.ts、web/src/main.tsx。只恢复 C07 所需最小构建入口，不恢复 C08-C10 页面或无关依赖。


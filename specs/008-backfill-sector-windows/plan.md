# C06-M01 实施计划

## 技术栈与边界

Python 3.11、现有 `.venv`、PyMySQL、Pandas/NumPy、现有 TuShare transport、pytest/Ruff。凭据只走环境变量或忽略的 `.env`。不切换分支、不清理既有工作区、不连接旧库。

## 模块落位

| 层 | 文件 | 职责 |
| --- | --- | --- |
| 命令与上下文 | `scripts/backfill_c06_sector_windows.py` | preview/execute、日期推导、目录冻结、结果输出 |
| 核心服务 | `src/morning_conference/sector_rotation/sector_market_data.py` | 分层预检、取数编排、成员统计、原子发布、readiness |
| 既有取数 | `src/data_ingestion/sw_daily_source.py` | 复用字段/单位校验，不修改 |
| 既有成员 | `src/morning_conference/sector_rotation/industry_meta.py` | 复用半开成员语义，不修改 |
| 物理表 | `sql/003_sector_daily.mysql.sql` | 继续使用，不新建表 |
| Harness | `tests/fixtures/c06/sector_windows.json`、`tests/morning_conference/test_sector_windows.py`、`tests/integration/test_sector_windows_mysql.py` | 两层目录、失败注入、事务与回读 |
| 证据 | `docs/reports/C06-M01-sector-windows-acceptance.md` | 六项证据与真实有限结果 |

## 处理顺序

1. Fixture 与失败先行测试锁定 61 日、165 目录、空源和 partial。
2. 扩展服务层分层 preview，不触碰 C07 和固定旧 builder。
3. 逐行业对账：完整 61 日才可发布；单行业空源记录缺口；身份/结构冲突整批停止。
4. 批量读取 C05 PIT/C01 qfq，保持半开规则、NULL 和统计守恒。
5. execute 单事务发布、回读并生成按层 readiness；异常 rollback。
6. 真实执行前核对正式库和共享请求预算；真实结果单独留证。

## Gotcha 防护

- 61 日而非 60 行：由 qfq 日历反推并断言每行业恰 61 行。
- 事后成员观察：保存 partial 原因，绝不升 complete。
- 165 行业局部失败：空源按目录记录；结构、身份或事务错误整批回滚。

## 完成定义

Inner Harness、独立 MySQL、全量离线、适用 Ruff/format、diff check、白名单物理存在全部通过；功能和真实覆盖分开判定。

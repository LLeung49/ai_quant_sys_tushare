# 数据层离线实现与边界

日期：2026-10-30。当前可执行的是**合成/Mock 数据的完整离线链路**；MySQL 发布契约已在独立本机开发库做过受控真实集成验证，真实 TuShare 的能力矩阵仍未完成。

## 已实现

- `transport.py`：限定 HTTPS、接口参数、请求数/总时限/响应体大小、有限重试、无重定向、脱敏错误和审计摘要。
- `ingestion.py`：`daily` 类接口按日期和代码分片；请求前按参数长度切代码集合，满页递归拆分，单日单代码仍满页则失败；分片结果与拆分决策持久化，重启可恢复；检查点键为固定长度哈希，拒绝重复及范围外行。空响应只是空响应，不视为停牌。
- `adapters/stock.py`、`adapters/fund.py`：raw 股票/场内基金 OHLC 与手/千元→手/元；因子采用严格的代码、日期、正有限数校验。
- `projection.py`：显式 raw/qfq/hfq，qfq 用窗口结束锚点，hfq 用显式基础日；版本哈希包含输入值和版本；缺因子失败，不填充。负前复权进入隔离门禁。
- `reference.py`：交易日历、证券上市区间、申万历史成员有效区间与信息可得时间的规范化；预期证券集合必须明确给定观察截点。
- `storage.py`：SQLite staging、证据排除、质量报告、持久检查点、幂等请求、发布指针 CAS、不可变 release、回退、历史窗口读取和哈希校验。发布门禁要求每个预期键具备三轨或证据排除。
- `pipeline.py`：股票/基金的 Mock 可执行获取→归一化→因子→投影→staging→门禁→发布入口。`demo.py` 提供临时库演示。
- `storage_mysql.py` 提供接收调用方 DB-API 连接的 MySQL Store，要求字典行、已选中的独立项目 schema；发布时锁住 batch 和 current 行。离线方言对照测试借助 SQLite 模拟 MySQL 查询及 JSON 重排；另有显式 opt-in 的真实 MySQL 集成测试。
- `sql/001_data_releases.mysql.sql` 已在本机独立开发库执行。`cursor` 是 MySQL 保留字，DDL 和 MySQL 方言 SQL 均以反引号转义；没有迁移执行器，不得用于旧库。

## 接口依据与未验证项

[TuShare 股票日线](https://tushare.pro/document/2?doc_id=27)说明 `daily` 支持逗号分隔多个 `ts_code`、单次最多 6000 行、`vol` 为手、`amount` 为千元。
[场内基金日线](https://tushare.pro/document/2?doc_id=127)文档也是 `vol` 手、`amount` 千元；实际第三方端点响应仍未探测。
[交易日历](https://tushare.pro/document/2?doc_id=26)列出 `exchange/cal_date/is_open/pretrade_date`，其中样例不总含前交易日，因此解析器允许缺失。
[申万分级成员](https://tushare.pro/document/2?doc_id=335)返回 `l1/l2/l3_code`、`in_date/out_date`，单次最多 2000 行；本地适配按层级映射到 canonical `index_code`。
股票[复权因子](https://tushare.pro/document/2?doc_id=28)提供 `ts_code/trade_date/adj_factor`。接口文档及权限并不证明第三方端点已开通这些能力。

真实 TuShare 小样本已确认 `trade_cal` 可访问、股票 `daily` 在 2025-10-30 返回 5,431 行及预期字段；权限、速率、数据精度与历史覆盖尚未完成。MySQL 8.4 已在本机独立开发库实际验证；PyMySQL 1.2.3 已锁定。真实测试只在 `QUANT_SYS_RUN_MYSQL_INTEGRATION=1` 与本地 `.env` 同时存在时执行，写入随机 scope 并清理；默认测试保持离线。
`fund_daily`/`fund_adj` 的样本响应、字段和权限仍需真实小样本确认。股票基础信息的历史变更和停牌证据来源未接入；调用者必须提供可信预期键，缺口会阻断发布。
`index_member_all` 默认只返回最新成员的行为需在真实回补时明确请求历史，不能拿当前成员反推过去。
检查点保存供应商数据行，正式部署前需确定数据许可、保留期和本地文件权限。
同一请求键须代表固定输入版本；因子/原始数据有修订时使用新请求键、重建投影和下游快照。

## 使用与下一步

```sh
uv sync --frozen --extra api --extra data
.venv/bin/quant-sys data-demo
.venv/bin/pytest -q
.venv/bin/ruff check src tests
.venv/bin/ruff format --check src tests
```

数据库下一步是建立受限运行时账号、再验证该账号只拥有项目 schema 的最小读写权限；凭据只在本机环境变量或忽略的本地配置提供，不发送到聊天。之后完成 TuShare 基金/因子/日历/申万的小样本能力矩阵，再推进 M3 扫描算法与 API。

新库初始化文件已准备好：`sql/000_create_dev_schema.mysql.sql` 固定创建 `ai_quant_sys_tushare_dev`，若已存在则失败；`sql/001_data_releases.mysql.sql` 只创建 `qs_*` 表。代理沙箱无法连接本机 MySQL，需在用户自己的 Terminal 执行并核对结果：

```sh
cd /Users/liangnuxi/projects/ai_quant_sys_tushare
mysql -u root < sql/000_create_dev_schema.mysql.sql
mysql -u root ai_quant_sys_tushare_dev < sql/001_data_releases.mysql.sql
mysql -u root -N ai_quant_sys_tushare_dev -e 'SHOW TABLES;'
```

这一步仅用于本机新库 DDL 验证，应用运行时仍不得使用 root。正式接入前创建只具备项目库读写权限的独立账号，并在忽略的本地配置中保存凭据。`mysql_secure_installation` 可交互设置 root 密码；设置后上述命令应使用 `-p`，密码在提示处输入，不写进命令行或聊天。真实存储测试运行命令为 `QUANT_SYS_RUN_MYSQL_INTEGRATION=1 uv run --env-file .env --no-sync pytest tests/test_mysql_integration.py -q`；它绝不应连接旧库或生产库。

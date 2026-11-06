# ai_quant_sys_tushare

独立量化研究工程，已具备有限范围行情准备与形态雷达离线验证闭环。完整需求见 [任务书](docs/PROJECT_BRIEF.md)，
实际限制和下次入口见 [状态](docs/STATUS.md)。原 docs/init 文件完整保留。

Mac arm64 已验证 Python 3.11.15。安装 uv 后：

```sh
uv sync --frozen --extra api
.venv/bin/quant-sys config-check
.venv/bin/pytest -q
.venv/bin/ruff check src tests
.venv/bin/ruff format --check src tests
.venv/bin/uvicorn quant_sys.api:app --host 127.0.0.1 --port 8000
# 另一终端
curl http://127.0.0.1:8000/health
```

健康响应 `{"status":"ok","mode":"offline"}` 只证明应用存活。
核心无第三方运行依赖；API 服务需 api extra；开发工具通过默认 dev 组安装。
`uv.lock` 锁定全部已声明依赖。首次安装需网络或完整缓存，本轮离线安装补救细节见 STATUS。

配置读取环境变量，不自动加载 .env。可用 `uv run --env-file .env --no-sync quant-sys config-check`
显式加载被忽略的本地配置。`.env.example` 无凭据；无需 token 即可验证 M0。
`config-check` 无效配置退出1，离线凭据缺失允许退出0；`--require-live` 缺凭据退出1。
仅校验配置状态，不验证接口权限或数据库连通性。第三方端点并非官方保证。
不要输入已泄露旧 token；新 token 仅本地注入，不发到聊天或日志。

前端位于 web，React/TypeScript/Vite 占位。使用 Node 22.12+（本机26.0.0）运行 `cd web && npm ci && npm run build`。
React19.2.5/TypeScript5.9.3/Vite7.3.2 精确锁定于 package-lock.json，已通过安装与构建；业务尚未迁移。
TA-Lib 已通过 uv 锁定并在本机运行；本机 MySQL 和有限端点验证范围见 STATUS。完整扫描与真实数据端到端仍未验收，回测依赖尚未安装。
本项目未创建远程、push、部署或执行全量历史下载；有限真实样本范围见 STATUS。

项目文档： [调研](docs/IndustryResearch.md) → [需求](docs/DemandAnalysis.md) → [技术方案](docs/TechnicalSolution.md) → [实施指引](docs/AiProgrammingGuide.md)。

M1 已增加股票日线首切片：受控HTTPX请求、raw行情归一化和覆盖报告。
安装数据依赖 `uv sync --frozen --extra api --extra data`；
运行 `.venv/bin/pytest tests/test_stock_slice.py -q` 验证完整离线调用链。
接口与当前边界见 [M1 股票切片](docs/M1_STOCK_SLICE.md)。
真实端点的有限小样本证据、未确认权限和单位边界见 [TuShare 能力报告](docs/TUSHARE_CAPABILITY_REPORT.md)；它不代表历史回补或全市场验收。

数据层离线演示：`.venv/bin/quant-sys data-demo`。该命令在临时 SQLite 数据库中构造合成
raw/因子，发布 raw/qfq/hfq，读取三轨窗口后删除临时库；不访问 TuShare 或用户数据库。
离线实现、接口依据、局限与 MySQL 草案见 [数据层说明](docs/DATA_LAYER_IMPLEMENTATION.md)。
MySQL 8.4 的 DB-API 适配位于 `storage_mysql.py`；`mysql` extra 锁定 PyMySQL 1.2.3，且已在独立
本地开发库验证检查点、发布、读取和回退。默认测试不会连接数据库；仅在本机显式运行：

```sh
QUANT_SYS_RUN_MYSQL_INTEGRATION=1 uv run --env-file .env --no-sync pytest tests/test_mysql_integration.py -q
```

该测试写入随机 scope 并在 `finally` 清理；只能针对 `DATABASE_URL` 指向的独立项目开发库运行，绝不能指向旧库或生产库。

## 有限行情与扫描入口

先安装所需 extra，配置 `.env` 并确认数据库为独立项目开发库。以下是有限样本，不代表全市场；`prepare-market` 的显式有限范围最多 10 只证券、最多 365 天，依赖真实交易日历及接口权限。日常本地名单不受 10 只限制，但性能和全市场能力未验收。当前尚无上市/停牌覆盖证据时，即使保存了可用行情也会报告 `partial` 并以退出码 2 提醒不能声称完整。日常更新可以不传代码，使用独立保存的证券名单，并默认回看 10 个自然日；`--retry-missing` 仅补持久化缺口。名单记录观察日期，不能用于观察日期之前的历史目标日；名单与覆盖完整性仍未验收。

```sh
uv sync --frozen --extra api --extra data --extra mysql
# 按需刷新当前证券资料；这不是历史行情下载
uv run --env-file .env --no-sync quant-sys refresh-universe --asset-type a_share
uv run --env-file .env --no-sync quant-sys refresh-universe --asset-type exchange_etf
uv run --env-file .env --no-sync quant-sys prepare-market \
  --asset-type a_share --code 600000.SH --start 2025-05-01 --date 2025-10-30
uv run --env-file .env --no-sync python 'src/pattern_detection/9-形态选股雷达.py' \
  --date 2025-10-30 --stock 600000.SH --name '600000.SH=浦发银行'
uv run --env-file .env --no-sync python 'src/pattern_detection/10-MACD全市场扫描选股.py' \
  --date 2025-10-30 --stock 600000.SH --name '600000.SH=浦发银行'
```

两个扫描入口也可以省略日期和证券代码：此时读取本地已有范围及最新数据日期，不代表全市场。准备数据时会尝试获取并记录证券名称；仅当名称在目标日或之前已观察到时，扫描入口才自动使用它。历史扫描如无可用名称，需要使用 `--name` 指定；名称用于旧版 ST 过滤，不能用代码代替。名单完整性、全市场日常效率及历史状态尚未验收。CSV 写入本地 `outputs`。供应商授权、ETF 单位/历史范围和复权历史修订仍需单独验证。

B02 形态雷达已完成有限范围开发验收，见 [验收报告](docs/reports/B02-acceptance-report.md)。它只读取本地已准备行情，不触发 TuShare 请求：最多读取 120 根，至少需要 60 根，最后日期和复权锚点须匹配目标日。上面的准备范围为预热留出了空间，实际可用根数仍由交易日及数据完整性决定；仅更新最近 10 天不能替代首次窗口准备。

终端按股票、ETF/基金分别显示双重共振、底背离、看涨形态及统计；单信号组仅显示前 30 项，统计包含全部命中。候选 CSV 保留旧版 14 列、UTF-8 BOM、A/B/C 分级和排序。ST/st 字符串、±9.9% 等是继承的旧筛选规则，不是官方证券状态或涨跌停判定。无命中与行情不足分开报告；有可扫描证券时退出 0，全部不可扫描或数据库/输出失败时退出 1，参数格式错误退出 2。没有候选时不新建 CSV，也不删除历史同日文件，应以本次输出路径为准。

默认省略代码只扫描本地已准备范围。名称缺失须提供有依据的 `--name`，不会用代码冒充名称。B03 MACD 扫描仍待独立切片验收；以上兼容入口存在不代表其整卡已交付。复现 B02 无凭据验证：

```sh
.venv/bin/pytest -q tests/test_pattern_radar.py tests/test_pattern_radar_cli.py
```

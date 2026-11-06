> 当前入口（2026-11-07）：B01、B02 有限范围 DoD 已完成，项目基线 `6646539`；**B02 本轮交付待 Review/提交**，见 [B02 报告](reports/B02-acceptance-report.md)。下一候选 B03。历史任务待审核和 G2/G3 阻断不代表当前状态。

# 实际状态与下次入口

日期：2026-10-29。M0 可离线工程交付已落盘并验证；**M0 尚有 Git 初始化环境阻塞，未全部验收**。
用户原有 docs/init 两文件、系统文件均保留；docs/PROJECT_BRIEF.md 与原件 cmp 一致。
工作目录 /Users/liangnuxi/projects/ai_quant_sys_tushare，初始 git status 确认无父仓库管理。
`git init -b main` 实际失败：`.git: Operation not permitted`。当前权限对 .git 仅允许读；未绕过限制，未提交/配置远程/push/部署。

## 完成内容

- AGENTS.md 持久入口；PROJECT_BRIEF/ARCHITECTURE/DATA_CONTRACT/ROADMAP/LEGACY_INVENTORY/本文件及 M0 清单。
- 旧库只读固定 commit bb0f96d493f6634a08a21750d96bcdd606231926，关键源码/API/SQL/测试证据见清单及 legacy-evidence.json。
- Python src 包、pyproject/uv.lock/.python-version、无外部 I/O ASGI /health、配置状态 CLI。
- Decimal canonical bar、三种显式价格模式、手/元单位、合成 fixture、11个测试。
- React/TS/Vite 占位、package-lock.json、Mac Python/前端 CI、忽略规则、空凭据样例、README。

## 实际验证证据

环境：Darwin arm64；CPython 3.11.15；uv 0.11.6；Node 26.0.0 / npm 11.12.1。
Python 核心零第三方依赖，api extra Uvicorn0.46.0；开发 pytest9.0.3/ruff0.15.12/httpx0.28.1，传递依赖锁文件。
前端 React19.2.5/TS5.9.3/Vite7.3.2，基于可用缓存选兼容版本，未搬完整旧前端。

| 命令/操作 | 实际结果 |
| --- | --- |
| git ls-remote 旧仓库 HEAD | DNS失败；改用连接的 GitHub fetch 固定commit成功 |
| uv lock --offline（最终配置） | 成功，17包 |
| uv sync --offline --frozen --no-group dev | 核心 editable 安装成功 |
| 完整 uv sync --offline --frozen --extra api | 失败，缓存wheel缺可直接下载归档；不能算通过 |
| 缓存补救安装 | 复制只读 uv 缓存至/tmp，按缓存dist-info/WHEEL重建临时wheel，用 uv pip install --offline --no-index --find-links /tmp/quant-wheels 安装锁定工具和Uvicorn；未更改原缓存 |
| pytest 首次执行 | 预期 ModuleNotFoundError（产品模块未实现），实现后重跑 |
| .venv/bin/pytest -q | 11 passed |
| .venv/bin/ruff check src tests | All checks passed |
| .venv/bin/ruff format --check src tests | 5 files already formatted |
| UV_CACHE_DIR=/tmp/quant-uv-cache uv build --offline | sdist 与 wheel 均成功 |
| 全新 /tmp/quant-clean-venv 安装项目wheel并运行 CLI | 成功；证明非editable核心可安装 |
| quant-sys config-check（无token/DB） | 状态输出、退出0，无配置值 |
| config-check --require-live（移除token/DB） | 退出1；测试含合成凭据后退出0、无效配置退出1与脱敏断言 |
| HTTPX ASGITransport GET /health、/unknown | 200 offline / 404；进程内HTTP验证，无真实行情/DB请求 |
| npm install/ci --offline --ignore-scripts --cache /tmp/quant-npm-home --prefix web | 成功；从本机缓存tgz恢复缺失packument元数据到/tmp，未修改用户缓存 |
| npm run build --prefix web | tsc通过，Vite构建26模块成功 |
| uv pip install --offline TA-Lib | 失败，缓存无包；可安装性尚未验证 |
| cmp docs/init/PROJECT_BRIEF.md docs/PROJECT_BRIEF.md | 一致 |

网络安装及远程 CI 未运行；本机缓存补救不等于在线干净环境安装已通过。
健康测试限制socket外连，默认测试完全离线。尚未验证端口监听/浏览器交互，仅ASGI请求与前端构建。

## 未实现与待核验

- Git本地仓库初始化受权限阻塞；用户在终端当前目录执行 `git init -b main`，或调整会话 .git 写权限后重试。
- FastAPI/Pydantic Core未安装，M0使用独立ASGI；M1切入框架时增加依赖并锁定。
- 数据、MySQL、回测依赖按用途规划但尚未安装锁定；TA-Lib需联网/可用wheel验证。
- 无 transport/真实采集/复权计算/DB schema/发布机制/算法迁移；中文兼容脚本留M3。
- 前端只有明确待迁移占位；MACD池、中期、短期、回放、K线、研究驾驶舱均未迁移。
- 旧页面完整正文、后端依赖/全库DDL、bfq命名、指数编制/许可仍需核验，详见 LEGACY_INVENTORY。
- 无token、数据库；第三方端点、15000积分实际权限/单位/限额均未验证。

## 下次可直接继续

1. 先读 AGENTS.md、本文件与任务书；检查 Git权限并初始化（仅仍无Git管理时），核验忽略规则，记录结果。
2. 网络允许时执行 README 的 `uv sync --frozen --extra api` 和 `npm ci`，核验标准全新安装；运行CI。
3. 获得M1授权后，先逐页核验官方候选接口文档，建立字段/单位/权限矩阵；实现受控transport离线测试。
4. transport必须HTTPS、禁用重定向、有限超时/重试、脱敏错误；分页满页/重复/429/超时/断点为必测。
5. 再实现股票/基金适配与因子投影的合成边界测试；不开始全量下载、不设计策略。

推进M1需要用户：授权M1范围；如要真实能力探测，在本地安全注入新签发 token（先撤销旧token），
确认第三方端点使用及数据许可/样本品种范围。无需把token发聊天，纯离线M1不要求token或数据库。
旧源码复制复用前确认许可。M2再提供独立新schema连接，不需要旧库写权限。

## 2026-10-29 GitHub 连接复核

- 当前会话已发现 GitHub MCP 工具。调用 `github_get_repo(repository_full_name="LLeung49/ai_quant_sys")` 成功，返回旧仓库元数据（`isError=false`）。因此 GitHub 连接当前可用于该仓库的只读查询；本次未验证写入能力，也未创建或修改远程资源。
- 本地 `git` 网络链路和 `.git` 写权限仍以各自实际验证为准；这次 MCP 成功不代表先前 `git ls-remote` DNS 失败或 `git init` 权限阻塞已解决。
- 下一步按任务范围继续用固定 commit 只读核验旧仓库；如需新仓库远程创建或 push，须另获授权。

## 2026-10-29 四项 numi skill 文档初始化

执行顺序：numi-project-research → numi-project-requirements → numi-technical-design → numi-implementation-guide。
每项均实际读取本地SKILL.md、references/writing-guide.md、assets/document-template.md；文档按上游完成后读取再承接。

新增交付：

- IndustryResearch.md：四类行业架构路线、比较矩阵、具体数据问题场景、可借鉴机制与不做清单，附官方资料与许可状态。
- DemandAnalysis.md：角色、全部保留功能、正常/异常/持久结果验收、四层研究质量边界、十个候选垂直切片。
- TechnicalSolution.md：分层/时序/状态图、不变量等级、领域模型/SPI、逻辑schema、版本/PIT、原子发布及失败恢复、页面兼容差距。
- AiProgrammingGuide.md：阅读顺序、现有/待建Harness、受保护路径、第三方API核验、SpecKit映射、Loop11段卡模板及M1首卡、失败恢复与文档生命周期。
- AGENTS.md、README.md仅追加文档链入口；本轮未修改业务代码、测试、依赖锁或CI，未启动M1实现。

外部只读资料：通过web读取TuShare daily官方文档、Backtrader Data Feeds与官方仓库、Qlib及vn.py官方仓库。
确认daily的vol手/amount千元；新adapter设计采用金额×1000，真实第三方端点尚未验证。其他接口单位/权限仍待逐页核验。
Qlib.ai首页不可达，改读官方GitHub；通用行情页面未提取到足够正文，不以此声称pro_bar已核验。
外部框架只作页面级调研，未固定其源码commit、未复制或引入；旧项目仍固定原commit。
smart-search/opencli已做registry及帮助预检，实际OpenCLI站点搜索0次；无关键词搜索，事实引用来自直接读取的一手页面。

本轮实际验证：

| 检查 | 结果 |
| --- | --- |
| git status --short --branch | fatal: not a git repository；本轮未再尝试写.git，先前权限阻塞尚未解决 |
| .venv/bin/pytest -q | 11 passed in 0.01s |
| .venv/bin/ruff check src tests | All checks passed |
| .venv/bin/ruff format --check src tests | 5 files already formatted |
| npm run build --prefix web | tsc通过，Vite7.3.2构建26模块，334ms |
| 四份文档本地链接/代码围栏/模板占位检查 | 全部通过；正文行数117/148/235/171 |

本轮未重跑依赖安装，未运行远程CI；没有Git提交/合并。设计文件中的SPI/schema/门禁为后续基线，非现有实现。
人工一致性复核覆盖：保留中期/短期/回放/驾驶舱；无新增策略/实盘；当前ASGI与目标FastAPI区分；候选复权公式与供应商事实区分；公共契约/自动门禁未实现状态明确。

### 下一次第一步与待决项

先按AGENTS读取任务书和状态，再读AiProgrammingGuide；本轮文档链已经完成，不需重新生成。
优先解决M0 Git初始化权限及标准安装证据。用户授权M1后，按实施指引第一张11段卡拆分“单日股票合成响应→规范bar→质量报告”切片。
实现前落实公共契约和真实HTTP库签名，并建立离线transport边界测试；不要开始全量历史下载。
需进一步确定：旧源码复用许可；新端点真实权限/基金申万单位；后复权基点口径与负前复权例外；驾驶舱完整依赖；DECIMAL存储精度与性能预算样本。
这些待核验项不阻止当前文档初始化完成，也不表示已经通过M1或第一阶段功能验收。

## 继续开发：M1 股票日线首切片

用户已授权继续开发。本轮落实实施指引首卡的受控请求与单日raw股票样本链路，M1整体尚未完成。
新增transport.py、contracts.py、adapters/stock.py及包入口、tests/test_stock_slice.py、
docs/plans/M1-stock.md、docs/M1_STOCK_SLICE.md；更新README、pyproject与uv.lock。
HTTPX0.28.1作为data extra锁定，核心默认依赖仍为空。原测试/fixture与受保护设计基准未修改。

证据：先执行新测试，ModuleNotFoundError确认缺实现；实现后全量pytest为33 passed in 0.05s；
Ruff check通过；format --check为10 files already formatted；config-check无凭据退出0。
`UV_CACHE_DIR=/tmp/quant-uv-cache uv lock --offline`解析17包；
`UV_CACHE_DIR=/tmp/quant-uv-cache uv sync --frozen --extra api --extra data --offline`成功。
这是已有环境及缓存同步，不能替代联网全新安装证明。HTTPX实际签名已通过inspect核验。
TuShare协议通过官方SDK client.py只读核验；HTTP接口文档首次读取超时，未将其记为验证通过。
所有新请求测试使用MockTransport，无真实token、数据库或外部请求。

覆盖：HTTP429恢复、超时重试上限、重定向/权限拒绝不重试、敏感异常与供应商msg不回显、
坏schema/日期/非有限值/包络/空值/重复证券、满页与超上限阻断、空响应缺失报告、金额转换、
不安全端点拒绝、完整mock请求→adapter→quality链路。

当前限制：尚无分片续取与断点恢复；业务限流code统一失败；只有HTTP阶段超时，无作业绝对deadline；
未实现响应大小限制及完整批次审计metadata；基金/复权/日历与证券主数据仍待后续M1切片。
complete仅为显式证券集合的raw日线完整性，绝不是正式发布门禁或全市场验收。
当前git status仍报非仓库；本轮未绕过.git权限、未提交/推送/部署。前端未改，未重复构建。

下一步：完善请求预算/响应上限/批次审计和已核验分片协议，再推进基金单位与因子样本。
真实能力验证仅在本地安全提供新凭据后进行；不需要用户把token发到聊天。

## 2026-10-29 数据层离线主链路

用户要求持续开发至一个大模块完成。本轮将数据层的**离线可验收主链路**落盘：
`transport → 可恢复分片 → 股票/基金规范化 → 因子与三轨投影 → SQLite staging/门禁/发布/回退 → 历史窗口读取`。
详情与接口依据见 [DATA_LAYER_IMPLEMENTATION.md](DATA_LAYER_IMPLEMENTATION.md)；本节只记录实际结果与后续入口。

新增 `ingestion.py`、`reference.py`、`pipeline.py`、`demo.py`、`tests/test_data_pipeline.py`、MySQL 新库 DDL 草案 `sql/001_data_releases.mysql.sql`；此前中断代理已写入的 `projection.py`、`storage.py`、`adapters/fund.py` 和相应测试已核查、格式化并集成。`cli.py` 增加 `data-demo`；README、数据层说明更新。未修改旧仓库或旧数据库。

离线行为证据：Mock HTTP 分片饱和后拆日期并保存拆分决策；重启从 checkpoint 读取已完成分片；单日单标的仍满页失败。Mock 价格与因子完整链路发布两天的 raw/qfq/hfq，各轨读取两根；缺因子、缺预期证券和冲突请求键都阻止发布或复用，旧指针保持不变。SQLite 关闭重开后发布指针仍在，可 CAS 回退。日历、证券上市区间、申万层级成员及可得时间有合成边界测试。

| 命令 | 本轮实际结果 |
| --- | --- |
| `.venv/bin/pytest -q` | 66 passed in 0.13s；含中途分片失败后续取与发布哈希篡改拒读 |
| `.venv/bin/ruff check src tests` | All checks passed |
| `.venv/bin/ruff format --check src tests` | 22 files already formatted |
| `.venv/bin/quant-sys data-demo` | `synthetic-offline`，raw/qfq/hfq 各2行，status published |
| `UV_CACHE_DIR=/tmp/quant-uv-cache uv sync --frozen --extra api --extra data --offline` | Checked 16 packages |
| `uv sync --frozen --extra api --extra data` | 失败：默认 uv 缓存位于不可写路径，初始化 `.git` 报 Operation not permitted；不算标准在线安装通过 |
| `.venv/bin/quant-sys config-check` | 退出0，token/DB 均 missing，未输出值 |
| `git status --short --branch` | fatal: not a git repository；本地 Git 初始化权限问题仍未解决 |

限制：未用新 token 探测第三方端点、实际权限/速率/历史覆盖；未连接 MySQL，SQL 是草案而非已迁移 schema，运行时仅 SQLite。股票/基金样本和复权公式只有合成验证，尚未与真实样本或官方 SDK 比对。停牌证据、daily_basic 换手率、申万指数行情、历史证券主数据获取以及原始响应许可/保留策略仍待接入。`ingest_price_window` 要求调用方提供可信的预期证券日集合、固定请求键与版本；无缺口解释时不发布。前端与两个中文扫描器仍在 M3/M4 范围，未迁移。无全量历史下载、远程 Git、push、部署。

下一轮可直接继续：

1. 先处理 `.git` 写权限并仅在仍无 Git 管理时初始化；不要创建远程。
2. 在用户提供独立新建的 MySQL 测试 schema 后，实现 MySQL Store、迁移执行器与 SQLite 同契约对照测试；绝不使用旧库连接。
3. 在本机安全注入**新签发** TuShare 凭据后，对 `daily/adj_factor/fund_daily/fund_adj/trade_cal/index_member_all` 做小样本权限、字段、精度和时延探测，写能力报告，不跑全量历史。
4. 依据结果补停牌证据与真实预期集合、交易日历和主数据持久化，再推进 M3 的旧算法固定输入回归、中文兼容入口与 MACD 池。

## 2026-10-30 本机 Git/MySQL 环境复核

只读检查：`pwd` 为 `/Users/liangnuxi/projects/ai_quant_sys_tushare`；`ls -ldOe . .git` 显示项目目录归 `liangnuxi:staff`、无特殊 flag，`.git` 不存在；`git status --short --branch` 仍报非仓库。先前 `git init -b main` 的 `.git: Operation not permitted` 来自当前代理会话对 `.git` 仅有读取权限，并非项目目录的 macOS 属主异常。需用户在自己的 Terminal 于此目录运行 `git init -b main`；无需 sudo/chmod。代理随后复核，不创建远程。

环境：`uname -m` 为 arm64；`sw_vers -productVersion` 为 27.0.1；Homebrew 位于 `/opt/homebrew/bin/brew`。`command -v mysql`、`brew list --versions mysql mysql@8.4 mysql@8.0` 与本机常见安装路径均未发现 MySQL。建议本机 Homebrew `mysql@8.4`，无需 Docker；用户安装并启动后，再建立独立新库和受限账号、验证 MySQL Store。官方 MySQL 也提供 macOS DMG/PKG 安装器，作为不使用 Homebrew 的替代方式。当前未安装软件或连接数据库。

## 2026-10-30 本地 Git/MySQL 安装后继续开发

用户已在自己的 Terminal 完成 Git 初始化和 MySQL 安装。复核 `git status --short --branch`：当前目录是 `main`，**尚无提交**，现有文件均为未追踪；`git rev-parse --show-toplevel` 指向当前项目；`git remote -v` 为空。没有执行 commit、remote、push。

`mysql --version` 返回 8.4.13（macos27.0 arm64）；`brew list --versions mysql@8.4` 返回 8.4.13_1；`brew services list` 显示 `mysql@8.4 started`；`/tmp/mysql.sock` 存在。代理会话中的 `mysqladmin ping`（Unix socket）和 TCP 127.0.0.1:3306 都返回操作不允许 `(1)`，因此**未证明数据库可连接**，也未读取任何 schema 或写入数据库。`DATABASE_URL`/`TUSHARE_TOKEN` 环境变量均未配置（仅布尔检查，未回显值）。

实现 `src/quant_sys/storage_mysql.py`：接收调用方持有的 DB-API 字典行连接，只允许已选中的 `ai_quant_sys_tushare` 前缀新 schema；对 MySQL JSON 重排做规范化，写入事务锁住批次/当前发布行。`tests/test_mysql_store.py` 以 SQLite 方言替身测试发布、读取、幂等、回退、schema 拒绝和锁语句；**此测试不是 MySQL 服务器测试**。分片器请求前按 512 字符参数上限切代码集合，检查点键改为固定长度哈希；100 只合成证券的测试验证可取回且键长有界。

| 命令 | 结果 |
| --- | --- |
| `.venv/bin/pytest -q` | 69 passed in 0.16s |
| `.venv/bin/ruff check src tests` | All checks passed |
| `.venv/bin/ruff format --check src tests` | 24 files already formatted |
| `UV_CACHE_DIR=/tmp/quant-uv-cache uv sync --frozen --extra api --extra data --offline` | 项目重新构建并安装成功 |
| `.venv/bin/quant-sys data-demo` | synthetic-offline，raw/qfq/hfq 各2行，published |
| `.venv/bin/quant-sys config-check` | 退出0；token/DB 为 missing，无值输出 |
| `UV_CACHE_DIR=/tmp/quant-uv-cache UV_HTTP_TIMEOUT=10 uv add --optional mysql 'pymysql==1.2.3'` | PyPI DNS 失败；命令未改 pyproject/uv.lock，驱动未锁定 |

下一步：用户在自己 Terminal 验证 `mysql -u root`（若已设置密码则 `mysql -u root -p`），不把密码发聊天。在独立新 schema 建立受限项目账号并应用 `sql/001_data_releases.mysql.sql` 前，先确认所选 schema 名称；勿连接旧库。代理环境需能连本机 MySQL 且能获取 PyMySQL 分发包后，锁驱动并进行真实 MySQL 事务/幂等/回退测试；此前只声明离线方言通过。随后继续 TuShare 小样本能力探测和 M3。

## 2026-10-30 用户终端 MySQL 登录证据与新库脚本

用户报告：在自己的 Terminal 执行 `mysql -u root` 成功；查询 `mysql.user` 中 `root@localhost` 使用 `caching_sha2_password` 且 `authentication_string` 为空。此为**用户终端提供的证据**，代理没有读取或修改该系统表。代理重试 `mysqladmin ping` 仍因沙箱本机 socket 操作不允许 `(1)` 失败；两种结果分别记录，不将用户登录成功误记为代理集成测试通过。

新增 `sql/000_create_dev_schema.mysql.sql`，只创建名为 `ai_quant_sys_tushare_dev` 的独立开发库，已存在时失败；修正 `sql/001_data_releases.mysql.sql` 注释，并在 `docs/DATA_LAYER_IMPLEMENTATION.md` 写出用户 Terminal 执行新库 DDL 和核对表的命令。未执行任何数据库 DDL、未访问旧库；应用运行时独立低权限账号与驱动锁定仍未完成。建议用户交互运行 `mysql_secure_installation` 设置 root 密码，之后命令通过 `-p` 提示输入，禁止把密码发聊天。

本轮代码与文档后验证：`.venv/bin/pytest -q` 为 69 passed in 0.14s；Ruff check 通过；Ruff format --check 为 24 files already formatted。`git status --short --branch` 为 main、尚无提交、文件未追踪；未创建远程或 push。下一步用户仅需在自己的 Terminal 按数据层说明执行 000/001 新库脚本并反馈 `SHOW TABLES` 的表名和错误（如有），不提供密码。完成后继续锁定 MySQL Python 驱动、真实库对照与最小 TuShare 能力探测。

## 2026-10-30 MySQL socket 沙箱阻断根因

按 systematic-debugging 进行只读诊断。`/tmp/mysql.sock` 存在，模式为 `srwxrwxrwx`，属主 `liangnuxi:wheel`，无文件 flag；代理进程 uid=501，`os.access` 对该 socket 的读写均为 true。直接用 Python 分别执行 AF_UNIX `/tmp/mysql.sock` 与 AF_INET `127.0.0.1:3306` 的 `connect()`，二者都在系统调用阶段返回 `PermissionError errno=1 Operation not permitted`；`nc 127.0.0.1 3306` 同样返回 EPERM。用户自己的 Terminal 已能 `mysql -u root` 登录。由此确认阻断发生在 Codex 命令沙箱的网络策略层，早于 MySQL 握手和账号认证；chmod、MySQL GRANT、换账号或 bind-address 都不能解除当前会话的阻断。

本机 `codex doctor --summary` 报告 `restricted fs + restricted network`；当前会话不提供可由聊天批准的 sandbox escalation。已安装 Codex CLI 0.165.0 的 `codex --help` 提供 `--sandbox danger-full-access` 与 `--ask-for-approval on-request`，而 `codex sandbox --help` 另有单命令用的 `--allow-unix-socket`；这些启动参数不能在已经运行的当前线程内扩大外层沙箱权限。若需要代理直接联测本机 MySQL，需新开具备本机网络访问的 Codex 会话/执行环境；较安全的当前方案仍是用户在 Terminal 执行项目提供的数据库命令并返回脱敏结果。独立低权限 MySQL 账号值得创建，但用途是限制数据库权限，不是解决 EPERM。

## 2026-10-30 本地 `.env` 的真实 TuShare 小样本探测

用户已在项目根目录的被忽略 `.env` 配置 TuShare 与数据库键。本轮只输出五个预期键的存在状态，未读取或回显任何值。`uv run --env-file .env --no-sync quant-sys config-check --require-live` 返回 0，报告 token、数据库 URL 已配置，端点、超时及重试配置有效；这只代表 CLI 的存在性检查，并不等同于数据库 URL 的可连接性检查。

真实端点仅作三个有限、只读请求，未下载历史区间、未写入数据库：`trade_cal`（SSE、2026-10）返回预期四字段和 17 行；同月末 `daily` 返回 HTTP 成功但空集，故没有将其当作有可用行情的成功；`daily`（2025-10-30）返回 `ts_code,trade_date,open,high,low,close,vol,amount` 八字段和 5,431 行，所有行的交易日均匹配请求日。该结果实际确认此第三方端点可访问、凭据被接受，并与股票日线 raw 适配器的字段契约相容；仍未确认积分权限、速率上限、基金/因子/申万接口、单位的真实数值合理性或许可。

同一轮中对 `DATABASE_URL` 做了不输出值的 URL 结构解析，结果不可解析，故没有调用 MySQL 客户端、更没有执行 DDL 或写操作。这与 `config-check` 的“configured”不矛盾：当前 CLI 只检查非空。下一步需用户在本地核对该行是否是单行 RFC URL；root 无密码且通过 Unix socket 的格式示例为 `DATABASE_URL=mysql+pymysql://root@localhost/ai_quant_sys_tushare_dev?unix_socket=/tmp/mysql.sock`。若密码含 `@`、`:`、`/`、`?`、`#` 或 `%`，必须 URL 编码；不要将实际 URL 或密码发到聊天。确认后再做一次只读 `SELECT DATABASE(), VERSION()`，并且先锁定 MySQL Python 驱动后才开始真实存储契约测试。

后续的脱敏定位表明失败发生于 Python `urlsplit()` 本身，并返回“Invalid IPv6 URL”；这通常意味着未编码的 `[` 或 `]` 出现在密码等 user-info 部分，或 URL 中的方括号结构确有错误，并非 MySQL 身份认证失败。单独 `:` 通常可被 URI user-info 解析，但统一对整个密码进行 percent-encoding 才是可靠做法。

用户修正本地 URL 编码后，代理的 `urlsplit()` 已成功解析 `DATABASE_URL`，并使用该配置经 MySQL CLI 发起只读 `SELECT DATABASE(), VERSION()`；命令未成功，但脱敏错误分类为 `schema_missing_or_not_authorized`。这证明先前的 URL 语法问题已解决且本机 MySQL 可达，但尚不能证明项目库存在或当前账号拥有它的访问权。未执行 DDL、DML 或旧库访问。下一步须由用户创建/授权独立 `ai_quant_sys_tushare_dev` schema，或明确授权代理应用项目现有的 `sql/000_create_dev_schema.mysql.sql` 与 `sql/001_data_releases.mysql.sql`；之后重试同一只读检查。

## 2026-10-30 MySQL 初始迁移保留字修复

用户手动执行 `sql/001_data_releases.mysql.sql` 时，MySQL 8.4 在第 34–41 行 `qs_checkpoints` 报 1064，精确位置为未转义的 `cursor JSON NOT NULL`。根因已追踪到两个位置：`cursor` 是 MySQL 保留字，且 MySQL 运行时桥接继承 SQLite 查询文本，也会发出未转义的 `SELECT/UPDATE cursor`。修复把 DDL 改为 `` `cursor` JSON NOT NULL ``，并仅在 `storage_mysql.py` 的 MySQL 方言边界把独立的 `cursor` 标识符转为反引号形式；SQLite 列名、JSON 内容及公开检查点契约均未改。

按 TDD 新增回归测试：修复前 `tests/test_mysql_store.py::test_mysql_checkpoint_cursor_is_escaped_in_ddl_and_runtime_sql` 因 DDL 缺少反引号而失败；修复后该测试通过。完整验证为 `.venv/bin/pytest -q` 结果 `70 passed in 0.11s`，`.venv/bin/ruff check src tests` 通过，`.venv/bin/ruff format --check src tests` 报 24 个文件均已格式化。尚未重新执行真实 MySQL 迁移：此前失败的 `001` 已在新的开发 schema 留下 `qs_batches`、`qs_bars`、`qs_exclusions` 三张部分表；要重新执行完整初始脚本，应先由用户确认后删除**仅此** `ai_quant_sys_tushare_dev` schema 并重新运行 `000/001`，或单独补齐未执行的 DDL。代理未做该破坏性操作。

## 2026-10-30 MySQL 真实发布契约验证

用户确认已清理并重建独立 `ai_quant_sys_tushare_dev`；其 `SHOW TABLES` 输出恰有 `qs_batches`、`qs_bars`、`qs_exclusions`、`qs_checkpoints`、`qs_releases`、`qs_current`、`qs_events` 七表。代理随后经 `.env` 仅作 `SELECT DATABASE(), COUNT(*) FROM qs_batches`，确认目标 schema 被选中且初始批次数为 0。

`uv add --optional mysql pymysql` 已成功从 PyPI 解析；项目将运行时驱动明确锁为 `PyMySQL==1.2.3`（`mysql` extra 及 `uv.lock`）。新增 `tests/test_mysql_integration.py`：默认离线套件因没有 `QUANT_SYS_RUN_MYSQL_INTEGRATION=1` 而跳过；显式命令 `QUANT_SYS_RUN_MYSQL_INTEGRATION=1 uv run --env-file .env --no-sync pytest tests/test_mysql_integration.py -q` 已在本机真实 MySQL 8.4 通过。该测试在随机 scope 内创建检查点、发布 raw/qfq/hfq、读取 qfq 窗口、发布第二个 release 并回退，然后在 `finally` 清理 `qs_*` 测试数据。它不得指向旧库或生产库。

本轮最终验证：`uv lock` 成功解析 18 包；`uv sync --frozen --extra api --extra data --extra mysql` 成功；`.venv/bin/pytest -q` 为 `70 passed, 1 skipped in 0.11s`；Ruff check 通过、format check 为 25 个文件已格式化；上述 opt-in MySQL 真实测试为 `1 passed in 0.04s`。README 和数据层说明已改为反映真实 MySQL 证据。MySQL runtime 仍临时使用 `.env` 当前账号；下一步应由用户建立项目专用最小权限账号并替换本地 URL，再对其权限做正/负向验证。TuShare 仍只完成股票日线/交易日历小样本，基金、因子、日历全边界、申万权限及单位/限速矩阵未验收。

用户确认 `.env` 当前账号即项目专用 `quant_app`，不是 root。代理以该连接只读执行 `SHOW GRANTS` 的脱敏分类：确认有 `ai_quant_sys_tushare_dev` schema 授权、没有 `*.*` 全局 `ALL PRIVILEGES`，并具备运行时所需 `SELECT/INSERT/UPDATE/DELETE`。此前“下一步创建专用账号”的表述不再适用；账号最小权限的进一步负向 DDL 验证尚未执行，避免为测试而尝试 DDL。下一项数据层工作改为 TuShare 的基金、因子、交易日历与申万小样本能力/字段/单位/权限矩阵。

## 2026-10-30 TuShare 实际小样本能力矩阵与换手率切片

在本机 `.env` 安全注入的新凭据下，代理对配置的第三方 HTTPS 端点执行有限、只读小样本；没有持久化响应、写 MySQL、下载历史区间或输出凭据/完整端点。`trade_cal`、`daily`、`daily_basic`、`adj_factor`、`fund_daily`、`fund_adj`、`stock_basic`、`fund_basic`、`index_classify`、`index_member_all`、`sw_daily` 均返回请求的字段并具有结构正确的行。关键规模证据：股票 `daily`（2025-10-30）5,431 行、正常上市股票 `stock_basic` 5,576 行、场内 `fund_basic` 3,010 行、`SW2021 index_classify` 511 行；其余为单证券/单行业/单日验证。2026-10-30 股票日线空集保持“无数据”，未误记作停牌或端点失败。

所有股票/ETF raw、因子、日历、主数据和 L1 申万成员样本均实际通过现有规范化函数；日历 `is_open` 实测为整数，已被正常接受。`daily_basic` 实测返回 `ts_code,trade_date,turnover_rate` 一行，新增 `adapters/daily_basic.py` 与三项离线边界测试：严格字段/日期/去重、供应商 null 保持 `None`、拒绝 NaN 与负值，缺失单独报告。TDD 证据：先运行 `tests/test_stock_slice.py`，因新模块不存在而 collection failure；实现后该文件 `25 passed in 0.02s`，Ruff check 通过、format check 为 26 文件已格式化。真实小样本矩阵、官方来源、已知限制与后续验证项详见 [TUSHARE_CAPABILITY_REPORT.md](TUSHARE_CAPABILITY_REPORT.md)。

已确认的股票 `daily` 官方单位为手/千元；股票/ETF样本以此转换所得隐含均价均落在 OHLC 包络内，只能作为合理性证据。基金和申万量额单位、跨期成员覆盖、因子历史变化、业务限流/分页和真实历史权限仍未验收，不能据此启动全量下载或称第一阶段数据完整。下一步小切片：同日对齐 `daily` 与 `daily_basic` 并在发布前明确换手率是否必需；随后再做 ETF/申万多样本单位与有效期验证。

本轮最终验证：`uv sync --frozen --extra api --extra data --extra mysql` 成功（17 packages）；`.venv/bin/pytest -q` 为 `73 passed, 1 skipped in 0.11s`；Ruff check 通过、format check 为 26 文件已格式化；`uv run --env-file .env --no-sync quant-sys config-check --require-live` 返回 0 且只输出状态；显式 MySQL 集成测试为 `1 passed in 0.07s`。`git status --short --branch` 显示本地 `main` 尚无提交、无远程操作；所有工程文件仍为未追踪，这是用户尚未要求 commit 的既有状态。

继续同日换手率切片：新增 `merge_turnover_rates`，只接受相同的预期证券集合；它把有效 `daily_basic` 值附到 raw bar 的 `turnover_rate`，不触碰 OHLCVA。daily basic 的缺失或规范化 issue 会显式使合并结果不完整，绝不以 0 代替。TDD 证据：新合并测试先因函数不存在而 collection failure；实现后股票切片为 `26 passed in 0.03s`。最终 `.venv/bin/pytest -q` 为 `74 passed, 1 skipped in 0.10s`，Ruff check 通过；格式器对 `stock.py` 做一次机械重排后，format check 为 26 文件均已格式化。该合并函数尚未接入 `pipeline.py` 的发布入口，故不改变现有发布门槛或真实数据库内容。

## 2026-11-04 M1-03 单交易日股票受控发布（离线实现）

按原子需求与验收门禁流程新增 [原料卡](raw-materials/M1-03-single-day-stock-publish.md) 和开发前的 [验收方案](reports/M1-03-stock-publish-acceptance-plan.md)；方案中的真实端点/MySQL 发布仍为 `NOT_RUN`。实现 `stock_publish.publish_stock_day`：调用方必须传入明确交易日、有限带交易所后缀代码、请求键和 Store；函数请求 `daily`、`daily_basic`、`adj_factor`，严格规范化，合并换手率，调用既有三轨投影与发布门禁。任一 raw/daily_basic 质量问题即以稳定 `StorageError` 停止，未进入发布；不含 CLI、调度、全市场范围推导或自动真实调用。

TDD 证据：先新增 `tests/test_stock_publish.py`，因 `quant_sys.stock_publish` 不存在而 collection failure；实现后该文件 `2 passed in 0.04s`，覆盖完整 Mock 三接口发布和 daily_basic 空响应保持 current 为 `None`。格式器机械重排两个新文件后，全量 `.venv/bin/pytest -q` 为 `76 passed, 1 skipped in 0.16s`；Ruff check 通过、format check 为 28 文件已格式化。真实受控发布尚未执行：需要操作者随后选择有限交易日、证券集合和 request_key；不得将该实现用于全量历史下载或旧库。

## 2026-11-04 业界调研重生成

用户显式要求重新生成 `docs/IndustryResearch.md`。依 `numi-project-research` 完整阅读技能指南、标杆案例、模板及项目任务书/状态/旧库清点/能力报告；项目已明确用户、痛点、范围与技术约束，故无需新增消歧问题。新文档以研究平台、交易框架、回测引擎与本地数据发布管道四类流派对比，形成 Adopt/Adapt/Build 与七条下游约束；未验证的第三方端点许可、单位、历史覆盖与旧源码许可仍显式留白。

外部依据只使用 TuShare、Qlib、vn.py、Backtrader 官方页面。按 `smart-search` 执行 registry/help 预检，Google 搜索尝试 1 次但因无浏览器会话失败；没有使用失败结果，改用官方页面直读。此轮仅重写调研文档和状态记录，未变更业务代码、依赖、真实数据或数据库。

## 2026-11-04 需求文档重生成

用户显式要求用 `numi-project-requirements` 重新生成 `docs/DemandAnalysis.md`。已完整读取该技能指南、标杆案例、模板，以及任务书、重生成的调研、旧库清点和状态。输入足以确定核心角色、第一阶段范围、异常降级原则和 Anti-Scope，故未新增消歧问题；全市场范围、时效阈值、驾驶舱写入语义及数据许可仍按要求显式列为待决。

新版 PRD 只定义可观察行为和验收：项目定位、术语、四个用户故事、六个模块需求、范围/不做清单、非功能要求、七类 Given-When-Then 情境与九个端到端切片。未规定数据库、框架或具体实现算法。本轮仅重写需求文档与状态记录，未变更业务代码、依赖、真实数据或数据库。

## 2026-10-30 业界调研文档恢复

本轮按用户点名的 `numi-project-research` 技能读取写作指南、标杆案例和模板，并按 AGENTS 入口读取任务书、状态与旧库清点。检查发现当前 `docs/IndustryResearch.md` 不存在，尽管本文件早期记录它曾完成；`DemandAnalysis.md`、`TechnicalSolution.md`、`AiProgrammingGuide.md` 当前也不存在。仅恢复本轮指定的 `docs/IndustryResearch.md`，以前的“新增交付”记录应理解为当时记录，不能证明文件当前存在。

调研文档覆盖业务痛点、接口脚本/Backtrader/Qlib/VeighNa 四种路径、横向矩阵、以 Adopt/Adapt 为主的选型、底层机制与明确不做清单；保留旧源码许可、第三方端点数据许可/覆盖、ETF/申万单位和完整页面依赖为待决。外部来源直接读取 TuShare、Backtrader、Qlib 和 VeighNa 一手页面；OpenCLI 注册表已预检，未执行关键词搜索。未复制旧源码、运行旧仓库或修改业务代码。

| 命令/检查 | 实际结果 |
| --- | --- |
| `git status --short --branch` | `main` 尚无提交；工程文件仍未追踪，本轮无远程操作 |
| `uv sync --frozen --extra api` | 失败：默认 `~/.cache/uv` 下 `.git` 写入被沙箱拒绝；不计为通过 |
| `UV_CACHE_DIR=/tmp/quant-uv-cache uv sync --frozen --extra api` | 退出 0；同步时卸载不在本命令 extra 内的 PyMySQL，非全新联网安装证据 |
| `.venv/bin/pytest -q` | `74 passed, 1 skipped in 0.15s`；跳过项为 opt-in MySQL 集成测试 |
| `.venv/bin/ruff check src tests` | `All checks passed!` |
| `.venv/bin/ruff format --check src tests` | `26 files already formatted` |
| `.venv/bin/quant-sys config-check` | 退出 0；仅显示 token/DB 缺失及其他项有效，无配置值 |
| 文档结构/本地链接检查 | 97 行、11 个本地链接均存在、代码围栏平衡 |

下一步：若需继续文档链，先确认缺失的三份文件是意外删除还是尚未落盘，再按顺序恢复；业务开发继续按既有数据层和 M3/M4 范围推进。文档调研结论是选型依据，不能视为接口权限、第一阶段功能或许可已经验收。

## 2026-10-30 需求规格文档恢复

用户点名 `numi-project-requirements`。本轮读取该技能的写作指南、标杆案例和模板，并按 AGENTS 入口读取任务书、状态、旧库清点及已恢复的业界调研；新增 `docs/DemandAnalysis.md`。文档按“做什么与如何验收”写明角色、能力、术语、三类端到端场景、七个模块的职责/输入输出/规则/不做项、第一阶段范围、非功能需求、八类带异常分支的验收情境与十二个候选垂直切片。中期、短期、回放、行情抽屉和研究驾驶舱均明确保留；未证实的驾驶舱写操作、全市场范围、性能/时效阈值和数据许可均列为待决，不视为已验收规则。未修改业务代码、旧仓库、数据库或远程资源。

| 命令/检查 | 实际结果 |
| --- | --- |
| `UV_CACHE_DIR=/tmp/quant-uv-cache uv sync --frozen --extra api` | 退出 0，检查 16 个包；不代表默认缓存路径或全新联网安装通过 |
| `.venv/bin/pytest -q` | `74 passed, 1 skipped in 0.14s`，跳过项为需显式开启的 MySQL 集成测试 |
| `.venv/bin/ruff check src tests` | `All checks passed!` |
| `.venv/bin/ruff format --check src tests` | `26 files already formatted` |
| `.venv/bin/quant-sys config-check` | 退出 0，仅显示 token/数据库配置缺失等状态，无值输出 |
| 需求文档结构/本地链接检查 | 205 行、8 个本地链接均存在、代码围栏平衡 |

限制：这是需求草案，不是第一阶段功能验收。旧页面/API 的完整对照、旧代码和数据许可、数据能力全边界及性能指标仍需确认。下游技术方案应以本需求和待决事项为输入；当前 `docs/TechnicalSolution.md`、`docs/AiProgrammingGuide.md` 仍不存在。

## 2026-10-30 技术方案文档恢复

用户点名 `numi-technical-design`。本轮按技能读取写作指南、标杆案例和模板；读取任务书、完整状态、旧仓库清点、调研、需求及当前架构/数据契约/数据层说明、真实能力报告、MySQL DDL和关键源码。新增 `docs/TechnicalSolution.md`，区分已实现数据层与未迁移业务。文档覆盖单体分层与单向依赖、五项核心决策的选择理由及舍弃方案、九条系统不变量、技术不做清单、现有/候选公共模型与 SPI、七张现有 `qs_*` 表和未来逻辑对象、版本/PIT、主路径时序、异常恢复及逐项页面依赖。候选接口、行业表和业务 API 只是后续切片设计，不是现有代码。

| 命令/检查 | 实际结果 |
| --- | --- |
| `UV_CACHE_DIR=/tmp/quant-uv-cache uv sync --frozen --extra api` | 退出 0，检查 16 个包；仍非默认缓存路径或全新联网安装证明 |
| `.venv/bin/pytest -q` | `74 passed, 1 skipped in 0.15s`，跳过项为需显式开启的 MySQL 集成测试 |
| `.venv/bin/ruff check src tests` | `All checks passed!` |
| `.venv/bin/ruff format --check src tests` | `26 files already formatted` |
| `.venv/bin/quant-sys config-check` | 退出 0，仅显示配置状态，未输出值 |
| 技术文档结构/链接检查 | 233 行、15 个本地链接均存在、代码围栏平衡、无模板占位符 |
| `git status --short --branch` | `main` 尚无提交，工程文件仍未追踪；本轮无远程操作 |

限制：没有修改业务代码或验证候选 API。真实数据许可、基金/申万单位、旧算法与页面完整依赖、性能阈值仍待核验。当前 `docs/AiProgrammingGuide.md` 仍不存在；若继续文档链，应在读取本技术方案后编写实施指引。下一轮业务实现继续以 `DemandAnalysis.md` 的垂直切片与本方案公共契约为界，每个候选契约须在对应切片实现并测试。

## 2026-11-04 首期范围决议

用户明确确认下列四项，已同步到 `IndustryResearch.md` 与 `DemandAnalysis.md`：

1. 第一阶段“全市场”目标范围为沪、深、北 A 股及场内 ETF；ST、停牌和退市证券保留为可解释状态，历史成员资格不得由当前快照反推。
2. 用户确认拥有固定旧仓库的复用与改造授权。该授权不改变旧库只读、不得回显凭据、不得修改旧仓库，以及第三方数据许可仍须核验的限制。
3. 研究驾驶舱首期只读，可展示已发布数据、版本、结果、覆盖和可用性；观察名单、人工决策、备注及其他写入后置，不建写入 API 或表语义。
4. 首期采用操作者人工触发、质量检查和发布，不承诺每日自动完成时刻；页面应显示最近已发布交易日和新鲜度。

这解除“全市场目标范围”、旧源码复用授权、驾驶舱首期边界和日更承诺四项产品决策阻塞。尚未解除的事实核验为：第三方端点的数据留存/展示许可、ETF/申万单位、历史覆盖、限流，以及旧板块指数和页面 API 的完整对照。它们分别限制正式基金/板块发布和完整页面迁移，但不阻塞既有受控股票数据层、离线测试与扫描器的清洁迁移准备。

本轮仅更新文档决议，未调用外部端点、数据库或旧仓库，未修改业务代码、凭据、远程资源或 Git 配置。

下次可直接继续：以已确认的股票/ETF目标范围完善历史证券范围证据与有限基金/申万能力探测；驾驶舱只建设只读读取模型，自动调度在连续实测后另开决议。

## 2026-10-30 AI 编程实施指引与断点恢复

用户点名 `numi-implementation-guide`。本轮读取技能写作指南、标杆案例和模板，复核任务书、完整状态、旧仓库清点、需求、技术方案，以及 `pyproject.toml`、CI、前端脚本、现有源码/测试清单和 Git 状态。新增 `docs/AiProgrammingGuide.md` 与 `docs/session-handoff.md`；未修改业务代码、测试、依赖、CI、旧库或远程资源。文档给出两分钟阅读路径、环境与安全边界、G1～G7 的真实命令和未配置状态、受保护路径、切片开工步骤、失败停机预算与跨会话交接。当前不存在 Python 类型检查器、自动依赖无环检查、完整业务端到端套件或 SpecKit/Loop Runner；均未伪称已配置。

| 命令/检查 | 实际结果 |
| --- | --- |
| `UV_CACHE_DIR=/tmp/quant-uv-cache uv sync --frozen --extra api` | 退出 0，检查 16 包；不是默认缓存路径或全新联网安装证明 |
| `.venv/bin/pytest -q` | `74 passed, 1 skipped in 0.15s`；MySQL 集成测试默认跳过 |
| `.venv/bin/ruff check src tests` | `All checks passed!` |
| `.venv/bin/ruff format --check src tests` | `26 files already formatted` |
| `.venv/bin/quant-sys config-check` | 退出 0，仅输出配置状态，无凭据值 |
| `.venv/bin/quant-sys data-demo` | `synthetic-offline`；raw/qfq/hfq 各 2 行，`published` |
| `npm run build --prefix web` | TypeScript 与 Vite 构建通过，26 模块；仍是业务占位前端 |
| 指引结构/链接检查 | 101 行、G1～G7 全列出、16 个本地链接均存在、围栏平衡 |
| `git status --short --branch` | 本地 `main` 尚无提交，文件未追踪；无远程操作 |

限制与下一步：G2 Python/G3 自动门禁和完整 G7 未配置；G4/G5 仅覆盖现有数据层，不能宣称第一阶段验收。后续先按断点核对实际状态，再选一个需求文档中的垂直切片；优先有限核验 ETF/申万多样本单位与历史成员、明确 `daily_basic` 是否为扫描必需输入，随后再进入扫描与页面迁移。真实接口许可、旧源码许可和用户待决业务规则仍需确认；不进行全量历史下载。

## 2026-11-04 技术方案文档重生成

用户显式要求使用 `numi-technical-design` 重生成 `docs/TechnicalSolution.md`。已完整读取技能指南、标杆案例和模板，并按项目入口复核任务书、状态、旧库清点、重生成后的业界调研和需求规格；同时读取当前 Python 包、MySQL DDL、数据契约与能力报告，确保设计区分“已实现”与“后续候选”。

新方案冻结为 Mac 本机 Python 3.11 模块化单体：受控 HTTPS transport → adapter/reference → canonical facts → SQLite/MySQL 同语义 release store → 只读消费者。它明确 SQLite 只作离线契约实现、独立 MySQL 为本机持久运行实现，定义 batch/release 状态机、公共模型/SPI 边界、七张 `qs_*` 表职责、人工发布/崩溃恢复、单向依赖、九项不变量和风险矩阵。已确认的沪深北 A 股+场内 ETF 范围、旧仓库复用授权、只读驾驶舱与人工发布决议均已承接；ETF/申万单位/许可/历史范围、旧板块 API 对照以及性能/SLA 仍明确为待核验或待压测，未伪称已有结论。

本轮只重写技术文档与本状态记录：未改业务代码、依赖、数据库、`.env`、旧仓库或远程资源；未调用真实端点。验证：`git diff --check --no-index /dev/null docs/TechnicalSolution.md` 与同一命令检查 `docs/STATUS.md` 均无空白错误输出；技术文档 284 行，代码围栏计数为 12（成对），模板占位词 `项目名称`/`如无`、`TODO`、`FIXME` 未命中；`sql/001_data_releases.mysql.sql` 链接目标存在。下次可直接按文档第 10 节继续有限参考数据能力核验或进入扫描器兼容切片，仍不得全量下载、自动调度或实现驾驶舱写入。

## 2026-11-04 AI 编程实施指引重生成

用户显式要求使用 `numi-implementation-guide` 重生成 `docs/AiProgrammingGuide.md`。已完整读取该技能的写作指南、标杆案例和模板，并复核新技术方案、任务书、状态、旧库清点、当前指引/交接、`pyproject.toml` 和 CI。新版指引给出两分钟阅读顺序、事实优先级、现有/未配置 G1～G7 门禁、受保护路径、反作弊规则、单切片动作、文档治理、失败停机预算与交接格式；同步重写 `docs/session-handoff.md`，使其承接本轮已确认的范围、旧库授权、只读驾驶舱和人工发布决议。

本轮实机验证：`uv sync --frozen --extra api` 退出 0（`Checked 16 packages`）；`.venv/bin/pytest -q` 为 `76 passed, 1 skipped in 0.17s`；Ruff check 通过，format check 为 28 个文件已格式化；`.venv/bin/quant-sys config-check` 退出 0，只输出状态并在未加载 `.env` 时显示 token/DB missing；`.venv/bin/quant-sys data-demo` 返回合成发布 raw/qfq/hfq 各 2 行；`npm run build --prefix web` 通过，构建 26 modules。Python 类型检查与自动依赖无环门禁仍为 `NOT_CONFIGURED`，完整业务 E2E 也未配置；没有把它们写成通过。

本轮只更新实施/交接/状态文档并运行本地验证；未改业务代码、依赖锁、数据库、`.env`、旧仓库或远程资源，未调用真实端点。文档检查：`AiProgrammingGuide.md` 116 行、代码围栏计数为 2（成对），`session-handoff.md` 12 行；技术方案和能力报告的本地链接目标存在；两文件及本状态文件的 `git diff --check --no-index` 均无空白错误输出；模板占位词、`TODO`、`FIXME` 未命中。下一步按新交接单选择一个有界切片；当前优先候选是 ETF/申万多样本能力核验，或固定旧 commit 的中文扫描器纯算法回归。两者都不授权全量下载、自动日更或驾驶舱写入。

## 2026-11-04 全局切片路线图（等待确认）

用户点名 `numi-atomic-requirements` 并询问是否开始拆需求。本轮已完整读取技能指南、标杆案例、模板，以及需求、技术方案、实施指引、任务书、状态和旧库清点；按技能阶段一仅新增 [全局切片路线图](raw-materials/README.md)，未创建新的 11 段原料卡、未改业务代码。

路线图以 `S00` 已有工程/契约为根，分解 `S01` 历史证券池/交易日证据、`S02` ETF/申万能力事实、`S03` 受控发布与读取模型、`S04` 扫描窗口基础、`S05/S06` 两个中文扫描器、`S07-S11` 行业事实/板块/MACD 池/回放/只读驾驶舱、`S12` 第一阶段集成验收和 `S13` 第二阶段回测数据基础；已有 `M1-03` 标为离线实现完成、真实受控发布未验收。ETF/申万单位、许可、历史覆盖与板块 API 的未验证事实被显式标为 `BLOCKED-FACT`，不通过假设绕过。

文档验证：路线图 90 行，代码围栏计数 2（成对）；模板占位词、`TODO`、`FIXME` 未命中，已有 M1-03 卡链接目标存在，`git diff --check --no-index /dev/null docs/raw-materials/README.md` 无空白错误输出。本轮到技能要求的强制软停点：须由用户确认切片粒度、优先级和依赖后，才编写新原料卡或授权后续开发。推荐渐进细化 `S01`、`S02`、`S04`（必要时加 S03 读模型）；扫描器卡可在固定旧 commit 与窗口契约明确后提前细化。

## 2026-11-05 首批原料卡已确认并落盘

用户确认全局切片 DAG、优先级与渐进策略。按 `numi-atomic-requirements` 阶段二新增四张标准 11 段原料卡：`S01` 历史证券池/交易日/状态证据、`S02` ETF/申万能力与单位/许可核验、`S03` 受控发布与 release 读取模型、`S04` 扫描窗口与旧算法对照基础；路线图同步标示四张卡已就绪。卡片分别冻结强类型 DTO、主/异常路径、字段规则、Inner Harness、Anti-Scope 与物理交付物白名单，均承接人工发布、只读驾驶舱、默认离线、独立新库和禁止全量下载边界。

S01/S02/S03/S04 的 11 节标题计数均为 11；四张卡共 514 行；模板占位词、`TODO`、`FIXME` 未命中；逐卡 `git diff --check --no-index` 无空白错误输出。本轮仅编写原料卡和路线图状态，未执行真实端点/MySQL、未改业务代码/依赖/数据库/凭据/旧仓库/远程资源。下一步可按新卡进入 S01 的切片开发，或先做 S02 的有限只读能力核验；进入实际编码时须使用 `numi-slice-dev` 并先建立该卡的验收方案。

## 2026-11-05 路线图顺序重排

用户指出初版把历史证券池误排为最先开发项，并明确授权不参考既有 M0/M1/M2/M3 编号、按正确依赖重新拆分。已重写 `docs/raw-materials/README.md`：先从 S01 已发布 qfq 扫描窗口开始，随后可并行迁移两个中文扫描器（S02 形态雷达、S03 MACD 扫描）；S04 才承载显式有限行情发布和单只/有限样本真实连通性验收；S05 历史证券池仅在需要宣称全市场覆盖或执行每日全市场运行时成为硬依赖。ETF/申万能力与行业事实改为 S07，继续标为 `BLOCKED-FACT`。

先前四张 `s01-...` 至 `s04-...` 原料卡保留作决策轨迹，但 README 明确标注为废止草案、不得作为开发输入；新编号卡尚未生成。本轮仅重排路线图和状态，未修改业务代码或外部状态。验证：重排后的 README 78 行、代码围栏计数 2（成对），无模板占位词/`TODO`/`FIXME`，`git diff --check --no-index` 无空白错误。下一步应按新路线先编写 S01 已发布扫描窗口卡，再进入其验收/开发；不因已有 M1-03 代码改变该顺序。

## 2026-11-05 重新拆分与现有代码处置授权

用户要求重新拆分，授权在证据表明不合理时删除或重写原 M0–M3 代码。本轮核对 `storage.py`、`pipeline.py`、`stock_publish.py`、`reference.py` 入口：已有发布、窗口读取、单日发布和参考模型，但其完整设计适配性尚未通过逐项审查；单日同日锚点不能证明历史窗口复权正确。修正路线图中 S05/S07 依赖描述，新增 `s01-released-scanner-window.md` 作为新编号首张 11 段原料卡，旧草案继续保留为历史记录。未删除代码或运行真实服务；下一步核验该卡与现有读取实现、固定旧算法的输入语义，再制定验收并实施。

## S01 原料卡按更新技能细化

用户更新并点名 `numi-atomic-requirements`，要求重写 S01。已读取更新后的技能及三个前置资产，核对现有 Store 的 `current`、`get_release`、`load_window` 实际签名与行为；S01 卡增加职责红线、三项工程陷阱、两证券三日合成实例、输入/输出字典、契约差距和可判定断言。停牌缺口和旧算法窗口语义仍待只读核验，不臆造结果。本轮未修改业务代码或调用真实服务。下一步对照固定旧 commit 的两个扫描器，明确窗口规则，再建立验收方案并进入切片开发。

## 旧项目流程优先的拆分方向

用户确认以旧 `ai_quant_sys` 的大致业务流程为主线；现有新项目实现只在独立梳理旧流程之后评估复用。只读查看固定 commit 的 `src/data_ingestion/run_daily_market_pipeline.py`：旧流程先采集 raw/复权行情并检查缺口和投影，再依次运行申万一级/二级板块 K 线、形态雷达、MACD 全市场扫描、板块短期与中期指标、MACD 标的池及研究候选快照；财务步骤为可选。仅证明此编排文件的步骤，不证明全部下游实现或运行结果。旧流程也有部分步骤没有显式传递目标日，迁移不得原样继承这一缺陷。

当前 S01 原料卡和重新排序的路线图暂不作为已确认开发依据；下一步须只读核验固定旧 commit 两个扫描器、板块页面/API 和每日编排的依赖及产物，以旧业务闭环为主线重新拆分。遵守首期人工发布、研究驾驶舱只读及不设计新策略的已确认边界。

## 旧流程业务切片第一轮

按用户要求只读查看固定 commit 两个扫描器、板块轮动 API 和研究驾驶舱 API：雷达加载器最多 120 根、至少 60 根且最后日匹配；MACD 扫描加载器最多 120 根、至少 55 根且最后日匹配。前者结合底背离和 K 线形态；后者按 MACD 金叉、零轴和量比筛选并区分股票/基金。旧板块 API 含快照、历史、日历及模型版本；研究驾驶舱旧版含读写接口，本项目首期仍按用户确认只读。未运行旧代码或连接旧数据库。

路线图新增第 0 节，以行情准备、申万板块行情、两个扫描、板块指标、MACD 池、回放、驾驶舱和人工运行验收描述用户可见闭环；旧 S01 和旧编号 DAG 明确暂停使用。旧编排显示 MACD 池为独立任务，不能假设它由 MACD 扫描结果直接生成。后续须继续核验旧池/板块算法和结果契约，再写新卡；本轮无业务代码或数据库修改。

## 旧项目 MACD 池与板块依赖核验

只读读取固定 commit 的 `sector_rotation2/run_macd_daily.py`、`macd_pool.py`、`run_daily.py`、`short_term/run_daily.py`、`data_loader.py`、`research/orchestrator/run_daily.py` 和 `sector_rotation/2-run_data_daily.py`。证据表明 MACD 池独立扫描 ETF/申万实体，采用 pandas EMA 和按类型量比阈值，与中文 TA-Lib 扫描器不是同一输出；中期和短期分别计算并持久化快照，板块机会任务读取这两种快照；旧板块日线从自建 `trade_sector_daily` 加载，不能与官方申万序列无证据拼接。旧短期入口的 `coverage_ratio` 为缺失占位。上述结果已补入路线图；尚未运行旧代码，ETF/个股研究候选和板块指数编制细节仍需核验。

## 旧板块编制和研究候选依赖核验

只读读取固定 commit 的 `sector_index_builder.py`、`industry_meta.py`、`research/etf_core/run_daily.py`、`research/etf_core/mapping.py` 和 `research/stock_alpha/run_trend_daily.py`。旧板块指数以 1000 为基点，按具有前收盘数据的成员等权收益累乘；重算时单次读取当前成员并应用于所选日期，不能证明历史点时成员正确。旧聚合以 ±9.7% 近似涨跌停，`avg_turnover=0.0` 是占位，须在迁移设计中单列，不能作为已验证事实。ETF 候选读取同日板块机会、有效期内收益暴露映射和 ETF MACD/流动性证据；个股趋势候选读取板块机会、板块证券范围、板块和个股行情，生成特征与候选快照。结果已补入路线图；未运行旧代码、访问数据库或改变业务实现。

## 板块指数迁移方向澄清

用户明确：第一阶段板块指数直接从 TuShare 获取，旧 1000 基点等权自建指数不是新系统必须保留的契约。路线图已修正为 TuShare 申万指数行情 + 必要行业成员/个股数据；旧合成序列只供对照，不与官方序列无证据拼接。TuShare 指数不能未经字段核验被认为已包含旧页面所需的上涨/下跌家数、领涨股等成分聚合指标，这些依赖须逐项对照并在缺失时明确不可用。接口权限、单位与历史范围仍需真实验证。本轮仅修改文档，没有访问数据库、真实端点或修改业务代码。

## 板块字段映射初稿

对照既有 TuShare 小样本报告、固定旧代码以及官方 `stk_limit`、`index_daily` 文档，新增 [板块 TuShare 字段映射](SECTOR_TUSHARE_FIELD_MAPPING.md)。申万日 OHLC 候选 `sw_daily` 已有单行业单日字段证据；成员候选 `index_member_all` 已有单样本；指数单位、跨期覆盖和第三方许可未验收。上涨/下跌家数、领涨股、涨跌停家数、平均换手率需结合成员及个股数据按明确口径派生，不能假定 `sw_daily` 覆盖。官方 `index_daily` 文档明确不包括申万行业指数；`stk_limit` 官方文档列出涨跌停价格，第三方权限及其聚合规则仍待验。本轮只更新文档，未访问真实端点或数据库，未改业务代码。

## 旧业务主线切片草案

依据用户确认的旧项目大致流程与 TuShare 指数方向，曾新增 BUSINESS_SLICES.md：B01 行情准备，B02 形态雷达，B03 MACD 扫描，B04 申万数据，B05/B06 短中期板块，B07 独立 MACD 标的池，B08 回放抽屉，B09 只读驾驶舱，B10 每日人工运行与验收。该文档现已整合至 [路线图](raw-materials/README.md)。首条建议闭环为 B01→B02/B03；旧 S 编号路线图和原料卡不作为实施依据。此为业务拆分草案，尚未形成新 11 段原料卡或实现；未访问真实端点/数据库，未修改代码或凭据。下一步细化 B01 输入输出与验收，先核验旧行情采集需求和当前 TuShare 样本限制，再逐项确定可复用代码。

## 路线图入口整合

用户要求整合并删除不再需要的历史文档。已将 B01–B10 业务切片和必要旧流程证据集中到 [raw-materials/README.md](raw-materials/README.md)，删除重复的 BUSINESS_SLICES.md 和五张已废止 S 编号草案卡；M1-03 原料卡是已有实现的历史证据，予以保留。此前各节保留为时点记录；其中旧文件路径不再是有效入口。此次未改业务代码、数据库或凭据；下一步从唯一 README 进入 B01 原料卡细化。

## B01–B10 原料卡首轮拆分

用户要求继续拆分 B01–B10；按 `numi-atomic-requirements` 创建十张 11 节初稿，并在路线图加入索引。各卡明确业务目标、来源、异常、不做范围及待核验事项，但当前具体 DTO、专属测试、精确交付文件和完整旧版算法事实仍待深化，不能宣称已冻结或具备直接开发条件；B04/板块相关许可、单位和历史能力仍待实测。本轮仅新增文档、无业务代码/数据库/真实端点变更。下一步按依赖细化 B01，实证旧采集与 TuShare 窗口后再完善 B02/B03。

## 2026-11-05 路线图重新审查与废卡清理

用户更新并点名 `numi-atomic-requirements`，要求重新审查 README、删除 B01–B10 卡并重新开始拆分。本轮明确使用 roadmap 模式，读取更新后的技能及指南、案例和模板，以及项目入口和四份基准文档。十张 `b01-business.md` 至 `b10-business.md` 因通用命名、占位接口及不完整验收而按用户要求删除；此前均未被 Git 跟踪。保留 M1-03 历史卡，不作为新路线图通过依据。README 移除死链接，保留基于旧业务和 TuShare 的 B01–B10 用户闭环，补充无环依赖图、首条闭环与单卡编制顺序。本轮未新建任何切片原料卡，也未修改业务代码、数据库或凭据。下一步等待用户确认路线图，再按技能单卡模式先深入 B01；具体契约需物理查阅相关源码，不能以大纲代替。

## B01 行情准备原料卡

用户确认路线图；按更新后的 `numi-atomic-requirements` 单卡模式创建 `raw-materials/b01-prepare-scanner-market-data.md`。实际只读查看固定旧 commit 行情采集和两个扫描器，以及本地 `stock_publish.py`、`pipeline.py`、`projection.py`、股票/基金适配器；卡片记录旧窗口 60/55 根门槛与 120 根上限、单日发布与多日窗口差距、两日合成复权示例、输入输出字典、候选类型契约、失败与验收。ETF 单位/停牌因子/许可仍待核验，卡片不是实现或真实验收。本轮未修改业务代码、数据库或凭据；下一步根据用户反馈完善 B01，随后按技能单卡推进。

## 2026-11-05 B01 契约语义澄清

用户指出 B01 第 6 节将操作者输入、内部质量分母和输出结果混为一谈，且 `kind`、`expected_keys` 等命名缺乏业务语义。已按 `numi-atomic-requirements` 复核其 `SKILL.md`、模板和写作指南：技能明确要求输入/输出字段表与强类型契约，但未规定这三层必须分开；本项目在 B01 中补充该规范。

已重写 B01 的第 5–7 节为三层固定契约：操作者只提交 `PrepareScannerHistoryCommand`（资产类别、有限证券、历史开始日、截至日、幂等键及可选 current release 保护）；`TradingSessionPlanner` 生成不暴露给 UI 的 `ScannerHistoryFetchPlan`（`required_security_sessions`、复权基准日、供应商接口和发布 scope）；B02/B03 只消费 `ScannerHistoryPreparation`（同一 release 的 qfq 历史、覆盖、逐证券不可用原因和脱敏诊断）。`expected_keys` 只保留为现有基础设施的实现术语，不能进入新的操作者接口；`kind` 改为 `asset_class`，明确 A 股与场内 ETF。同步把贯穿示例改为“操作者命令 → 派生交易日计划 → 结果”的具体流转。

实机证据：已重新读取 `.codex/skills/numi-atomic-requirements/SKILL.md`、`assets/document-template.md`、`references/writing-guide.md`，以及 `src/quant_sys/stock_publish.py`、`pipeline.py`、`projection.py`；`git diff --check` 对本次文档改动无输出（通过）。本轮未改业务代码、数据库、凭据、旧库或远程资源，未运行真实端点。下次可先由用户确认 B01 以“交易日历派生完整性分母”为固定边界，然后按单卡原则进入 B02 或将 B01 交给 `numi-slice-dev` 实施；实施前仍须定义并验收 `TradingSessionPlanner` 的来源与点时口径。

## 2026-11-05 B01 简化重写

用户要求按个人日常投研场景简化 B01，并指定 `numi-atomic-requirements`。已重新读取技能、模板、本地行情编排/投影代码，并通过固定 commit 的旧形态雷达源码核对 `batch_load_recent` 的 120 根上限、60 根门槛与目标日检查。重写 B01：用户输入资产类别、有限证券、目标日和历史起始日；运行编号与复权基准由系统决定；结果分业务数据和溯源信息。单次整体成功或失败，校验失败保留旧数据；取消用户输入并发发布字段。覆盖分母必须考虑上市与停牌证据，证据不足不宣称完整。

本轮为文档规格修改，未实现代码或实测真实端点；ETF 单位、权限、历史覆盖、数据许可及证券状态事实来源仍需核验。下一步审阅 B01 的范围与验收，再按单卡流程继续；实现前应解决证券状态证据获取与当前存储契约的适配，不得把交易日历笛卡尔积当作证券真实交易记录。

## 2026-11-05 迁移目标重新校准

用户明确：旧系统运行良好，核心目标是替换不可用的 QMT/MiniQMT 与不稳定缓慢的 AKShare 默认数据源为付费 TuShare，并保留核心功能及大致流程；TuShare 提供的申万指数行情可替代不再必要的自建行情计算。已按 `numi-project-requirements` 读取技能及其指南、案例与模板，对照四份初始文档和固定旧库清点。四份均需调整：需求把发布版本过度产品化；调研、技术方案、实施指引把不可变版本/三轨/指针过早固定为必要架构。

已更新 `DemandAnalysis.md` 的目标、核心表述与验收，纠正 MACD 池误写成扫描输出的依赖；在 `IndustryResearch.md`、`TechnicalSolution.md`、`AiProgrammingGuide.md` 文首标明本轮迁移优先校准与旧方案待重审，保留历史论证和已实现事实供核查。旧任务书、代码、数据库和凭据未修改；首期既有范围、驾驶舱只读、第二阶段不设计策略与旧库只读边界未改变。TuShare 真实权限/单位/历史/许可及新旧行业指标等价性仍待验证。

下一步重新审视四份文档中发布管道与旧项目复用的逐项取舍，完成技术方案与实施指引的正文重写；随后重新审核路线图及 B01，避免按旧的重型发布设计实施。不得把本轮顶部校准说明误认为技术重设计或业务迁移已经完成。

## 2026-11-05 四份初始文档按迁移目标更新

用户要求分别调用各自技能。已读取 `numi-project-research`、`numi-project-requirements`、`numi-technical-design`、`numi-implementation-guide` 及各自指南、案例和模板；对照固定旧版清点、项目代码、CI 与配置。调研改为旧系统适配优先；需求明确用户操作与可观察结果；技术方案按旧功能、TuShare 适配、独立新库和安全失败重写，区分存量 release/三轨与候选实现；实施指引按同一边界校准，并更新 session handoff。历史任务书及旧数据层/测试保持原样，旧任务书三轨要求与用户简化方向须逐消费者验证后处理。

本轮命令与结果：`uv sync --frozen --extra api` 退出 0、16 packages；`.venv/bin/pytest -q` 为 76 passed、1 skipped；`.venv/bin/ruff check src tests` 通过；`.venv/bin/ruff format --check src tests` 为 28 files already formatted；`.venv/bin/quant-sys config-check` 退出 0，未加载 `.env`。Git 本地 main 尚无 commit，文件均未跟踪。未执行真实 MySQL/行情集成、旧项目或业务端到端测试；四份文档更新不代表迁移完成。

下一步按新的目标重新审阅 `docs/raw-materials/README.md` 和 B01，按固定旧源码核对数据需求和实际用户流程，再决定切片及数据层复用方案。ETF/申万单位、历史覆盖、许可、限流和历史成员仍需有限实证，不得全量下载。

## 2026-11-05 切片路线图与 B01 审阅

按用户要求及 `numi-atomic-requirements` 审阅路线图和 B01，对照四份更新后的基准、本地 `pipeline.py`、`stock_publish.py`、`reference.py`，并只读固定旧 commit 的 `run_daily_market_pipeline.py`、`8-原始行情与复权数据采集.py`。旧每日入口 `--as-of-date` 可选，行情默认回看 10 个自然日；证券范围默认经 `get_code_universe()` 从旧表获取，支持 `--stock-code` 与 `--missing-only`。旧每日流程检测目标日缺失并报告，下游继续使用当日有 K 线的标的，不能概括为所有单证券缺口均中断整批。旧扫描器与板块任务的目标日传递仍须逐项核验。

发现：路线图第 5 行误称无新原料卡；B01 每次强制手填证券/起日、整体失败不返回任何数据不等于旧流程；B01 作为 B05–B07 硬依赖却只定义扫描 qfq OHLCV，尚不足证明所有消费方行情需求；覆盖依赖上市/停牌证据但未定义可用来源及证据不足的运行语义；`DailyBar` 无成交额却要求金额验收，`SecurityDate` 未定义、问题类型无限定；重复运行按日期更新与不同前复权基准/现有不可变 release 存储兼容关系未解决。原任务书三轨约束与用户简化偏好仍需按旧消费方审查，不能简单删除。有限样本验证不能冒称全市场。

本轮仅审阅并记录，未改路线图、B01、业务代码、数据库、凭据或旧项目，未运行业务测试或真实 TuShare。下一步建议先按 `numi-atomic-requirements` roadmap 模式修订路线图，再单轮细化 B01；先恢复旧项目的默认使用流程、明示有限验收与全市场目标的区别，并以具体旧消费接口为依据设计更新与错误处理。

## 2026-11-05 迁移优先路线图修订

用户要求先修订路线图；本轮按 `numi-atomic-requirements` 的 roadmap 模式更新 `docs/raw-materials/README.md`，保留 B01 草案并明确尚需后续单卡重写。路线图基于固定旧版日常入口、缺口报告和补采行为，区分有限测试与日常目标范围；区分扫描窗口与板块/ETF 消费需求，取消未核实的 B01→B05/B06/B07 硬依赖，保留 B01/B04→各相关业务和 B01–B09→最终验收的拓扑；将首条闭环明确为 B01→B02 或 B03。B01–B10 未标记为已交付。

本轮仅修改路线图与本状态记录；未修改 B01、代码、依赖、数据库、凭据或旧仓库，未执行真实数据调用或功能测试。下一步待路线图确认后，以单卡模式重审 B01 的默认证券范围、日常增量/补采、目标日、部分缺口和历史复权；使用固定旧源码及本地实现作证，不将旧库设为新系统运行依赖。

## 2026-11-05 B01 按确认路线图重写

用户确认路线图，按 `numi-atomic-requirements` 单卡模式重写 `raw-materials/b01-prepare-scanner-market-data.md`。实际只读固定旧 commit `run_daily_market_pipeline.py` 和 `8-原始行情与复权数据采集.py`，复核本地 pipeline、stock_publish、reference、projection：旧行情逐证券校验三轨，目标日缺失列待补，其他采集失败与每日入口全局质量门禁区分；新项目现有多日全批质量门禁尚不实现 B01 逐证券部分成功。卡片明确日常自动使用独立新库名单、10 自然日更新、有限历史准备、缺口补采、部分成功、覆盖无法证实、失败保护及复权基准变化；区分操作输入和内部参数，给出合成实例、目标 DTO 与离线验收。上海时区当天作为默认是新卡设计，不假称旧代码已具备上海时区处理。

本轮仅更新 B01 与本状态记录，未改路线图或业务代码、数据库、凭据，未调用真实端点；状态仍是规格草案，不能宣称已实现。下一步审阅 B01 并按需设计其验收/实施；ETF 单位、历史范围、停牌/证券事实、许可和现有 release 与逐证券保存的兼容性需逐项实证。有限样本不等于全市场能力。

## 2026-11-05 B02/B03 扫描需求卡

用户明确要求本轮完成 B02 与 B03；按照用户对本轮交付的明确要求覆盖 `numi-atomic-requirements` 的单轮单卡限制，仍使用其 11 节、源码核验、输入输出分层与验收结构。实际只读固定 commit 的 `9-形态选股雷达.py` 与 `10-MACD全市场扫描选股.py`，新增 `raw-materials/b02-pattern-radar.md` 和 `b03-macd-market-scanner.md`，并更新路线图索引。B02 记录底背离严格大于 5%、10 种看涨形态、A/B/C 和 CSV 导出过滤；B03 记录两日金叉、两日期零轴与任一日量比 ≥1.5，及 CSV 交易过滤仅标记不剔除的区别。例子为指标桩，不能当成 TA-Lib 实测结果。

本轮仅编写文档，未修改代码、数据库、凭据或旧仓库，未运行业务测试、真实接口或旧扫描器。B01 尚无可用的固定扫描窗口读取契约，证券名称/分类及 TA-Lib Mac 运行未验收；新卡均为草案。下一步先统一 B01→B02/B03 的读取、范围、类别与失败语义，再按用户选择的首条闭环建立验收和实施，不冒称已完成迁移。

## 2026-11-05 B01–B03 开发进行中

用户确认三张需求卡并要求开发，同时要求实施指引明确使用 uv；`AiProgrammingGuide.md` 已补充 `uv add`、`uv sync --frozen` 与锁文件规则。开始按 `numi-slice-dev` 核对卡片、依赖与源码；用户已明确授权连续开发，不以技能建议的逐卡停等缩小本轮授权。

通过 `uv add --optional data 'numpy>=2,<3' 'TA-Lib>=0.6,<0.7'` 和 `uv add --dev` 锁定并安装 NumPy 2.4.6、TA-Lib 0.6.8；pandas 下载长期无进展，中断了包含 pandas 的第一次依赖操作，未将 pandas 写入依赖。新增 `src/quant_sys/pattern_radar.py` 的底背离及单证券指标计算，`src/quant_sys/macd_market_scanner.py` 的 MACD 门槛函数，及对应初步测试。保留旧浮点比较语义：十进制 5% 的二进制浮点边界可能有表示误差，测试用精确可表示的阈值验证严格大于。

本轮验证：`uv sync --frozen --extra api` 通过（20 packages）；`.venv/bin/pytest -q` 78 passed、1 skipped；Ruff check 通过、format 32 files already formatted。新增测试仅覆盖底背离和金叉日量比判断，未跑固定旧脚本数值对照，不能作为两支扫描器已迁移的证据。B01 行情准备、逐证券安全发布、扫描行情/证券资料读取、B02/B03 服务、中文兼容入口、CSV 导出、专属 fixture 和验收报告均尚未完成；默认测试对新依赖仍需在干净环境验证。真实 TuShare/MySQL 未调用。

下一步：先统一并实现 B01 的独立新库证券名单、有限范围日线与因子准备、逐证券缺口/保存以及可读窗口，审查现有 release 读取是否跨批次可安全合并；然后实现两个扫描器的候选、跳过、CSV 和入口，补齐旧版固定样本对照与 TA-Lib 实测，执行全部门禁。不得将当前两个算法函数当作 B01–B03 完成。

## 2026-11-05 B01 编排初步实现

用户追问停止原因；此前没有需要用户授权或业务判断的阻塞，提前结束是执行错误。继续开发后新增 `src/quant_sys/scanner_market_data.py` 的请求校验、10 自然日默认、范围/补采选择、逐证券结果、全局错误分类与凭据脱敏；`tests/test_scanner_market_data.py` 四项测试使用本地替身验证部分成功、空补采、全局错误和非法历史请求。当前 `MarketHistorySource` 仅为接口，尚无真实 TuShare/独立数据库适配器或扫描窗口读取，不能用于宣称 B01 完成；全局失败与已经逐证券提交数据的可见性仍需在持久化实现时验证。

本轮实测 `uv sync --frozen --extra api` 通过、20 packages；pytest 82 passed、1 skipped；Ruff check 通过、format 34 files already formatted。没有访问真实数据库或 TuShare。下一步实现与既有 release 存储兼容的可读行情和补采：必须解决不同日期/因子锚点的历史合并、逐证券更新不覆盖其他证券、权限/全局错误与部分成功隔离；然后完成 B02/B03 读取、CSV、入口及固定旧算法对照。

## 2026-11-05 B01–B03 有限闭环与实测

用户再次追问提前停止；无待用户确认的授权事项。继续实现 `scanner_market_source.py`：TuShare 股票/ETF 有界获取、内存分片、按证券独立 release、历史重新取数及统一复权锚点、同数据重试复用、批次全局错误前暂存与事务切换；`scanner_windows.py` 只接受目标日一致的 qfq 窗口。B02/B03 增加扫描、跳过、CSV、中文入口；B02 保留原始检测信号，B03 的 ST 交易过滤保留并标记。CLI `prepare-market` 支持有限历史和本地已准备范围的日常/缺口运行；仅支持最多 10 只，尚不是全市场。证券名称记录观察日，历史目标不能自动使用事后名称。

实测：`.venv/bin/pytest -q` 91 passed、2 skipped；Ruff check 通过，format 45 文件通过；`uv sync --frozen --extra api` 20 packages。真实独立 MySQL 的原存储测试与新增扫描源事务测试 `2 passed`，随机 scope 已清理。第三方兼容端点真实 `daily`、`adj_factor`、`trade_cal` 各 2 行，`stock_basic` 1 行且字段匹配；单只 `600000.SH`、2025-07-01 至 2025-10-30 以内存 SQLite 准备返回 `partial`（覆盖未核验），两个真实 TA-Lib 扫描器各扫描 1 只。固定旧 commit 只读代码与新函数各比较 200 组随机合成样本，B02/B03 均 200/200 一致（分别 25、4 组命中），摘要纳入离线回归。未全量下载、未写真实行情至项目 MySQL。

详细证据与未完成项见 `docs/reports/B01-acceptance-report.md`、`B02-pattern-radar-acceptance.md`、`B03-macd-market-scanner-acceptance.md`：均为 PARTIAL。全市场证券范围与名称/停牌点时事实、批量高效采集与性能、超过 10 只的日常入口、ETF 真实单位/历史/许可、所有旧显示/异常边界、历史因子修订全面刷新尚未验收；不能标记 B01–B03 完成。下次继续实现/验证这些缺口，仍不得全量下载或将空结果视为完整。

### 同轮补充：本地默认范围与名称

`prepare-market` 增加从独立新库现有证券 scope 推导日常范围、10 自然日默认和 `--retry-missing`；首轮历史仍需指定有限证券和日期，本地范围目前限制 10 只且不等同全市场。采集时尝试获取证券名称并记录观察日期；两个中文入口支持默认扫描本地范围/最新日期，历史名称观察日期晚于目标日时需显式提供名称，避免用当前名称误判历史 ST。`tests/test_market_prepare_cli.py` 覆盖有限历史→本地日常→无缺口补采；`tests/test_scanner_end_to_end.py` 覆盖两个入口的默认本地范围。

最后执行 `uv sync --frozen --extra api` 通过；pytest `92 passed, 2 skipped`（两项 MySQL 为默认 opt-in）；Ruff check 通过、format `46 files already formatted`；`config-check` 退出 0 且未加载 `.env`。此前同轮独立 MySQL 两项 opt-in `2 passed`（含全局失败保护），真实 TuShare 单只股票内存闭环和算法固定旧版对照见上条。B01–B03 仍为 PARTIAL：未实现全市场批量高效更新或权威历史证券/停牌/名称，ETF 单位与许可等仍未全面实测。不得把本地已有证券范围称作全市场。

## 2026-11-06 B01 numi-slice-dev 流程核验

用户要求使用 `numi-slice-dev` 依次完成 B01–B03 及后续原子需求。此前 B01–B03 的部分代码并未完整执行该技能要求的 SpecKit 四阶段、逐卡软停等与 6 项证据交付；上文“开始按技能核对”不代表完整使用该技能，三个切片仍为 PARTIAL。

本轮阅读技能及其三份附件、B01 原料卡、技术方案相关章节、实施指引、路线图和交接；执行 `git status --short --branch` 显示 main 无提交、项目文件均未跟踪；`command -v specify`、`command -v speckit` 未找到命令，`.specify` 和 `.codex/commands` 不存在，`uv tool list` 为 `No tools installed`，当前会话未发现 speckit 工具。故未执行 `/speckit-specify`、`/speckit-clarify`、`/speckit-plan`、`/speckit-tasks`，不能声称已完成这些阶段。B01 卡含具体样本及明确交付路径，未发现文件名或通用伪签名拒收项；卡片第 11 节中 `tests/fixtures/scanner_market_data.json` 不存在，其余列示文件存在。已有 `scanner_market_source.py`、`scanner_windows.py` 等实现需要对照卡片清单与受保护路径进一步核定，不能宣称交付物已完全对齐。现有仓库无提交且工作区不干净，不能无损满足技能要求的干净切片分支，保留现场未切换分支。

本轮未修改业务代码，未运行测试、真实接口或数据库；旧仓库和凭据未触碰。下一步先解决 SpecKit 命令入口和当前未提交工作区的适配，再完成 B01 的规格、消歧、计划、任务及第 11 节逐项对照，并按用户当前明确要求执行技能的任务清单软停等。完成 B01 验收后再逐卡检查 B02、B03；B04 及以后尚无原料卡，应先按路线图逐卡编制，不能假定需求已经存在。

## 2026-11-06 Spec Kit 项目宪章

用户安装 Spec Kit 并要求从 `speckit-constitution` 开始。读取任务书、旧项目清点、状态、技术方案、实施指引和技能；`.specify/scripts/bash/resolve-template.sh constitution-template --json` 退出 0，`.specify/extensions.yml` 不存在。根据解析后的模板和既有项目约束编写 `.specify/memory/constitution.md` 初稿 1.0.0；批准日期未确认，明确保留 TODO。未修改模板、业务代码、测试或数据库，未运行功能测试。下一步请用户审阅宪章；延续 B01 的 `numi-slice-dev` 流程时先运行相应 Spec Kit 规格阶段，不将初稿视为批准或切片验收。

## 2026-11-06 B01 Spec Kit 开工与任务清单

用户确认先提交宪章并要求按 `numi-slice-dev` 串行推进 B01–B03。宪章移除临时报告、记录批准日期后单文件提交 `5c9f5b4`；已有项目文件均未跟踪，未一并提交。创建 `feat/b01-scanner-market-data`，工作区仍含原有未跟踪内容，不能声称干净。B01 原料卡 DoR 初审通过；`scanner_market_data`、`scanner_market_source`、`projection` 导入成功。`tests/test_scanner_market_data.py tests/test_scanner_market_source.py` 离线结果 7 passed。一次探索性 `ls` 中猜测的 `src/quant_sys/adapter.py` 不存在，实际适配器位于 `src/quant_sys/adapters/`。

按已安装的 Spec Kit 技能创建 `specs/001-prepare-scanner-market-data/` 规格、检查清单、计划、研究、模型、契约、快速验证和任务；模板解析、`setup-plan.sh --json`、`check-prerequisites.sh --json --paths-only`、`setup-tasks.sh --json` 退出 0。规格消歧未新增用户问题；ETF 权限、单位和覆盖属于外部事实未核验，不能宣称已解决。注意 `setup-plan.sh` 因 feature.json 报告的 BRANCH 为目录名，实际 Git 分支为 `feat/b01-scanner-market-data`。生成 plan 模板发生在消歧检查之前；未在该时间点实施代码，依旧须诚实记录此顺序偏差。

原料卡第 11 节六项中 fixture 缺失，其余文件存在；现有适配器、CLI 和额外测试不在原有清单，任务中逐项列明，尚不能声称与白名单 100% 一致。本轮未改业务代码、数据库或调用真实服务。当前在任务清单软停等，待审阅确认后实施 B01；B02/B03 尚未开始本轮 Spec Kit 流程。

## 2026-11-06 B01 实施：合成 fixture 与历史刷新保护

用户确认任务清单后继续 B01。新增 `tests/fixtures/scanner_market_data.json`，通过临时 SQLite 测试两证券部分成功、前复权收盘 5/20 和成交额 100000/400000。新增历史刷新回归，先运行 `.venv/bin/pytest -q tests/test_scanner_market_source.py::test_incomplete_refresh_never_replaces_existing_history`，结果 1 failed：原实现对供应商漏掉已保存日期没有拒绝；修改 `scanner_market_source.py`，要求重取历史包含原先已保存日期，否则拒绝更新并保留原 release。

实测：专属两组 `.venv/bin/pytest -q tests/test_scanner_market_data.py tests/test_scanner_market_source.py` 9 passed；`uv sync --frozen --extra api` 退出 0、20 packages；完整 `.venv/bin/pytest -q` 94 passed、2 skipped；`.venv/bin/ruff check src tests` 通过；`.venv/bin/ruff format --check src tests` 46 files already formatted。初次 format 检查发现一文件需格式化，执行 Ruff format 后通过。本轮未运行真实端点、MySQL，未提交业务文件。

发现未解决的重要缺口：`selected_codes` 从已成功发布的证券 scope 推导；首次请求缺目标日而未产生 scope 的证券不会进入后续 `missing_codes`。因此自动补采可能漏证券或错误返回 `nothing_to_retry`，尚无可靠的持久缺口清单。须先增加失败样本和独立新库安全持久化方案，验证跨进程与全局失败保护，评估与受保护数据库 schema 的兼容；不能靠放宽测试或假设覆盖完整。B01 仍 PARTIAL，任务清单未完成，B02/B03 不得宣称按流程完成。下一步优先处理该缺口，再处理日常名单、数量限制、状态证据和原料卡剩余验收；严格限制真实验证范围。

## 2026-11-06 B01 可靠补采清单进行中

用户要求除必须判断/操作外持续完成 B01。先新增跨进程重开数据库的缺口测试，修复前测试失败：首次缺行情证券被遗漏。随后新增 `qs_scanner_gaps` 独立表及 `sql/002_scanner_gaps.mysql.sql`；SQLite 临时库自动建表，真实 MySQL 需应用迁移。将本次选中证券的已准备/待补记录与发布指针切换放在同一事务；没有可靠运行记录时返回 `universe_unavailable`，不伪报无需补采。补充全局失败保留缺口及缺口写入失败回滚发布测试；修改原直接写入场景的两个断言以验证没有正式运行记录时拒绝声称缺口清单可靠，并非放宽旧存储契约测试。MySQL opt-in 测试的缺口记录使用独立随机命名空间并清理，避免干扰真实业务记录。

已实测：缺口跨进程测试修复前 1 failed、修复后通过；`.venv/bin/pytest -q` 96 passed、2 skipped（新增事务故障测试之后应重新运行全量）；Ruff check 与 format 通过；新增单文件事务故障测试 8 passed。`uv sync --frozen --extra api --extra mysql` 安装已锁定 pymysql 1.2.3。尝试使用独立项目账号应用 MySQL 新表迁移，MySQL 错误码 1142（CREATE 权限不足），未输出配置或密码；已请用户在独立库用 root 执行 `mysql -u root ai_quant_sys_tushare_dev < sql/002_scanner_gaps.mysql.sql`。真实 MySQL 集成尚未重新验证。

仍待：确认迁移已应用并运行隔离 MySQL 集成；日常完整证券名单建立、超过 10 只的日常能力、上市/停牌点时证据、ETF 实证及其余原料卡验收，不能将 B01 标为完成。下一步处理这些问题并运行最新全量测试、更新验收报告。

同轮最终离线回归：`.venv/bin/pytest -q` 97 passed、2 skipped；Ruff check 通过，format 46 files already formatted。真实 MySQL 迁移仍待用户执行，真实集成尚未运行。

## 2026-11-06 B01 MySQL 缺口验证与日常入口

用户已在独立新库执行 `sql/002_scanner_gaps.mysql.sql`。显式 opt-in 运行 `QUANT_SYS_RUN_MYSQL_INTEGRATION=1 uv run --env-file .env --no-sync pytest tests/test_mysql_integration.py tests/test_mysql_scanner_source_integration.py -q --tb=no` 为 2 passed；扩充隔离测试后再次 2 passed，覆盖缺口记录、重新创建数据源、补采与清理，未输出凭据。取消日常本地名单的 10 只硬限制，显式证券有界历史仍保持最多 10 只及最多 365 天；新增 11 只的离线编排测试，不代表全市场或真实性能已验证。修复交易日历未返回目标日时误判非交易日的问题，缺失目标日直接失败而非推断闭市。

实测全量 `.venv/bin/pytest -q` 99 passed、2 skipped；Ruff check 通过，格式化一文件后 format check 46 files already formatted；`.venv/bin/quant-sys data-demo` 返回合成 raw/qfq/hfq 各 2 行、published。未真实下载行情。B01 依然 PARTIAL：独立本地名单目前仍仅从已发布的证券 scope 推导，不能代表由证券资料建立的完整名单；日常大范围采集效率、历史因子修订、上市停牌事实、ETF 单位/权限/历史和外部许可未完成。G2 Python 类型检查与 G3 自动分层检查仍 NOT_CONFIGURED，不能报全门禁通过。下一步为独立持久证券资料建立可信名单并限定可授权日常范围，扩充异常、覆盖与事务测试，之后再按切片验收；不得使用旧库或全量历史下载。

## 2026-11-06 B01 独立证券名单

用户要求除必须判断外继续至 B01 完成。先补跨进程失败测试，随后新增 `qs_scanner_universe` 和 `sql/003_scanner_universe.mysql.sql`；用户已在独立开发库执行该迁移。名单与已有行情 scope 分离，保存观察日期、事务替换，早于观察日的历史查询拒绝使用新名单；失败时保留旧名单。扫描器默认范围仍按已准备行情获取，避免改变原默认扫描行为。新增 `quant-sys refresh-universe --asset-type a_share|exchange_etf`；股票资料按市场及货币过滤人民币股票，未知类别或币种拒绝更新；ETF 使用 TuShare `etf_basic` 独立接口而不把全部场内基金当 ETF。依 TuShare 官方文档 https://tushare.pro/document/2?doc_id=385 ，该接口单次最多 5000 条，满页拒绝；账户具体权限不能凭积分推断。

有限真实只读探测：`stock_basic` 仅 `600000.SH` 的 market/curr_type 等字段返回 1 行；`etf_basic` 仅 `510300.SH` 返回 1 行及要求字段。没有请求全市场行情或保存这些响应。独立 MySQL opt-in 测试 2 passed，使用随机名单和缺口命名空间并清理；SQLite 离线测试覆盖名单跨进程、观察日、空响应保护、股票类别过滤及 ETF 数据源。`uv sync --frozen --extra api` 退出 0；完整 pytest 103 passed、2 skipped；Ruff check 通过、format 46 files already formatted。该 sync 按指定 extra 移除了 pymysql；再次运行 MySQL opt-in 前需 `uv sync --frozen --extra api --extra mysql`。

B01 仍为 PARTIAL：全市场当前名单未真实刷新、其完整性和接口权限仅有限样本，证券状态及停复牌未核验；大名单日常性能/transport 请求预算未验证（默认 transport 1000 请求和 300 秒，不能将去掉 10 只 CLI 限制说成全市场可用），复权因子历史修订/重取效率仍需核验，ETF 行情单位、历史与许可未验证；G2/G3 NOT_CONFIGURED。下一步先解决大名单有界采集与全局失败保护的可扩展性，并补停牌/上市事实及原料卡剩余异常测试，再按六证据 DoD 诚实验收。

## 2026-11-06 B01 分段连接和覆盖证据

为适应独立本地名单，`prepare-market` 的内部连接按最多 200 次请求或 240 秒轮换，整个运行仍有最多 20000 次请求和 7200 秒的总上限；供应商失败不转为成功。新增 350 只证券、1051 次模拟请求的临时 SQLite 全流程测试，覆盖跨连接轮换及所有证券发布；这是离线规模测试，不证明真实全市场性能、权限或完整性。补充总请求预算测试，并修复空预期交易日也被标记 `coverage_complete=True` 的错误；错误、重复、缺因子、非法 OHLC 和结构漂移等未发布行为有离线覆盖。

本次实际 `pytest -q` 111 passed、2 skipped；Ruff check 与 format 通过；G4 子集 48 passed，G5 子集 32 passed；`config-check` 退出 0（未加载 .env）；独立 MySQL opt-in 两项 2 passed。此前单只股票和 ETF 的资料接口只读样本已记录。未全量下载或刷新真实证券名单。B01 仍 PARTIAL：尚需完成上市前/确证停牌/未知状态三类证据的契约与测试、复权修订全面验证及实际范围/权限/许可核验；G2 Python 类型检查和 G3 自动分层检查未配置，不能称 G1–G7 全绿。下一步先补原料卡剩余离线异常和状态证据，逐项对照六项 DoD，保持外部未验事项单列。

同轮继续：通过历史因子修订样本验证旧窗口重新投影；补充单日满页截断测试。连接总请求预算按底层实际尝试次数（含重试）累计，且每段不超过剩余额度；对应模拟测试通过。最新全量 pytest 114 passed、2 skipped，Ruff check 与 format 通过，MySQL opt-in 2 passed。

发现原料卡验收要求报告已确证停牌证据，但第 6 节固定结果字段和 ProblemCode 没有可表达该证据的字段；原卡同时要求未经证据不得推断停牌。为避免擅自改变用户此前特别强调的固定接口，已向用户提出增加可空 `confirmed_suspensions` 字段或保持现有接口仅报告待补的决策问题。答复前可继续其他离线检查，不假称停牌证据已实现。

## 2026-11-06 B01 确证停牌字段

用户明确同意增加 `confirmed_suspensions`；已更新 B01 原料卡、Spec Kit 规格及接口文档。结果仅在 `suspend_d` 返回匹配证券、目标日、S 且无日内停牌时段时填入证据，原缺口仍保留；空响应、日内停牌、复牌、ETF 和权限/普通网络失败均不推断为全天停牌。请求总预算耗尽仍中止。离线测试覆盖确认/未知/日内/无权限等分支，专属三组 36 passed；默认全量 120 passed、2 skipped；Ruff check 和 format 通过。独立 MySQL opt-in 2 passed；G4/G5 子集分别 48/32 passed；合成 data-demo 成功；第 11 节六项文件均存在。

真实 `suspend_d` 对 `600000.SH`、2025-10-30 的有限只读探测返回 0 行且字段列表为空，不能证明停牌记录、接口完整性或权限。ETF 状态、真实范围与性能仍需单独核验。G2 Python 类型检查、G3 自动分层检查尚未配置：`command -v mypy/pyright/basedpyright/pyre` 均未找到，项目锁文件/CI 无对应检查。`numi-slice-dev` 要求 G1–G7 全绿，同时受保护路径规定不擅改 `pyproject.toml`/`uv.lock`；因此不能把 B01 标为完整 DoD。下一步须解决全局 G2/G3 门禁并重新运行，再核对剩余验收；不把未配置项包装成通过。

## 2026-11-06 G2/G3 原文核对

用户询问门禁来源。只读核验 `docs/AiProgrammingGuide.md` 第 3 节：G2 明确 Python 类型检查 NOT_CONFIGURED，选择并锁定工具前不得称类型安全通过；G3 明确自动分层检查 NOT_CONFIGURED，须单独实现验证才成为门禁。该指引并未写明必须在 B01 中建设两项。`numi-slice-dev/SKILL.md` 则要求执行 G1–G7 且全绿，存在适用上的张力；G4/G5 也标为 PARTIAL，G7 完整业务 E2E NOT_CONFIGURED，因此仅建设 G2/G3 不足以证明全门禁已绿。之前把两项表述成 B01 必须先建设的前提过于绝对，应更正。只读核对未改业务代码，未运行测试。

## 2026-11-06 重新生成 AI 编程实施指引

按更新后的 `numi-implementation-guide` 重新编写 `docs/AiProgrammingGuide.md`：采用原料卡与 Spec Kit 单切片协作，按 B01–B10 依赖归纳阶段目标、模块、任务、风险和验收 Demo；补充三层输入、保护路径、质量阶梯、六项 DoD 与交接规则。明确未配置自动检查不能称通过，也不把该指引解释成取消 `numi-slice-dev` 更严格的适用要求。时点进度和测试数量保留在本文件，未写入长效指引。未修改业务代码或对 B01 作新的完成声明。

实际验证：`uv sync --frozen --extra api` 首次因沙箱不能访问 uv 缓存失败，经授权重试退出 0，移除了不属于所选 extra 的 pymysql；`.venv/bin/pytest -q` 为 120 passed、2 skipped；`.venv/bin/ruff check src tests` 通过；`.venv/bin/ruff format --check src tests` 为 46 files already formatted；`npm run build --prefix web` 退出 0。`rg` 检查指引无测试计数、40 位 commit 或时点状态字样，交接文件存在。未运行真实接口、MySQL 或完整业务 E2E；后续需要 MySQL 时须重新同步 mysql extra。下一步按用户授权继续 B01 的剩余验收和门禁适用问题，不将文档更新视为切片验收。

## 2026-11-06 重生成实施指引后的 B01 评估

用户重新生成 `docs/AiProgrammingGuide.md` 并要求重评 B01；已完整阅读指引、B01 卡、验收记录及 `numi-acceptance-gate`。新指引要求已配置且适用门禁通过，未配置项不得伪报，但明确更严格的 `numi-slice-dev` G1–G7 全绿要求仍须如实列为未满足；不能声称新指引自动取消技能门槛。B01 代码尚未提交，工作区文件大多未跟踪，按验收技能不是提交后的正式模式 B；本轮为工作区进度评估，`git diff` 不能覆盖未跟踪文件。

本轮实际 `uv sync --frozen --extra api` 退出 0；B01 专属三组 36 passed；完整 pytest 120 passed、2 skipped；Ruff check 通过、format 46 files already formatted；config-check 退出 0（未加载 .env），合成 data-demo 三轨各 2 行 published。未执行真实 MySQL 或网络；历史独立 MySQL 2 passed、有限真实样本见此前记录。业务实现可用性与可靠性已有覆盖，但原料卡完整上市前/停牌/未知组合、真实名单/ETF 数据及覆盖与许可仍未全部核验。G2/G3 未配置，完整业务 E2E 未配置；B01 判定 PARTIAL，不能把数据源有限样本视为全市场验收。具体评估见 B01 验收记录末尾。下一步完成剩余离线状态样本和业务边界，核实严格技能门槛与已配置质量阶梯的适用方式，再进行提交后正式验收。

## 2026-11-06 B01 历史重采与上市前离线测试

用户要求继续按 `numi-slice-dev` 开发。新增历史目标早于已发布最新日的回归，修复前测试失败：历史重采会替换当前版本，使较新日期不可读。修改 `scanner_market_source.py`，对较早目标使用按目标日隔离的历史发布范围；`load_window` 优先读取该日历史版本，原最新版本及其当前指针保持不变。SQLite 与独立 MySQL 测试均覆盖通过编排流程准备历史日、分别读取历史和最新日期，MySQL 测试使用随机 scope 并清理。新增已知上市日期的离线样本，上市前日期不会被误报为缺行情；这是调用方提供可信预期交易日的模拟，不证明真实证券点时状态已完成接入。

本轮实际：专属源测试 23 passed；完整 `.venv/bin/pytest -q` 122 passed、2 skipped；独立 MySQL 两项 2 passed；Ruff check 通过，格式化测试文件后 format 46 files already formatted；合成 `data-demo` published。首次历史测试在修复前 1 failed，作为真实回归证据。未执行真实行情网络和全量下载。B01 仍为 PARTIAL：真实上市/停牌覆盖证据、ETF 量额/历史/许可和真实大范围性能未验收；指引要求未配置项如实报告，严格 `numi-slice-dev` 的 G1–G7 全绿未满足；大多数文件仍未跟踪，提交后正式 diff 验收尚不可用。下一步继续完善有界历史与缺口语义、状态证据和验收，不能仅因测试绿而宣称切片已按严格技能完成。

### 同轮补充：可读历史版本及最终验证

历史请求不只是被拒绝：在验证不得覆盖最新指针后，继续实现按目标日期隔离发布，允许历史和最新窗口分别读取；较早目标的历史名称也从对应 release 读取。SQLite 编排和隔离 MySQL 编排均通过。上条中“先拒绝旧目标”的开发中间状态已被此实现替代。补充非法请求在 IO 前拒绝、日常回看 10 自然日、上市前预期日期及历史名称测试；默认全量 `.venv/bin/pytest -q` 为 128 passed、2 skipped，B01 专属三组 44 passed，Ruff check 通过、format 46 files already formatted；独立 MySQL opt-in 2 passed。`uv sync --frozen --extra api` 退出 0，按 extra 选择卸载了 pymysql；下次真实 MySQL 验证需先同步 mysql extra。

真实名单、停牌记录和 ETF 单位/覆盖等外部能力不能由离线测试替代。严格技能 G1–G7 全绿及提交后正式验收依然未满足，B01 不能宣称完全交付；下一步继续对照原料卡、记录真实验证和未配置门禁，不访问旧库或全量历史下载。

## 2026-11-07 B01 数据源边界与有界 ETF 验证

用户要求继续直至 B01 完成。根据 TuShare 股票基础资料文档 `https://tushare.pro/document/1?doc_id=25` 的单次 6000 行上限，增加饱和页保护；离线测试先以 6000 个不同代码复现错误覆盖，修复后刷新失败并保留旧名单。显式 ETF 在请求基金行情前先由 `etf_basic` 核验身份、交易所和上市日期；无证据的普通场内基金不进入 ETF 行情，上市前保持缺口且不推断停牌。补充未知来源返回值作为全局契约错误并中止整批的故障测试和修复；补全源失败的稳定代码 `source_failure`，不能无证据伪称权限失败，已同步原料卡。补充空名单、非交易日测试。

有界真实只读：`510300.SH`、2025-10-20 至 2025-10-30，经 ETF 资料、基金日线及因子、内存 SQLite 执行行情准备，结果 `partial`、成功 1、缺口 0、覆盖未核验；未向 MySQL 写行情。对 `510300.SH`、`510050.SH`、`159915.SZ` 的 2025-10-30 各一日共 3 个样本，按候选的手/千元口径计算隐含均价，3/3 在当日高低范围内；这只是合理性抽样，不证明全部 ETF 口径、历史或许可。未做全量历史下载。

本轮实际 `uv sync --frozen --extra api` 退出 0；`.venv/bin/pytest -q` 135 passed、2 skipped；B01 专属三组 51 passed；Ruff check 通过、format 46 files already formatted；合成 data-demo 正常；再用 `uv sync --frozen --extra api --extra data --extra mysql` 恢复 mysql extra，独立 MySQL 两组 opt-in 2 passed（含 ETF 合成行情、随机 scope 和清理）。已完成的卡片任务在 tasks.md 中按真实覆盖标记；T006 和严格交付证据仍保留未完成。

B01 仍未正式交付：真实证券范围/停复牌、ETF 口径与授权、全市场规模性能仍只有限证据；适用技能严格 G1–G7 全绿与提交后正式验收尚未满足，工作区绝大部分文件尚未跟踪，不能伪称 diff 已审查。下一步继续核验 T006 的范围/错误边界并完成可执行验收，外部未验证项按真实证据标识，不修改旧库或下载全量历史。

### 2026-11-07 证券名单分区与最新检查

股票名单刷新改为分别查询 SSE、SZSE、BSE，再统一校验并事务保存；任一交易所失败、字段漂移、跨交易所代码或达到单次上限时保留原名单。离线测试覆盖三交易所合并和最后分区失败保护。有限真实单证券探测：上交所、深交所各返回 1 行；最初选择的北交所样本返回 0 行，不能从空结果推断权限；另以北交所公开上市证券 `920096.BJ` 探测返回 1 行、6 个请求字段。未请求真实全市场证券名单或历史行情。

更新后 `.venv/bin/pytest -q` 137 passed、2 skipped；B01 专属三组 53 passed；Ruff check 与 format 通过；独立 MySQL opt-in 2 passed。按执行事实在 tasks.md 完成任务项并记录完整外部未验事项，任务完成不等同严格技能 DoD 通过。G2/G3 和完整业务 E2E 未配置；真实全市场范围、ETF 单位/许可/历史和规模性能仍未验收；业务代码和既有测试尚未作为 Git 基线提交，不能进行完整提交差异审计。下一步审查未跟踪交付物与安全边界，明确严格技能的全门禁与正式提交验收条件，不伪称通过。

同轮交付流程核查：`git check-ignore .env` 确认本地凭据文件被忽略；`git ls-files --others --exclude-standard | wc -l` 显示 159 个未跟踪文件，`git diff --stat` 为空，当前唯一提交为宪章 `5c9f5b4`。因此普通 diff 不能审计绝大多数项目代码。已就实施指引允许如实记录未配置项、`numi-slice-dev` 又要求 G1–G7 全绿的冲突向用户提出收尾方式选择；用户答复前不得把严格技能条件标为通过或擅改受保护依赖/锁文件。

## 2026-11-07 更新三个 skill 后重评 B01

用户更新 `numi-slice-dev`、`numi-acceptance-gate`、`numi-project-requirements` 并要求分别对照交付物重评；已读取三份 SKILL.md 及其指南、标杆和模板，核对 B01 卡、Spec Kit tasks、验收记录、PRD、实现与 Git 状态。新版 `numi-slice-dev` 已明确未配置门禁不阻断切片，之前以 G2/G3 作为严格技能阻断的结论失效；新版 `numi-acceptance-gate` 明确标准单切片不必重复独立大验收，提交后模式 B 此时尚不适用；`numi-project-requirements` 的 PRD 用于业务目标和验收，不能把整个一期当 B01。

实际复验：`uv sync --frozen --extra api --extra data --extra mysql` 退出 0；B01 专属三组 53 passed，全量 pytest 137 passed、2 skipped；Ruff check 通过、format 46 files already formatted；契约与不变量子集 48/32 passed；config-check 退出 0（未加载 .env），data-demo 合成发布成功；独立 MySQL opt-in 2 passed。`.env` 被 Git 忽略。当前 `git ls-files src tests docs pyproject.toml uv.lock | wc -l` 为 0，无法通过通常 diff 审查受保护测试，未声称提交后模式 B 验收。

结论：有限范围准备闭环已有实际证据，但 B01 整体保留 PARTIAL：原料卡第 11 节与实际扩展文件清单未 1:1、真实点时证券状态和覆盖无法由现有日常入口证明（source 未接入 `expected_days`，历史证券快照被新快照替换），上市前/停牌/未知状态的完整验收及实际外部覆盖尚待核对。G2/G3 未配置本身不再构成阻断，也不需要为 B01 强行建设。真实全市场性能、ETF 单位/历史和许可维持未验证；证据不足时保持 partial 是卡片要求。下一步持续补足 B01 原料卡和交付清单缺口，不做全量历史下载，详见验收记录末尾。

## 2026-11-07 B01 六项证据收尾完成

使用更新后的 `numi-slice-dev` 承接用户持续授权，补全原料卡第 11 节的 27 个实际交付路径及 tasks 映射，校准 source 内部依赖注入签名；报告统一改名 `docs/reports/B01-acceptance-report.md`，全部历史记录保留。原有 G2/G3 阻断、全市场外部限制导致切片无限 PARTIAL 的评估已由最新报告区分：**本卡有限范围开发 DoD PASS，工作区待 Review/提交；真实全市场及外部准入未验收。**没有删减第 8 节验收或用 Mock 冒充真实覆盖。

新增同流程上市区间/全天停牌/未知状态及跨连接补采回归，另验证原始价与因子同步修订、qfq 数值相同仍更新三轨。既有业务代码已满足新样本，本轮无需改生产源码。新增测试最初比较整对象时因预期忽略版本差异失败，随后按价格与版本分别断言；原有测试和黄金基线未修改。

实际命令：`uv sync --frozen --extra api` 退出 0；完整 pytest **139 passed、2 skipped**；B01 三组 **55 passed**；底座契约子集 **76 passed**；Ruff check/format 退出 0（46 files formatted）；config-check 退出 0，未加载 .env；data-demo 合成三轨各 2 行 published；`npm run build --prefix web` 成功（26 modules）。再同步 api/data/mysql extras 后，显式独立 MySQL opt-in 两项 **2 passed**，使用唯一测试 scope 并清理。本轮未请求真实 TuShare。27/27 路径物理存在；本轮开始时的 53 文件哈希快照对比仅新增测试所在文件变化，生产源码、保护基线、CI、锁和 SQL 本轮未改，不等于证明此前无变化。

限制：Python 类型/自动分层/完整业务 E2E 为 NOT_CONFIGURED；真实点时证券范围、覆盖、ETF 单位/历史和数据许可仍 NOT VERIFIED，日常入口可保守 partial。Git HEAD 仍只含宪章，源码/测试未跟踪，未执行提交后独立模式 B，未擅自批量提交或 push。

下次直接继续：先读最新 B01 报告与本节，B01 不再重复开工；下一候选 B02（已确认原料卡且已有初步实现），按 numi-slice-dev 独立核验旧算法、CSV/参数和 B01 读取边界，之后 B03。代码 Review/建立项目提交基线可先进行，不触碰 .env 或自动提交 skills/工具目录。

## 2026-11-07 B02 开工核验与 Spec Kit 任务审核

用户在 B01 交付后回复“好，继续吧”，承接下一候选 B02。先对 103 个项目文件做凭据模式检查，排除 `.env`、本地工具及数据/构建目录，建立本地基线提交 `6646539`（chore: record project and completed B01 baseline）；未 push，Git 使用既有自动推断的本机提交身份，没有修改身份设置。该快照包含此前 B02/B03 初步实现，不代表它们已验收。初次扫描的空值环境变量误报由跨行正则引起，修为行内匹配后仅匹配已知合成值/占位。`git diff --cached --check` 在既有三份 Markdown 中报告 9 处双空格换行；为保留用户保护文档，未清理这些排版，不把该命令记为通过。

提交前本轮运行 `uv sync --frozen --extra api` 成功；完整 pytest **139 passed、2 skipped**；Ruff check 通过，format 46 files formatted。之后切换到 `feat/b02-pattern-radar`；跟踪的业务目录在文档准备前干净，本地 `.agents/`、`.codex/` 与 Spec Kit 工具文件仍未跟踪，不纳入项目快照。

按 numi-slice-dev 读取 B02 卡、技术方案及现有实现，核验 B01 `load_window/security_name/prepared_codes` 真实签名；使用系统 Python 的首次导入失败后改用安装环境 `.venv/bin/python` 核验通过，未把环境错误算项目测试。只读重新获取固定旧 commit 的雷达源码 22655 字节，SHA-256 `177aec1acb0bf5b209e5bc83d40faca0cdd6894ab5d1de3cd8e2c8908c018407`；只执行计算函数 AST，不导入旧数据库模块。实际新旧 `scan_one` 对照 **200/200 逐字段一致**；既有雷达/服务/算法摘要/消费者四组 **7 passed**。确证大小写过滤差异：旧 ST/st 原样匹配允许合成 St 名称，现 lower() 额外过滤，已列修复任务；终端三类分组/明细、CSV 边界和独立 fixture 也列待补。

实际执行 Spec Kit 分层模板解析、`check-prerequisites.sh --json --paths-only`、`setup-plan.sh --json`、`setup-tasks.sh --json`，生成 `specs/002-pattern-radar/` 下 spec、plan、research、data-model、contracts/pattern-radar、quickstart、checklists/requirements 和 tasks 共 8 份文档。无 extensions.yml，前后 hooks 不适用。`.specify/feature.json` 是被忽略的本地 B02 指针；脚本输出的 BRANCH 为特性目录派生名 `002-pattern-radar`，实际 Git 分支以 git 命令核验的 `feat/b02-pattern-radar` 为准。

B02 卡已同步真实上游和内部依赖、detections 显示字段及 **22 个交付路径**；tasks 共 **15 项，T001–T002 前置文档核验完成，其余 13 项待实施**。卡片与 tasks 文件表完全一致。没有修改生产源码、测试、SQL、锁文件或 CI；新 fixture、CLI 测试及新增场景均 NOT_RUN，未宣称 B02 完成。当前 `git diff --check` 通过；新 Spec Kit 目录仍未跟踪，普通 diff 不包含其内容，另作物理和清单核对。

下一步：按 `.codex/skills/numi-slice-dev/SKILL.md` 阶段五，展示任务清单与原料卡交付映射后强制软停，等用户审核；收到“继续”后从 T003 生成可溯源 fixture 开始，依次 US1 算法/读取、US2 CSV、US3 中文展示，再全量回归及六项证据。不要再次询问 B01 是否可用，不重写已对照一致的算法；不要跳过任务审核先编码。

## 2026-11-07 B02 实施与六项证据完成

用户在任务审核后回复“继续”，按 numi-slice-dev 及 speckit-implement 串行实施 T003–T015；前置 requirements 检查清单 8/8 完成，无扩展 hooks。保留旧 MACD/背离算法，补独立固定旧版预期 fixture（4×120 根合成 OHLCV）、读取及严格阈值测试；修复 ST/st 大小写过滤偏差；恢复中文终端股票/ETF 三类分组、排序、前 30 项限制与完整汇总，保留 CSV 14 列/BOM/分级规则。PatternDetection 增加 close/change_pct/macd 供显示。共享 scanner_windows 增加数值转换、非负量和 OHLC 包络验证，仍允许有效负前复权价格；共享 scanner_cli 安全处理 SQLite 路径及输出错误，B03 原逻辑不重写。

失败先行：ST 差异先 2 failed/64 passed；终端及输出错误先 5 failed/4 passed；SQLite 非法路径先复现 OperationalError，再最小修复。测试装配误用也已纠正，不改原有断言/黄金摘要/skip。中文薄入口实际由安装环境在临时目录运行，合成 transport 经 B01 准备、SQLite、真实 TA-Lib 到候选 CSV，退出 0；不使用真实提供方或数据库。

实际命令及结果：`uv sync --frozen --extra api` 退出 0（20 packages）；专属两个文件 **80 passed**；旧算法摘要/服务/消费者三组 **6 passed**；B01 三组 **55 passed**；底座五组 **40 passed**；完整 `.venv/bin/pytest -q` 及 `-rs` 均 **218 passed、2 skipped**，仅两项显式 MySQL opt-in 跳过。Ruff check 通过，format **47 files already formatted**；config-check 退出 0（未加载 .env，鉴权状态 missing）；data-demo 合成三轨各 2 行 published；前端 tsc/Vite 构建成功（26 modules）。以上未加载 .env，未访问真实 TuShare/MySQL；不把历史 MySQL 结果当本轮结果。

六项证据规范报告为 `docs/reports/B02-acceptance-report.md`，旧命名报告迁入并完整保留历史，不重复保留当前报告。原料卡/tasks 22 个路径动作逐项核对，21 个非空现存文件、1 个旧报告迁名删除；中文脚本核验无改动。已用 Git 对保护路径执行 diff --exit-code（退出 0），公共契约/存储/投影、SQL、依赖锁、CI 和既有不变量/摘要/消费者测试不变；AST 核对原 B02 测试函数一致。Spec Kit、路线图、卡片、README 与交接已同步完成状态。

判定 **B02 有限范围开发 DoD PASS，待 Review/提交**。Python 类型、自动分层与完整业务端到端为 NOT_CONFIGURED；真实全市场/点时名称/停复牌、覆盖、ETF 单位/历史、端点权限与数据许可仍未验证。未下载全量历史、修改旧库、建远程、push 或部署。分支 feat/b02-pattern-radar、HEAD 6646539；工具目录继续未跟踪，不自动加入交付。

下次直接继续：阅读本节、B02 报告及 `docs/raw-materials/README.md`，无需重开 B01/B02。用户 Review/提交后，以 `numi-slice-dev` 开发 **B03**：核验真实 B01 读取接口、固定旧 MACD 扫描代码及参数/排序/CSV/终端规则，独立生成或更新 Spec Kit 规格/计划/tasks，展示清单后按技能软停等待确认，再实施和获取六证据。没有需要现在额外裁决的业务问题；不以既有 B03 文件存在判其已验收。

收尾核对：原料卡与 tasks 路径表精确一致，22/22 动作符合预期；报告保留旧文全文，所有新增/修改项目文件均在白名单内，T001–T015 全部勾选。`git diff --check` 独立复跑退出 0；`git diff --stat` 为 10 个已跟踪文件、674 插入/56 删除（不含未跟踪新报告、specs、fixture、CLI 测试；之后本条文字会增加文档计数），未用普通 diff 隐藏新文件。未执行本轮提交或提交后独立验收。

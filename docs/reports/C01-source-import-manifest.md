# C01源码导入清单

固定commit bb0f96d493f6634a08a21750d96bcdd606231926；2026-11-17本地选择性复制，未公开分发。旧仓库/旧库只读，未复制旧.env或配置值。

先核对每文件Git blob与确认卡一致；SHA256列为源内容hash。db_config按卡§11结构参考，旧默认配置不落盘，只复制无配置值的原连接/查询函数，随后按已批准规则安全适配。其他13文件原样写入后再做必要差异。

| 路径 | 源blob SHA | 源SHA256 | 导入方式 |
| --- | --- | --- | --- |
| `src/data_ingestion/__init__.py` | e69de29bb2d1d6434b8b29ae775ad8c2e48c5391 | e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855 | 原样复制 |
| `src/data_ingestion/market_provider.py` | cb03c3f12431c13b16ae35b3fb5496eb606b71bb | aea8f0ae9b61221d0c419f5f1a02a4950be457437136c9646d0640d69444d9a6 | 原样复制 |
| `src/data_ingestion/8-原始行情与复权数据采集.py` | e8b06d69fcee4f6760d237729be41825dd1ed468 | 682b91709bab2aed3953cbcac4e864224b47f8a5c87fd95fd9c44f9d351fb553 | 原样复制 |
| `src/data_ingestion/akshare_market_provider.py` | 44410ff87db46e838d73e5441a8b3784c9b08f8e | b0831716759d563f25da355f428b5f6c37cb7f2a80ca53e7a3617316d0484d2e | 原样复制 |
| `src/data_ingestion/market_row_validation.py` | a4e900e707036079f5a6971de198b9b5a23db818 | 18260c32303e5eb1b1419eb6fcc18100dea95e85af393119b0fef829e950bb14 | 原样复制 |
| `src/data_ingestion/price_projection_store.py` | 769409c66c9cf0183da4ac079275120f5778ac39 | a8a209796dfddb22440426c0a9eca8d9942ec408e6bd53f91106b9fc3bb30463 | 原样复制 |
| `src/data_ingestion/db_config.py` | 961f5a0f0a843056f637578d0ac30a445adf5d24 | 4a1bb66c9e573562b8dc004bd69a597cc59df0f0c7e80275ebb242d503bd49af | 旧配置默认值未复制；安全适配中 |
| `src/data_ingestion/market_gap.py` | 0817151e11f36197af6d3155c11766e278de6fce | 7eb289ba78b88a220e4895733bdbf5c9b4bbd8ad681e48b2ea4a7728bf607a34 | 原样复制 |
| `src/data_ingestion/akshare_market_fallback.py` | af878396b50c975f78530d9096b0b586f93e3123 | 2c72e983e097d8baac92862e5f069d4caa4b03b6aa29eb9bedb21944a98410ea | 原样复制 |
| `src/data_ingestion/price_projection_integrity.py` | a54485530f577d25e46e49e2ce845beb49bbdcae | 684b5692dd4dc2d0edeeaae161080db0487a9cd8a30d8263fe9d6f04f9432352 | 原样复制 |
| `tests/data_ingestion/test_akshare_market_provider.py` | 6940f64e807e4e13914f5f90ef221bef47058a0c | e137a42a375d1620114acc3384be2d8bfb70c79f2c72f4a2ba77ff7160a027d0 | 原样复制 |
| `tests/data_ingestion/test_market_collection_cli.py` | 8b119af1f1b0972b1ffd08d06f2b530536fe80e5 | 71921110e78b46323d795777b254195be43c7d9dbb0ca1c12909b112881b68e0 | 原样复制 |
| `tests/data_ingestion/test_market_row_validation.py` | 757ef7f754fb06d8723948aa70a87703c768e5dc | 8bb70a2091ef8003524e8e8eea9c37ce94c962cd31c06e096c2d688e1ba20617 | 原样复制 |
| `tests/test_price_projection_store.py` | 13af086af55f022c991f833fa1d65559085cb6e9 | c654f3143872857d36382c2dece397f468aa560f811694d802a98f3d48d8ee5f | 原样复制 |

## A阶段最小差异

- 用户确认AKShare固定1.20.45，安装包要求Python>=3.11.5，项目限定3.11.5至3.11.x；原六个API签名保留。
- 环境/安全配置、CLI范围/摘要及存储差异按实施更新，不修改AKShare算法。
- A基线阶段当时B尚未开始；完成后的B差异见下节。

## A阶段差异与保真验证（当时的基线证据）

- 原AKShare provider、行校验、事务writer、fallback/gap/integrity及四份原测试，仅Ruff格式化；AST对比与固定源一致。
- market_provider仅删除未使用Sequence导入，MarketBatch/MarketProvider接口无变化。
- 旧中文入口保留全部原函数/类（含原main）AST不变，追加私有_c01_main作为直接执行入口：显式日期/证券/范围、网络/写库开关、空停牌接受集、安全摘要和pending退出2；原main只用于原回归，README不指导调用它。
- db_config保留resolve_env_path/get_connection/execute_query/execute_update/execute_many签名；旧配置默认值未落盘，改为惰性读取项目本地配置、连接前专用schema白名单；兼容已有mysql+pymysql URL写法，连接异常安全映射、查询/写入资源finally关闭，写失败rollback。无旧凭据/额外AI配置复制。
- 测试先行：数据库边界12项初跑失败→安全适配后12通过；兼容URL新增3项初跑失败→适配后22项通过；新CLI初跑15失败/3通过→安全包装后18通过，再补数量/日期边界后24通过。
- B源文件未创建，A真实MySQL落库未通过前不进入B；AKShare有限主接口股票/ETF只读测试2项已通过，不能代替A完整基线。

## B阶段必要差异及审查

- 新增受控HTTP transport：只允许stk_factor_pro/fund_daily/fund_adj，HTTPS、无重定向、30秒最多3次，JSON小数以Decimal解码，原响应/凭据/内部异常不输出。没有引入SDK、通用发布平台或新业务表。
- 新provider复用MarketBatch/MarketProvider；股票成品逐值映射，ETF仅必要因子适配，Decimal工作精度50位；价格HALF_UP6、量额精确容纳6/4位；字段、日期、OHLC、重复/截断及满页日期拆分有界。
- run_collection只为TuShare读取真实来源基准（股票None、ETF目标日），原A仍沿end_date；安全CLI接显式类别并输出逐证券provenance。stock NULL/非点时、ETF factor_hash/公式/目标基准分别记录，原函数签名保留。
- 原三轨writer增加TuShare事务内三个固定表SELECT FOR UPDATE及完整窗口/换锚/历史覆盖保护，来源标签改为已批准两项；A路径保持原事务行为。没有更改表/字段名，volume扩大及date|None为卡内已批准差异。
- 市场校验对TuShare价格/量额保持Decimal比较，A仍用原浮点分支；保留负qfq研究隔离。独立审查发现大数第六位转float漏检，新增provider/writer两项RED→GREEN反例修复，复核无剩余阻断。
- 原四份测试AST/断言不变；旧writer禁止动态SELECT的守点保留，新增锁查询为三条固定SQL。MySQL测试只修复注释分号解析与加强为服务器SIGNAL1644真故障，不删断言或放宽容差。
- 本地忽略配置的DATABASE_URL目标已切正式库，账号/密码/其他配置保留；配置示例仅空秘密字段和quant_app@localhost非敏感身份。未提交/推送。

## 当前文件hash（安全适配/格式化后）

| 文件 | 当前SHA256 | 行数 | 字节 |
| --- | --- | --- | --- |
| `src/data_ingestion/__init__.py` | e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855 | 0 | 0 |
| `src/data_ingestion/market_provider.py` | 8a95fa88a1034f444f34dd9e1f3a128cb1f8a685de3999d361d08bc2a860fea5 | 34 | 986 |
| `src/data_ingestion/8-原始行情与复权数据采集.py` | 237f2817a7516df2d99c82c4a825f00a85a00c435fd6b29b249c81500da4b367 | 440 | 16249 |
| `src/data_ingestion/akshare_market_provider.py` | 8ac781aa69cb74ea86567ba10aafa651a21d1c9afa9469aa9b089fe0653e8d3f | 394 | 16384 |
| `src/data_ingestion/market_row_validation.py` | b91ee4ccdcd3d02af95cb960ee6aaba66db928971831806626ed1de977cfa899 | 278 | 9028 |
| `src/data_ingestion/price_projection_store.py` | b9e2e7f881f92a550573af895666165d2329b123c7650982f3d5885592bb65fd | 427 | 16582 |
| `src/data_ingestion/db_config.py` | d683a3de8b41c0eac58531e39595aa333d011a1854cc3ec88a29bc586be3778f | 98 | 2642 |
| `src/data_ingestion/market_gap.py` | bd4ebd1c6e2f8d2578d67cb49f1f02e984c6ca17fd42d5f1f021fbb7eabb1f3e | 110 | 4004 |
| `src/data_ingestion/akshare_market_fallback.py` | 4deff558ad167554e9590f7b5aaa10604b76a1545c24edd95bec61f63c649f4b | 219 | 6795 |
| `src/data_ingestion/price_projection_integrity.py` | 200f2c56cca12d0b156605d59e1ea38da784098dd4ec7111c8c2a6d5147b3d1b | 108 | 3725 |
| `tests/data_ingestion/test_akshare_market_provider.py` | 9ec1b3b015fbb89915c57e5171640693e706c766fe873aa83bc0e243bde6655c | 314 | 9768 |
| `tests/data_ingestion/test_market_collection_cli.py` | d09147a55b635763dec8437a9ca46a835a72e50c4a92a7cf5012ddadb223f5b4 | 330 | 8462 |
| `tests/data_ingestion/test_market_row_validation.py` | 3d3d5158bb36640d3b8b44a86f291e7f9d25aefee695c1fab91df186ef21e60c | 143 | 3926 |
| `tests/test_price_projection_store.py` | 01d48e6888642e47aafe47338b123aa245b2b78c29892611a2bdf3769528ace2 | 397 | 10988 |
| `src/data_ingestion/tushare_transport.py` | 784ae661114bed2d661d2ca5dc80d24827da6535619ac380e4e927e0c76c9d28 | 75 | 2944 |
| `src/data_ingestion/tushare_market_provider.py` | 2608799ab1c7555e9797a7f5f90ab4d4fb91d6dcfcf419356fd17eaa64a56d65 | 248 | 10231 |
| `tests/data_ingestion/test_tushare_market_provider.py` | c6c3f4f233fd98a30d9c2dc96f6e0f172259d67a859e224cb51919d4d3fe66ab | 377 | 12633 |

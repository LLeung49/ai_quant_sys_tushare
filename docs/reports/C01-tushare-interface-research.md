# C01｜TuShare接口选型调查

日期：2026-11-17。结论来自归档、当前官方文档/SDK及本轮有限只读TuShare样本；未连接数据库。**接口方案已选定，所选股票/ETF两日必需字段结构样本取得；静态前复权实际源基准仍未知，不能伪称目标日锚点。尚未复制或开发业务代码。**

## 1. 先继承已讨论事实，再按最新要求选择

已只读回看 `.restart-backups/before-legacy-akshare-20261117/removed-active-files/`：

| 归档证据 | 当时的选择及原因 | 本轮处理 |
| --- | --- | --- |
| `docs/session-handoff.md` 11月8日R2及11月9日记录 | 股票优先stk_factor_pro直接三轨；ETF因fund_factor_pro只有raw而保留必要适配 | 直接三轨能力已讨论过，不能当新发现或说TuShare只能返回因子 |
| `docs/raw-materials/b01-prepare-scanner-market-data.md` §7.1、`specs/001-prepare-scanner-market-data/research.md` | 11月10日确认股票daily+adj_factor、ETF fund_daily+fund_adj；考虑盘后基础数据时效，stk_factor_pro仅有限对照 | 这是历史时效取舍，不证明成品接口不存在；按用户本轮“有现成接口必须直接取数”更新股票路线，不能无声继续旧选择 |
| 同卡§7.1.2及交接 | hfq应按供应商因子尺度；旧窗口首日归一化不等价；静态qfq不自动等于指定日动态qfq | 保留这些数值/基准警示，不照搬旧发布/版本平台 |

归档只读保留，当前选型以本报告、TechnicalSolution及新C01卡为准。不是把归档原料卡恢复成活动实施输入。

## 2. 文档选型结果

| 能力 | 锁定接口与取得方式 | 不采用的做法 / 核验点 |
| --- | --- | --- |
| 股票raw/qfq/hfq日线 | **HTTP `stk_factor_pro`**：直接读取普通OHLC、`*_qfq`、`*_hfq`；vol/amount一次映射到旧单位 | 不自行daily+adj_factor生成已有价格；不消费供应商MACD等额外指标替换旧算法；单页10000，日期循环完整性需核验 |
| ETF raw日线 | **HTTP `fund_daily`** | ETF不是股票；量手/额千元、单页5000单独核对 |
| ETF qfq/hfq | 未核实到官方HTTP成品ETF三轨；**采用已讨论的 `fund_daily + fund_adj` 最小适配**，仅限此能力 | fund_adj单页2000；若目标服务另有真实成品接口，必须先改选型为直接取得。不得凭stock接口名称推断ETF支持 |
| 申万一级/二级行业日线（C06） | **HTTP `sw_daily`** | 不继续以成分股自建等权OHLC；官方序列与旧自建序列独立，不拼接；量万股/额万元，不套股票换算 |
| 申万分类（C05） | **HTTP `index_classify(level=L1/L2, src=SW2021)`** | 版本参数显式指定；不抄旧重复抓取/维护 |
| 申万成员（C05） | **HTTP `index_member_all`**，按层级代码查询并核对in_date/out_date | 默认is_new=Y不能当历史全集；单页2000，历史覆盖另验 |

官方依据：[股票专业因子及三轨字段](https://tushare.pro/document/2?doc_id=328)、[ETF日线](https://tushare.pro/document/2?doc_id=127)、[ETF复权因子](https://tushare.pro/document/2?doc_id=199)、[申万日线](https://tushare.pro/document/2?doc_id=327)、[分类](https://tushare.pro/document/2?doc_id=181)、[成员](https://tushare.pro/document/2?doc_id=335)。文档积分/更新描述不能替代当前TuShare服务实际权限/时效证明。

### ETF为何没有直接照搬股票方案

[fund_factor_pro](https://tushare.pro/document/2?doc_id=359)当前文档仅列未复权价格，没有完整qfq/hfq OHLC；不是ETF现成三轨证据。[pro_bar说明](https://tushare.pro/document/2?doc_id=146)指出动态复权位于SDK，不能直接HTTP调用；[当前官方源码](https://github.com/waditu/tushare/blob/master/tushare/pro/data_pro.py)中asset=E分支复权，而FD分支调用fund_daily，没有同样复权过程。本轮实际读取blob为774a6c0a6c53787809e4792fbfd1bd440dfc50b1；链接为上游分支页面，不据此推断未来版本永不支持。

因此不能把 `pro_bar(asset=FD,adj=qfq)` 写成已经验证的ETF复权能力。上述不足只是当前公开契约/源码证据边界，不是声称所有服务都不可能扩展ETF三轨。目标服务公开首页本轮工具无法访问；没有以该失败推断接口不可用。

用户追问后再次核验同一官方blob，并在 `/private/tmp/c01_pro_bar_fd_check.py` 中提取实际pro_bar函数、注入Fake API离线运行：asset=FD分别传adj=None/qfq/hfq，三次均只调用fund_daily，模拟输入价格原样返回。当前项目未安装tushare，本验证不是某个已安装发行版或真实ETF行情测试；它直接验证所读官方函数的基金分支没有处理adj。官方通用行情文档也将adj标为仅针对股票。asset=E走daily/adj_factor，不会因代码字符串自动进入基金分支，不能将改传E当作已验证ETF复权方案。

## 3. 价格映射及静态基准

股票最小字段集：ts_code、trade_date、open/high/low/close及对应qfq/hfq四价格、vol、amount。`*_qfq`直接写旧qfq价格列，`*_hfq`直接写旧bfq价格列；**供应商字段后缀 `_bfq` 在其他技术指标中指不复权，不能与旧表名bfq（后复权）混同。**

只做代码/日期/单位、Decimal/存储精度及字段转换，不重新计算股票复权。股票三轨若缺必需列/日期，失败，不自动退回因子公式或另一接口。附带的换手率/指标不因接口返回就加入本卡存取范围。

`stk_factor_pro`是静态成品价格输入。当前页面没有足够说明证明其历史行共同使用哪个复权参考日，不能把请求end_date写成真实qfq锚点；[stk_factor](https://tushare.pro/document/2?doc_id=296)还明确警示静态快照与pro_bar动态end_date口径可能不同。后者不能直接当作前者具有相同基准的证明。

选型据此区分：stock的source_adjustment_reference_date未知保持NULL，price_acquisition=direct；ETF factor_adaptation的目标日锚点可确定。当前供应商静态历史快照**不证明历史当时可得，也不直接通过点时回测门禁**。若后续需求必须指定日动态复权，先另核现成SDK pro_bar的股票能力/目标服务支持；不得在实现中悄悄重锚股票成品价格。

## 4. 实际开发前的研究闭环

以下属于有限只读契约探测，须在业务复制/编码前完成；可以用独立临时探测，不先写生产adapter再补调查。

1. 对600519.SH有限两日请求stk_factor_pro，核对三轨必需列、范围、单位、无重复及服务权限；记录实际价格来源/静态基准说明或明确未知。
2. 对510300.SH同范围核对fund_daily/fund_adj，以及目标服务是否提供有文档和实际样本的成品ETF三轨。没有证据不臆造接口名；采用本报告的必要ETF适配须记录理由。
3. 锁定最终接口、字段映射、页满处理、存储精度、来源基准/可见性与限制；若与本报告不符先回写卡片及设计再实施。
4. 形成脱敏实测记录后才进入C01业务实施；权限/字段不符时相关门禁未满足，不用“文档有接口”报通过，也不自行回到股票手算。

### 本轮实际只读探测结果

使用已有项目本地安全配置运行临时脚本 `/private/tmp/c01_interface_probe.py`，只请求所列样本；未输出token/连接串或价格值，未写MySQL。先在受限网络环境发生ConnectError，不作接口失败结论；取得网络执行权限后按10秒超时首次股票ReadTimeout，ETF两项成功，再仅对股票按30秒预算复核一次成功。

| 接口 | 样本/范围 | HTTP与返回结构 | 结论 |
| --- | --- | --- | --- |
| stk_factor_pro | 600519.SH，20260917–20260918 | HTTP200，2行，代码/日期匹配；必需普通/qfq/hfq四价格及量额字段均存在、非NULL | 成品股票三轨字段小样本已取得，不再把它说成不可用 |
| fund_daily | 510300.SH，同范围 | HTTP200，2行，所选OHLC/vol/amount字段齐，代码/日期匹配 | ETF基础行情字段小样本取得 |
| fund_adj | 510300.SH，同范围 | HTTP200，2行，因子字段齐，代码/日期匹配 | ETF因子字段小样本取得 |

结论限于本次字段/范围/可调用性，不证明全市场、持续权限/时效、完整价格校验、分页、MySQL或静态源基准正确；这些不得因HTTP200自动通过。直接ETF成品三轨仍无已验证契约，保留本报告有依据的最小适配，不冒称不存在任何未来扩展。

官方/归档调查、当前选型与有限字段探测均已完成，可作为后续规格/计划输入。实际业务仍须numi-slice-dev任务审查后才开始；C05/C06接口真实权限/历史成员及单位在对应卡开发前核实，不提前塞进C01。

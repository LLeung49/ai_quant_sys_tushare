# C02-M03 设计核对记录

状态：基于物理源码的离线设计核对；非真实数据库或来源验收。

## Decision: 独立稀疏表

Rationale：三轨OHLC/量额非空，raw18列且只有raw含suspend_flag；qfq/bfq16列。trade_stock_status仅4列且无日期。价格消费者直接读qfq。新增状态行会改变物理兼容、日期集合和计算语义。
Alternatives：价格表改NULL状态行、复用行业维表、继续只写报告；分别有消费面过大、主键粒度错误、无法稳定管理的问题。

## Decision: 起点按每证券三轨一致MIN

Rationale：用户要求停牌历史与行情起点一致，稀疏记录不能强制MIN(停牌日期)=MIN(行情日期)。下界是允许范围，不造首日记录；上界target可晚于最后行情。
Alternatives：全市场统一起点、五年固定回扫、以价格MAX为上界；会额外追溯或漏掉今天停牌。无基线/起点不同直接未完成。

## Decision: 复用既有有限来源响应

物理读取`market_universe.py::_suspended_codes/_full_day_suspension/_full_day_suspensions_in_range`、`market_update.py`全部停牌分支、`market_daily_batch.py`证据携带、`market_gap.py`及有限采集入口。正向原规则为准确日期S且suspend_timing为空；页满5000拒绝，重复/歧义不确认。

新模块私有适配复用`_reference_rows`和现有请求参数，保留原验证并让明确负证据可用于已有行更正；不修改前序公共source接口，不因保存新加来源请求。按日S过滤响应不包含R，这种缺席不能撤销历史。

官方[每日停复牌文档](https://tushare.pro/document/2?doc_id=214)在前轮已核对，给出字段和行数限制；本轮不重新请求接口，也不宣称中转服务权限/覆盖已核验。ETF无有效正向来源时仍未知。

## Decision: 观察时间防本地乱序，读取侧检查价格

Rationale：源响应没有在本卡核实的修订序号，observed_at只能排序本地观察；不同请求不保证同快照。状态事务不能假称和所有独立价格writer共享锁。读侧在同一连接检查有效价格冲突，写侧有证据时更新已有conflict。
Alternatives：改所有writer全局锁、引入发布平台或供应商版本表；超出卡片且缺必要性。只相信状态字段则可能保留被后到价格推翻的停牌。

## Decision: 当前目录仅编制文档

用户2026-11-26明确批准本轮规格/计划/任务工作区例外，并要求C02全市场优化收口后统一审查合主干。本轮无分支切换、提交、合并。共享feature.json原指C08，所有脚本采用SPECIFY_FEATURE_DIRECTORY和SPECIFY_FEATURE_NO_PERSIST=1，不覆盖它。

## Evidence limitations

当前前序文件存在非空，pyproject Python版本和已有依赖已读取；无constitution或extensions.yml，未重建。M02 MySQL 11通过1失败为历史记录，不在此关闭。新物理表、字段、真实源覆盖及性能全部NOT_RUN。实施前须跑analyze并核对私有适配保留原来源验证的测试，发现卡外契约或文件需要则停下。

# C02-M02 每日入口与结果契约

**状态：** 待实施。完整字段字典和4证券示例以[原料卡§6](../../../docs/raw-materials/c02-m02-verify-market-increments.md)为准。本契约不得改变其表名、既有命令或公开对象签名。

## 调用范围

保留现有 `PYTHONPATH=src .venv/bin/python -m data_ingestion.market_update --provider tushare --target-date YYYY-MM-DD` 参数和预览默认值；`--execute`仍表示原正式执行意图。显式强刷、目标日期、自动名单和证券范围沿用现有保护。一次调用先做全名单增量，再运行限额历史维护；不新增cron、服务、命令或默认并发。

报告中的建议下一步不是授权。固定测试库、只读来源探测、正式有限写及全市场运行分别审阅范围。

## 价格轨与原子性

股票raw/qfq/hfq直接复用`stk_factor_pro`的相应成品字段；ETF raw来自`fund_daily`，qfq/hfq使用现有`fund_adj`适配。三轨均经基础校验；qfq另经衔接判断。普通新增继续三轨同一证券事务。

必要qfq修复时，在一个事务内重写允许范围的完整qfq历史，同时只插入raw/qfq/hfq的新日期行；raw/hfq既有行和审计列必须保持。失败全回滚。任一受保护状态漂移均阻止提交。旧目标缺行只报告，不自动倒写。

## 报告兼容与状态规则

旧证券状态`updated/unchanged/suspended/pending/failed`及reason/audit保持兼容；整体`complete/partial/failed/closed`保持原字面量。增加`report_schema_version=2`及原料卡定义的逐证券阶段、分轨覆盖、因子/重叠、历史维护、原因、建议下一步和请求统计字段。

- 日更commit后，后段例行对账失败仍保留已写事实；例行积压与必要未完成分开。
- 必要工作仍未完成时整体不能`complete`，即便进度100%或`failed=0`。
- 旧目标齐全标`verified_existing`并写明核验范围，不暗示全历史验证。
- C03/C04未经各自门禁标`not_evaluated`；raw到货不构成qfq扫描ready。
- 汇总按证券数和证券日轨键数分别守恒，unfinished按证券并集去重。

## 请求计数与脱敏

按共享200次/分钟预算保守设计，0.4秒时隙/重试计次沿用项目约束；HTTP与业务429需要共用退避冷却。预算为阶段软启动约束，不冒充严格总取消保证。记录脱敏接口、阶段、日期、响应分类、耗时、请求/attempt/retry、分页及回退。不得输出凭据、请求头、完整响应或敏感异常文本。多次来源响应不构成原子快照。

## 验收边界

离线测试证明逻辑，不证明真实源覆盖、账户级限流、MySQL事务或扫描器可运行。上述外部项分别记PASS/NOT_RUN。不得把11月23日旧报告或11月26日固定时刻数据库观察当作当前数据状态。

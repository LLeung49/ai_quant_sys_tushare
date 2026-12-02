# 每日停牌事实内部契约

状态：已实施，整体验收仍未完成，实际验证范围见验收报告。来源：[原料卡§6](../../../docs/raw-materials/c02-m03-persist-daily-suspensions.md)。公共新符号仅以下两个数据类和两个函数；原有CLI不变。

```python
@dataclass(frozen=True)
class ConfirmedSuspension:
    stock_code: str
    trade_date: date
    source: str
    observed_at: datetime

@dataclass(frozen=True)
class SuspensionWriteResult:
    confirmed_days: tuple[date, ...]
    unresolved_days: tuple[date, ...]
    conflict_days: tuple[date, ...]
    inserted_count: int
    updated_count: int
    unchanged_count: int
    reason: str | None

def persist_confirmed_suspensions(
    facts: tuple[ConfirmedSuspension, ...], *, target_date: date
) -> SuspensionWriteResult: ...

def read_confirmed_suspension_dates(
    codes: tuple[str, ...], start_date: date, end_date: date
) -> dict[str, frozenset[date]]: ...
```

## 保存前提与结果

facts是现有请求范围内、经过资产/日历/响应完整性校验的正向全天事实，不是用户直接提交的任意状态。调用方不新增字段或人工起点。观察层用已有已校验日历，保存层重新读三轨起点和日期价格；不额外请求trade_cal、行情或停牌。

source固定ts_suspend_d_v1，observed_at要求带UTC时区且不晚于可信当前观察时刻；写入DATETIME前转UTC去时区；拒绝朴素时间歧义。空输入不连接、不写。无基线、不同起点、范围外、价格冲突分别给出稳定原因；数据库失败映射suspension_store_failed，不泄漏异常配置值。

生产编排每次按证券调用保存，以保留结果归属；批量多证券时结果日期集合为日期并集、计数为总数，不能用其猜某证券是否成功。失败证券独立回滚，其他证券成功不回滚；出现多个原因时reason使用suspension_partial，详细原因由编排按证券记录。单证券也可能有部分合格和范围外日期，成功日期与未解决日期分开。

updated_count是已存在事实内容/最近观察时间确实变化的键数，unchanged_count是相同内容/时间重放键数；成功后confirmed_days为本次仍有效的无冲突日期，不把revoked日期列为confirmed。未提交事务的任何键不得计成功。

## 读取保证与错误

返回所有请求代码到有效日期集合的映射，无记录为frozenset()；重复代码去重；空代码输入零IO。日期范围倒置直接ValueError。最多100证券一组，SQL带日期边界。缺表/SQL失败为脱敏RuntimeError，不能返回全空假成功。

只读接口不修改数据库。有效集合只包含范围内confirmed、当前价格读取未见有效冲突的日期；不会把状态日期混入行情日期集合。调用方在需要区别未解决和冲突时使用同模块私有的明细读取结果，不能从空集合推断正常。私有结果不新增public实体或配置。

## 私有证据适配与更正

新模块中的私有适配沿现有`_reference_rows`/TuShareTransport及请求预算完成观察，market_update改为消费它。S且空时间段才生成ConfirmedSuspension；R/日内仅用于同日已有行更正。按日S过滤结果不能证明没返回的证券已复牌。空、失败、重复和饱和均无负面事实，不更新现有有效性。

不暴露外部任意更正函数。私有更正写入只接收本轮已验证的明确观察；不创建新键，旧观察拒绝、首次时间保留。相同时间矛盾返回suspension_evidence_conflict。UTC时间只用于本地乱序保护，不证明源端版本先后。

## 既有接口改造点

`find_missing_market_codes(target: date) -> tuple[date | None, list[str]]`签名不变，target准确匹配事实，旧raw末行suspend_flag不再排除目标缺口。

`get_latest_suspended_codes(stock_codes, target_date=None) -> set[str]`保留一参可调用，无日期返回空集合；main传end_date。它是已列入原料卡的兼容改造，不增加CLI参数。读取失败不得返回“没有缺口”的成功结果。

`MarketUpdateRequest/Result`公共字段不变。停牌数据库写失败映射pending和明确reason，报告中的新增审计仅为状态保存结果；保留原日更已提交事实，不放宽三轨/扫描门禁。

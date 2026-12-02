# C05 调用契约

```python
@dataclass(frozen=True)
class IndustrySyncCommand:
    as_of_date: date
    industry_codes: tuple[str, ...]
    source_stage: Literal["akshare_baseline", "tushare"]

def sync_sw_industry_members(command: IndustrySyncCommand) -> IndustrySyncResult: ...
def list_sw_members_as_of(industry_code: str, as_of_date: date) -> tuple[str, ...]: ...
```

三个命令字段是调用方业务意图；分类版本、父级范围、请求预算和审计分母由内部推导。结果分业务可用数据与覆盖、来源、脱敏错误。AKShare 基线只写临时库当前投影，时点查询不可用；TuShare 阶段只接收通过 `SW2021` 目录交叉校验的成员，不隐式回退。

旧兼容函数保留 `list_sectors_from_db(level=2)`、`get_sector_member_codes(sector_name,level=2)`、`get_industry_map(level=2)`、`list_all_stocks_with_sector(level=2)` 的名称、参数和 SQL 列语义；以真实独立 MySQL SQL 读取证明。

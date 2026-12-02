# C06-M02 接口契约

## 固定公共签名

```python
@dataclass(frozen=True)
class StockListingInterval:
    stock_code: str
    list_date: date
    delist_date: date | None
    observed_at: datetime

def fetch_stock_listing_intervals(
    required_stock_codes: tuple[str, ...],
) -> dict[str, StockListingInterval]: ...

def is_listed_on(interval: StockListingInterval, day: date) -> bool: ...

@dataclass(frozen=True)
class SectorMemberRecalculationCommand:
    target_date: date = date(2026, 11, 19)
    execute: bool = False

def recalculate_sector_member_statistics(
    command: SectorMemberRecalculationCommand,
) -> SectorMemberRecalculationResult: ...
```

定义文件逐字沿原料卡§5.3。adapter完整返回required_stock_codes或失败；空退市日只接受已验证未退市记录。纯日期函数不查当前L/D/P。结果按卡§6.1输出A/B字段：mode/status、changed_industry_days/updated_industry_days、member_statistics/readiness_by_level、member_exclusions/missing_member_bars/unresolved_listings、request_count/retry_count、protected_columns_before/after、input_fingerprint/listing_observed_at。

## CLI

`PYTHONPATH=src .venv/bin/python scripts/recalculate_c06_sector_members.py [--target-date 2026-11-19] [--refresh-listing-evidence | --execute]`

不传模式为preview；三模式互斥、其他目标日拒绝。refresh仅有限stock_basic；preview/execute零源请求，缺证据不联网。成功刷新后preview失效。输出稳定JSON摘要，失败非零退出；previewed不冒充written，commit成功才报updated。CLI不要求输入证券名单/hash。

## 文件/失败契约

证据为 `outputs/c06_listing_intervals_2026-11-19.json`，预览/执行分别为 `outputs/c06_member_recalculation_2026-11-19_preview.json`、`outputs/c06_member_recalculation_2026-11-19_execute.json`；按卡§6/§11内容冻结、原子替换成功产物，失败不能保留误导性成功状态。不建业务表或配置键。

原卡已定错误：`listing_reference_incomplete`、`delist_date_missing`、`top_stock_name_would_be_stale`。其他失败按既有项目异常/摘要规范，不引入未经批准的公共枚举。排除原因 `not_yet_listed`、`delisted_before_or_on_day`；未知证据是失败，不是排除。

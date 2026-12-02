# C06 调用契约

```python
@dataclass(frozen=True)
class SectorMarketCommand:
    start_date: date
    end_date: date
    industry_codes: tuple[str, ...]
    source_stage: Literal['akshare_baseline', 'tushare']

def prepare_sector_market_data(command: SectorMarketCommand) -> SectorMarketResult: ...
```

调用方指定范围和来源阶段；系统推导交易日、前日、行业层级、版本、请求切片及覆盖分母。结果包含 `bars`、`statistics`、`coverage_status`、`coverage_counts`、`source_provenance`；行情有效不意味着成员统计完整。缺前收、部分成员、无法证明历史覆盖不得返回完整统计。

旧消费者依赖的 `trade_sector_daily` 21 列及 `load_sector_panel`、`load_sector_kline` 查询须通过独立 MySQL 验证。源码函数名称、输入、输出和差异在固定旧 commit 对照；旧基线不成为正式降级路径。

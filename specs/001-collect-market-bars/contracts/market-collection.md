# C01采集契约

日期2026-11-17；来源为确认卡§6/7，现已实现并通过C01有限样本验收。

## CLI与安全配置

入口`src/data_ingestion/8-原始行情与复权数据采集.py`。

| 参数 | 规则 |
| --- | --- |
| --provider | akshare/tushare必填，不暗回退 |
| --stock-code | 可重复；A也传ETF，保留旧分类；B明确a_share |
| --etf-code | B明确exchange_etf，仅SH/SZ，.OF拒绝不改后缀 |
| --start-date / --end-date | ISO必填，start≤end≤今天，含首尾≤365自然日 |
| --workers | 默认1最大2，真实首次1 |
| --dry-run | 默认false，会真实取数但零写，不是离线 |

总代码1–10，股票SH/SZ/BJ；重复/类别冲突拒绝；禁止缺代码/日期、自动名单和missing-only。不把run_id、rebuild/指纹/基准作为用户必填。

DATABASE_URL明确且连接前校验：AKShare只写临时对照库ai_quant_sys_tushare_akshare_baseline，TuShare写长期正式库ai_quant_sys_tushare，自动测试及表清理只允许固定ai_quant_sys_tushare_test；禁止旧库/未知schema及任意后缀扩展。正式/测试库跨切片复用，不带编号/日期；已有正式库保留。token/基址沿既有忽略配置或注入，不增加未批准公开配置键，不复制旧.env、不输出值。.env.example空占位。C01_RUN_MYSQL、C01_RUN_AKSHARE、C01_RUN_TUSHARE默认关闭；真实访问显式打开。import/--help零IO，dry-run不写且不额外查停牌。

## Python契约

```python
from datetime import date
from typing import Literal, Mapping
from data_ingestion.market_provider import MarketBatch, MarketProvider

class TushareTransport:
    def request(
        self, api_name: Literal['stk_factor_pro', 'fund_daily', 'fund_adj'],
        parameters: Mapping[str, str], fields: tuple[str, ...],
    ) -> Mapping[str, object]: ...

class TushareMarketProvider(MarketProvider):
    def __init__(
        self, transport: TushareTransport,
        asset_types: Mapping[str, Literal['a_share', 'exchange_etf']],
    ) -> None: ...

    def fetch_batch(
        self, stock_code: str, start_date: date, end_date: date,
    ) -> MarketBatch: ...
```

保持旧`run_collection(provider,stock_codes,start_date,end_date,*,dry_run,workers=1,accepted_suspended_codes=None)`顺序，C01传空停牌接受集。`write_projection_batch(rows_by_mode,adjustment_asof)`调用形状不变，日期类型扩date|None。MarketBatch模式none/front/back，沿旧provenance/failures/quarantines/gaps，不造平行批次类型。

## 数据源边界

transport仅三API，30秒/3次、不重定向、返回解包fields/items；异常仅安全码不带原响应。满页10000/5000/2000日期二分，单日饱和/重复失败，provider校验字段/行长/代码日期/重复/数值。

股票stk_factor_pro普通OHLC→raw、*_qfq→qfq、*_hfq→bfq，逐值直取不自算/重锚。ETF fund_daily+fund_adj同日因子，qfq=raw*f(day)/f(target)，hfq=raw*f(day)，不首日归一。三轨日期/量额一致，目标日须存在；量手、额千元×1000成元。

股票price_acquisition=direct、source_adjustment_reference_date=None、adjustment_asof=NULL；ETF factor_adaptation/目标日，记录factor_hash/公式。snapshot_observed_at为抓取，不证明历史可得。rebuild_source分别ts_stk_factor_pro_v1/ts_fund_ratio_v1；未取pre_close/suspend_flag/turnover_rate为NULL。

## 结果与保护

CollectionResult保留succeeded/failed/pending/written_rows/failures；written_rows不是新增数。安全码如provider_failed、missing_target_date、batch_validation_failed、persistence_failed、requires_full_reprojection；原details不输出。0仅全部完成，失败1、参数错误/pending2。单证券三轨事务，成功者可保留，失败者三表旧内容不变。

股票新快照覆盖现存qfq全部日期窗口；ETF变基准覆盖全部受影响窗口，历史不得覆盖更新目标，否则零写；检查/写入同事务，无新表。字段/精度/键见[data-model.md](../data-model.md)，不得实现时静默改契约。

from datetime import date

DAYS = (date(2026, 11, 17), date(2026, 11, 18), date(2026, 11, 19))
STOCK = "600519.SH"
ETF = "510300.SH"


def _stock_row(day, *, qfq=10):
    row = {
        "ts_code": STOCK,
        "trade_date": day.strftime("%Y%m%d"),
        "open": 10,
        "high": 11,
        "low": 9,
        "close": 10,
        "vol": 100,
        "amount": 1000,
        "adj_factor": 1,
    }
    for suffix in ("_qfq", "_hfq"):
        row.update(
            {
                f"open{suffix}": qfq,
                f"high{suffix}": qfq + 1,
                f"low{suffix}": qfq - 1,
                f"close{suffix}": qfq,
            }
        )
    return row


def _fund_row(day):
    return {
        "ts_code": ETF,
        "trade_date": day.strftime("%Y%m%d"),
        "open": 10,
        "high": 11,
        "low": 9,
        "close": 10,
        "pre_close": 10,
        "vol": 100,
        "amount": 1000,
    }


class Source:
    def __init__(self, *, bad_stock_anchor=False, missing_etf_day=False):
        self.calls = []
        self.bad_stock_anchor = bad_stock_anchor
        self.missing_etf_day = missing_etf_day

    def request(self, api, params, fields):
        self.calls.append((api, dict(params)))
        day = date.fromisoformat(params["trade_date"])
        if api == "stk_factor_pro":
            row = _stock_row(
                day,
                qfq=11 if self.bad_stock_anchor and day == DAYS[-1] else 10,
            )
            rows = [row]
        elif api == "fund_daily":
            rows = [] if self.missing_etf_day and day == DAYS[-1] else [_fund_row(day)]
        else:
            rows = [
                {"ts_code": ETF, "trade_date": day.strftime("%Y%m%d"), "adj_factor": 1}
            ]
        return {
            "fields": list(fields),
            "items": [[row.get(field) for field in fields] for row in rows],
        }


def test_daily_batch_normalizes_stock_and_etf_without_per_code_requests():
    from data_ingestion.market_daily_batch import prefetch_daily_market

    source = Source()
    cache = prefetch_daily_market(source, (STOCK,), (ETF,), DAYS)
    stock = cache.batch_for(STOCK, "a_share", DAYS[0], DAYS[-1])
    etf = cache.batch_for(ETF, "exchange_etf", DAYS[0], DAYS[-1])
    assert stock.is_complete and etf.is_complete
    assert len(stock.rows_by_mode["front"]) == 3
    assert len(etf.rows_by_mode["front"]) == 3
    assert all("ts_code" not in params for _, params in source.calls)


def test_etf_batch_retains_factor_evidence_for_each_trading_day():
    from data_ingestion.market_daily_batch import prefetch_daily_market

    cache = prefetch_daily_market(Source(), (STOCK,), (ETF,), DAYS)
    batch = cache.batch_for(ETF, "exchange_etf", DAYS[0], DAYS[-1])
    assert batch.provenance["fund_factor_values"] == {
        day.isoformat(): "1" for day in DAYS
    }


def test_daily_batch_rejects_cross_day_anchor_or_missing_etf_row():
    from data_ingestion.market_daily_batch import prefetch_daily_market

    cache = prefetch_daily_market(
        Source(bad_stock_anchor=True, missing_etf_day=True), (STOCK,), (ETF,), DAYS
    )
    assert cache.batch_for(STOCK, "a_share", DAYS[0], DAYS[-1]) is None
    assert cache.batch_for(ETF, "exchange_etf", DAYS[0], DAYS[-1]) is None


def test_daily_batch_records_specific_rejection_and_clears_it_after_recovery():
    from data_ingestion.market_daily_batch import prefetch_daily_market

    cache = prefetch_daily_market(
        Source(bad_stock_anchor=True, missing_etf_day=True), (STOCK,), (ETF,), DAYS
    )
    assert cache.batch_for(STOCK, "a_share", DAYS[0], DAYS[-1]) is None
    assert (
        getattr(cache, "_rejections", {}).get((STOCK, DAYS[0], DAYS[-1]))
        == "cross_day_factor_basis_unverified"
    )
    assert cache.batch_for(ETF, "exchange_etf", DAYS[0], DAYS[-1]) is None
    assert (
        cache._rejections[(ETF, DAYS[0], DAYS[-1])] == "etf_price_or_factor_day_missing"
    )
    cache.stock_rows[DAYS[-1]][STOCK] = _stock_row(DAYS[-1])
    assert cache.batch_for(STOCK, "a_share", DAYS[0], DAYS[-1]).is_complete
    assert (STOCK, DAYS[0], DAYS[-1]) not in cache._rejections


def test_daily_stock_batch_allows_only_explicitly_confirmed_suspension_gap():
    from data_ingestion.market_daily_batch import prefetch_daily_market

    cache = prefetch_daily_market(Source(), (STOCK,), (), DAYS)
    cache.stock_rows[DAYS[1]].pop(STOCK)

    assert cache.batch_for(STOCK, "a_share", DAYS[0], DAYS[-1]) is None
    batch = cache.batch_for(
        STOCK,
        "a_share",
        DAYS[0],
        DAYS[-1],
        confirmed_suspensions={DAYS[1]},
    )
    assert batch.is_complete
    assert [row["trade_date"] for row in batch.rows_by_mode["none"]] == [
        DAYS[0].isoformat(),
        DAYS[-1].isoformat(),
    ]
    assert batch.provenance["confirmed_full_day_suspensions"] == [DAYS[1].isoformat()]


def test_daily_batch_rejects_unstable_etf_factor_pagination():
    from data_ingestion.market_daily_batch import prefetch_daily_market

    class Unstable(Source):
        first_page_reads = 0

        def request(self, api, params, fields):
            if api != "fund_adj":
                return super().request(api, params, fields)
            day = params["trade_date"]
            offset = int(params.get("offset", 0))
            if offset:
                rows = [[ETF, day, 1]]
            else:
                self.first_page_reads += 1
                rows = [[f"{number:06d}.OF", day, 1] for number in range(2000)]
                if self.first_page_reads > 1:
                    rows[0][2] = 2
            return {"fields": list(fields), "items": rows}

    cache = prefetch_daily_market(Unstable(), (), (ETF,), DAYS)
    assert cache.batch_for(ETF, "exchange_etf", DAYS[0], DAYS[-1]) is None


def test_failed_early_day_keeps_later_stock_batch_available():
    from data_ingestion.market_daily_batch import prefetch_daily_market

    class FailedEarly(Source):
        def request(self, api, params, fields):
            if api == "stk_factor_pro" and params["trade_date"] == "20261117":
                raise RuntimeError("provider_failed")
            return super().request(api, params, fields)

    cache = prefetch_daily_market(FailedEarly(), (STOCK,), (), DAYS)
    assert cache.batch_for(STOCK, "a_share", DAYS[0], DAYS[-1]) is None
    assert cache.batch_for(STOCK, "a_share", DAYS[1], DAYS[-1]).is_complete


def test_expired_prefetch_budget_makes_no_source_requests():
    from data_ingestion.market_daily_batch import prefetch_daily_market

    source = Source()
    cache = prefetch_daily_market(source, (STOCK,), (ETF,), DAYS, deadline=0)
    assert source.calls == []
    assert cache.stock_rows == cache.fund_rows == cache.fund_factors == {}


def test_etf_price_arrival_is_retained_when_factor_request_fails():
    from data_ingestion.market_daily_batch import prefetch_daily_market

    class FactorFailure(Source):
        def request(self, api, params, fields):
            if api == "fund_adj" and params["trade_date"] == "20261119":
                raise RuntimeError("provider_failed")
            return super().request(api, params, fields)

    cache = prefetch_daily_market(FactorFailure(), (), (ETF,), DAYS)

    assert ETF in cache.fund_rows[DAYS[-1]]
    assert DAYS[-1] not in cache.fund_factors
    assert cache.batch_for(ETF, "exchange_etf", DAYS[-1], DAYS[-1]) is None


def test_stock_daily_and_factor_pages_reject_duplicates_and_changed_first_page():
    import pytest
    from data_ingestion.market_daily_batch import _stock_day_pages

    class Pages:
        def __init__(self, changed=False, duplicate=False):
            self.calls = []
            self.changed = changed
            self.duplicate = duplicate

        def request(self, api, params, fields):
            offset = int(params["offset"])
            self.calls.append(offset)
            codes = ["000001.SZ", "000002.SZ"] if offset == 0 else ["000003.SZ"]
            if offset == 0 and self.changed and self.calls.count(0) > 1:
                codes = ["000004.SZ", "000002.SZ"]
            if offset and self.duplicate:
                codes = ["000001.SZ"]
            rows = [
                {"ts_code": code, "trade_date": "20261119", "adj_factor": "1"}
                for code in codes
            ]
            return {
                "fields": list(fields),
                "items": [[row.get(f) for f in fields] for row in rows],
            }

    for api in ("daily", "adj_factor"):
        valid = Pages()
        result = _stock_day_pages(
            valid,
            api,
            DAYS[-1],
            ("ts_code", "trade_date", "adj_factor")
            if api == "adj_factor"
            else ("ts_code", "trade_date"),
            page_size=2,
            max_pages=3,
        )
        assert len(result) == 3 and valid.calls == [0, 2, 0]
        with pytest.raises(ValueError):
            _stock_day_pages(
                Pages(changed=True),
                api,
                DAYS[-1],
                ("ts_code", "trade_date", "adj_factor")
                if api == "adj_factor"
                else ("ts_code", "trade_date"),
                page_size=2,
                max_pages=3,
            )
        with pytest.raises(ValueError):
            _stock_day_pages(
                Pages(duplicate=True),
                api,
                DAYS[-1],
                ("ts_code", "trade_date", "adj_factor")
                if api == "adj_factor"
                else ("ts_code", "trade_date"),
                page_size=2,
                max_pages=3,
            )


def test_stock_pages_reject_full_limit_invalid_factor_and_wrong_date():
    import pytest
    from data_ingestion.market_daily_batch import _stock_day_pages

    class SourcePages:
        def __init__(self, factor="1", wrong_date=False):
            self.factor = factor
            self.wrong_date = wrong_date

        def request(self, api, params, fields):
            day = "20261118" if self.wrong_date else "20261119"
            rows = [
                {"ts_code": "000001.SZ", "trade_date": day, "adj_factor": self.factor}
            ]
            return {
                "fields": list(fields),
                "items": [[r.get(f) for f in fields] for r in rows],
            }

    for api in ("daily", "adj_factor"):
        fields = (
            ("ts_code", "trade_date", "adj_factor")
            if api == "adj_factor"
            else ("ts_code", "trade_date")
        )
        with pytest.raises(ValueError):
            _stock_day_pages(
                SourcePages(), api, DAYS[-1], fields, page_size=1, max_pages=1
            )
        with pytest.raises(ValueError):
            _stock_day_pages(
                SourcePages(wrong_date=True),
                api,
                DAYS[-1],
                fields,
                page_size=2,
                max_pages=2,
            )
    for factor in ("0", "-1", "NaN", None):
        with pytest.raises(ValueError):
            _stock_day_pages(
                SourcePages(factor=factor),
                "adj_factor",
                DAYS[-1],
                ("ts_code", "trade_date", "adj_factor"),
                page_size=2,
                max_pages=2,
            )


def test_stock_factor_batch_requires_prices_and_factors_on_all_required_days():
    import pytest
    from decimal import Decimal
    from data_ingestion.market_daily_batch import _stock_factor_batch

    prices = {day: {STOCK: _stock_row(day)} for day in DAYS}
    factors = {
        day: {
            STOCK: {
                "ts_code": STOCK,
                "trade_date": day.strftime("%Y%m%d"),
                "adj_factor": "2",
            }
        }
        for day in DAYS
    }
    batch = _stock_factor_batch(STOCK, DAYS, prices, factors, confirmed_suspensions=())
    assert batch.is_complete
    assert batch.rows_by_mode["front"][0]["close_price"] == Decimal("10.000000")
    assert batch.rows_by_mode["none"][0]["amount"] == Decimal("1000000.0000")
    assert batch.rows_by_mode["none"][0]["rebuild_source"] == "ts_stock_daily_v1"
    prices[DAYS[1]].pop(STOCK)
    with pytest.raises(ValueError):
        _stock_factor_batch(STOCK, DAYS, prices, factors, confirmed_suspensions=())
    batch = _stock_factor_batch(
        STOCK, DAYS, prices, factors, confirmed_suspensions=(DAYS[1],)
    )
    assert len(batch.rows_by_mode["none"]) == 2
    factors[DAYS[0]][STOCK]["trade_date"] = "20261116"
    with pytest.raises(ValueError):
        _stock_factor_batch(
            STOCK, DAYS, prices, factors, confirmed_suspensions=(DAYS[1],)
        )
    factors[DAYS[0]][STOCK]["trade_date"] = DAYS[0].strftime("%Y%m%d")
    factors[DAYS[-1]].pop(STOCK)
    with pytest.raises(ValueError):
        _stock_factor_batch(
            STOCK, DAYS, prices, factors, confirmed_suspensions=(DAYS[1],)
        )


def test_stock_ratio_prefetch_reads_both_interfaces_and_rejects_partial_day():
    import pytest
    from data_ingestion.market_daily_batch import _prefetch_stock_ratio

    class Source:
        def __init__(self, failing=False):
            self.calls = []
            self.failing = failing

        def request(self, api, params, fields):
            self.calls.append((api, params["trade_date"]))
            if (
                self.failing
                and api == "adj_factor"
                and params["trade_date"] == "20261118"
            ):
                raise RuntimeError("provider_failed")
            day = date.fromisoformat(params["trade_date"])
            row = _stock_row(day)
            return {"fields": list(fields), "items": [[row.get(f) for f in fields]]}

    source = Source()
    prices, factors = _prefetch_stock_ratio(source, DAYS, page_size=2, max_pages=3)
    assert len(source.calls) == 12
    assert prices[DAYS[0]][STOCK]["close"] == 10
    assert factors[DAYS[-1]][STOCK]["adj_factor"] == 1
    with pytest.raises(RuntimeError):
        _prefetch_stock_ratio(Source(failing=True), DAYS, page_size=2, max_pages=3)


def test_ratio_cache_dispatches_stock_and_preserves_etf_path():
    from data_ingestion.market_daily_batch import DailyMarketCache, _StockRatioCache

    prices = {day: {STOCK: _stock_row(day)} for day in DAYS}
    factors = {
        day: {
            STOCK: {
                "ts_code": STOCK,
                "trade_date": day.strftime("%Y%m%d"),
                "adj_factor": "1",
            }
        }
        for day in DAYS
    }
    etf = DailyMarketCache(
        DAYS,
        {},
        {day: {ETF: _fund_row(day)} for day in DAYS},
        {
            day: {
                ETF: {
                    "ts_code": ETF,
                    "trade_date": day.strftime("%Y%m%d"),
                    "adj_factor": "1",
                }
            }
            for day in DAYS
        },
        "observed",
    )
    cache = _StockRatioCache(DAYS, prices, factors, etf, "observed")
    stock = cache.batch_for(STOCK, "a_share", DAYS[0], DAYS[-1])
    assert (
        stock.is_complete and stock.provenance["source_interface"] == "daily+adj_factor"
    )
    assert cache.batch_for(ETF, "exchange_etf", DAYS[0], DAYS[-1]).is_complete
    factors[DAYS[-1]].pop(STOCK)
    assert cache.batch_for(STOCK, "a_share", DAYS[0], DAYS[-1]) is None
    assert (
        cache._rejections[(STOCK, DAYS[0], DAYS[-1])] == "stock_price_or_factor_invalid"
    )


def test_ratio_prefetch_market_fails_closed_without_stock_fallback(monkeypatch):
    from data_ingestion import market_daily_batch as module

    etf = module.DailyMarketCache(DAYS, {}, {}, {}, "observed")
    calls = []

    def old(transport, stock, funds, days, deadline=None):
        calls.append(stock)
        return etf

    monkeypatch.setattr(module, "prefetch_daily_market", old)
    monkeypatch.setattr(
        module,
        "_prefetch_stock_ratio",
        lambda *a, **k: (_ for _ in ()).throw(ValueError("provider_failed")),
    )
    cache = module._prefetch_ratio_market(object(), (STOCK,), (), DAYS)
    assert calls == [()]
    assert cache.stock_rows == {}
    assert cache.batch_for(STOCK, "a_share", DAYS[0], DAYS[-1]) is None


def test_daily_prefetch_ratio_mode_dispatches_to_stock_ratio_cache(monkeypatch):
    from data_ingestion import market_daily_batch as module

    sentinel = object()
    calls = []
    monkeypatch.setattr(
        module,
        "_prefetch_ratio_market",
        lambda *args, **kwargs: calls.append((args, kwargs)) or sentinel,
    )
    assert (
        module.prefetch_daily_market(object(), (STOCK,), (ETF,), DAYS, stock_ratio=True)
        is sentinel
    )
    assert len(calls) == 1


def test_single_stock_ratio_window_uses_two_bounded_requests():
    from data_ingestion.market_daily_batch import _fetch_single_stock_ratio

    class Transport:
        def __init__(self):
            self.calls = []

        def request(self, api, params, fields):
            self.calls.append((api, params))
            result = []
            for day in DAYS:
                r = _stock_row(day)
                result.append([r.get(f) for f in fields])
            return {"fields": list(fields), "items": result}

    source = Transport()
    batch = _fetch_single_stock_ratio(source, STOCK, DAYS, confirmed_suspensions=())
    assert batch.is_complete
    assert batch.provenance["source_interface"] == "daily+adj_factor"
    assert [x[0] for x in source.calls] == ["daily", "adj_factor"]
    assert all(x[1]["ts_code"] == STOCK for x in source.calls)


def test_stock_single_page_rechecks_first_page_for_both_sources():
    import pytest
    from data_ingestion.market_daily_batch import _stock_day_pages

    class Source:
        def __init__(self):
            self.n = 0

        def request(self, api, params, fields):
            self.n += 1
            code = "000001.SZ" if self.n == 1 else "000002.SZ"
            row = {"ts_code": code, "trade_date": "20261119", "adj_factor": "1"}
            return {"fields": list(fields), "items": [[row.get(f) for f in fields]]}

    for api in ("daily", "adj_factor"):
        fields = (
            ("ts_code", "trade_date", "adj_factor")
            if api == "adj_factor"
            else ("ts_code", "trade_date")
        )
        with pytest.raises(ValueError, match="first_page_changed"):
            _stock_day_pages(Source(), api, DAYS[-1], fields, page_size=2, max_pages=2)


def test_stock_pages_stop_starting_requests_after_deadline(monkeypatch):
    import pytest
    from types import SimpleNamespace
    from data_ingestion import market_daily_batch as module

    clock = {"now": 0}
    monkeypatch.setattr(module, "time", SimpleNamespace(monotonic=lambda: clock["now"]))

    class Source:
        def __init__(self):
            self.calls = 0

        def request(self, api, params, fields):
            self.calls += 1
            clock["now"] = 2
            return {"fields": list(fields), "items": [["000001.SZ", "20261119"]]}

    source = Source()
    with pytest.raises(ValueError, match="deadline"):
        module._stock_day_pages(
            source,
            "daily",
            DAYS[-1],
            ("ts_code", "trade_date"),
            page_size=2,
            max_pages=2,
            deadline=1,
        )
    assert source.calls == 1

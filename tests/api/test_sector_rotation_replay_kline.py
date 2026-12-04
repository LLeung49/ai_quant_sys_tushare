from fastapi.testclient import TestClient

from morning_conference.sector_rotation2.api import repository, router


def test_stock_kline_is_local_and_reports_stale(monkeypatch):
    class Repo:
        def market_bars(self, entity, code, end, level, source):
            assert (entity, code, end) == ("stock", "000001.SZ", "2026-12-02")
            return [
                {
                    "trade_date": "2026-12-01",
                    "open": 10,
                    "high": 12,
                    "low": 9,
                    "close": 11,
                    "volume": 100,
                    "amount": 1000,
                    "rebuild_source": "ts_stock_ratio_v1",
                    "adjustment_asof": "2026-12-01",
                    "rebuild_validation_status": "valid",
                }
            ]

    monkeypatch.setattr(repository, "factory", Repo)
    client = TestClient(router.app)
    response = client.get(
        router.PREFIX + "/stock-kline",
        params={"code": "000001.SZ", "end_date": "2026-12-02"},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["actual_end_date"] == "2026-12-01"
    assert body["meta"]["stale"] is True
    assert body["meta"]["source"] == "ts_stock_ratio_v1"
    assert body["meta"]["price_basis"] == "qfq"
    assert body["meta"]["volume_unit"] == "手"


def test_missing_kline_and_invalid_date(monkeypatch):
    class Repo:
        def market_bars(self, *args):
            return []

    monkeypatch.setattr(repository, "factory", Repo)
    client = TestClient(router.app)
    assert (
        client.get(
            router.PREFIX + "/etf-kline",
            params={"code": "510300.SH", "end_date": "2026-12-01"},
        ).status_code
        == 404
    )
    assert (
        client.get(
            router.PREFIX + "/etf-kline",
            params={"code": "510300.SH", "end_date": "bad"},
        ).status_code
        == 422
    )


def test_etf_endpoint_rejects_stock_source(monkeypatch):
    class Repo:
        def market_bars(self, *args):
            return [
                {
                    "trade_date": "2026-12-01",
                    "open": 10,
                    "high": 12,
                    "low": 9,
                    "close": 11,
                    "volume": 100,
                    "amount": 1000,
                    "rebuild_source": "ts_stock_ratio_v1",
                    "adjustment_asof": "2026-12-01",
                    "rebuild_validation_status": "valid",
                }
            ]

    monkeypatch.setattr(repository, "factory", Repo)
    response = TestClient(router.app).get(
        router.PREFIX + "/etf-kline",
        params={"code": "000001.SZ", "end_date": "2026-12-01"},
    )
    assert response.status_code == 404


def test_sector_wave_leaders_are_derived_from_local_history(monkeypatch):
    class Repo:
        def market_bars(self, *args):
            return [
                {
                    "trade_date": day,
                    "open": close,
                    "high": close + 1,
                    "low": close - 1,
                    "close": close,
                    "volume": 100,
                    "amount": 1000,
                    "data_source": "tushare_sw_daily_v1",
                }
                for day, close in [
                    ("2026-11-25", 100),
                    ("2026-11-26", 100),
                    ("2026-11-27", 110),
                    ("2026-11-30", 104),
                ]
            ]

        def wave_inputs(self, code, level, start, end):
            assert (code, level, start, end) == (
                "801016.SI",
                2,
                "2026-11-25",
                "2026-11-27",
            )
            members = [
                {"stock_code": "000001.SZ", "in_date": "2020-01-01", "out_date": None}
            ]
            prices = [
                {
                    "stock_code": "000001.SZ",
                    "trade_date": day,
                    "close": price,
                    "adjustment_asof": "2026-12-01",
                    "rebuild_source": "ts_stock_ratio_v1",
                    "rebuild_validation_status": "valid",
                }
                for day, price in [(start, 10), (end, 11)]
            ]
            return members, prices

    monkeypatch.setattr(repository, "factory", Repo)
    response = TestClient(router.app).get(
        router.PREFIX + "/sector-kline",
        params={"code": "801016.SI", "end_date": "2026-11-30"},
    )
    assert response.status_code == 200
    assert response.json()["waves"][0]["leaders"][0]["stock_code"] == "000001.SZ"
    assert response.json()["meta"]["availability"] == "partial"


def test_mixed_adjustment_anchors_are_not_silently_combined(monkeypatch):
    class Repo:
        def market_bars(self, *args):
            return [
                {
                    "trade_date": day,
                    "open": 10,
                    "high": 12,
                    "low": 9,
                    "close": 11,
                    "volume": 100,
                    "amount": 1000,
                    "rebuild_source": "ts_stock_ratio_v1",
                    "adjustment_asof": anchor,
                    "rebuild_validation_status": "valid",
                }
                for day, anchor in [
                    ("2026-12-01", "2026-12-01"),
                    ("2026-11-30", "2026-11-30"),
                ]
            ]

    monkeypatch.setattr(repository, "factory", Repo)
    response = TestClient(router.app).get(
        router.PREFIX + "/stock-kline",
        params={"code": "000001.SZ", "end_date": "2026-12-01"},
    )
    assert response.status_code == 200
    assert len(response.json()["bars"]) == 1
    assert response.json()["meta"]["skipped"] == 1


def test_repository_queries_are_bounded_and_parameterized(monkeypatch):
    observed = []

    def fake_query(query, params):
        observed.append((query, params))
        return []

    monkeypatch.setattr(repository, "execute_query", fake_query)
    monkeypatch.setattr(repository, "_require_source_database", lambda source: None)
    repo = repository.SectorRotationRepository()
    repo.market_bars("sector", "801016.SI", "2026-12-01", 2, "tushare")
    repo.market_bars("stock", "000001.SZ", "2026-12-01", 2, "tushare")
    assert all("ORDER BY trade_date DESC LIMIT 350" in query for query, _ in observed)
    assert observed[0][1] == ("801016.SI", 2, "tushare_sw_daily_v1", "2026-12-01")
    assert observed[1][1] == ("000001.SZ", "2026-12-01")


def test_all_market_endpoints_never_call_live_sources(monkeypatch):
    from data_ingestion import stock_listing_source, tushare_transport

    def forbidden(*args, **kwargs):
        raise AssertionError("live source requested")

    monkeypatch.setattr(
        stock_listing_source, "fetch_stock_listing_intervals", forbidden
    )
    monkeypatch.setattr(tushare_transport.TushareTransport, "request", forbidden)

    class Repo:
        def market_bars(self, *args):
            return []

    monkeypatch.setattr(repository, "factory", Repo)
    client = TestClient(router.app)
    for entity, code in (
        ("sector", "801016.SI"),
        ("stock", "000001.SZ"),
        ("etf", "510300.SH"),
    ):
        response = client.get(
            router.PREFIX + "/" + entity + "-kline",
            params={"code": code, "end_date": "2026-12-01"},
        )
        assert response.status_code == 404


def test_medium_history_allows_five_but_rejects_six(monkeypatch):
    monkeypatch.setattr(repository, "execute_query", lambda sql, params: [])
    repo = repository.SectorRotationRepository()
    assert (
        repo.history(
            ["A", "B", "C", "D", "E"], "2026-11-19", "2026-12-01", 2, "v1", "tushare"
        )
        == []
    )
    client = TestClient(router.app)
    monkeypatch.setattr(repository, "factory", lambda: repo)
    params = [("start_date", "2026-11-19"), ("end_date", "2026-12-01")] + [
        ("sector_name", str(i)) for i in range(6)
    ]
    assert (
        client.get(router.PREFIX + "/sector-history", params=params).status_code == 422
    )

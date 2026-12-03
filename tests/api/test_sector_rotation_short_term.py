from fastapi.testclient import TestClient

from morning_conference.sector_rotation2.api.router import app, repository


class FakeShortRepository:
    def available_dates(self, level, version, source):
        return ["2026-12-01"]

    def snapshot(self, target, level, version, source):
        if target != "2026-12-01":
            return []
        return [
            {
                "sector_name": "种植业",
                "score_eligible": 1,
                "short_term_labels": "volume_spike",
                "short_term_intensity": "mild",
                "limit_up_ratio": None,
                "limit_down_ratio": None,
                "coverage_status": "partial",
            }
        ]

    def history(self, names, start, end, level, version, source):
        return [{"sector_name": names[0], "as_of_date": end}]


def test_short_term_queries_and_null_kpi(monkeypatch):
    monkeypatch.setattr(repository, "short_term_factory", lambda: FakeShortRepository())
    client = TestClient(app)
    base = "/api/v1/sector-rotation/short-term"
    assert client.get(base + "/available-dates").json()["dates"] == ["2026-12-01"]
    response = client.get(base + "/snapshot", params={"as_of_date": "2026-12-01"})
    assert response.status_code == 200
    assert response.json()["meta"]["limit_cluster_count"] is None
    assert (
        client.get(base + "/leaders", params={"as_of_date": "2026-12-01"}).status_code
        == 200
    )
    assert (
        client.get(
            base + "/history",
            params={
                "sector_names": "种植业",
                "start_date": "2026-11-01",
                "end_date": "2026-12-01",
            },
        ).status_code
        == 200
    )
    response = client.get(base + "/snapshot", params={"as_of_date": "2026-11-30"})
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "SHORT_TERM_SNAPSHOT_NOT_FOUND"


def test_leaders_uses_contract_field_and_filters(monkeypatch):
    monkeypatch.setattr(repository, "short_term_factory", lambda: FakeShortRepository())
    response = TestClient(app).get(
        "/api/v1/sector-rotation/short-term/leaders",
        params={"as_of_date": "2026-12-01", "labels": "volume_spike"},
    )
    assert response.status_code == 200
    assert response.json()["leaders"][0]["sector_name"] == "种植业"


def test_validation_errors_use_envelope():
    client = TestClient(app)
    response = client.get("/api/v1/sector-rotation/short-term/snapshot")
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "INVALID_PARAMETER"


def test_kpi_unknown_when_evidence_is_missing_and_zero_when_known(monkeypatch):
    class KnownRepository(FakeShortRepository):
        def snapshot(self, target, level, version, source):
            return [
                {
                    "sector_name": "A",
                    "score_eligible": True,
                    "short_term_labels": "",
                    "short_term_intensity": "none",
                    "coverage_status": "complete",
                    "rs_1": 0,
                    "breadth_up": 0.5,
                    "rvol_1_20": 1,
                    "share_impulse_1d": 1,
                    "limit_up_ratio": 0,
                    "limit_down_ratio": 0,
                }
            ]

    monkeypatch.setattr(repository, "short_term_factory", lambda: KnownRepository())
    data = (
        TestClient(app)
        .get(
            "/api/v1/sector-rotation/short-term/snapshot",
            params={"as_of_date": "2026-12-01"},
        )
        .json()
    )
    assert data["meta"]["limit_cluster_count"] == 0
    assert data["meta"]["limit_cluster_sectors"] == []

    class UnknownRepository(KnownRepository):
        def snapshot(self, *args):
            rows = super().snapshot(*args)
            rows[0]["rvol_1_20"] = None
            rows[0]["share_impulse_1d"] = None
            return rows

    monkeypatch.setattr(repository, "short_term_factory", lambda: UnknownRepository())
    data = (
        TestClient(app)
        .get(
            "/api/v1/sector-rotation/short-term/snapshot",
            params={"as_of_date": "2026-12-01"},
        )
        .json()
    )
    assert data["meta"]["volume_spike_count"] is None
    assert data["meta"]["volume_spike_sectors"] is None


def test_repository_checks_database_source_before_reads(monkeypatch):
    calls = []
    monkeypatch.setattr(
        repository, "_require_source_database", lambda source: calls.append(source)
    )
    monkeypatch.setattr(repository, "execute_query", lambda sql, params=None: [])
    repo = repository.ShortTermRepository()
    repo.available_dates(2, "v2_short_term_pit_v1", "tushare")
    repo.snapshot("2026-12-01", 2, "v2_short_term_pit_v1", "tushare")
    repo.history(
        ["种植业"], "2026-11-01", "2026-12-01", 2, "v2_short_term_pit_v1", "tushare"
    )
    assert calls == ["tushare"] * 3


def test_history_rejects_more_than_five_names(monkeypatch):
    monkeypatch.setattr(repository, "short_term_factory", lambda: FakeShortRepository())
    params = [("start_date", "2026-11-01"), ("end_date", "2026-12-01")] + [
        ("sector_names", f"行业{i}") for i in range(6)
    ]
    response = TestClient(app).get(
        "/api/v1/sector-rotation/short-term/history", params=params
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "INVALID_SECTOR_COUNT"

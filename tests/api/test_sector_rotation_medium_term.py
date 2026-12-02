from fastapi.testclient import TestClient

from morning_conference.sector_rotation2.api.router import app, repository


class FakeRepository:
    def available_dates(self, level, version, source):
        return ["2026-11-19"]

    def calendar(self, level, version, source, start, end):
        return (["2026-11-18", "2026-11-19"], ["2026-11-19"])

    def snapshot(self, target, level, version, source):
        return [
            {
                "sector_name": "种植业",
                "score_eligible": False,
                "coverage_status": "partial",
                "data_source": "tushare_sw_daily_v1",
                "composite_rank": None,
                "lifecycle_state": None,
            }
        ]

    def history(self, names, start, end, level, version, source):
        return []

    def replay(self, start, end, level, version, source):
        return []


def test_five_read_only_endpoints(monkeypatch):
    monkeypatch.setattr(repository, "factory", lambda: FakeRepository())
    client = TestClient(app)
    base = {"level": 2, "model_version": "v1", "source_stage": "tushare"}
    assert client.get("/api/v1/sector-rotation/available-dates", params=base).json()[
        "dates"
    ] == ["2026-11-19"]
    assert (
        client.get(
            "/api/v1/sector-rotation/calendar-availability",
            params={**base, "start_date": "2026-11-01", "end_date": "2026-11-30"},
        ).status_code
        == 200
    )
    snapshot = client.get(
        "/api/v1/sector-rotation/snapshot", params={**base, "as_of_date": "2026-11-19"}
    ).json()
    assert (
        snapshot["availability"] == "partial"
        and snapshot["sectors"][0]["composite_rank"] is None
    )
    assert (
        client.get(
            "/api/v1/sector-rotation/sector-history",
            params=[
                *base.items(),
                ("start_date", "2026-11-01"),
                ("end_date", "2026-11-19"),
                ("sector_name", "种植业"),
            ],
        ).status_code
        == 200
    )
    assert (
        client.get(
            "/api/v1/sector-rotation/replay",
            params={**base, "start_date": "2026-11-01", "end_date": "2026-11-19"},
        ).status_code
        == 200
    )


def test_invalid_ranges_use_stable_error_envelope(monkeypatch):
    monkeypatch.setattr(repository, "factory", lambda: FakeRepository())
    response = TestClient(app).get(
        "/api/v1/sector-rotation/replay",
        params={
            "level": 2,
            "model_version": "v1",
            "source_stage": "tushare",
            "start_date": "2026-11-20",
            "end_date": "2026-11-19",
        },
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "INVALID_DATE_RANGE"

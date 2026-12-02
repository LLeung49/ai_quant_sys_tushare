"""Offline by default; live tests are explicitly selected, never counted as passed."""

import os
import socket

import pymysql
import pytest


def pytest_collection_modifyitems(config, items):
    selected, not_run = [], []
    for item in items:
        required = {
            "mysql": "C01_RUN_MYSQL",
            "akshare": "C01_RUN_AKSHARE",
            "tushare": "C01_RUN_TUSHARE",
        }
        if any(
            item.get_closest_marker(marker) and os.environ.get(flag) != "1"
            for marker, flag in required.items()
        ):
            not_run.append(item)
        else:
            selected.append(item)
    items[:] = selected
    if not_run:
        config.hook.pytest_deselected(items=not_run)


@pytest.fixture(autouse=True)
def offline_boundary(monkeypatch, request, tmp_path):
    if any(request.node.get_closest_marker(m) for m in ("mysql", "akshare", "tushare")):
        return

    from data_ingestion import market_universe, tushare_transport

    monkeypatch.setattr(
        market_universe, "_SNAPSHOT_DIRECTORY", tmp_path / "market_universe"
    )
    monkeypatch.setattr(tushare_transport, "_RATE_LOCK_PATH", tmp_path / "rate.lock")

    def denied(*args, **kwargs):
        raise AssertionError("offline_external_io_forbidden")

    monkeypatch.setattr(socket.socket, "connect", denied)
    monkeypatch.setattr(socket.socket, "connect_ex", denied)
    monkeypatch.setattr(socket, "getaddrinfo", denied)
    monkeypatch.setattr(pymysql, "connect", denied)
    monkeypatch.setenv("DATABASE_URL", "mysql://fixture:fixture@localhost/forbidden")
    for key in (
        "TUSHARE_TOKEN",
        "TUSHARE_API_URL",
        "C01_RUN_MYSQL",
        "C01_RUN_AKSHARE",
        "C01_RUN_TUSHARE",
    ):
        monkeypatch.delenv(key, raising=False)

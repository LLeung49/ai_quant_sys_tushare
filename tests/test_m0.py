import asyncio
import json
from dataclasses import replace
from decimal import Decimal
from pathlib import Path

import pytest

from quant_sys.api import app
from quant_sys.cli import main
from quant_sys.market import load_bars


def test_health_no_external_io(monkeypatch):
    import socket

    def blocked(*args, **kwargs):
        raise AssertionError("external I/O")

    monkeypatch.setattr(socket, "create_connection", blocked)
    messages = []

    async def send(message):
        messages.append(message)

    asyncio.run(app({"type": "http", "method": "GET", "path": "/health"}, None, send))
    assert messages[0]["status"] == 200
    assert json.loads(messages[1]["body"]) == {"status": "ok", "mode": "offline"}


def test_config_missing_and_redacted(monkeypatch, capsys):
    for key in ("TUSHARE_TOKEN", "DATABASE_URL"):
        monkeypatch.delenv(key, raising=False)
    assert main(["config-check"]) == 0
    assert main(["config-check", "--require-live"]) == 1
    monkeypatch.setenv("TUSHARE_TOKEN", "synthetic-secret-marker")
    monkeypatch.setenv("DATABASE_URL", "mysql://user:synthetic-password@localhost/db")
    assert main(["config-check", "--require-live"]) == 0
    monkeypatch.setenv("TUSHARE_TIMEOUT", "synthetic-invalid-secret")
    assert main(["config-check"]) == 1
    output = capsys.readouterr().out
    assert "synthetic" not in output
    assert "mysql://" not in output


def test_fixture_units_precision():
    bars = load_bars(Path("tests/fixtures/bars.json"))
    assert len(bars) == 3
    assert bars[0].volume == Decimal("100.25")
    assert bars[0].amount_unit == "CNY"
    assert {bar.price_mode for bar in bars} == {"raw", "qfq", "hfq"}
    assert bars[0].turnover_rate is None


@pytest.mark.parametrize(
    "changes",
    [
        {"close_price": Decimal("NaN")},
        {"high_price": Decimal("1")},
        {"volume": Decimal("-1")},
        {"amount_unit": "thousand_CNY"},
        {"price_mode": "unknown"},
        {"stock_code": "000001"},
        {"unexpected": 1},
    ],
)
def test_invalid_bar(changes):
    bar = load_bars(Path("tests/fixtures/bars.json"))[0]
    with pytest.raises((ValueError, TypeError)):
        replace(bar, **changes)


def test_duplicate_key(tmp_path):
    row = json.loads(Path("tests/fixtures/bars.json").read_text())[0]
    path = tmp_path / "duplicate.json"
    path.write_text(json.dumps([row, row]))
    with pytest.raises(ValueError, match="duplicate"):
        load_bars(path)

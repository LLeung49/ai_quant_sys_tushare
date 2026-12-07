import importlib.util
from pathlib import Path
import sys

import numpy as np
import pandas as pd
import pytest

from morning_conference.sector_rotation2 import sector_etf_mapping as subject

spec = importlib.util.spec_from_file_location(
    "fixed_legacy_mapping", Path("tests/fixtures/c12_m01/legacy_return_exposure.py")
)
legacy = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = legacy
spec.loader.exec_module(legacy)


def prices(count=61):
    idx = pd.bdate_range("2026-09-01", periods=count)
    x = pd.Series(
        100 * np.cumprod(1 + 0.001 + 0.01 * np.sin(np.arange(count))), index=idx
    )
    y = pd.Series(
        4
        * np.cumprod(
            1
            + 0.001
            + 0.008 * np.sin(np.arange(count))
            + 0.002 * np.cos(np.arange(count))
        ),
        index=idx,
    )
    return x, y


def test_fixed_legacy_equal():
    sector, etf = prices()
    expected, _ = legacy.assess_return_exposure({"510300.SH": etf}, sector)
    actual, errors = subject.assess({"510300.SH": etf}, sector)
    assert not errors
    for key in ("corr", "beta", "r_squared", "residual_vol", "sector_fit_score"):
        assert getattr(actual[0], key) == pytest.approx(
            getattr(expected[0], key), abs=1e-12
        )
    assert actual[0].sample_count == expected[0].sample_count == 60
    assert actual[0].confidence_status == expected[0].confidence_status


@pytest.mark.parametrize("n,accepted", [(50, False), (51, True)])
def test_sample_boundary(n, accepted):
    sector, etf = prices(n)
    result, _ = subject.assess({"510300.SH": etf}, sector)
    assert bool(result) is accepted


def test_missing_target_and_zero_price_are_rejected():
    sector, etf = prices()
    assert not subject.assess({"510300.SH": etf.iloc[:-1]}, sector)[0]
    etf.iloc[-5] = 0
    assert not subject.assess({"510300.SH": etf}, sector)[0]


def test_real_universe_asset_type():
    assert subject.is_etf_security({"asset_type": "exchange_etf"})
    assert not subject.is_etf_security({"asset_type": "a_share"})


def test_trailing_common_dates_respects_market_calendar():
    days = list(pd.bdate_range("2026-09-01", periods=61).date)
    etf = {d: 1 for d in days}
    sector = {d: 2 for d in days}
    del sector[days[-10]]
    assert len(subject.trailing_common_dates(days, sector, etf)) == 9
    assert len(subject.trailing_common_dates(days, {d: 2 for d in days}, etf)) == 61


def test_digest_ignores_itself_and_is_stable():
    plan = {"target": "2026-12-04", "sectors": [{"sector_name": "样本"}]}
    digest = subject.plan_digest(plan)
    assert digest == subject.plan_digest({**plan, "plan_digest": digest})
    assert digest != subject.plan_digest(
        {"target": "2026-12-03", "sectors": plan["sectors"]}
    )


def test_execute_guard_and_recheck():
    plan = {"target": "2026-12-04"}
    with pytest.raises(ValueError, match="plan_digest_mismatch"):
        subject.validate_plan_digest(plan, "wrong")
    subject.validate_plan_digest(plan, subject.plan_digest(plan))


@pytest.mark.parametrize(
    "bad_source,mixed_anchor", [(False, False), (True, False), (False, True)]
)
def test_preview_is_read_only_and_provenance_is_explicit(
    monkeypatch, bad_source, mixed_anchor
):
    sector, etf = prices()
    target = sector.index[-1].date()
    monkeypatch.setattr(
        subject,
        "load_inventory_files",
        lambda target: ({"510300.SH"}, {"etfs_total": 1}),
    )
    dates = [d.date() for d in sector.index]
    sector_rows = [
        dict(
            sector_code="801001.SI",
            sector_name="测试行业",
            trade_date=d,
            close_idx=x,
            coverage_status="partial",
        )
        for d, x in zip(dates, sector)
    ]
    etf_rows = [
        dict(
            stock_code="510300.SH",
            trade_date=d,
            close_price=x,
            rebuild_source="ts_fund_ratio_v1",
            rebuild_validation_status="valid",
            adjustment_asof=target,
        )
        for d, x in zip(dates, etf)
    ]

    if bad_source:
        etf_rows[0]["rebuild_source"] = "unknown"
    if mixed_anchor:
        etf_rows[0]["adjustment_asof"] = dates[0]

    class Cursor:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def execute(self, sql, params=()):
            assert sql.startswith(("SET TRANSACTION", "START TRANSACTION", "SELECT "))
            if "SELECT DISTINCT trade_date" in sql:
                self.rows = [dict(trade_date=d) for d in dates]
            elif "SELECT sector_code" in sql:
                self.rows = sector_rows
            elif "SELECT stock_code" in sql:
                self.rows = etf_rows
            else:
                self.rows = []

        def fetchall(self):
            return self.rows

    class Connection:
        def cursor(self, *args):
            return Cursor()

        def rollback(self):
            self.rolled_back = True

    conn = Connection()
    p = subject.preview(target, conn)
    assert conn.rolled_back
    if bad_source or mixed_anchor:
        assert p["mapping_count"] == 0
        reason = (
            "invalid_source_or_quality" if bad_source else "mixed_or_missing_anchor"
        )
        assert p["etf_exclusions"][reason] == 1
        return
    assert p["mapping_count"] == 1
    assert p["source_provider"] == p["price_source"] == "tushare_local_sw2_etf_v1"
    assert p["etf_physical_source"] == "ts_fund_ratio_v1"
    assert p["sector_physical_source"] == "tushare_sw_daily_v1"
    assert p["etf_adjustment_asof"]["510300.SH"] == str(target)
    assert p["sector_adjustment_asof"] == "not_applicable"
    expected = legacy.assess_return_exposure({"510300.SH": etf}, sector)[0][0]
    actual = p["sectors"][0]["mappings"][0]
    for key in ("corr", "beta", "r_squared", "residual_vol", "sector_fit_score"):
        assert actual[key] == pytest.approx(getattr(expected, key), abs=1e-12)


def test_assess_invalid_and_zero_variance():
    sector, etf = prices()
    invalid = etf.copy()
    invalid.iloc[-3] = np.nan
    assert not subject.assess({"510300.SH": invalid}, sector)[0]
    constant = pd.Series(4.0, index=etf.index)
    assert not subject.assess({"510300.SH": constant}, sector)[0]
    duplicated = pd.concat([etf, etf.iloc[-1:]])
    assert not subject.assess({"510300.SH": duplicated}, sector)[0]


def test_low_confidence_matches_legacy():
    sector, etf = prices()
    inverse = 1.0 / etf
    actual, _ = subject.assess({"510300.SH": inverse}, sector)
    expected, _ = legacy.assess_return_exposure({"510300.SH": inverse}, sector)
    assert (
        actual[0].confidence_status == expected[0].confidence_status == "low_confidence"
    )


def test_execute_digest_mismatch_prevents_write(monkeypatch):
    import importlib.util

    module_spec = importlib.util.spec_from_file_location(
        "build_sector_etf_map", "scripts/build_sector_etf_map.py"
    )
    cli = importlib.util.module_from_spec(module_spec)
    module_spec.loader.exec_module(cli)

    class Conn:
        def close(self):
            pass

    writes = []
    plan = {"target": "2026-12-04", "mapping_table": "existing", "sectors": []}
    monkeypatch.setattr(cli, "get_connection", Conn)
    monkeypatch.setattr(cli, "preview", lambda *args: plan)
    monkeypatch.setattr(cli, "persist_sector", lambda *args: writes.append(args))
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "build_sector_etf_map.py",
            "--date",
            "2026-12-04",
            "--execute",
            "--plan-digest",
            "wrong",
        ],
    )
    with pytest.raises(ValueError, match="plan_digest_mismatch"):
        cli.main()
    assert not writes


def test_execute_stops_on_failure_and_discloses_prior_commit(monkeypatch, capsys):
    module_spec = importlib.util.spec_from_file_location(
        "build_sector_etf_map_2", "scripts/build_sector_etf_map.py"
    )
    cli = importlib.util.module_from_spec(module_spec)
    module_spec.loader.exec_module(cli)

    class Conn:
        def close(self):
            pass

    plan = {
        "target": "2026-12-04",
        "mapping_table": "existing",
        "sectors": [{"sector_name": "A"}, {"sector_name": "B"}, {"sector_name": "C"}],
    }
    calls = []

    def persist(conn, target, event):
        calls.append(event["sector_name"])
        if event["sector_name"] == "B":
            raise RuntimeError("database failed")
        return 1

    monkeypatch.setattr(cli, "get_connection", Conn)
    monkeypatch.setattr(cli, "preview", lambda *args: plan)
    monkeypatch.setattr(cli, "persist_sector", persist)
    monkeypatch.setattr(
        sys, "argv", ["build_sector_etf_map.py", "--date", "2026-12-04", "--execute"]
    )
    with pytest.raises(RuntimeError, match="database failed"):
        cli.main()
    assert calls == ["A", "B"]
    assert '"sector": "A"' in capsys.readouterr().err


def test_incompatible_existing_table_fails_closed(monkeypatch):
    sector, etf = prices()
    days = [d.date() for d in sector.index]
    monkeypatch.setattr(
        subject, "load_inventory_files", lambda target: ({"510300.SH"}, {})
    )

    class Cursor:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def execute(self, sql, params=()):
            assert sql.startswith(("SET TRANSACTION", "START TRANSACTION", "SELECT "))
            if "SELECT DISTINCT trade_date" in sql:
                self.rows = [{"trade_date": d} for d in days]
            elif "information_schema.columns" in sql:
                self.rows = [
                    {
                        "COLUMN_NAME": "id",
                        "DATA_TYPE": "bigint",
                        "COLUMN_TYPE": "bigint",
                        "IS_NULLABLE": "NO",
                    }
                ]
            else:
                self.rows = []

        def fetchall(self):
            return self.rows

    class Conn:
        def cursor(self, *args):
            return Cursor()

    with pytest.raises(ValueError, match="mapping_schema_incompatible"):
        subject.preview(days[-1], Conn())


def test_top_three_order_matches_fixed_legacy():
    sector, etf = prices()
    options = {
        "510003.SH": etf,
        "510001.SH": etf,
        "510002.SH": etf,
        "510004.SH": 1 / etf,
    }
    expected, _ = legacy.assess_return_exposure(options, sector)
    actual, _ = subject.assess(options, sector)
    assert [r.etf_code for r in actual] == [r.etf_code for r in expected[:3]]
    assert len(actual) == 3


def test_preview_existing_table_reports_events_and_is_read_only(monkeypatch):
    import re

    sector, etf = prices()
    days = [d.date() for d in sector.index]
    monkeypatch.setattr(
        subject, "load_inventory_files", lambda target: ({"510300.SH"}, {})
    )
    ddl = Path("sql/008_sector_etf_map.mysql.sql").read_text()
    definitions = re.findall(
        r"^\s{4}([a-z][a-z0-9_]*)\s+((?:BIGINT|TINYINT|SMALLINT|VARCHAR|DATETIME|DATE|DECIMAL|ENUM)(?:\([^\n]*?\))?)([^\n]*)",
        ddl,
        re.M | re.I,
    )
    columns = [
        {
            "COLUMN_NAME": n,
            "COLUMN_TYPE": t.lower(),
            "IS_NULLABLE": "NO" if "NOT NULL" in tail.upper() else "YES",
        }
        for n, t, tail in definitions
    ]
    unique = [
        "sector_level",
        "sector_name",
        "etf_code",
        "mapping_type",
        "effective_from",
    ]
    indexed = ["sector_level", "sector_name", "effective_from", "effective_to"]
    indexes = [
        {"INDEX_NAME": "uk_sector_etf_map", "COLUMN_NAME": n, "NON_UNIQUE": 0}
        for n in unique
    ] + [
        {"INDEX_NAME": "idx_sector_etf_effective", "COLUMN_NAME": n, "NON_UNIQUE": 1}
        for n in indexed
    ]

    class Cursor:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def execute(self, sql, params=()):
            assert sql.startswith(("SET TRANSACTION", "START TRANSACTION", "SELECT "))
            if "SELECT DISTINCT trade_date" in sql:
                self.rows = [{"trade_date": d} for d in days]
            elif "information_schema.columns" in sql:
                self.rows = columns
            elif "information_schema.statistics" in sql:
                self.rows = indexes
            elif "SELECT * FROM trade_sector_etf_map" in sql:
                self.rows = [
                    {
                        "sector_name": "测试",
                        "etf_code": "510300.SH",
                        "effective_from": days[-1],
                    }
                ]
            else:
                self.rows = []

        def fetchall(self):
            return self.rows

    class Conn:
        def cursor(self, *args):
            return Cursor()

        def rollback(self):
            pass

    p = subject.preview(days[-1], Conn())
    assert p["mapping_table"] == "existing"
    assert p["existing_events"][0]["sector_name"] == "测试"

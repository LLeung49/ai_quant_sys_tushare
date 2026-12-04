from datetime import date, datetime
from pathlib import Path
import sys

import pytest


SRC_DIR = Path(__file__).parents[1] / "src"
INGESTION_DIR = SRC_DIR / "data_ingestion"
sys.path.insert(0, str(SRC_DIR))

from data_ingestion import price_projection_store as store  # noqa: E402
from data_ingestion import price_projection_integrity as integrity  # noqa: E402


def test_fund_increment_anchor_requires_complete_unchanged_factors():
    previous = date(2026, 12, 1)
    target = date(2026, 12, 3)
    incoming = {date(2026, 12, 2), target}
    factors = {previous: "1", date(2026, 12, 2): "1", target: "1"}
    assert store._fund_increment_anchor(
        factors, previous, incoming, date(2026, 11, 17)
    ) == date(2026, 11, 17)
    for bad in ({previous: "1", target: "1"}, {**factors, target: "2"}):
        with pytest.raises(ValueError, match="requires_full_reprojection"):
            store._fund_increment_anchor(bad, previous, incoming, date(2026, 11, 17))


def test_raw_qfq_validator_accepts_cash_adjusted_affine_projection():
    raw_rows = [
        {
            "stock_code": "515450.SH",
            "trade_date": "2020-02-26",
            "open_price": 0.970,
            "high_price": 0.999,
            "low_price": 0.970,
            "close_price": 0.994,
        }
    ]
    qfq_rows = [
        {
            "stock_code": "515450.SH",
            "trade_date": "2020-02-26",
            "open_price": 0.530,
            "high_price": 0.559,
            "low_price": 0.530,
            "close_price": 0.554,
            "adjustment_asof": None,
        }
    ]

    issues = integrity.find_raw_qfq_issues(raw_rows, qfq_rows)

    assert issues == []


def test_projection_audit_loads_raw_and_qfq_for_the_same_stock(monkeypatch):
    raw_rows = [
        {
            "stock_code": "515450.SH",
            "trade_date": "2020-02-26",
            "open_price": 0.970,
            "high_price": 0.999,
            "low_price": 0.970,
            "close_price": 0.994,
        }
    ]
    qfq_rows = [
        {
            "stock_code": "515450.SH",
            "trade_date": "2020-02-26",
            "open_price": 0.530,
            "high_price": 0.559,
            "low_price": 0.530,
            "close_price": 0.554,
        }
    ]
    calls = []

    def fake_query(sql, params):
        calls.append(params)
        return raw_rows if "trade_stock_daily_raw" in sql else qfq_rows

    monkeypatch.setattr(integrity, "execute_query", fake_query)

    issues = integrity.audit_raw_qfq_projection("515450.SH")

    assert issues == []
    assert calls == [("515450.SH",), ("515450.SH",)]


def test_mode_to_table_mapping_is_explicit_and_fixed():
    assert store.table_for_mode("none") == "trade_stock_daily_raw"
    assert store.table_for_mode("front") == "trade_stock_daily_qfq"
    assert store.table_for_mode("back") == "trade_stock_daily_bfq"

    with pytest.raises(ValueError, match="Unsupported dividend type"):
        store.table_for_mode("invalid")

    source = (INGESTION_DIR / "price_projection_store.py").read_text(encoding="utf-8")
    assert 'f"SELECT' not in source


def test_raw_rows_preserve_pre_close_and_suspend_flag(monkeypatch):
    written = []
    monkeypatch.setattr(
        store, "execute_many", lambda sql, rows: written.append((sql, rows))
    )

    store.write_daily_rows(
        "none",
        [
            {
                "stock_code": "600519.SH",
                "trade_date": "2025-01-02",
                "open_price": 10.0,
                "high_price": 11.0,
                "low_price": 9.0,
                "close_price": 10.5,
                "volume": 100,
                "amount": 1000.0,
                "pre_close": 9.8,
                "suspend_flag": 0,
            }
        ],
        adjustment_asof=date(2025, 1, 3),
    )

    sql, rows = written[0]
    assert "INSERT INTO trade_stock_daily_raw" in sql
    assert [row[:11] for row in rows] == [
        (
            "600519.SH",
            "2025-01-02",
            10.0,
            11.0,
            9.0,
            10.5,
            100,
            1000.0,
            9.8,
            0,
            "akshare",
        )
    ]


def test_raw_rows_persist_the_actual_fallback_source(monkeypatch):
    written = []
    monkeypatch.setattr(
        store, "execute_many", lambda sql, rows: written.append((sql, rows))
    )

    store.write_daily_rows(
        "none",
        [
            {
                "stock_code": "600519.SH",
                "trade_date": "2025-01-02",
                "open_price": 10.0,
                "high_price": 11.0,
                "low_price": 9.0,
                "close_price": 10.5,
                "volume": 100,
                "amount": 1000.0,
                "pre_close": 9.8,
                "suspend_flag": 0,
                "data_source": "akshare",
            }
        ],
        adjustment_asof=None,
    )

    sql, rows = written[0]
    assert "data_source" in sql
    assert rows[0][10] == "akshare"


@pytest.mark.parametrize(
    ("mode", "table_name"),
    [("front", "trade_stock_daily_qfq"), ("back", "trade_stock_daily_bfq")],
)
def test_adjusted_rows_write_adjustment_asof_to_its_own_table(
    monkeypatch, mode, table_name
):
    written = []
    monkeypatch.setattr(
        store, "execute_many", lambda sql, rows: written.append((sql, rows))
    )

    store.write_daily_rows(
        mode,
        [
            {
                "stock_code": "600519.SH",
                "trade_date": "2025-01-02",
                "open_price": 10.0,
                "high_price": 11.0,
                "low_price": 9.0,
                "close_price": 10.5,
                "volume": 100,
                "amount": 1000.0,
                "turnover_rate": None,
            }
        ],
        adjustment_asof=date(2025, 1, 3),
    )

    sql, rows = written[0]
    assert f"INSERT INTO {table_name}" in sql
    assert rows[-1][9] == date(2025, 1, 3)


def test_batch_adjusted_rows_keep_each_stock_own_adjustment_asof(monkeypatch):
    """Batching must not assign one stock's corporate-action version to another stock."""
    written = []
    monkeypatch.setattr(
        store, "execute_many", lambda sql, rows: written.append((sql, rows))
    )

    store.write_daily_rows_batch(
        "front",
        [
            {
                "stock_code": "000001.SZ",
                "trade_date": "2025-01-02",
                "open_price": 10,
                "high_price": 11,
                "low_price": 9,
                "close_price": 10.5,
                "volume": 100,
                "amount": 1000,
            },
            {
                "stock_code": "600519.SH",
                "trade_date": "2025-01-02",
                "open_price": 20,
                "high_price": 21,
                "low_price": 19,
                "close_price": 20.5,
                "volume": 200,
                "amount": 2000,
            },
        ],
        {
            "000001.SZ": date(2025, 1, 1),
            "600519.SH": date(2025, 1, 2),
        },
    )

    sql, values = written[0]
    assert "INSERT INTO trade_stock_daily_qfq" in sql
    assert [row[9] for row in values] == [date(2025, 1, 1), date(2025, 1, 2)]


def test_batch_write_splits_large_row_sets_into_database_chunks(monkeypatch):
    calls = []
    monkeypatch.setattr(
        store,
        "execute_many",
        lambda sql, rows: calls.append(list(rows)) or len(rows),
    )
    rows = [
        {
            "stock_code": "600519.SH",
            "trade_date": f"2025-01-{index:02d}",
            "open_price": 10,
            "high_price": 11,
            "low_price": 9,
            "close_price": 10.5,
            "volume": 100,
            "amount": 1000,
        }
        for index in range(1, 6)
    ]

    assert (
        store.write_daily_rows_batch(
            "front", rows, {"600519.SH": date(2025, 1, 1)}, chunk_size=2
        )
        == 5
    )
    assert [len(chunk) for chunk in calls] == [2, 2, 1]


def test_projection_batch_rolls_back_all_modes_if_one_write_fails(monkeypatch):
    events = []

    class Cursor:
        def executemany(self, sql, values):
            events.append(sql)
            if "trade_stock_daily_bfq" in sql:
                raise RuntimeError("last projection failed")
            return len(values)

        def close(self):
            pass

    class Connection:
        def cursor(self):
            return Cursor()

        def commit(self):
            events.append("commit")

        def rollback(self):
            events.append("rollback")

        def close(self):
            pass

    monkeypatch.setattr(store, "get_connection", lambda: Connection())
    row = {
        "stock_code": "600519.SH",
        "trade_date": "2026-09-18",
        "open_price": 10,
        "high_price": 11,
        "low_price": 9,
        "close_price": 10.5,
        "volume": 100,
        "amount": 1000,
    }
    with pytest.raises(RuntimeError, match="last projection failed"):
        store.write_projection_batch(
            {mode: [dict(row)] for mode in ("none", "front", "back")}, date(2026, 9, 18)
        )
    assert len([event for event in events if "INSERT INTO" in event]) == 3
    assert "rollback" in events
    assert "commit" not in events


def test_projection_batch_rejects_zero_before_opening_transaction(monkeypatch):
    monkeypatch.setattr(
        store, "get_connection", lambda: pytest.fail("database touched")
    )
    row = {
        "stock_code": "600519.SH",
        "trade_date": "2026-09-18",
        "open_price": 0,
        "high_price": 0,
        "low_price": 0,
        "close_price": 0,
        "volume": 0,
        "amount": 0,
    }
    with pytest.raises(ValueError, match="market row validation failed"):
        store.write_projection_batch(
            {mode: [dict(row)] for mode in ("none", "front", "back")}, date(2026, 9, 18)
        )


def test_projection_batch_supplies_metadata_required_by_cutover_schema(monkeypatch):
    writes = []

    class Cursor:
        def executemany(self, sql, values):
            writes.append((sql, list(values)))
            return len(values)

        def close(self):
            pass

    class Connection:
        def cursor(self):
            return Cursor()

        def commit(self):
            pass

        def rollback(self):
            pytest.fail("valid projection should commit")

        def close(self):
            pass

    monkeypatch.setattr(store, "get_connection", lambda: Connection())
    row = {
        "stock_code": "000001.SZ",
        "trade_date": "2026-10-16",
        "open_price": 10,
        "high_price": 11,
        "low_price": 9,
        "close_price": 10.5,
        "volume": 100,
        "amount": 1000,
        "data_source": "akshare",
    }

    store.write_projection_batch(
        {mode: [dict(row)] for mode in ("none", "front", "back")},
        date(2026, 10, 18),
    )

    assert len(writes) == 3
    for sql, values in writes:
        assert "rebuild_batch_id" in sql
        assert "rebuild_source" in sql
        assert "rebuild_fetched_at" in sql
        assert "rebuild_fingerprint" in sql
        assert "rebuild_validation_status" in sql
        value = values[0]
        assert "daily-akshare-20261018" in value
        assert "akshare_daily" in value
        assert any(isinstance(item, __import__("datetime").datetime) for item in value)
        assert any(
            isinstance(item, str)
            and len(item) == 64
            and set(item) <= set("0123456789abcdef")
            for item in value
        )


def test_qfq_refresh_writer_rejects_non_new_raw_hfq_dates_before_database(monkeypatch):
    monkeypatch.setattr(
        store, "get_connection", lambda: pytest.fail("database touched")
    )
    qfq = _incremental_rows()["front"]
    raw = _incremental_rows()["none"]
    hfq = _incremental_rows()["back"]

    with pytest.raises(ValueError, match="refresh_scope_invalid"):
        store._write_qfq_refresh_with_increment(
            qfq_rows=qfq,
            raw_increment=raw,
            hfq_increment=hfq,
            adjustment_asof=None,
            observed_full_state=[[], [], []],
            protected_overlap_digests={},
        )


@pytest.mark.parametrize("fail_mode", [None, "back"])
def test_qfq_refresh_writer_commits_mixed_ranges_or_rolls_back(monkeypatch, fail_mode):
    events = []
    old_day, new_day = date(2026, 9, 17), date(2026, 9, 18)
    source = "ts_stk_factor_pro_v1"
    state = [
        [(old_day, None, source, datetime(2026, 9, 17))],
        [(old_day, None, source, datetime(2026, 9, 17))],
        [(old_day, None, source, datetime(2026, 9, 17))],
    ]

    class Cursor:
        def __init__(self):
            self.reads = iter(state)

        def execute(self, query, params):
            assert "FOR UPDATE" in query
            events.append(("lock", query.split("FROM ")[1].split()[0]))

        def fetchall(self):
            return next(self.reads)

        def executemany(self, query, values):
            table = query.split("INSERT INTO ")[1].split()[0]
            events.append(("write", table, tuple(row[1] for row in values)))
            if table == "trade_stock_daily_bfq" and fail_mode:
                raise RuntimeError("synthetic_write_failure")
            return len(values)

        def close(self):
            events.append(("cursor_close",))

    class Connection:
        def cursor(self):
            return Cursor()

        def commit(self):
            events.append(("commit",))

        def rollback(self):
            events.append(("rollback",))

        def close(self):
            events.append(("connection_close",))

    monkeypatch.setattr(store, "get_connection", lambda: Connection())
    old = _incremental_rows(old_day.isoformat())
    new = _incremental_rows(new_day.isoformat())
    qfq = old["front"] + new["front"]

    if fail_mode:
        with pytest.raises(RuntimeError, match="synthetic_write_failure"):
            store._write_qfq_refresh_with_increment(
                qfq, new["none"], new["back"], None, state, {}
            )
        assert ("rollback",) in events and ("commit",) not in events
    else:
        affected = store._write_qfq_refresh_with_increment(
            qfq, new["none"], new["back"], None, state, {}
        )
        assert affected == 4
        assert ("commit",) in events and ("rollback",) not in events

    writes = [event for event in events if event[0] == "write"]
    assert writes == [
        ("write", "trade_stock_daily_qfq", ("2026-09-17", "2026-09-18")),
        ("write", "trade_stock_daily_raw", ("2026-09-18",)),
        ("write", "trade_stock_daily_bfq", ("2026-09-18",)),
    ]


def test_qfq_only_refresh_rewrites_front_track_after_daily_increment(monkeypatch):
    events = []
    day = date(2026, 9, 18)
    source = "ts_stk_factor_pro_v1"
    state = [[(day, None, source, datetime(2026, 9, 18))] for _ in range(3)]
    row = _incremental_rows(day.isoformat())["front"][0]

    class Cursor:
        def __init__(self):
            self.reads = iter([*state, [(day, 10, 11, 9, 9, 100, 1000, None)]])

        def execute(self, query, params):
            events.append(("read", query))

        def fetchall(self):
            return next(self.reads)

        def executemany(self, query, values):
            events.append(("write", query.split("INSERT INTO ")[1].split()[0]))
            return len(values)

        def close(self):
            pass

    class Connection:
        def cursor(self):
            return Cursor()

        def commit(self):
            events.append(("commit",))

        def rollback(self):
            events.append(("rollback",))

        def close(self):
            pass

    monkeypatch.setattr(store, "get_connection", lambda: Connection())

    affected = store._write_qfq_refresh_with_increment([row], [], [], None, state, {})

    assert affected == 1
    assert [event for event in events if event[0] == "write"] == [
        ("write", "trade_stock_daily_qfq")
    ]
    assert ("commit",) in events
    assert ("rollback",) not in events


def test_qfq_refresh_writer_rejects_locked_state_drift(monkeypatch):
    events = []
    old_day, new_day = date(2026, 9, 17), date(2026, 9, 18)
    source = "ts_stk_factor_pro_v1"
    expected = [
        [(old_day, None, source, datetime(2026, 9, 17))],
        [(old_day, None, source, datetime(2026, 9, 17))],
        [(old_day, None, source, datetime(2026, 9, 17))],
    ]
    drifted = [list(rows) for rows in expected]
    drifted[1] = [(old_day, None, source, datetime(2026, 9, 18))]

    class Cursor:
        def __init__(self):
            self.reads = iter(drifted)

        def execute(self, query, params):
            assert "FOR UPDATE" in query

        def fetchall(self):
            return next(self.reads)

        def executemany(self, query, values):
            pytest.fail("drift must block every write")

        def close(self):
            pass

    class Connection:
        def cursor(self):
            return Cursor()

        def commit(self):
            events.append("commit")

        def rollback(self):
            events.append("rollback")

        def close(self):
            pass

    monkeypatch.setattr(store, "get_connection", lambda: Connection())
    old = _incremental_rows(old_day.isoformat())
    new = _incremental_rows(new_day.isoformat())

    with pytest.raises(ValueError, match="refresh_state_drift"):
        store._write_qfq_refresh_with_increment(
            old["front"] + new["front"], new["none"], new["back"], None, expected, {}
        )

    assert events == ["rollback"]


@pytest.mark.parametrize("digest_matches", [True, False])
def test_qfq_refresh_writer_checks_locked_overlap_digest(monkeypatch, digest_matches):
    import hashlib
    import json

    events = []
    old_day, new_day = date(2026, 9, 17), date(2026, 9, 18)
    source = "ts_stk_factor_pro_v1"
    state = [
        [(old_day, None, source, datetime(2026, 9, 17))],
        [(old_day, None, source, datetime(2026, 9, 17))],
        [(old_day, None, source, datetime(2026, 9, 17))],
    ]
    overlap = (10, 11, 9, 10, 100, 1000, None)
    digest_values = overlap if digest_matches else (*overlap[:-1], 1.0)
    expected_digest = hashlib.sha256(
        json.dumps(
            [digest_values], sort_keys=True, default=str, separators=(",", ":")
        ).encode()
    ).hexdigest()

    class Cursor:
        def __init__(self):
            self.reads = iter([*state, [overlap]])

        def execute(self, query, params):
            events.append(("read", params, query))

        def fetchall(self):
            return next(self.reads)

        def executemany(self, query, values):
            events.append(("write", query, tuple(values)))
            return len(values)

        def close(self):
            pass

    class Connection:
        def cursor(self):
            return Cursor()

        def commit(self):
            events.append(("commit",))

        def rollback(self):
            events.append(("rollback",))

        def close(self):
            pass

    monkeypatch.setattr(store, "get_connection", lambda: Connection())
    old = _incremental_rows(old_day.isoformat())
    new = _incremental_rows(new_day.isoformat())
    args = (
        old["front"] + new["front"],
        new["none"],
        new["back"],
        None,
        state,
        {"qfq:2026-09-17": expected_digest},
    )

    if digest_matches:
        assert store._write_qfq_refresh_with_increment(*args) == 4
        assert ("commit",) in events
        assert ("rollback",) not in events
    else:
        with pytest.raises(ValueError, match="refresh_state_drift"):
            store._write_qfq_refresh_with_increment(*args)
        assert ("rollback",) in events
        assert not [event for event in events if event[0] == "write"]

    assert any(
        event[0] == "read"
        and event[1] == ("600519.SH", old_day)
        and "trade_stock_daily_qfq" in event[2]
        for event in events
    )


def test_qfq_refresh_writer_only_submits_new_raw_hfq_rows(monkeypatch):
    events = []
    old_day, new_day = date(2026, 9, 17), date(2026, 9, 18)
    source = "ts_stk_factor_pro_v1"
    old_metadata = datetime(2026, 9, 17, 8, 30)
    state = [
        [(old_day, None, source, old_metadata)],
        [(old_day, None, source, old_metadata)],
        [(old_day, None, source, old_metadata)],
    ]
    prior_rows = {
        "raw": {
            "open_price": 9.0,
            "high_price": 10.0,
            "low_price": 8.0,
            "close_price": 9.5,
            "volume": 90,
            "amount": 900,
            "pre_close": 8.5,
            "suspend_flag": 0,
            "data_source": "tushare",
            "rebuild_batch_id": "prior-raw",
            "rebuild_source": source,
            "rebuild_fetched_at": old_metadata,
            "rebuild_fingerprint": "a" * 64,
            "rebuild_validation_status": "valid",
            "updated_at": datetime(2026, 9, 17, 8, 31),
        },
        "hfq": {
            "open_price": 9.0,
            "high_price": 10.0,
            "low_price": 8.0,
            "close_price": 9.5,
            "volume": 90,
            "amount": 900,
            "turnover_rate": None,
            "adjustment_asof": None,
            "rebuild_batch_id": "prior-hfq",
            "rebuild_source": source,
            "rebuild_fetched_at": old_metadata,
            "rebuild_fingerprint": "b" * 64,
            "rebuild_validation_status": "valid",
            "refreshed_at": datetime(2026, 9, 17, 8, 31),
        },
    }
    before = {mode: dict(row) for mode, row in prior_rows.items()}
    persisted = {
        mode: {("600519.SH", old_day): dict(row)} for mode, row in prior_rows.items()
    }

    class Cursor:
        def __init__(self):
            self.reads = iter(state)

        def execute(self, query, params):
            assert "FOR UPDATE" in query

        def fetchall(self):
            return next(self.reads)

        def executemany(self, query, values):
            table = query.split("INSERT INTO ")[1].split()[0]
            if table.endswith("_qfq"):
                events.append((table, tuple(values)))
                return len(values)
            mode = "raw" if table.endswith("_raw") else "hfq"
            rows = tuple(values)
            events.append((table, rows))
            for row in rows:
                key = (row[0], date.fromisoformat(row[1]))
                if key in persisted[mode]:
                    # Model the relevant ON DUPLICATE behavior, including audit refresh.
                    persisted[mode][key].update({"rebuild_fetched_at": row[-2]})
                    persisted[mode][key][
                        "updated_at" if mode == "raw" else "refreshed_at"
                    ] = datetime(2026, 9, 18)
                else:
                    assert key == ("600519.SH", new_day)
            return len(rows)

        def close(self):
            pass

    class Connection:
        def cursor(self):
            return Cursor()

        def commit(self):
            events.append(("commit",))

        def rollback(self):
            events.append(("rollback",))

        def close(self):
            pass

    monkeypatch.setattr(store, "get_connection", lambda: Connection())
    old = _incremental_rows(old_day.isoformat())
    new = _incremental_rows(new_day.isoformat())

    assert (
        store._write_qfq_refresh_with_increment(
            old["front"] + new["front"],
            new["none"],
            new["back"],
            None,
            state,
            {},
        )
        == 4
    )

    assert [event[0] for event in events if event[0] != "commit"] == [
        "trade_stock_daily_qfq",
        "trade_stock_daily_raw",
        "trade_stock_daily_bfq",
    ]
    assert persisted["raw"][("600519.SH", old_day)] == before["raw"]
    assert persisted["hfq"][("600519.SH", old_day)] == before["hfq"]


def test_qfq_refresh_writer_replay_after_commit_is_a_noop(monkeypatch):
    old_day, new_day = date(2026, 9, 17), date(2026, 9, 18)
    source = "ts_stk_factor_pro_v1"
    fetched_at = datetime(2026, 9, 18, 12)
    applied_state = [
        [
            (old_day, None, source, datetime(2026, 9, 17)),
            (new_day, None, source, fetched_at),
        ],
        [
            (old_day, None, source, datetime(2026, 9, 17)),
            (new_day, None, source, fetched_at),
        ],
        [
            (old_day, None, source, datetime(2026, 9, 17)),
            (new_day, None, source, fetched_at),
        ],
    ]
    prior = _incremental_rows(old_day.isoformat())
    added = _incremental_rows(new_day.isoformat())
    rows_by_mode = {
        "raw": prior["none"] + added["none"],
        "qfq": prior["front"] + added["front"],
        "hfq": prior["back"] + added["back"],
    }
    events = []

    class Cursor:
        def __init__(self):
            self.result = []

        def execute(self, query, params):
            table = query.split("FROM ")[1].split()[0]
            events.append(("read", table))
            if "rebuild_source,rebuild_fetched_at" in query:
                self.result = applied_state[
                    0 if table.endswith("_raw") else 1 if table.endswith("_qfq") else 2
                ]
                return
            mode = (
                "raw"
                if table.endswith("_raw")
                else "qfq"
                if table.endswith("_qfq")
                else "hfq"
            )
            fields = {
                "raw": (
                    "open_price",
                    "high_price",
                    "low_price",
                    "close_price",
                    "volume",
                    "amount",
                    "pre_close",
                    "suspend_flag",
                ),
                "qfq": (
                    "open_price",
                    "high_price",
                    "low_price",
                    "close_price",
                    "volume",
                    "amount",
                    "turnover_rate",
                ),
                "hfq": (
                    "open_price",
                    "high_price",
                    "low_price",
                    "close_price",
                    "volume",
                    "amount",
                    "turnover_rate",
                ),
            }[mode]
            self.result = [
                (
                    date.fromisoformat(row["trade_date"]),
                    *(row.get(field) for field in fields),
                )
                for row in rows_by_mode[mode]
            ]

        def fetchall(self):
            return self.result

        def executemany(self, query, values):
            events.append(("write", query))
            return len(values)

        def close(self):
            pass

    class Connection:
        def cursor(self):
            return Cursor()

        def commit(self):
            events.append(("commit",))

        def rollback(self):
            events.append(("rollback",))

        def close(self):
            pass

    monkeypatch.setattr(store, "get_connection", lambda: Connection())

    assert (
        store._write_qfq_refresh_with_increment(
            prior["front"] + added["front"],
            added["none"],
            added["back"],
            None,
            applied_state,
            {},
        )
        == 0
    )
    assert not [event for event in events if event[0] == "write"]
    assert ("commit",) in events
    assert ("rollback",) not in events


def _incremental_rows(day="2026-09-18"):
    row = {
        "stock_code": "600519.SH",
        "trade_date": day,
        "open_price": 10,
        "high_price": 11,
        "low_price": 9,
        "close_price": 10,
        "volume": 100,
        "amount": 1000,
        "data_source": "tushare",
        "rebuild_source": "ts_stk_factor_pro_v1",
    }
    return {mode: [dict(row)] for mode in ("none", "front", "back")}


class _IncrementalCursor:
    def __init__(self, records):
        self.records = iter(records)

    def execute(self, query, params):
        assert "FOR UPDATE" in query

    def fetchall(self):
        return next(self.records)


def test_fund_guard_uses_locked_latest_anchor_and_rejects_drift():
    prior, target, anchor = date(2026, 9, 17), date(2026, 9, 18), date(2026, 9, 10)
    rows = _incremental_rows()
    for values in rows.values():
        values[0]["rebuild_source"] = "ts_fund_ratio_v1"
    stamp = datetime(2026, 9, 17)
    state = [
        [(prior, None, "ts_fund_ratio_v1", stamp)],
        [(prior, anchor, "ts_fund_ratio_v1", stamp)],
        [(prior, prior, "ts_fund_ratio_v1", stamp)],
    ]
    factors = {prior: "1", target: "1"}
    assert (
        store._guard_tushare_increment(
            _IncrementalCursor(state), rows, target, prior, state, fund_factors=factors
        )
        == anchor
    )
    changed = [
        [(prior, None, "ts_fund_ratio_v1", stamp)],
        [(prior, target, "ts_fund_ratio_v1", stamp)],
        state[2],
    ]
    with pytest.raises(ValueError, match="requires_full_reprojection"):
        store._guard_tushare_increment(
            _IncrementalCursor(changed),
            rows,
            target,
            prior,
            state,
            fund_factors=factors,
        )


def test_incremental_guard_allows_only_newer_rows_after_matching_locked_history():
    day = date(2026, 9, 17)
    records = [[(day, None, "ts_stk_factor_pro_v1", datetime(2026, 9, 17))]] * 3
    cursor = _IncrementalCursor(records)
    store._guard_tushare_increment(cursor, _incremental_rows(), None, day, records)


def test_incremental_guard_rejects_concurrent_advance_or_cross_track_gap():
    prior, newer = date(2026, 9, 17), date(2026, 9, 18)
    source = "ts_stk_factor_pro_v1"
    for records in (
        [[(newer, None, source, datetime(2026, 9, 18))]] * 3,
        [
            [(prior, None, source, datetime(2026, 9, 17))],
            [(prior, None, source, datetime(2026, 9, 17))],
            [],
        ],
        [[], [], []],
    ):
        with pytest.raises(ValueError, match="requires_full_reprojection"):
            store._guard_tushare_increment(
                _IncrementalCursor(records),
                _incremental_rows(),
                None,
                prior,
                [[(prior, None, source, datetime(2026, 9, 17))]] * 3,
            )


def test_incremental_guard_rejects_same_day_concurrent_reprojection():
    prior = date(2026, 9, 17)
    source = "ts_stk_factor_pro_v1"
    before = [[(prior, None, source, datetime(2026, 9, 17, 12))]] * 3
    after = [[(prior, None, source, datetime(2026, 9, 17, 13))]] * 3
    with pytest.raises(ValueError, match="requires_full_reprojection"):
        store._guard_tushare_increment(
            _IncrementalCursor(after), _incremental_rows(), None, prior, before
        )


def test_stock_projection_track_bases_allow_older_proven_qfq_anchor():
    from decimal import Decimal

    anchor, target = date(2026, 11, 20), date(2026, 11, 26)
    factors = {anchor: Decimal("5.384"), target: Decimal("5.384")}
    assert store._validate_stock_track_bases(anchor, target, factors) == (
        anchor,
        target,
    )
    with pytest.raises(ValueError):
        store._validate_stock_track_bases(
            anchor, target, {**factors, anchor: Decimal("5.3347")}
        )
    with pytest.raises(ValueError):
        store._validate_stock_track_bases(anchor, target, {target: Decimal("5.384")})
    with pytest.raises(ValueError):
        store._validate_stock_track_bases(date(2026, 11, 27), target, factors)


def test_stock_ratio_guard_accepts_mixed_raw_sources_and_distinct_proven_anchors():
    from decimal import Decimal
    from data_ingestion.tushare_market_provider import _project_stock_from_raw

    prior, target = date(2026, 11, 20), date(2026, 11, 26)
    rows = tuple(
        {
            "stock_code": "600475.SH",
            "trade_date": d.isoformat(),
            "open_price": Decimal("10"),
            "high_price": Decimal("11"),
            "low_price": Decimal("9"),
            "close_price": Decimal("10"),
            "volume": Decimal("100"),
            "amount": Decimal("1000"),
            "data_source": "tushare",
            "rebuild_source": source,
        }
        for d, source in (
            (prior, "ts_stk_factor_pro_v1"),
            (target, "ts_stock_daily_v1"),
        )
    )
    factors = {prior: Decimal("5.384"), target: Decimal("5.384")}
    batch = _project_stock_from_raw(rows, factors, target)
    store._validate_stock_ratio_candidate(batch.rows_by_mode, prior, target, factors)
    bad = {
        mode: [dict(row) for row in values]
        for mode, values in batch.rows_by_mode.items()
    }
    bad["front"][0]["close_price"] += Decimal("0.01")
    with pytest.raises(ValueError):
        store._validate_stock_ratio_candidate(bad, prior, target, factors)
    bad = {
        mode: [dict(row) for row in values]
        for mode, values in batch.rows_by_mode.items()
    }
    bad["none"][0]["rebuild_source"] = "unknown"
    with pytest.raises(ValueError):
        store._validate_stock_ratio_candidate(bad, prior, target, factors)


@pytest.mark.parametrize(
    "drift,fail_write",
    [(False, False), (True, False), (False, True), ("metadata", False)],
)
def test_stock_ratio_transaction_locks_full_rows_and_rolls_back(
    monkeypatch, drift, fail_write
):
    from decimal import Decimal
    from data_ingestion.tushare_market_provider import _project_stock_from_raw

    old, target = date(2026, 11, 20), date(2026, 11, 26)

    def row(day, source):
        return {
            "stock_code": "600475.SH",
            "trade_date": day.isoformat(),
            "open_price": Decimal("10"),
            "high_price": Decimal("11"),
            "low_price": Decimal("9"),
            "close_price": Decimal("10"),
            "volume": Decimal("100"),
            "amount": Decimal("1000"),
            "data_source": "tushare",
            "rebuild_source": source,
            "pre_close": None,
            "suspend_flag": None,
            "turnover_rate": None,
        }

    raw = [row(old, "ts_stk_factor_pro_v1"), row(target, "ts_stock_daily_v1")]
    factors = {old: Decimal("2"), target: Decimal("2")}
    batch = _project_stock_from_raw(tuple(raw), factors, target)
    observed = {mode: [] for mode in ("none", "front", "back")}
    observed["none"] = [
        (
            old,
            Decimal("10"),
            Decimal("11"),
            Decimal("9"),
            Decimal("10"),
            Decimal("100"),
            Decimal("1000"),
            None,
            None,
            "tushare",
            "ts_stk_factor_pro_v1",
        )
    ]
    for mode in ("front", "back"):
        a = batch.rows_by_mode[mode][0]
        observed[mode] = [
            (
                old,
                a["open_price"],
                a["high_price"],
                a["low_price"],
                a["close_price"],
                a["volume"],
                a["amount"],
                None,
                None,
                "ts_stk_factor_pro_v1",
            )
        ]
    observed = {
        mode: [
            (*item, "batch", datetime(2026, 11, 27), "a" * 64, "valid")
            for item in items
        ]
        for mode, items in observed.items()
    }
    events = []

    class Cursor:
        def __init__(self):
            self.n = 0

        def execute(self, query, params):
            assert "FOR UPDATE" in query
            self.mode = ("none", "front", "back")[self.n]
            self.n += 1

        def fetchall(self):
            result = list(observed[self.mode])
            if drift and self.mode == "none":
                a = list(result[0])
                if drift == "metadata":
                    a[-2] = "b" * 64
                else:
                    a[4] = Decimal("10.1")
                result = [tuple(a)]
            return result

        def executemany(self, query, values):
            table = query.split("INSERT INTO ")[1].split()[0]
            events.append(("write", table, list(values)))
            if fail_write and table == "trade_stock_daily_bfq":
                raise RuntimeError("write_failed")

        def close(self):
            pass

    class Connection:
        def cursor(self):
            return Cursor()

        def commit(self):
            events.append(("commit",))

        def rollback(self):
            events.append(("rollback",))

        def close(self):
            pass

    monkeypatch.setattr(store, "get_connection", lambda: Connection())
    args = (batch.rows_by_mode, old, target, factors, observed)
    if drift or fail_write:
        with pytest.raises((ValueError, RuntimeError)):
            store._write_stock_ratio_transaction(*args)
        assert ("rollback",) in events and ("commit",) not in events
        if drift:
            assert not any(x[0] == "write" for x in events)
    else:
        store._write_stock_ratio_transaction(*args)
        writes = [x for x in events if x[0] == "write"]
        assert [x[1] for x in writes] == [
            "trade_stock_daily_raw",
            "trade_stock_daily_qfq",
            "trade_stock_daily_bfq",
        ]
        assert [x[1] for x in writes[0][2]] == [target.isoformat()]
        assert all(v[9] == old for v in writes[1][2])
        assert all(v[9] == target for v in writes[2][2])
        assert ("commit",) in events


def test_stock_ratio_transaction_is_idempotent_for_unchanged_tracks(monkeypatch):
    from decimal import Decimal
    from data_ingestion.tushare_market_provider import _project_stock_from_raw

    day = date(2026, 11, 26)
    raw = {
        "stock_code": "600475.SH",
        "trade_date": day.isoformat(),
        "open_price": Decimal("10"),
        "high_price": Decimal("11"),
        "low_price": Decimal("9"),
        "close_price": Decimal("10"),
        "volume": Decimal("100"),
        "amount": Decimal("1000"),
        "data_source": "tushare",
        "rebuild_source": "ts_stock_daily_v1",
        "pre_close": None,
        "suspend_flag": None,
        "turnover_rate": None,
    }
    factors = {day: Decimal("2")}
    batch = _project_stock_from_raw((raw,), factors, day)
    observed = {
        "none": [
            (
                day,
                Decimal("10"),
                Decimal("11"),
                Decimal("9"),
                Decimal("10"),
                Decimal("100"),
                Decimal("1000"),
                None,
                None,
                "tushare",
                "ts_stock_daily_v1",
            )
        ]
    }
    for mode in ("front", "back"):
        r = batch.rows_by_mode[mode][0]
        observed[mode] = [
            (
                day,
                r["open_price"],
                r["high_price"],
                r["low_price"],
                r["close_price"],
                r["volume"],
                r["amount"],
                None,
                day,
                "ts_stock_ratio_v1",
            )
        ]
    events = []

    class Cursor:
        def __init__(self):
            self.i = 0

        def execute(self, query, params):
            self.mode = ("none", "front", "back")[self.i]
            self.i += 1

        def fetchall(self):
            return observed[self.mode]

        def executemany(self, query, values):
            events.append("write")

        def close(self):
            pass

    class Connection:
        def cursor(self):
            return Cursor()

        def commit(self):
            events.append("commit")

        def rollback(self):
            events.append("rollback")

        def close(self):
            pass

    monkeypatch.setattr(store, "get_connection", lambda: Connection())
    assert (
        store._write_stock_ratio_transaction(
            batch.rows_by_mode, day, day, factors, observed
        )
        == 0
    )
    assert events == ["commit"]


def test_stock_ratio_snapshot_reads_three_tracks_without_writing(monkeypatch):
    events = []

    class Cursor:
        def execute(self, query, params):
            assert "FOR UPDATE" not in query
            events.append((query, params))

        def fetchall(self):
            return []

        def close(self):
            pass

    class Connection:
        def cursor(self):
            return Cursor()

        def close(self):
            pass

    monkeypatch.setattr(store, "get_connection", lambda: Connection())
    assert store._read_stock_ratio_state("600475.SH") == {
        "none": [],
        "front": [],
        "back": [],
    }
    assert len(events) == 3 and all(e[1] == ("600475.SH",) for e in events)


def test_stock_ratio_does_not_rewrite_unchanged_hfq_for_new_asof(monkeypatch):
    from decimal import Decimal
    from data_ingestion.tushare_market_provider import _project_stock_from_raw

    old, target = date(2026, 11, 20), date(2026, 11, 26)

    def row(day, source):
        return {
            "stock_code": "600475.SH",
            "trade_date": day.isoformat(),
            "open_price": Decimal("10"),
            "high_price": Decimal("11"),
            "low_price": Decimal("9"),
            "close_price": Decimal("10"),
            "volume": Decimal("100"),
            "amount": Decimal("1000"),
            "data_source": "tushare",
            "rebuild_source": source,
            "pre_close": None,
            "suspend_flag": None,
            "turnover_rate": None,
        }

    rows = (row(old, "ts_stock_daily_v1"), row(target, "ts_stock_daily_v1"))
    factors = {old: Decimal("2"), target: Decimal("2")}
    batch = _project_stock_from_raw(rows, factors, target)
    observed = {
        "none": [
            (
                old,
                Decimal("10"),
                Decimal("11"),
                Decimal("9"),
                Decimal("10"),
                Decimal("100"),
                Decimal("1000"),
                None,
                None,
                "tushare",
                "ts_stock_daily_v1",
            )
        ]
    }
    for mode in ("front", "back"):
        r = batch.rows_by_mode[mode][0]
        observed[mode] = [
            (
                old,
                r["open_price"],
                r["high_price"],
                r["low_price"],
                r["close_price"],
                r["volume"],
                r["amount"],
                None,
                old,
                "ts_stock_ratio_v1",
            )
        ]
    writes = {}

    class Cursor:
        def __init__(self):
            self.i = 0

        def execute(self, q, p):
            self.mode = ("none", "front", "back")[self.i]
            self.i += 1

        def fetchall(self):
            return observed[self.mode]

        def executemany(self, q, values):
            writes[q.split("INSERT INTO ")[1].split()[0]] = values

        def close(self):
            pass

    class Connection:
        def cursor(self):
            return Cursor()

        def commit(self):
            pass

        def rollback(self):
            pass

        def close(self):
            pass

    monkeypatch.setattr(store, "get_connection", lambda: Connection())
    store._write_stock_ratio_transaction(
        batch.rows_by_mode, old, target, factors, observed
    )
    assert [r[1] for r in writes["trade_stock_daily_bfq"]] == [target.isoformat()]
    assert [r[1] for r in writes["trade_stock_daily_qfq"]] == [target.isoformat()]


def test_stock_ratio_transaction_rejects_erasing_existing_turnover(monkeypatch):
    from decimal import Decimal
    from data_ingestion.tushare_market_provider import _project_stock_from_raw

    day = date(2026, 11, 26)
    raw = {
        "stock_code": "600475.SH",
        "trade_date": day.isoformat(),
        "open_price": Decimal("10"),
        "high_price": Decimal("11"),
        "low_price": Decimal("9"),
        "close_price": Decimal("10"),
        "volume": Decimal("100"),
        "amount": Decimal("1000"),
        "data_source": "tushare",
        "rebuild_source": "ts_stock_daily_v1",
        "pre_close": None,
        "suspend_flag": None,
        "turnover_rate": None,
    }
    factors = {day: Decimal("2")}
    batch = _project_stock_from_raw((raw,), factors, day)
    observed = {
        "none": [
            (
                day,
                Decimal("10"),
                Decimal("11"),
                Decimal("9"),
                Decimal("10"),
                Decimal("100"),
                Decimal("1000"),
                None,
                None,
                "tushare",
                "ts_stock_daily_v1",
            )
        ]
    }
    for mode in ("front", "back"):
        r = batch.rows_by_mode[mode][0]
        observed[mode] = [
            (
                day,
                r["open_price"],
                r["high_price"],
                r["low_price"],
                r["close_price"],
                r["volume"],
                r["amount"],
                Decimal("0.1"),
                day,
                "ts_stock_ratio_v1",
            )
        ]
    monkeypatch.setattr(
        store, "get_connection", lambda: pytest.fail("must reject before connection")
    )
    with pytest.raises(ValueError, match="turnover"):
        store._write_stock_ratio_transaction(
            batch.rows_by_mode, day, day, factors, observed
        )


def test_stock_ratio_factor_revision_changes_only_hfq_when_qfq_is_identical(
    monkeypatch,
):
    from decimal import Decimal
    from data_ingestion.tushare_market_provider import _project_stock_from_raw

    day = date(2026, 11, 26)
    raw = {
        "stock_code": "600475.SH",
        "trade_date": day.isoformat(),
        "open_price": Decimal("10"),
        "high_price": Decimal("11"),
        "low_price": Decimal("9"),
        "close_price": Decimal("10"),
        "volume": Decimal("100"),
        "amount": Decimal("1000"),
        "data_source": "tushare",
        "rebuild_source": "ts_stock_daily_v1",
        "pre_close": None,
        "suspend_flag": None,
        "turnover_rate": None,
    }
    batch = _project_stock_from_raw((raw,), {day: Decimal("2")}, day)
    old = (
        day,
        Decimal("10"),
        Decimal("11"),
        Decimal("9"),
        Decimal("10"),
        Decimal("100"),
        Decimal("1000"),
        None,
        day,
        "ts_stock_ratio_v1",
    )
    observed = {
        "none": [
            (
                day,
                Decimal("10"),
                Decimal("11"),
                Decimal("9"),
                Decimal("10"),
                Decimal("100"),
                Decimal("1000"),
                None,
                None,
                "tushare",
                "ts_stock_daily_v1",
            )
        ],
        "front": [old],
        "back": [old],
    }
    writes = []

    class Cursor:
        def __init__(self):
            self.i = 0

        def execute(self, q, p):
            self.mode = ("none", "front", "back")[self.i]
            self.i += 1

        def fetchall(self):
            return observed[self.mode]

        def executemany(self, q, values):
            writes.append(q.split("INSERT INTO ")[1].split()[0])

        def close(self):
            pass

    class Connection:
        def cursor(self):
            return Cursor()

        def commit(self):
            pass

        def rollback(self):
            pass

        def close(self):
            pass

    monkeypatch.setattr(store, "get_connection", lambda: Connection())
    assert (
        store._write_stock_ratio_transaction(
            batch.rows_by_mode, day, day, {day: Decimal("2")}, observed
        )
        == 1
    )
    assert writes == ["trade_stock_daily_bfq"]


def test_old_static_stock_batch_cannot_replace_migrated_ratio_history():
    day = date(2026, 9, 18)
    rows = _incremental_rows(day.isoformat())
    old = "ts_stk_factor_pro_v1"
    new = "ts_stock_ratio_v1"
    state = [[(day, None, old)], [(day, day, new)], [(day, day, new)]]

    class Cursor:
        def __init__(self):
            self.items = iter(state)

        def execute(self, query, params):
            pass

        def fetchall(self):
            return next(self.items)

    with pytest.raises(ValueError, match="requires_full_reprojection"):
        store._guard_tushare_window(Cursor(), rows, None)


def test_old_static_refresh_cannot_overwrite_migrated_ratio(monkeypatch):
    day = date(2026, 9, 18)
    source = "ts_stk_factor_pro_v1"
    ratio = "ts_stock_ratio_v1"
    state = [
        [(day, None, source, datetime(2026, 9, 18))],
        [(day, day, ratio, datetime(2026, 9, 18))],
        [(day, day, ratio, datetime(2026, 9, 18))],
    ]
    events = []

    class Cursor:
        def __init__(self):
            self.i = 0

        def execute(self, q, p):
            events.append("read")

        def fetchall(self):
            result = state[self.i]
            self.i += 1
            return result

        def executemany(self, *a):
            pytest.fail("must reject before writing")

        def close(self):
            pass

    class Connection:
        def cursor(self):
            return Cursor()

        def commit(self):
            events.append("commit")

        def rollback(self):
            events.append("rollback")

        def close(self):
            pass

    monkeypatch.setattr(store, "get_connection", lambda: Connection())
    with pytest.raises(ValueError, match="requires_full_reprojection"):
        store._write_qfq_refresh_with_increment(
            _incremental_rows(day.isoformat())["front"], [], [], None, state, {}
        )
    assert "rollback" in events and "commit" not in events


def test_stock_ratio_increment_accepts_mixed_raw_and_distinct_bases():
    prior, target = date(2026, 11, 26), date(2026, 11, 30)
    timestamp = datetime(2026, 11, 26)
    state = [
        [(prior, None, "ts_stk_factor_pro_v1", timestamp)],
        [(prior, prior, "ts_stock_ratio_v1", timestamp)],
        [(prior, prior, "ts_stock_ratio_v1", timestamp)],
    ]
    from data_ingestion.tushare_market_provider import _project_stock_from_raw

    raw = _incremental_rows(target.isoformat())["none"][0]
    raw["rebuild_source"] = "ts_stock_daily_v1"
    rows = _project_stock_from_raw((raw,), {target: "2.5"}, target).rows_by_mode
    store._guard_tushare_increment(
        _IncrementalCursor(state),
        rows,
        target,
        prior,
        state,
        stock_factors={prior: "2.5", target: "2.5"},
    )


def test_stock_ratio_increment_rejects_changed_factor():
    prior, target = date(2026, 11, 26), date(2026, 11, 30)
    state = [[(prior, prior, "ts_stock_ratio_v1", datetime(2026, 11, 26))]] * 3
    rows = _incremental_rows(target.isoformat())
    rows["none"][0]["rebuild_source"] = "ts_stock_daily_v1"
    for mode in ("front", "back"):
        rows[mode][0]["rebuild_source"] = "ts_stock_ratio_v1"
    with pytest.raises(ValueError, match="requires_full_reprojection"):
        store._guard_tushare_increment(
            _IncrementalCursor(state),
            rows,
            target,
            prior,
            state,
            stock_factors={prior: "2.5", target: "2.6"},
        )


def test_stock_ratio_short_transaction_preserves_anchor_and_rolls_back(monkeypatch):
    from data_ingestion.tushare_market_provider import _project_stock_from_raw

    prior, target = date(2026, 11, 26), date(2026, 11, 30)
    stamp = datetime(2026, 11, 26)
    state = [
        [(prior, None, "ts_stk_factor_pro_v1", stamp)],
        [(prior, prior, "ts_stock_ratio_v1", stamp)],
        [(prior, prior, "ts_stock_ratio_v1", stamp)],
    ]
    raw = _incremental_rows(target.isoformat())["none"][0]
    raw["rebuild_source"] = "ts_stock_daily_v1"
    rows = _project_stock_from_raw((raw,), {target: "2.5"}, target).rows_by_mode
    events = []

    class Cursor:
        def __init__(self):
            self.i = 0

        def execute(self, query, params):
            assert "DESC LIMIT 1 FOR UPDATE" in query

        def fetchall(self):
            result = state[self.i]
            self.i += 1
            return result

        def executemany(self, sql, values):
            events.append((sql, values))
            return len(values)

        def close(self):
            pass

    class Connection:
        def cursor(self):
            return Cursor()

        def commit(self):
            events.append("commit")

        def rollback(self):
            events.append("rollback")

        def close(self):
            pass

    monkeypatch.setattr(store, "get_connection", Connection)
    assert (
        store._write_projection_batch(
            rows,
            target,
            incremental_state=(prior, state),
            stock_factors={prior: "2.5", target: "2.5"},
        )
        == 3
    )
    assert events[1][1][0][9] == prior
    assert events[2][1][0][9] == target
    assert events[-1] == "commit"
    events.clear()
    state_after = [list(x) for x in state]
    state_after[0] = [(prior, None, "ts_stock_daily_v1", stamp)]
    with pytest.raises(ValueError, match="requires_full_reprojection"):
        store._write_projection_batch(
            rows,
            target,
            incremental_state=(prior, state_after),
            stock_factors={prior: "2.5", target: "2.5"},
        )
    assert events == ["rollback"]

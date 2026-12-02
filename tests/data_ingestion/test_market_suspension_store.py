"""Offline contract tests for sparse daily suspension persistence."""

from dataclasses import fields, is_dataclass
from datetime import date, datetime
from importlib import import_module
import inspect
import json
from pathlib import Path
import sqlite3

import pytest


@pytest.fixture
def sample():
    path = Path(__file__).parents[1] / "fixtures/c02/daily_suspensions.json"
    return json.loads(path.read_text(encoding="utf-8"))


@pytest.fixture
def store():
    return import_module("data_ingestion.market_suspension_store")


def test_fixture_describes_sparse_range_and_adverse_observations(sample):
    assert len(set(sample["ordinary_dates"])) == 20
    assert len(set(sample["confirmed_dates"])) == 2
    assert not set(sample["ordinary_dates"]) & set(sample["confirmed_dates"])
    assert sample["inventory_cases"]["empty"] == dict.fromkeys(("raw", "qfq", "bfq"))
    assert len(set(sample["inventory_cases"]["mismatched"].values())) == 2
    assert len(sample["observations"]["duplicate_response"]) == 2
    assert sample["observations"]["saturated_response_count"] == 5000
    assert sample["price_conflict"]["trade_date"] == sample["target_date"]
    assert sample["concurrent_price"]["trade_date"] == sample["target_date"]


def test_public_value_objects_and_function_signatures_match_contract(store):
    assert is_dataclass(store.ConfirmedSuspension)
    assert [f.name for f in fields(store.ConfirmedSuspension)] == [
        "stock_code",
        "trade_date",
        "source",
        "observed_at",
    ]
    assert is_dataclass(store.SuspensionWriteResult)
    assert [f.name for f in fields(store.SuspensionWriteResult)] == [
        "confirmed_days",
        "unresolved_days",
        "conflict_days",
        "inserted_count",
        "updated_count",
        "unchanged_count",
        "reason",
    ]
    write = inspect.signature(store.persist_confirmed_suspensions)
    assert list(write.parameters) == ["facts", "target_date"]
    assert write.parameters["target_date"].kind is inspect.Parameter.KEYWORD_ONLY
    read = inspect.signature(store.read_confirmed_suspension_dates)
    assert list(read.parameters) == ["codes", "start_date", "end_date"]


def test_empty_inputs_do_not_connect(store, monkeypatch, sample):
    from data_ingestion import db_config

    def fail_connection(*args, **kwargs):
        raise AssertionError("empty input must not connect")

    monkeypatch.setattr(db_config, "get_connection", fail_connection)
    target = date.fromisoformat(sample["target_date"])
    result = store.persist_confirmed_suspensions((), target_date=target)
    assert result.inserted_count == result.updated_count == result.unchanged_count == 0
    assert store.read_confirmed_suspension_dates((), target, target) == {}


def test_read_rejects_inverted_dates_without_connecting(store, monkeypatch, sample):
    from data_ingestion import db_config

    monkeypatch.setattr(
        db_config, "get_connection", lambda: pytest.fail("unexpected connection")
    )
    start = date.fromisoformat(sample["next_date"])
    end = date.fromisoformat(sample["target_date"])
    with pytest.raises(ValueError):
        store.read_confirmed_suspension_dates((sample["stock_code"],), start, end)


@pytest.mark.parametrize(
    "source,observed",
    [
        ("unknown", "2026-11-25T00:00:00+00:00"),
        ("ts_suspend_d_v1", "2026-11-26T12:00:00"),
        ("ts_suspend_d_v1", "2099-01-01T00:00:00+00:00"),
    ],
)
def test_invalid_source_or_observation_time_does_not_connect(
    store, monkeypatch, sample, source, observed
):
    from data_ingestion import db_config

    monkeypatch.setattr(
        db_config, "get_connection", lambda: pytest.fail("unexpected connection")
    )
    fact = store.ConfirmedSuspension(
        stock_code=sample["stock_code"],
        trade_date=date.fromisoformat(sample["target_date"]),
        source=source,
        observed_at=datetime.fromisoformat(observed),
    )
    with pytest.raises(ValueError):
        store.persist_confirmed_suspensions((fact,), target_date=fact.trade_date)


def test_invalid_security_identity_is_rejected_before_connection(
    store, monkeypatch, sample
):
    from data_ingestion import db_config

    monkeypatch.setattr(
        db_config, "get_connection", lambda: pytest.fail("unexpected connection")
    )
    target = date.fromisoformat(sample["target_date"])
    observed = datetime.fromisoformat(sample["observations"]["observed_at"])
    for code in (None, "600519", "600519.XX"):
        with pytest.raises(ValueError):
            store.persist_confirmed_suspensions(
                (store.ConfirmedSuspension(code, target, "ts_suspend_d_v1", observed),),
                target_date=target,
            )


class InventoryCursor:
    """Allow only inventory reads, so any attempted write fails the test."""

    def __init__(self, inventory):
        self.inventory = inventory
        self.result = None

    def execute(self, sql, params=None):
        statement = " ".join(sql.lower().split())
        if not statement.startswith("select "):
            pytest.fail("range rejection attempted a database mutation")
        if "database()" in statement:
            self.result = ("ai_quant_sys_tushare_test",)
        elif "min(" in statement or "order by trade_date asc limit 1" in statement:
            for suffix in ("raw", "qfq", "bfq"):
                if "trade_stock_daily_" + suffix in statement:
                    value = self.inventory[suffix]
                    self.result = (date.fromisoformat(value) if value else None,)
                    break
            else:
                pytest.fail("unexpected inventory query")
        else:
            self.result = None
        return 0

    def fetchone(self):
        return self.result

    def fetchall(self):
        return () if self.result is None else (self.result,)

    def close(self):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()


class InventoryConnection:
    def __init__(self, inventory):
        self.test_cursor = InventoryCursor(inventory)

    def cursor(self, *args, **kwargs):
        return self.test_cursor

    def commit(self):
        pass

    def rollback(self):
        pass

    def close(self):
        pass


def test_physical_database_mismatch_is_rejected_before_inventory(
    store, monkeypatch, sample
):
    from data_ingestion import db_config

    class WrongCursor(InventoryCursor):
        def execute(self, sql, params=None):
            if "DATABASE()" in sql.upper():
                self.result = ("another_database",)
                return 0
            pytest.fail("must stop before reading inventory")

    connection = InventoryConnection(sample["inventory_cases"]["matching"])
    connection.test_cursor = WrongCursor(sample["inventory_cases"]["matching"])
    monkeypatch.setattr(db_config, "get_connection", lambda: connection)
    monkeypatch.setattr(
        db_config,
        "_connection_options",
        lambda: {"database": "ai_quant_sys_tushare_test"},
    )
    target = date.fromisoformat(sample["target_date"])
    fact = store.ConfirmedSuspension(
        sample["stock_code"],
        target,
        "ts_suspend_d_v1",
        datetime.fromisoformat(sample["observations"]["observed_at"]),
    )
    result = store.persist_confirmed_suspensions((fact,), target_date=target)
    assert result.reason == "suspension_store_failed"
    assert result.inserted_count == 0


def test_physical_database_mismatch_is_not_reported_as_empty_read(
    store, monkeypatch, sample
):
    from data_ingestion import db_config

    class WrongCursor(InventoryCursor):
        def execute(self, sql, params=None):
            if "DATABASE()" in sql.upper():
                self.result = ("another_database",)
                return 0
            pytest.fail("must stop before reading evidence")

    connection = InventoryConnection(sample["inventory_cases"]["matching"])
    connection.test_cursor = WrongCursor(sample["inventory_cases"]["matching"])
    monkeypatch.setattr(db_config, "get_connection", lambda: connection)
    monkeypatch.setattr(
        db_config,
        "_connection_options",
        lambda: {"database": "ai_quant_sys_tushare_test"},
    )
    target = date.fromisoformat(sample["target_date"])
    with pytest.raises(RuntimeError, match="suspension_store_failed"):
        store.read_confirmed_suspension_dates((sample["stock_code"],), target, target)


@pytest.mark.parametrize(
    "inventory_name,fact_date,expected_reason",
    [
        ("empty", "target_date", "history_baseline_unavailable"),
        ("mismatched", "target_date", "history_start_mismatch"),
        ("matching", "outside_history", "suspension_date_out_of_range"),
    ],
)
def test_missing_or_inconsistent_baseline_and_outside_range_never_write(
    store, monkeypatch, sample, inventory_name, fact_date, expected_reason
):
    from data_ingestion import db_config

    monkeypatch.setattr(
        db_config,
        "get_connection",
        lambda: InventoryConnection(sample["inventory_cases"][inventory_name]),
    )
    monkeypatch.setattr(
        db_config,
        "_connection_options",
        lambda: {"database": "ai_quant_sys_tushare_test"},
    )
    day = date.fromisoformat(sample[fact_date])
    fact = store.ConfirmedSuspension(
        sample["stock_code"],
        day,
        "ts_suspend_d_v1",
        datetime.fromisoformat(sample["observations"]["observed_at"]),
    )
    result = store.persist_confirmed_suspensions(
        (fact,), target_date=date.fromisoformat(sample["target_date"])
    )
    assert result.reason == expected_reason
    assert day in result.unresolved_days
    assert result.inserted_count == result.updated_count == 0


class SQLiteCursor:
    """Exercise the SQL transaction behavior offline using SQLite storage."""

    def __init__(self, cursor):
        self.cursor = cursor

    def execute(self, sql, params=()):
        self.schema_query = "DATABASE()" in sql.upper()
        if self.schema_query:
            return 0
        self.aggregate_date = "MIN(trade_date)" in sql
        sql = sql.replace("%s", "?").replace(" FOR UPDATE", "")
        return self.cursor.execute(sql, params)

    def fetchone(self):
        if self.schema_query:
            return ("ai_quant_sys_tushare_test",)
        row = self.cursor.fetchone()
        if self.aggregate_date and row and isinstance(row[0], str):
            return (date.fromisoformat(row[0]),)
        return row

    def fetchall(self):
        return self.cursor.fetchall()


class SQLiteConnection:
    def __init__(self, path):
        self.connection = sqlite3.connect(path, detect_types=sqlite3.PARSE_DECLTYPES)

    def cursor(self):
        return SQLiteCursor(self.connection.cursor())

    def commit(self):
        self.connection.commit()

    def rollback(self):
        self.connection.rollback()

    def close(self):
        self.connection.close()


@pytest.fixture
def local_database(tmp_path, monkeypatch, sample):
    from data_ingestion import db_config

    path = tmp_path / "suspensions.sqlite"
    conn = sqlite3.connect(path, detect_types=sqlite3.PARSE_DECLTYPES)
    for suffix in ("raw", "qfq", "bfq"):
        conn.execute(
            f"CREATE TABLE trade_stock_daily_{suffix} "
            "(stock_code TEXT, trade_date DATE, close_price TEXT, "
            "open_price TEXT DEFAULT '10', high_price TEXT DEFAULT '11', "
            "low_price TEXT DEFAULT '9', volume TEXT DEFAULT '100', amount TEXT DEFAULT '1000', "
            "PRIMARY KEY(stock_code, trade_date))"
        )
        conn.execute(
            f"INSERT INTO trade_stock_daily_{suffix} (stock_code,trade_date,close_price) VALUES (?, ?, ?)",
            (sample["stock_code"], sample["history_start"], "10"),
        )
    conn.execute(
        "CREATE TABLE trade_security_daily_suspension "
        "(stock_code TEXT, trade_date DATE, evidence_status TEXT, evidence_source TEXT, "
        "first_confirmed_at TIMESTAMP, last_observed_at TIMESTAMP, resolution_reason TEXT, "
        "PRIMARY KEY(stock_code, trade_date))"
    )
    conn.commit()
    conn.close()
    monkeypatch.setattr(db_config, "get_connection", lambda: SQLiteConnection(path))
    monkeypatch.setattr(
        db_config,
        "_connection_options",
        lambda: {"database": "ai_quant_sys_tushare_test"},
    )
    return path


def test_two_confirmed_days_persist_idempotently_without_price_rows(
    store, sample, local_database
):
    observed = datetime.fromisoformat(sample["observations"]["observed_at"])
    facts = tuple(
        store.ConfirmedSuspension(
            sample["stock_code"], date.fromisoformat(day), "ts_suspend_d_v1", observed
        )
        for day in sample["confirmed_dates"]
    )
    target = date.fromisoformat(sample["target_date"])
    first = store.persist_confirmed_suspensions(facts, target_date=target)
    assert first.inserted_count == 2
    for _ in range(3):
        retry = store.persist_confirmed_suspensions(facts, target_date=target)
        assert (retry.inserted_count, retry.updated_count, retry.unchanged_count) == (
            0,
            0,
            2,
        )
    assert store.read_confirmed_suspension_dates(
        (sample["stock_code"],), date.fromisoformat(sample["history_start"]), target
    ) == {sample["stock_code"]: frozenset(f.trade_date for f in facts)}
    with sqlite3.connect(local_database) as connection:
        assert (
            connection.execute(
                "SELECT COUNT(*) FROM trade_security_daily_suspension"
            ).fetchone()[0]
            == 2
        )
        for suffix in ("raw", "qfq", "bfq"):
            assert (
                connection.execute(
                    f"SELECT COUNT(*) FROM trade_stock_daily_{suffix}"
                ).fetchone()[0]
                == 1
            )


def test_newer_confirmation_counts_update_per_key_and_preserves_first_time(
    store, sample, local_database
):
    from datetime import timedelta

    target = date.fromisoformat(sample["target_date"])
    observed = datetime.fromisoformat(sample["observations"]["observed_at"])
    initial = store.ConfirmedSuspension(
        sample["stock_code"], target, "ts_suspend_d_v1", observed
    )
    later = store.ConfirmedSuspension(
        sample["stock_code"], target, "ts_suspend_d_v1", observed + timedelta(minutes=1)
    )
    assert (
        store.persist_confirmed_suspensions(
            (initial,), target_date=target
        ).inserted_count
        == 1
    )
    result = store.persist_confirmed_suspensions((later,), target_date=target)
    assert (result.inserted_count, result.updated_count, result.unchanged_count) == (
        0,
        1,
        0,
    )
    with sqlite3.connect(local_database) as connection:
        first, last = connection.execute(
            "SELECT first_confirmed_at,last_observed_at FROM trade_security_daily_suspension"
        ).fetchone()
    assert first == "2026-11-25 00:00:00"
    assert last == "2026-11-25 00:01:00"


def test_later_price_disqualifies_previously_confirmed_suspension(
    store, sample, local_database
):
    target = date.fromisoformat(sample["target_date"])
    fact = store.ConfirmedSuspension(
        sample["stock_code"],
        target,
        "ts_suspend_d_v1",
        datetime.fromisoformat(sample["observations"]["observed_at"]),
    )
    assert (
        store.persist_confirmed_suspensions((fact,), target_date=target).inserted_count
        == 1
    )
    with sqlite3.connect(local_database) as connection:
        connection.execute(
            "INSERT INTO trade_stock_daily_qfq (stock_code,trade_date,close_price) VALUES (?, ?, ?)",
            (sample["stock_code"], target, "10"),
        )
    assert store.read_confirmed_suspension_dates(
        (sample["stock_code"],), target, target
    ) == {sample["stock_code"]: frozenset()}
    result = store.persist_confirmed_suspensions((fact,), target_date=target)
    assert result.conflict_days == (target,)
    with sqlite3.connect(local_database) as connection:
        assert (
            connection.execute(
                "SELECT evidence_status FROM trade_security_daily_suspension"
            ).fetchone()[0]
            == "conflict"
        )


def test_write_failure_rolls_back_all_days_for_security(store, sample, local_database):
    observed = datetime.fromisoformat(sample["observations"]["observed_at"])
    facts = tuple(
        store.ConfirmedSuspension(
            sample["stock_code"], date.fromisoformat(day), "ts_suspend_d_v1", observed
        )
        for day in sample["confirmed_dates"]
    )
    with sqlite3.connect(local_database) as connection:
        connection.execute(
            "CREATE TRIGGER fail_second BEFORE INSERT ON trade_security_daily_suspension "
            "WHEN NEW.trade_date = '2026-11-26' BEGIN SELECT RAISE(FAIL, 'injected'); END"
        )
    result = store.persist_confirmed_suspensions(
        facts, target_date=date.fromisoformat(sample["target_date"])
    )
    assert result.reason == "suspension_store_failed"
    assert result.inserted_count == 0
    assert set(result.unresolved_days) == {fact.trade_date for fact in facts}
    with sqlite3.connect(local_database) as connection:
        assert (
            connection.execute(
                "SELECT COUNT(*) FROM trade_security_daily_suspension"
            ).fetchone()[0]
            == 0
        )


def test_failed_security_does_not_rollback_another_security(
    store, sample, local_database
):
    observed = datetime.fromisoformat(sample["observations"]["observed_at"])
    target = date.fromisoformat(sample["target_date"])
    other = "000001.SZ"
    with sqlite3.connect(local_database) as connection:
        for suffix in ("raw", "qfq", "bfq"):
            connection.execute(
                f"INSERT INTO trade_stock_daily_{suffix} (stock_code,trade_date,close_price) VALUES (?, ?, ?)",
                (other, sample["history_start"], "10"),
            )
        connection.execute(
            "CREATE TRIGGER fail_one BEFORE INSERT ON trade_security_daily_suspension WHEN NEW.stock_code='600519.SH' BEGIN SELECT RAISE(FAIL, 'injected'); END"
        )
    facts = tuple(
        store.ConfirmedSuspension(code, target, "ts_suspend_d_v1", observed)
        for code in (sample["stock_code"], other)
    )
    result = store.persist_confirmed_suspensions(facts, target_date=target)
    assert result.inserted_count == 1
    assert result.reason == "suspension_store_failed"
    with sqlite3.connect(local_database) as connection:
        assert connection.execute(
            "SELECT stock_code FROM trade_security_daily_suspension"
        ).fetchall() == [(other,)]


def test_first_price_day_with_valid_bar_is_not_added_as_suspension(
    store, sample, local_database
):
    start = date.fromisoformat(sample["history_start"])
    fact = store.ConfirmedSuspension(
        sample["stock_code"],
        start,
        "ts_suspend_d_v1",
        datetime.fromisoformat(sample["observations"]["observed_at"]),
    )
    result = store.persist_confirmed_suspensions(
        (fact,), target_date=date.fromisoformat(sample["target_date"])
    )
    assert result.inserted_count == 0
    assert result.conflict_days == (start,)
    with sqlite3.connect(local_database) as connection:
        assert (
            connection.execute(
                "SELECT COUNT(*) FROM trade_security_daily_suspension"
            ).fetchone()[0]
            == 0
        )


def test_read_groups_inventory_and_price_checks_for_many_codes(
    store, monkeypatch, tmp_path
):
    from data_ingestion import db_config

    path = tmp_path / "many.sqlite"
    codes = tuple(f"{index:06d}.SZ" for index in range(1, 101))
    with sqlite3.connect(path) as connection:
        for suffix in ("raw", "qfq", "bfq"):
            connection.execute(
                f"CREATE TABLE trade_stock_daily_{suffix} (stock_code TEXT, trade_date DATE, open_price TEXT DEFAULT '10', high_price TEXT DEFAULT '11', low_price TEXT DEFAULT '9', close_price TEXT DEFAULT '10', volume TEXT DEFAULT '100', amount TEXT DEFAULT '1000')"
            )
            connection.executemany(
                f"INSERT INTO trade_stock_daily_{suffix} (stock_code,trade_date) VALUES (?, ?)",
                [(code, "2021-11-26") for code in codes],
            )
        connection.execute(
            "CREATE TABLE trade_security_daily_suspension (stock_code TEXT, trade_date DATE, evidence_status TEXT)"
        )
        connection.executemany(
            "INSERT INTO trade_security_daily_suspension VALUES (?, ?, 'confirmed')",
            [(code, "2026-11-26") for code in codes],
        )

    queries = []

    class CountingCursor(SQLiteCursor):
        def execute(self, sql, params=()):
            queries.append(sql)
            return super().execute(sql, params)

    class CountingConnection(SQLiteConnection):
        def cursor(self):
            return CountingCursor(self.connection.cursor())

    monkeypatch.setattr(db_config, "get_connection", lambda: CountingConnection(path))
    monkeypatch.setattr(
        db_config,
        "_connection_options",
        lambda: {"database": "ai_quant_sys_tushare_test"},
    )
    result = store.read_confirmed_suspension_dates(
        codes, date(2026, 11, 26), date(2026, 11, 26)
    )
    assert all(result[code] == frozenset({date(2026, 11, 26)}) for code in codes)
    assert len(queries) <= 8  # One identity check plus seven grouped reads.


@pytest.mark.parametrize("has_fact", [False, True])
def test_read_checks_prices_only_for_existing_suspension_keys(
    store, sample, local_database, monkeypatch, has_fact
):
    from data_ingestion import db_config

    target = date.fromisoformat(sample["target_date"])
    code = sample["stock_code"]
    if has_fact:
        fact = store.ConfirmedSuspension(
            code,
            target,
            "ts_suspend_d_v1",
            datetime.fromisoformat(sample["observations"]["observed_at"]),
        )
        store.persist_confirmed_suspensions((fact,), target_date=target)
    price_queries = []

    class Cursor(SQLiteCursor):
        def execute(self, sql, params=()):
            if "open_price,high_price" in sql:
                price_queries.append((sql, params))
                assert has_fact, "no status facts means no price reads"
                assert "trade_date BETWEEN" not in sql, (
                    "price reads must use exact fact keys"
                )
                assert tuple(params) == (code, target)
            return super().execute(sql, params)

    class Connection(SQLiteConnection):
        def cursor(self):
            return Cursor(self.connection.cursor())

    monkeypatch.setattr(db_config, "get_connection", lambda: Connection(local_database))
    result = store.read_confirmed_suspension_dates(
        (code,), date.fromisoformat(sample["history_start"]), target
    )
    assert result == {code: frozenset({target}) if has_fact else frozenset()}
    assert len(price_queries) == (3 if has_fact else 0)


def test_older_observation_cannot_replace_newer_conflict(store, sample, local_database):
    target = date.fromisoformat(sample["target_date"])
    newer = datetime.fromisoformat(sample["observations"]["observed_at"])
    older = datetime.fromisoformat(sample["observations"]["older_observed_at"])
    fact = store.ConfirmedSuspension(
        sample["stock_code"], target, "ts_suspend_d_v1", newer
    )
    assert (
        store.persist_confirmed_suspensions((fact,), target_date=target).inserted_count
        == 1
    )
    with sqlite3.connect(local_database) as connection:
        connection.execute(
            "UPDATE trade_security_daily_suspension SET evidence_status='conflict', resolution_reason='price_evidence_conflict'"
        )
    old_fact = store.ConfirmedSuspension(
        sample["stock_code"], target, "ts_suspend_d_v1", older
    )
    result = store.persist_confirmed_suspensions((old_fact,), target_date=target)
    assert result.reason == "suspension_evidence_conflict"
    assert result.updated_count == 0
    with sqlite3.connect(local_database) as connection:
        assert (
            connection.execute(
                "SELECT evidence_status FROM trade_security_daily_suspension"
            ).fetchone()[0]
            == "conflict"
        )


def test_invalid_price_row_does_not_falsely_conflict(store, sample, local_database):
    target = date.fromisoformat(sample["target_date"])
    with sqlite3.connect(local_database) as connection:
        connection.execute(
            "INSERT INTO trade_stock_daily_raw (stock_code,trade_date,close_price) VALUES (?, ?, ?)",
            (sample["stock_code"], target, "0"),
        )
    fact = store.ConfirmedSuspension(
        sample["stock_code"],
        target,
        "ts_suspend_d_v1",
        datetime.fromisoformat(sample["observations"]["observed_at"]),
    )
    result = store.persist_confirmed_suspensions((fact,), target_date=target)
    assert result.inserted_count == 1
    assert store.read_confirmed_suspension_dates(
        (sample["stock_code"],), target, target
    ) == {sample["stock_code"]: frozenset({target})}


def test_observation_preserves_explicit_same_day_reversal_without_extra_requests(
    store, monkeypatch, sample
):
    from data_ingestion import market_universe

    calls = []
    observations = sample["observations"]

    def reference(transport, api, params, fields):
        calls.append((api, params, fields))
        return [observations["resumed"]]

    monkeypatch.setattr(market_universe, "_reference_rows", reference)
    target = date.fromisoformat(sample["target_date"])
    result = store._observe_suspensions(
        object(), code=sample["stock_code"], days=(target,)
    )
    assert result.confirmed == frozenset()
    assert result.reversed_days == frozenset({target})
    assert len(calls) == 1


def test_empty_observation_never_means_reversal(store, monkeypatch, sample):
    from data_ingestion import market_universe

    monkeypatch.setattr(market_universe, "_reference_rows", lambda *args: [])
    target = date.fromisoformat(sample["target_date"])
    result = store._observe_suspensions(
        object(), code=sample["stock_code"], days=(target,)
    )
    assert not result.confirmed and not result.reversed_days


def test_missing_source_record_does_not_revoke_existing_confirmation(
    store, monkeypatch, sample, local_database
):
    from data_ingestion import market_universe, market_update

    day = date.fromisoformat(sample["target_date"])
    fact = store.ConfirmedSuspension(
        sample["stock_code"],
        day,
        "ts_suspend_d_v1",
        datetime.fromisoformat(sample["observations"]["observed_at"]),
    )
    store.persist_confirmed_suspensions((fact,), target_date=day)
    monkeypatch.setattr(market_universe, "_reference_rows", lambda *args: [])
    assert not market_update._observe_and_reconcile_suspensions(
        object(), sample["stock_code"], (day,)
    )
    assert store.read_confirmed_suspension_dates((sample["stock_code"],), day, day) == {
        sample["stock_code"]: frozenset({day})
    }


def test_market_s_filtered_absence_does_not_revoke_confirmation(
    store, monkeypatch, sample, local_database
):
    from data_ingestion import market_universe

    day = date.fromisoformat(sample["target_date"])
    code = sample["stock_code"]
    fact = store.ConfirmedSuspension(
        code,
        day,
        "ts_suspend_d_v1",
        datetime.fromisoformat(sample["observations"]["observed_at"]),
    )
    store.persist_confirmed_suspensions((fact,), target_date=day)
    calls = []

    def reference(transport, api, params, fields):
        calls.append((api, params))
        return []

    monkeypatch.setattr(market_universe, "_reference_rows", reference)
    assert market_universe._suspended_codes(object(), day) == set()
    assert calls == [
        ("suspend_d", {"trade_date": day.strftime("%Y%m%d"), "suspend_type": "S"})
    ]
    assert store.read_confirmed_suspension_dates((code,), day, day) == {
        code: frozenset({day})
    }


@pytest.mark.parametrize("response", ["rate_limit", "saturated"])
def test_incomplete_source_response_never_revokes_existing_confirmation(
    store, monkeypatch, sample, local_database, response
):
    from data_ingestion import market_universe, market_update

    day = date.fromisoformat(sample["target_date"])
    fact = store.ConfirmedSuspension(
        sample["stock_code"],
        day,
        "ts_suspend_d_v1",
        datetime.fromisoformat(sample["observations"]["observed_at"]),
    )
    store.persist_confirmed_suspensions((fact,), target_date=day)

    def reference(*args):
        if response == "rate_limit":
            raise RuntimeError("rate_limited")
        return [sample["observations"]["confirmed"]] * 5000

    monkeypatch.setattr(market_universe, "_reference_rows", reference)
    with pytest.raises((RuntimeError, ValueError)):
        market_update._observe_and_reconcile_suspensions(
            object(), sample["stock_code"], (day,)
        )
    assert store.read_confirmed_suspension_dates((sample["stock_code"],), day, day) == {
        sample["stock_code"]: frozenset({day})
    }


def test_reversal_on_one_day_keeps_other_day_confirmed(
    store, monkeypatch, sample, local_database
):
    from data_ingestion import market_universe, market_update

    first, second = sorted(
        date.fromisoformat(value) for value in sample["confirmed_dates"]
    )
    observed = datetime.fromisoformat(sample["observations"]["observed_at"])
    facts = tuple(
        store.ConfirmedSuspension(
            sample["stock_code"], day, "ts_suspend_d_v1", observed
        )
        for day in (first, second)
    )
    store.persist_confirmed_suspensions(facts, target_date=second)
    row = {
        "ts_code": sample["stock_code"],
        "trade_date": second.strftime("%Y%m%d"),
        "suspend_timing": None,
        "suspend_type": "R",
    }
    monkeypatch.setattr(market_universe, "_reference_rows", lambda *args: [row])
    market_update._observe_and_reconcile_suspensions(
        object(), sample["stock_code"], (first, second)
    )
    assert store.read_confirmed_suspension_dates(
        (sample["stock_code"],), first, second
    ) == {sample["stock_code"]: frozenset({first})}


def test_source_rate_limit_does_not_create_or_revoke_observations(
    store, monkeypatch, sample
):
    from data_ingestion import market_universe

    def fail(*args):
        raise RuntimeError("rate_limited")

    monkeypatch.setattr(market_universe, "_reference_rows", fail)
    target = date.fromisoformat(sample["target_date"])
    with pytest.raises(RuntimeError, match="rate_limited"):
        store._observe_suspensions(object(), code=sample["stock_code"], days=(target,))


@pytest.mark.parametrize("observation", ["wrong_code", "wrong_date"])
def test_observation_rejects_wrong_identity_or_date(
    store, monkeypatch, sample, observation
):
    from data_ingestion import market_universe

    row = sample["observations"][observation]
    monkeypatch.setattr(market_universe, "_reference_rows", lambda *args: [row])
    with pytest.raises(ValueError):
        store._observe_suspensions(
            object(),
            code=sample["stock_code"],
            days=(date.fromisoformat(sample["target_date"]),),
        )


@pytest.mark.parametrize(
    "observation,confirmed", [("confirmed", True), ("intraday", False)]
)
def test_only_full_day_source_observation_is_confirmed(
    store, monkeypatch, sample, observation, confirmed
):
    from data_ingestion import market_universe

    row = sample["observations"][observation]
    monkeypatch.setattr(market_universe, "_reference_rows", lambda *args: [row])
    target = date.fromisoformat(sample["target_date"])
    result = store._observe_suspensions(
        object(), code=sample["stock_code"], days=(target,)
    )
    assert (target in result.confirmed) is confirmed
    assert (target in result.reversed_days) is (not confirmed)


def test_reversal_only_updates_existing_fact_and_preserves_first_time(
    store, sample, local_database
):
    from datetime import timedelta

    target = date.fromisoformat(sample["target_date"])
    observed = datetime.fromisoformat(sample["observations"]["observed_at"])
    fact = store.ConfirmedSuspension(
        sample["stock_code"], target, "ts_suspend_d_v1", observed
    )
    assert (
        store.persist_confirmed_suspensions((fact,), target_date=target).inserted_count
        == 1
    )
    store._apply_reversals(
        sample["stock_code"], (target,), observed + timedelta(minutes=1)
    )
    with sqlite3.connect(local_database) as connection:
        status, first = connection.execute(
            "SELECT evidence_status,first_confirmed_at FROM trade_security_daily_suspension"
        ).fetchone()
        assert status == "revoked"
        assert first == "2026-11-25 00:00:00"
    assert store.read_confirmed_suspension_dates(
        (sample["stock_code"],), target, target
    ) == {sample["stock_code"]: frozenset()}


def test_gap_reappears_after_explicit_reversal(
    store, sample, local_database, monkeypatch
):
    from datetime import timedelta
    from data_ingestion import market_gap

    target = date.fromisoformat(sample["target_date"])
    observed = datetime.fromisoformat(sample["observations"]["observed_at"])
    code = sample["stock_code"]
    fact = store.ConfirmedSuspension(code, target, "ts_suspend_d_v1", observed)
    store.persist_confirmed_suspensions((fact,), target_date=target)

    def query(sql, params=None):
        if "MAX(trade_date)" in sql:
            return [{"prior_date": date.fromisoformat(sample["history_start"])}]
        if " UNION " in sql:
            return [{"stock_code": code}]
        return []

    monkeypatch.setattr(market_gap, "execute_query", query)
    assert market_gap.find_missing_market_codes(target)[1] == []
    store._apply_reversals(code, (target,), observed + timedelta(minutes=1))
    assert market_gap.find_missing_market_codes(target)[1] == [code]


def test_delayed_positive_observation_cannot_undo_newer_reversal(
    store, sample, local_database
):
    from datetime import timedelta
    from data_ingestion import market_update

    target = date.fromisoformat(sample["target_date"])
    observed = datetime.fromisoformat(sample["observations"]["observed_at"])
    initial = store.ConfirmedSuspension(
        sample["stock_code"], target, "ts_suspend_d_v1", observed
    )
    store.persist_confirmed_suspensions((initial,), target_date=target)
    earlier = observed + timedelta(minutes=1)
    audit = {}
    market_update._record_suspension_observations(
        audit, market_update._ObservedSuspensionDays((target,), earlier)
    )
    store._apply_reversals(
        sample["stock_code"], (target,), observed + timedelta(minutes=2)
    )
    assert not market_update._persist_suspension_days(
        sample["stock_code"], (target,), target, audit
    )
    with sqlite3.connect(local_database) as connection:
        assert connection.execute(
            "SELECT evidence_status FROM trade_security_daily_suspension"
        ).fetchone() == ("revoked",)


def test_equal_time_conflicting_reversal_is_rejected(store, sample, local_database):
    target = date.fromisoformat(sample["target_date"])
    observed = datetime.fromisoformat(sample["observations"]["observed_at"])
    fact = store.ConfirmedSuspension(
        sample["stock_code"], target, "ts_suspend_d_v1", observed
    )
    assert (
        store.persist_confirmed_suspensions((fact,), target_date=target).inserted_count
        == 1
    )
    with pytest.raises(ValueError, match="suspension_evidence_conflict"):
        store._apply_reversals(sample["stock_code"], (target,), observed)
    assert store.read_confirmed_suspension_dates(
        (sample["stock_code"],), target, target
    )[sample["stock_code"]] == frozenset({target})


def test_ambiguous_or_saturated_observation_is_rejected(store, monkeypatch, sample):
    from data_ingestion import market_universe

    target = date.fromisoformat(sample["target_date"])
    duplicate = sample["observations"]["duplicate_response"]
    for rows in (duplicate, duplicate * 2500):
        monkeypatch.setattr(market_universe, "_reference_rows", lambda *args: rows)
        with pytest.raises(ValueError):
            store._observe_suspensions(
                object(), code=sample["stock_code"], days=(target,)
            )


def test_reversal_never_creates_a_record_and_old_reversal_does_not_win(
    store, sample, local_database
):
    target = date.fromisoformat(sample["target_date"])
    observed = datetime.fromisoformat(sample["observations"]["observed_at"])
    older = datetime.fromisoformat(sample["observations"]["older_observed_at"])
    store._apply_reversals(sample["stock_code"], (target,), observed)
    with sqlite3.connect(local_database) as connection:
        assert (
            connection.execute(
                "SELECT COUNT(*) FROM trade_security_daily_suspension"
            ).fetchone()[0]
            == 0
        )
    fact = store.ConfirmedSuspension(
        sample["stock_code"], target, "ts_suspend_d_v1", observed
    )
    assert (
        store.persist_confirmed_suspensions((fact,), target_date=target).inserted_count
        == 1
    )
    store._apply_reversals(sample["stock_code"], (target,), older)
    assert store.read_confirmed_suspension_dates(
        (sample["stock_code"],), target, target
    )[sample["stock_code"]] == frozenset({target})


def test_reversal_database_error_is_redacted(store, monkeypatch):
    from datetime import timezone
    from data_ingestion import db_config

    def fail():
        raise RuntimeError("secret-connection-string")

    monkeypatch.setattr(db_config, "get_connection", fail)
    with pytest.raises(RuntimeError, match="suspension_store_failed") as error:
        store._apply_reversals(
            "600519.SH", (date(2026, 9, 18),), datetime.now(timezone.utc)
        )
    assert "secret-connection-string" not in str(error.value)


def test_read_missing_table_fails_closed_and_redacts_details(
    store, monkeypatch, local_database, sample
):
    with sqlite3.connect(local_database) as connection:
        connection.execute("DROP TABLE trade_security_daily_suspension")
    target = date.fromisoformat(sample["target_date"])
    with pytest.raises(RuntimeError, match="suspension_store_failed") as error:
        store.read_confirmed_suspension_dates((sample["stock_code"],), target, target)
    assert "no such table" not in str(error.value)

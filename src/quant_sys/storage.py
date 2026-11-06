"""Immutable market releases backed by SQLite for offline data-layer verification.

The separate MySQL DDL is a proposed target schema; no MySQL runtime backend or
connection is claimed here.
"""

import hashlib
import json
import sqlite3
from contextlib import contextmanager
from dataclasses import asdict, dataclass
from datetime import date, datetime, timezone
from decimal import Decimal
from uuid import uuid4

from quant_sys.market import CanonicalBar


class StorageError(ValueError):
    """Safe, stable storage error without driver/request details."""


@dataclass(frozen=True)
class StorageQualityReport:
    expected: int
    obtained: int
    missing: tuple[str, ...]
    issues: tuple[str, ...]
    excluded: int

    @property
    def complete(self):
        return self.expected > 0 and not self.missing and not self.issues


@dataclass(frozen=True)
class Release:
    release_id: str
    batch_id: str
    scope: str
    parent_release: str | None
    content_hash: str
    provenance: dict


@dataclass(frozen=True)
class WindowBatch:
    release_id: str
    rows: dict[str, tuple[CanonicalBar, ...]]
    skipped: dict[str, str]


def _json(value):
    def encode(item):
        if isinstance(item, (Decimal, date, datetime)):
            return str(item)
        raise TypeError("unsupported stored value")

    return json.dumps(value, default=encode, sort_keys=True, separators=(",", ":"), allow_nan=False)


def _hash(value):
    return hashlib.sha256(value.encode()).hexdigest()


def _bar(payload):
    row = json.loads(payload)
    for field in ("trade_date", "adjustment_anchor"):
        row[field] = date.fromisoformat(row[field])
    for field in (
        "open_price",
        "high_price",
        "low_price",
        "close_price",
        "volume",
        "amount",
        "turnover_rate",
    ):
        if row[field] is not None:
            row[field] = Decimal(row[field])
    return CanonicalBar(**row)


_SCHEMA = """
CREATE TABLE IF NOT EXISTS qs_batches (
 batch_id TEXT PRIMARY KEY, scope TEXT NOT NULL, request_key TEXT NOT NULL,
 spec TEXT NOT NULL, state TEXT NOT NULL, quality TEXT,
 UNIQUE(scope, request_key));
CREATE TABLE IF NOT EXISTS qs_bars (
 batch_id TEXT NOT NULL REFERENCES qs_batches(batch_id), stock_code TEXT NOT NULL,
 trade_date TEXT NOT NULL, mode TEXT NOT NULL, payload TEXT NOT NULL,
 PRIMARY KEY(batch_id,stock_code,trade_date,mode));
CREATE TABLE IF NOT EXISTS qs_exclusions (
 batch_id TEXT NOT NULL REFERENCES qs_batches(batch_id), stock_code TEXT NOT NULL,
 trade_date TEXT NOT NULL, reason TEXT NOT NULL, evidence TEXT NOT NULL,
 PRIMARY KEY(batch_id,stock_code,trade_date));
CREATE TABLE IF NOT EXISTS qs_checkpoints (
 batch_id TEXT NOT NULL REFERENCES qs_batches(batch_id), shard TEXT NOT NULL,
 cursor TEXT NOT NULL, revision INTEGER NOT NULL, PRIMARY KEY(batch_id,shard));
CREATE TABLE IF NOT EXISTS qs_releases (
 release_id TEXT PRIMARY KEY, batch_id TEXT NOT NULL UNIQUE REFERENCES qs_batches(batch_id),
 scope TEXT NOT NULL, parent_release TEXT, content_hash TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS qs_current (scope TEXT PRIMARY KEY, release_id TEXT);
CREATE TABLE IF NOT EXISTS qs_events (
 event_id TEXT PRIMARY KEY, scope TEXT NOT NULL, action TEXT NOT NULL,
 release_id TEXT NOT NULL, previous_id TEXT, created_at TEXT NOT NULL);
"""


class SQLiteReleaseStore:
    def __init__(self, path):
        self.db = sqlite3.connect(path, isolation_level=None, timeout=30)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA foreign_keys=ON")
        self.db.executescript(_SCHEMA)

    def close(self):
        self.db.close()

    @contextmanager
    def _transaction(self):
        self.db.execute("BEGIN IMMEDIATE")
        try:
            yield
            self.db.commit()
        except Exception:
            self.db.rollback()
            raise

    def _batch(self, batch_id):
        row = self.db.execute("SELECT * FROM qs_batches WHERE batch_id=?", (batch_id,)).fetchone()
        if row is None:
            raise StorageError("unknown_batch")
        return row

    def _mutable(self, batch_id):
        row = self._batch(batch_id)
        if row["state"] == "published":
            raise StorageError("immutable_batch")
        return row

    def create_batch(self, idempotency_key, scope, expected_keys, provenance):
        keys = sorted({(code, day.isoformat()) for code, day in expected_keys})
        required = {"provider", "interface", "fetched_at", "available_at", "availability_basis"}
        if not scope or not idempotency_key or not keys or not required <= provenance.keys():
            raise StorageError("invalid_batch_spec")
        try:
            for name in ("fetched_at", "available_at"):
                value = provenance[name]
                if value is not None and datetime.fromisoformat(str(value)).utcoffset() is None:
                    raise ValueError
            if provenance["availability_basis"] not in ("unknown", "first_observed", "provider"):
                raise ValueError
            if (provenance["available_at"] is None) != (
                provenance["availability_basis"] == "unknown"
            ):
                raise ValueError
            if (
                not provenance["fetched_at"]
                or not provenance["provider"]
                or not provenance["interface"]
            ):
                raise ValueError
        except (ValueError, TypeError):
            raise StorageError("invalid_provenance") from None
        spec = _json({"expected_keys": keys, "provenance": provenance})
        with self._transaction():
            row = self.db.execute(
                "SELECT * FROM qs_batches WHERE scope=? AND request_key=?", (scope, idempotency_key)
            ).fetchone()
            if row:
                if row["spec"] != spec:
                    raise StorageError("idempotency_conflict")
                return row["batch_id"]
            bid = uuid4().hex
            if (
                self.db.execute("SELECT scope FROM qs_current WHERE scope=?", (scope,)).fetchone()
                is None
            ):
                self.db.execute("INSERT INTO qs_current VALUES (?,NULL)", (scope,))
            self.db.execute(
                "INSERT INTO qs_batches VALUES (?,?,?,?,?,NULL)",
                (bid, scope, idempotency_key, spec, "staged"),
            )
            return bid

    def stage(self, batch_id, bars):
        with self._transaction():
            self._mutable(batch_id)
            for bar in bars:
                payload = _json(asdict(bar))
                _bar(payload)
                key = (batch_id, bar.stock_code, bar.trade_date.isoformat(), bar.price_mode)
                previous = self.db.execute(
                    "SELECT payload FROM qs_bars WHERE batch_id=? AND stock_code=? AND trade_date=? AND mode=?",
                    key,
                ).fetchone()
                if previous:
                    if previous["payload"] != payload:
                        raise StorageError("canonical_key_conflict")
                else:
                    self.db.execute("INSERT INTO qs_bars VALUES (?,?,?,?,?)", (*key, payload))
            self.db.execute(
                "UPDATE qs_batches SET state='staged',quality=NULL WHERE batch_id=?", (batch_id,)
            )

    def exclude(self, batch_id, key, reason, evidence):
        if not reason or not evidence:
            raise StorageError("exclusion_requires_evidence")
        with self._transaction():
            row = self._mutable(batch_id)
            code, day = key
            if [code, day.isoformat()] not in json.loads(row["spec"])["expected_keys"]:
                raise StorageError("unexpected_exclusion")
            args = (batch_id, code, day.isoformat())
            old = self.db.execute(
                "SELECT * FROM qs_exclusions WHERE batch_id=? AND stock_code=? AND trade_date=?",
                args,
            ).fetchone()
            if old:
                if (old["reason"], old["evidence"]) != (reason, evidence):
                    raise StorageError("exclusion_conflict")
            else:
                self.db.execute(
                    "INSERT INTO qs_exclusions VALUES (?,?,?,?,?)", (*args, reason, evidence)
                )
            self.db.execute(
                "UPDATE qs_batches SET state='staged',quality=NULL WHERE batch_id=?", (batch_id,)
            )

    def checkpoint(self, batch_id, shard):
        self._batch(batch_id)
        row = self.db.execute(
            "SELECT cursor,revision FROM qs_checkpoints WHERE batch_id=? AND shard=?",
            (batch_id, shard),
        ).fetchone()
        return (row["cursor"], row["revision"]) if row else None

    def save_checkpoint(self, batch_id, shard, cursor, *, expected_revision):
        with self._transaction():
            self._mutable(batch_id)
            current = self.checkpoint(batch_id, shard)
            revision = current[1] if current else 0
            if revision != expected_revision:
                raise StorageError("checkpoint_conflict")
            if current:
                self.db.execute(
                    "UPDATE qs_checkpoints SET cursor=?,revision=? WHERE batch_id=? AND shard=?",
                    (cursor, revision + 1, batch_id, shard),
                )
            else:
                self.db.execute(
                    "INSERT INTO qs_checkpoints VALUES (?,?,?,?)", (batch_id, shard, cursor, 1)
                )
            return revision + 1

    def load_shard(self, batch_id, shard_id):
        checkpoint = self.checkpoint(batch_id, shard_id)
        return json.loads(checkpoint[0]) if checkpoint else None

    def save_shard(self, batch_id, shard_id, payload):
        current = self.checkpoint(batch_id, shard_id)
        if current and current[0] == _json(payload):
            return
        self.save_checkpoint(
            batch_id, shard_id, _json(payload), expected_revision=current[1] if current else 0
        )

    def _quality(self, batch_id):
        batch = self._batch(batch_id)
        spec = json.loads(batch["spec"])
        modes = ("raw", "qfq", "hfq")
        expected = {(code, day, mode) for code, day in spec["expected_keys"] for mode in modes}
        excluded = {
            (r["stock_code"], r["trade_date"], mode)
            for r in self.db.execute(
                "SELECT * FROM qs_exclusions WHERE batch_id=?", (batch_id,)
            ).fetchall()
            for mode in modes
        }
        actual, issues, versions = set(), [], {"raw": set(), "qfq": set(), "hfq": set()}
        for row in self.db.execute(
            "SELECT * FROM qs_bars WHERE batch_id=?", (batch_id,)
        ).fetchall():
            actual.add((row["stock_code"], row["trade_date"], row["mode"]))
            bar = _bar(row["payload"])
            if bar.provider != spec["provenance"]["provider"]:
                issues.append("provider_mismatch")
            versions[bar.price_mode].add(
                (bar.projection_version, None if bar.price_mode == "raw" else bar.adjustment_anchor)
            )
        if any(len(items) > 1 for items in versions.values()):
            issues.append("mixed_projection_versions_or_anchors")
        adjusted_versions = {version for mode in ("qfq", "hfq") for version, _ in versions[mode]}
        if len(adjusted_versions) > 1:
            issues.append("mixed_projection_versions_or_anchors")
        if actual - expected:
            issues.append("unexpected_rows")
        if actual & excluded:
            issues.append("excluded_rows_present")
        missing = tuple("|".join(key) for key in sorted(expected - actual - excluded))
        return StorageQualityReport(
            len(expected),
            len(actual & expected),
            missing,
            tuple(sorted(set(issues))),
            len(excluded),
        )

    def validate(self, batch_id):
        with self._transaction():
            self._mutable(batch_id)
            report = self._quality(batch_id)
            self.db.execute(
                "UPDATE qs_batches SET state=?,quality=? WHERE batch_id=?",
                ("ready" if report.complete else "staged", _json(asdict(report)), batch_id),
            )
            return report

    def _manifest_hash(self, batch_id):
        contents = {"spec": self._batch(batch_id)["spec"]}
        for table, order in (
            ("qs_bars", "stock_code,trade_date,mode"),
            ("qs_exclusions", "stock_code,trade_date"),
        ):
            contents[table] = [
                dict(row)
                for row in self.db.execute(
                    f"SELECT * FROM {table} WHERE batch_id=? ORDER BY {order}", (batch_id,)
                ).fetchall()
            ]
        return _hash(_json(contents))

    def current(self, scope):
        row = self.db.execute(
            "SELECT release_id FROM qs_current WHERE scope=?", (scope,)
        ).fetchone()
        return row["release_id"] if row else None

    def get_release(self, release_id):
        row = self.db.execute(
            "SELECT * FROM qs_releases WHERE release_id=?", (release_id,)
        ).fetchone()
        if row is None:
            raise StorageError("unknown_release")
        return Release(
            **dict(row), provenance=json.loads(self._batch(row["batch_id"])["spec"])["provenance"]
        )

    def release_for_batch(self, batch_id):
        self._batch(batch_id)
        row = self.db.execute(
            "SELECT release_id FROM qs_releases WHERE batch_id=?", (batch_id,)
        ).fetchone()
        return self.get_release(row["release_id"]) if row else None

    def assert_batch_payload(self, batch_id, bars):
        self._batch(batch_id)
        actual = {
            (row["stock_code"], row["trade_date"], row["mode"]): row["payload"]
            for row in self.db.execute("SELECT * FROM qs_bars WHERE batch_id=?", (batch_id,))
        }
        proposed = {
            (bar.stock_code, bar.trade_date.isoformat(), bar.price_mode): _json(asdict(bar))
            for bar in bars
        }
        if actual != proposed:
            raise StorageError("idempotency_conflict")

    def _lock_scope(self, scope):
        return self.current(scope)

    def _move(self, scope, release_id, previous, action):
        self.db.execute("UPDATE qs_current SET release_id=? WHERE scope=?", (release_id, scope))
        self.db.execute(
            "INSERT INTO qs_events VALUES (?,?,?,?,?,?)",
            (
                uuid4().hex,
                scope,
                action,
                release_id,
                previous,
                datetime.now(timezone.utc).isoformat(),
            ),
        )

    def publish(self, batch_id, expected_current):
        with self._transaction():
            batch = self._batch(batch_id)
            existing = self.db.execute(
                "SELECT release_id FROM qs_releases WHERE batch_id=?", (batch_id,)
            ).fetchone()
            if existing:
                return self.get_release(existing["release_id"])
            if batch["state"] != "ready" or not self._quality(batch_id).complete:
                raise StorageError("quality_gate_failed")
            if self._lock_scope(batch["scope"]) != expected_current:
                raise StorageError("release_conflict")
            rid = uuid4().hex
            digest = self._manifest_hash(batch_id)
            self.db.execute(
                "INSERT INTO qs_releases VALUES (?,?,?,?,?)",
                (rid, batch_id, batch["scope"], expected_current, digest),
            )
            self.db.execute("UPDATE qs_batches SET state='published' WHERE batch_id=?", (batch_id,))
            self._move(batch["scope"], rid, expected_current, "publish")
            return self.get_release(rid)

    def rollback(self, release_id, expected_current):
        with self._transaction():
            result = self.get_release(release_id)
            if self._lock_scope(result.scope) != expected_current:
                raise StorageError("release_conflict")
            if self._manifest_hash(result.batch_id) != result.content_hash:
                raise StorageError("release_integrity_failed")
            self._move(result.scope, release_id, expected_current, "rollback")
            return result

    def load_window(self, security_ids, as_of, count, mode, release_id):
        if count < 1 or mode not in ("raw", "qfq", "hfq") or type(as_of) is not date:
            raise StorageError("invalid_window")
        release = self.get_release(release_id)
        if self._manifest_hash(release.batch_id) != release.content_hash:
            raise StorageError("release_integrity_failed")
        rows, skipped = {}, {}
        for code in security_ids:
            found = self.db.execute(
                "SELECT payload FROM qs_bars WHERE batch_id=? AND stock_code=? AND mode=? AND trade_date<=? ORDER BY trade_date DESC LIMIT ?",
                (release.batch_id, code, mode, as_of.isoformat(), count),
            ).fetchall()
            values = tuple(reversed([_bar(row["payload"]) for row in found]))
            rows[code] = values
            if not values:
                skipped[code] = "no_data"
            elif values[-1].trade_date != as_of:
                skipped[code] = "stale_target_date"
            elif len(values) < count:
                skipped[code] = "insufficient_history"
        return WindowBatch(release_id, rows, skipped)

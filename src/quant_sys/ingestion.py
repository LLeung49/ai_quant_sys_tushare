"""Bounded date/code splitting with durable, replayable shard checkpoints."""

from dataclasses import dataclass
from datetime import date, timedelta
import hashlib
import json


class IngestionError(ValueError):
    """Stable failure code without provider payloads or credentials."""


@dataclass(frozen=True)
class IngestionResult:
    fields: tuple[str, ...]
    rows: tuple[tuple, ...]
    audits: tuple[dict, ...]
    completed_shards: int


def fetch_sharded(
    transport,
    store,
    batch_id,
    interface,
    start: date,
    end: date,
    codes,
    fields,
    *,
    row_limit: int,
    max_shards: int = 128,
):
    """Split saturated responses. A one-day/one-code saturated page is an error.

    Checkpoints contain provider rows and sanitized audit, allowing restart without
    repeating completed requests. The caller must normalize and validate rows
    before publishing; this function never treats empty data as a suspension.
    """
    if (
        type(start) is not date
        or type(end) is not date
        or start > end
        or not codes
        or not {"ts_code", "trade_date"} <= set(fields)
        or type(row_limit) is not int
        or row_limit < 2
        or type(max_shards) is not int
        or max_shards < 1
    ):
        raise IngestionError("invalid_shard_request")
    codes = tuple(sorted(set(codes)))
    fields = tuple(fields)
    chunks, chunk = [], []
    for code in codes:
        if chunk and len(",".join((*chunk, code))) > 512:
            chunks.append(tuple(chunk))
            chunk = []
        chunk.append(code)
    chunks.append(tuple(chunk))
    pending = [(start, end, subset) for subset in chunks]
    collected, audits, done, seen = [], [], 0, set()
    while pending:
        if done + len(pending) > max_shards:
            raise IngestionError("shard_budget_exhausted")
        left, right, subset = pending.pop(0)
        identity = json.dumps(
            [interface, left.isoformat(), right.isoformat(), subset, fields, row_limit],
            separators=(",", ":"),
        )
        shard = f"{interface}:{hashlib.sha256(identity.encode()).hexdigest()}"
        saved = store.load_shard(batch_id, shard)
        if saved is not None and "split" in saved:
            children = [
                (date.fromisoformat(item[0]), date.fromisoformat(item[1]), tuple(item[2]))
                for item in saved["split"]
            ]
            pending[:0] = children
            continue
        if saved is None:
            params = {"start_date": left.strftime("%Y%m%d"), "end_date": right.strftime("%Y%m%d")}
            params["ts_code"] = ",".join(subset)
            envelope = transport.request_envelope(interface, params, fields)
            data = envelope["data"]
            if (
                not isinstance(data.get("fields"), list)
                or len(data["fields"]) != len(set(data["fields"]))
                or set(data["fields"]) != set(fields)
                or not isinstance(data.get("items"), list)
            ):
                raise IngestionError("schema_mismatch")
            rows = data["items"]
            if len(rows) > row_limit:
                raise IngestionError("provider_row_limit_exceeded")
            if len(rows) == row_limit:
                if left < right:
                    middle = left + timedelta(days=(right - left).days // 2)
                    children = [(left, middle, subset), (middle + timedelta(days=1), right, subset)]
                    store.save_shard(
                        batch_id,
                        shard,
                        {"split": [[a.isoformat(), b.isoformat(), c] for a, b, c in children]},
                    )
                    pending[:0] = children
                    continue
                if len(subset) > 1:
                    mid = len(subset) // 2
                    children = [(left, right, subset[:mid]), (left, right, subset[mid:])]
                    store.save_shard(
                        batch_id,
                        shard,
                        {"split": [[a.isoformat(), b.isoformat(), c] for a, b, c in children]},
                    )
                    pending[:0] = children
                    continue
                raise IngestionError("unsplittable_full_page")
            saved = {"fields": data["fields"], "rows": rows, "audit": envelope["audit"]}
            store.save_shard(batch_id, shard, saved)
        if set(saved["fields"]) != set(fields):
            raise IngestionError("checkpoint_schema_mismatch")
        for row in saved["rows"]:
            if not isinstance(row, list) or len(row) != len(fields):
                raise IngestionError("invalid_row")
            record = dict(zip(saved["fields"], row, strict=True))
            if (
                record.get("ts_code") not in subset
                or not isinstance(record.get("trade_date"), str)
                or not left.strftime("%Y%m%d") <= record["trade_date"] <= right.strftime("%Y%m%d")
            ):
                raise IngestionError("row_outside_shard")
            key = (record.get("ts_code"), record.get("trade_date"))
            if key in seen:
                raise IngestionError("duplicate_row")
            seen.add(key)
            collected.append(tuple(record[field] for field in fields))
        audits.append(saved["audit"])
        done += 1
    return IngestionResult(fields, tuple(collected), tuple(audits), done)

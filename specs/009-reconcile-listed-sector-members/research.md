# Research: C06-M02 每日上市有效成员统计

**Date**: 2026-11-25

## Decision 1: Use half-open listing intervals for each historical day

- **Decision**: Effective member is the intersection of the source industry interval `[in_date, out_date)` and verified listing interval `[list_date, delist_date)`. A null end is unbounded only for validated source semantics.
- **Rationale**: A current delisted status cannot erase legitimate pre-delisting membership. Existing C05 rows remain the source facts and are never rewritten.
- **Alternatives considered**: Excluding the 66 audited securities for all 61 dates (invalid historical deletion); filtering only current `list_status=L` (also deletes valid history); inferring from local names or price absence (not evidence).
- **Gate**: `delist_date` must be established as the first effective non-listed date. The previous finite audit established a value and cross-endpoint agreement for the 66 securities, but not independent exchange verification or the field's boundary semantics. Implementation must perform finite, documented source-contract verification before any formal write and stop if ambiguous.

## Decision 2: Freeze one complete batch of stock listing evidence

- **Decision**: Retrieve required historical candidates in bounded `stock_basic` L/D requests by SSE/SZSE/BSE; request P only for exchanges with still-unmatched required codes. Validate response shape, uniqueness, exchange, dates, completeness and the 6000-row saturation guard before freezing evidence.
- **Rationale**: One batch supports both hierarchy levels and all 61 dates without per-industry/day source traffic. Existing shared transport enforces 0.4-second local slots and handles HTTP/business 429 with backoff; retries consume budget.
- **Alternatives considered**: Per-day lookup (unbounded calls), latest-members-only queries (known incomplete for this historical set), unverified pagination (can silently truncate), a new listing business table (unneeded).
- **Bound**: At most 9 logical requests and 27 actual transport attempts; this is a ceiling, not an execution count. Total service limit remains conservatively shared at 200 requests/minute; local file locking does not prove cross-workspace coordination.

## Decision 3: Keep the repair bounded and isolated from source facts

- **Decision**: Fix target 2026-11-19, 61 qfq trading days 2026-08-19–2026-11-19, SW2021 directory counts L1=31/L2=134. Only existing `tushare_sw_daily_v1` sector rows are eligible. Do not redownload `sw_daily` or individual bars; preserve 10 catalog gaps.
- **Rationale**: Isolates the discovered member denominator issue from industry bar completeness and avoids hidden full-history repair.
- **Alternatives considered**: Rebuilding all sectors, filling missing official bars, expanding date range, running C07 as a side effect.

## Decision 4: Preview first, then narrowly update existing rows transactionally

- **Decision**: Refresh evidence, preview (default), execute are mutually exclusive. Preview and execute make zero source requests. Execute requires a successful preview and matching fingerprints under lock; it updates only the eight named member-statistic fields in one transaction and verifies every column/key on readback.
- **Rationale**: Existing `_persist_rows` is an upsert that can overwrite protected official bars and nullable fields. An explicit narrow UPDATE makes the preservation contract physical.
- **Alternatives considered**: Reusing full-row upsert, changing schema, allowing preview to fetch silently, writing only when input drift occurs.
- **Failure policy**: Unknown evidence, stale non-null `top_stock_name`, drift, exception, or readback mismatch stops before writing or rolls back. Successful updates preserve all other 18 columns and row identity.

## Decision 5: Share one pure daily filter across both TuShare paths

- **Decision**: Apply the validated daily listing interval filter in ordinary TuShare preparation and the 61-day window path. Leave AKShare baseline, C05 source-member data, thresholds, readiness calculation and C07 untouched.
- **Rationale**: Prevents the next normal or backfill run from recreating the erroneous denominator while keeping this slice limited to C06 member statistics.
- **Alternatives considered**: Fixing only the repair CLI, changing the source member records, or modifying downstream C07 threshold/scoring logic.

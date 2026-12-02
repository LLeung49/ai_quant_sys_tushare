# Data Model: C06-M02

## StockListingInterval

| Field | Type | Rule |
|---|---|---|
| stock_code | str | Exchange-suffixed security code; unique in frozen evidence |
| list_date | date | Required; valid source date |
| delist_date | date or null | First effective non-listed date after verification; null allowed only for validated still-listed source records |
| observed_at | datetime | Time the reference evidence was observed; never substitute for industry `source_observed_at` |

Validation rejects missing required securities, conflicting duplicates, malformed/reversed intervals, exchange disagreement, D without a delist date, and saturated/incomplete reference responses. Current L/D/P state organizes source queries and consistency checks; it does not itself decide historical daily membership.

## Daily effective member

Derived, not persisted as a new entity/table:

`industry interval contains day AND listing interval contains day`, each using inclusive start and exclusive end. Level 1 is the deduplicated union of its daily effective L2 members. Exclusion audit distinguishes not-yet-listed and delisted-before-or-on-day. A valid member with no quality-approved qfq close remains in the denominator and is recorded as a missing bar.

## SectorMemberRecalculationCommand

| Field | Type | Rule |
|---|---|---|
| target_date | date | Defaults to and accepts only 2026-11-19 |
| execute | bool | False by default; explicit write mode |

Required stock codes, 61 trading dates, catalogs, evidence, fingerprints and current rows are derived internally rather than accepted from the operator.

## SectorMemberRecalculationResult

Describes mode/status, old/new daily statistics, exclusions, valid members missing bars, unresolved evidence, per-level readiness, actual request/retry counts, listing observation time, input fingerprint, protected-column snapshots and updated row count. Preview reports zero writes. `written` is emitted only after commit and verified readback.

## Existing persistence contract

No migration or new business table. `trade_sector_daily` rows are matched by their complete existing identity; target eligibility is existing same-source rows only. Exactly these eight columns may change:

`stock_count, rise_count, fall_count, flat_count, top_stock, top_stock_pct, kline_stock_count, coverage_status`

All other 18 columns and row keys remain unchanged, including OHLC, amounts, official source time, limit fields and `top_stock_name`. A stale non-null top-stock name blocks the batch. C05 member intervals and C01 qfq rows are read-only.

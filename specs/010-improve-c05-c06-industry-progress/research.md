# Research: C05+C06 Industry Progress

**Date:** 2026-11-25
**Scope:** Small operational CLI progress improvement; no business-data model or external service contract is added.

## Decisions

### 1. Keep progress in the existing CLI boundary

- **Decision:** C05 gets one bounded CLI at `scripts/sync_c05_industry_members.py`; C06 progress is added only to existing `scripts/backfill_c06_sector_windows.py`. Do not create a CLI for `prepare_sector_market_data`.
- **Rationale:** Physical call-site search found `sync_sw_industry_members` has no executable caller. The ordinary C06 prepare function is a library service without a current CLI caller, while the C06-M01 window operation already has a CLI. Adding another C06 command would widen this temporary logging task.
- **Alternatives considered:** Alter old `industry_meta.main --show` or add a C06 ordinary-preparation CLI. Rejected because `--show` is an AKShare read-only stock-status display unrelated to TuShare member sync, and no C06 ordinary CLI is currently used.

### 2. Require a finite C05 scope

- **Decision:** The new C05 command requires `--as-of-date` and one or more `--industry-code`; source is fixed to `tushare`; there is no default whole-catalog run.
- **Rationale:** A progress tool must not silently authorize a broader network/database operation. `IndustrySyncCommand` already accepts a finite code tuple and date.
- **Alternatives considered:** Default to all SW2021 L2 industries. Rejected because it would create unbounded-by-operator work and would mix progress work with a newly implied full synchronization.

### 3. Reuse established display behavior

- **Decision:** Reuse `tqdm==4.70.1`; TTY uses one stderr bar, non-TTY uses low-frequency stderr snapshots at start, each 100 work items or 60 seconds, and finish. Libraries remain silent by default.
- **Rationale:** C02/C03/C04 implementations already establish this local convention, and the dependency is already direct and locked.
- **Alternatives considered:** Add a new progress dependency or shared framework. Rejected as unnecessary for two existing command paths and outside the bounded task.

### 4. Keep business results separate from observation

- **Decision:** C05 progress marks completed source collection/validation per industry; its final JSON and exit code remain authoritative for transaction outcome. C06-M01 progress counts frozen industry-day keys and leaves existing gap/readiness results unchanged.
- **Rationale:** C05 fetches and validates the whole scope before beginning one transaction; reporting an individual item as committed would be false. The C06 window denominator is the existing frozen audit-key set.
- **Alternatives considered:** Count requests, returned rows, or database affected rows. Rejected because retries, multirow responses and upsert semantics make those quantities unrelated to completed scope.

## Evidence checked

- `src/data_ingestion/sw_industry_source.py::_fetch_tushare_scope` performs per-L2 catalog and current/former membership requests and has no progress hook.
- `src/morning_conference/sector_rotation/industry_meta.py::sync_sw_industry_members` validates finite scope, fetches before one transaction, then writes and commits; no CLI calls it.
- `src/morning_conference/sector_rotation/industry_meta.py::main --show` uses AKShare/name-based `trade_stock_status` reads and is not the TuShare sync path.
- `src/morning_conference/sector_rotation/sector_market_data.py::fetch_sector_window_bars` loops over each code and returns successful bars plus per-industry gaps; `_collect_sector_window_rows` then computes per-industry-day statistics.
- `scripts/backfill_c06_sector_windows.py::main` preserves a single JSON stdout payload and currently has no progress output.
- Existing C02/C03/C04 progress implementations and the project lock confirm the local display pattern and pinned `tqdm` version.

## Unresolved research questions

None. The CLI scope and transaction-vs-progress meaning were resolved from the inspected call graph and user-authorized bounded scope. No real TuShare or MySQL access is part of this document phase.

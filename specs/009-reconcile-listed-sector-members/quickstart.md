# Quickstart: C06-M02 Validation

Validation has now been executed; actual results and remaining coverage limits are recorded in docs/reports/C06-M02-listed-members-acceptance.md. Default tests remain offline.

## 1. Focused offline tests

```bash
.venv/bin/pytest -q tests/data_ingestion/test_stock_listing_source.py tests/morning_conference/test_sector_member_recalculation.py tests/morning_conference/test_sector_market_data.py tests/morning_conference/test_sector_windows.py
```

Expected: all focused offline tests pass; no TuShare or database access.

## 2. Isolated MySQL physical contract

```bash
C01_RUN_MYSQL=1 .venv/bin/pytest -q tests/integration/test_sector_member_recalculation_mysql.py
```

Expected: explicit integration against `ai_quant_sys_tushare_test`; test asserts database identity, 8-column update, 18-column protection, transaction rollback, idempotency, and C05 immutability.

## 3. Full offline regression and static checks

Use the exact focused and full pytest, Ruff check/format, and `git diff --check` commands recorded in the raw-material card §8. A failure is reported as failure; network failure is never a pass.

## 4. Finite live gate, preview, and formal repair

Implementation must first document finite verification of the actual service's `stock_basic` parameters/response boundaries and evidence that `delist_date` is the first non-listed day. If the meaning is ambiguous, stop. If verified, execute the mutually exclusive evidence refresh, inspect `outputs/c06_listing_intervals_2026-11-19.json`, run default preview and review `outputs/c06_member_recalculation_2026-11-19_preview.json`, then explicit `--execute` only after preview review and applicable approval gates. Verify execute audit and full formal DB readback. These finite live actions have been executed for 2026-11-19; the acceptance report records actual counters, preview, commit and independent readback. Do not infer permission for a different target or C07.

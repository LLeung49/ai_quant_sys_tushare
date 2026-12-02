# Implementation Plan: C05+C06 申万行业流程进度显示

**Branch**: `[reinit/legacy-akshare-baseline]` | **Date**: 2026-11-25 | **Spec**: [spec.md](spec.md)

**Input**: `specs/010-improve-c05-c06-industry-progress/spec.md` and confirmed raw material card.

## Summary

Add a bounded TuShare C05 synchronization command because the service currently has no executable caller, and instrument it plus the existing C06-M01 window command with low-noise progress. Reuse the project's pinned tqdm pattern. Keep all provider calls, retry/rate behavior, SQL, transaction boundaries, data results, JSON contracts and exit semantics unchanged. No C06 ordinary-preparation command, model, contract, or quickstart is needed.

## Technical Context

**Language/Version**: Python 3.11+ (verify actual interpreter before implementation).
**Primary Dependencies**: Existing project modules; `tqdm==4.70.1` already directly pinned; pytest.
**Storage**: Existing MySQL tables only; offline tests use fakes/fixtures.
**Testing**: pytest; Ruff for scoped Python files; `git diff --check`.
**Target Platform**: Local macOS terminal, both TTY and redirected/non-TTY runs.
**Project Type**: Python CLI and library modules.
**Performance Goals**: Display at most one dynamic TTY bar or start/100-item-or-60-second/end non-TTY snapshots; no added provider calls.
**Constraints**: Shared TuShare service budget remains 200 calls/minute across interfaces/processes; retries count. Credentials stay in existing environment/ignored config. No real TuShare/MySQL/full synchronization during implementation acceptance unless separately authorized.
**Scale/Scope**: C05 explicit finite industry tuple; C06-M01 up to 165 industries × 61 trade dates = 10,065 industry-day keys. No implied full-catalog C05 default.

## Constitution Check

The repository constitution file is absent after the user's reinitialization. Apply current `AGENTS.md`, `docs/PROJECT_BRIEF.md`, `docs/TechnicalSolution.md`, the raw card, and current STATUS:

- **Pass**: one bounded slice; existing tables/columns and direct TuShare sources remain; no old database; no new dependency/table/platform; offline tests by default.
- **Pass**: C05 CLI requires an explicit date and industry code list; no implicit full run.
- **Pass**: `tqdm` is already a direct pinned dependency; service APIs stay silent unless an observer is explicitly injected.
- **Pass**: progress never changes data quality, transaction, partial/readiness, or C07 decisions.
- **Pass with scope extension authorized by user**: add `scripts/sync_c05_industry_members.py`; do not add a C06 ordinary service CLI.
- **Protected workspace**: keep current git branch and all pre-existing edits; do not change `.specify/feature.json` from `specs/008-backfill-sector-windows`.

No architecture exception is requested.

## Design

### Flow

1. **C05 bounded command** parses required ISO `--as-of-date` and repeated `--industry-code`, constructs the existing `IndustrySyncCommand` with `source_stage="tushare"`, and calls the existing sync service.
2. A private optional observer stays silent for library callers. During the existing per-industry source collection loop, each successfully validated industry advances once. The command renders TTY progress on stderr or low-frequency text snapshots on stderr. The source collection progress is explicitly not transaction progress; JSON/exit status is emitted only after the existing whole-scope transaction returns or fails.
3. **C06-M01 existing command** creates the observer from stderr TTY state and passes it to the existing window backfill service. Denominator is the already frozen context audit-key count. Each industry contributes 61 terminal audit keys after its source result is classified: processed bars are available keys; an industry rejected as empty/incomplete by the existing fetch contract remains a gap and does not generate fake stored bars. Existing final JSON on stdout is unchanged.
4. Both paths close the renderer on normal completion and exceptions. Display errors cannot replace the original business exception, change commit/rollback, or emit a false finished event.

### Module placement

| Responsibility | Existing/new file | Boundary |
|---|---|---|
| C05 per-industry collection progress hook | `src/data_ingestion/sw_industry_source.py` | Optional private observer/callback; no transport changes |
| C05 observer forwarding/result boundary | `src/morning_conference/sector_rotation/industry_meta.py` | Existing sync service; source collection remains distinct from transaction outcome |
| C05 operator command | `scripts/sync_c05_industry_members.py` | Explicit finite inputs, fixed TuShare stage, JSON stdout, progress stderr |
| C06-M01 work-key progress hook | `src/morning_conference/sector_rotation/sector_market_data.py` | Existing window collector only; ordinary C06 prepare unchanged |
| C06-M01 CLI renderer selection | `scripts/backfill_c06_sector_windows.py` | Preserve existing JSON schema and return/exit code |
| Progress, parity and CLI tests | Existing C05/C06 tests plus `tests/scripts/test_sync_c05_industry_members.py` | Fake stream/clock/transport/connection; no real IO |
| Operator usage note | `README.md` | Document only the bounded command and output channel behavior |

### Contracts and failure behavior

- C05 public business command/result types remain `IndustrySyncCommand` and `IndustrySyncResult`; no database fields or JSON additions to the service result. New CLI arguments are `--as-of-date` and repeatable `--industry-code`, both required.
- C05 progress events mean “industry source scope collected and validated.” Because the service persists the whole scope in one transaction after collection, a later transaction failure reports failure via the existing error/exit path; the progress renderer closes without claiming successful sync.
- C06 progress events use the fixed `(industry_level, industry_code, trade_date)` work key. For any source gap, all 61 keys for that industry are terminally classified as unavailable by the existing all-or-nothing window collector; no fake rows are emitted.
- TTY output uses the existing pinned tqdm. Non-TTY snapshots use `industry_progress`, emitted to stderr at start, each 100 completed work items or 60 seconds, and finish. stdout business JSON remains parseable.
- A renderer write error is suppressed only while closing/reporting progress and must never suppress a business exception; no raw exception is printed.

### Protected invariants and top-gotcha defenses

| Risk from raw card | Design defense | Harness proof |
|---|---|---|
| Retries mistaken for extra work | Advance once per successfully classified industry or industry-day key, never per request | Fake transport asserts request trace parity and exact progress count |
| Full progress mistaken for complete data | Keep source gaps/readiness/result status untouched; progress `finish` carries existing business status | 9,455 available + 610 gap keys reaches processed total while original audit remains PARTIAL |
| Display failure disturbs transaction or leaks secrets | Renderer owns only stderr; preserve original exception and sync service commit/rollback path | Inject renderer `OSError` and business failure; assert DB fake transaction outcome and secret-free output |

## Validation Strategy

Test-first. Add source-hook, CLI-argument, TTY/text rendering, window-gap conservation, and quiet-vs-observed parity cases to the whitelisted tests. Use FakeTqdm, FakeTextStream and FakeClock; no sleeps or credentials. For identical fixtures compare TuShare request parameters/order/count, SQL calls, returned result, JSON stdout and exit behavior. Run C05/C06 scoped pytest, all default offline pytest, scoped Ruff check/format, and `git diff --check`. No real service, database, production sync, or window execution is included in this plan.

## Project Structure

### Documentation (this feature)

```text
specs/010-improve-c05-c06-industry-progress/
├── spec.md
├── checklists/requirements.md
├── research.md
├── plan.md
└── tasks.md
```

No `data-model.md`, `contracts/`, or `quickstart.md`: this maintenance slice introduces no stored entity or external interface, and the user explicitly approved omitting unused SpecKit artifacts.

### Source and tests (repository root)

```text
src/data_ingestion/sw_industry_source.py
src/morning_conference/sector_rotation/industry_meta.py
src/morning_conference/sector_rotation/sector_market_data.py
scripts/sync_c05_industry_members.py
scripts/backfill_c06_sector_windows.py
tests/data_ingestion/test_sw_industry_source.py
tests/morning_conference/test_industry_meta.py
tests/morning_conference/test_sector_windows.py
tests/scripts/test_sync_c05_industry_members.py
README.md
docs/reports/C05-C06-industry-progress-acceptance.md
docs/STATUS.md
```

**Structure Decision**: Keep behavior at the two approved command boundaries and existing services; add one small C05 CLI because its existing service is unreachable by operators. Do not add a shared package, service layer, C06 ordinary command, or persistence artifact.

## Complexity Tracking

No constitution violation or architecture exception. The single new command is the explicitly approved gap closure for C05's existing finite sync service.

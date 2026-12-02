# Tasks: C05+C06 申万行业流程进度显示

**Input**: `spec.md`, `plan.md`, `research.md`, and `docs/raw-materials/c05-c06-improve-industry-progress.md`
**Status**: Implementation and default offline validation complete for T001–T018.
**Execution**: Sequential, test-first. No real TuShare, MySQL, full sync, commit or deployment in this plan.

## Phase 1: Setup and H0

- [x] T001 Verify Python/pytest/Ruff/tqdm environment and current git branch/worktree protections; physically recheck existing C05 sync and C06 window signatures, fixed `tqdm==4.70.1`, and `.specify/feature.json` remains pointed at 008; record baseline in `docs/reports/C05-C06-industry-progress-acceptance.md` without changing the feature pointer or switching branches.
- [x] T002 Reconcile the implementation file set against the raw card whitelist and update `docs/STATUS.md` with approved bounded C05 CLI scope, omitted unused artifacts, current NOT_RUN state, and preserved 008 feature pointer.

## Phase 2: Foundational progress behavior

**Purpose**: Freeze rendering and error semantics before connecting either workflow.

- [x] T003 [P] Add offline FakeTqdm, FakeTextStream, and FakeClock helpers in the approved progress tests; cover TTY single-instance, stderr-only non-TTY snapshots, 100-item/60-second thresholds, empty range, idempotent close, and output-write failure without sleeps.

## Phase 3: User Story 1 — Bounded C05 sync command (P1)

**Goal**: Let an operator invoke existing TuShare C05 sync for an explicit finite list and see source collection progress without confusing it with transaction success.

**Independent Test**: Fake transport and connection for 3 industry codes; confirm explicit CLI inputs, exactly one progress completion per successfully collected industry, no changed request trace/SQL/result, and transaction failure remains a nonzero business failure.

### Tests first

- [x] T004 [P] [US1] Add tests in `tests/data_ingestion/test_sw_industry_source.py` for optional per-industry source-collection callback: only after catalog and both member states validate; fail-fast stops without false finish; existing calls remain silent and request trace is identical.
- [x] T005 [P] [US1] Add tests in `tests/morning_conference/test_industry_meta.py` for observer forwarding through `sync_sw_industry_members`; collection reaching total before DB transaction does not imply successful commit, and existing rollback/result behavior is unchanged.
- [x] T006 [P] [US1] Create `tests/scripts/test_sync_c05_industry_members.py` CLI tests for required `--as-of-date`, repeatable explicit `--industry-code`, invalid input rejection before IO, fixed TuShare source, JSON stdout, TTY/non-TTY stderr progress, safe errors, and exit status.

### Implementation

- [x] T007 [US1] Add a private optional per-industry progress callback to `_fetch_tushare_scope` in `src/data_ingestion/sw_industry_source.py`; invoke it once after each industry catalog/current/former-member scope validates, never per transport attempt, and keep default calls silent.
- [x] T008 [US1] Add an optional keyword-only collection observer to `sync_sw_industry_members` in `src/morning_conference/sector_rotation/industry_meta.py`; forward safe industry completion from the source phase and retain existing transaction boundaries/results.
- [x] T009 [US1] Implement `scripts/sync_c05_industry_members.py` with required ISO `--as-of-date` and one-or-more `--industry-code`, no implicit full-catalog mode, fixed TuShare source, stderr progress renderer, JSON business summary, stable safe failure output, and existing service outcome as transaction success signal.
- [x] T010 [US1] Run the C05 source, service, and CLI focused tests; record actual commands/results in `docs/reports/C05-C06-industry-progress-acceptance.md`.

## Phase 4: User Story 2 — Existing C06-M01 window progress (P1)

**Goal**: Show bounded 61-day window processing while preserving unavailable keys, result JSON, and readiness.

**Independent Test**: Offline 31+134 catalog/61-date fixture; assert 10,065 denominator, exact terminal-key conservation, 9,455 available and 610 unavailable remain reflected in the existing audit, and stdout parses to the unchanged JSON shape.

### Tests first

- [x] T011 [P] [US2] Add tests in `tests/morning_conference/test_sector_windows.py` for optional per-industry-day progress: accepted dates advance once, empty/incomplete series classify expected keys unavailable without fake bars, and default service call stays silent.
- [x] T012 [P] [US2] Add CLI tests in `tests/scripts/test_sync_c05_industry_members.py` for `backfill_c06_sector_windows.py`; verify JSON stdout semantics, stderr progress, and unchanged return/exit behavior.

### Implementation

- [x] T013 [US2] Add an optional observer to `fetch_sector_window_bars` and `_collect_sector_window_rows`; emit each accepted industry-day key once and classify rejected windows as unavailable without changing gaps, bars, SQL, or readiness.
- [x] T014 [US2] Add TTY/non-TTY renderer selection and exception-safe close to `scripts/backfill_c06_sector_windows.py`; keep its existing stdout JSON fields, serialization, result status, and exit code unchanged.
- [x] T015 [US2] Run sector window tests, including 10,065-key/9,455+610 conservation and existing preview/execute behavior; record results in `docs/reports/C05-C06-industry-progress-acceptance.md`.

## Phase 5: Cross-cutting documentation and acceptance

- [x] T016 Update `README.md` with the explicit bounded C05 command example, required arguments, stderr progress/stdout JSON split, and warning that source progress is not transaction success; do not document or add a full sync shortcut.
- [x] T017 Run scoped Ruff check/format on all changed Python files, the C05/C06 focused regression suite, the complete default offline suite, and `git diff --check`; record exact results, remaining manual TTY observation, and NOT_RUN real-service/database items in `docs/reports/C05-C06-industry-progress-acceptance.md`.
- [x] T018 Verify scoped files and protected boundaries; update `docs/STATUS.md` with actual outcomes and stop without commit/push/deploy.

## Dependencies and validation order

- T001–T003 establish environment and renderer test support.
- US1 T004–T010 delivers an independently testable finite C05 command. Tests precede source/service/CLI implementation.
- US2 T011–T015 instruments the existing C06-M01 command. It can be implemented after the shared renderer behavior is fixed; source callbacks remain local to the existing service.
- T016–T018 cover documentation, project checks, whitelist audit, and status.

## Parallel opportunities

T004, T005, and T006 touch separate test files and can be authored independently after T003. T011 and T012 are dependent on the window behavior test seam and should be handled together if they share a file. C05 and C06 implementation phases modify separate files, but are sequenced to keep debugging straightforward. No subagent delegation is implied.

## Scope and architecture coverage

| Raw-card §3.1 constraint | Tasks |
|---|---|
| Single bounded slice and explicit scope | T001, T002, T009, T018 |
| Existing data/algorithm/SQL/transaction behavior preserved | T005, T008, T010, T013–T015, T017–T018 |
| Direct TuShare interface call parameters/order unchanged | T004, T007, T010 |
| Shared 200 calls/minute, retries counted, no added requests | T004, T007, T011, T013 |
| No old DB; no formal data operation during this task | T001, T003–T015, T017 |
| Offline default and failure is not success | T003–T006, T010–T015, T017 |
| Preserve partial/READY and C06-M02/C07/008 state | T011–T015, T018 |
| Redaction and worktree/feature-pointer protection | T001, T006, T009, T012, T018 |

## Deliverable whitelist three-state check

| Raw-card deliverable | Task coverage | State |
|---|---|---|
| `docs/raw-materials/c05-c06-improve-industry-progress.md` | Scope authority; no edit planned | Covered |
| `specs/010-improve-c05-c06-industry-progress/checklists/requirements.md` | Spec readiness record | Covered |
| `specs/010-improve-c05-c06-industry-progress/spec.md` | User stories/FRs | Covered |
| `specs/010-improve-c05-c06-industry-progress/plan.md` | Design | Covered |
| `specs/010-improve-c05-c06-industry-progress/research.md` | H0 decisions | Covered |
| `specs/010-improve-c05-c06-industry-progress/tasks.md` | This task plan | Covered |
| `src/data_ingestion/sw_industry_source.py` | T007 | Covered |
| `src/morning_conference/sector_rotation/industry_meta.py` | T008 | Covered |
| `src/morning_conference/sector_rotation/sector_market_data.py` | T013 | Covered |
| `scripts/backfill_c06_sector_windows.py` | T014 | Covered |
| `scripts/sync_c05_industry_members.py` | T009 | Covered |
| `tests/data_ingestion/test_sw_industry_source.py` | T003–T004 | Covered |
| `tests/morning_conference/test_industry_meta.py` | T005 | Covered |
| `tests/morning_conference/test_sector_windows.py` | T011–T012 | Covered |
| `tests/scripts/test_sync_c05_industry_members.py` | T006, T012 if shared fixture is appropriate | Covered |
| `README.md` | T016 | Covered |
| `docs/reports/C05-C06-industry-progress-acceptance.md` | T001, T010, T015, T017 | Covered |
| `docs/STATUS.md` | T002, T018 | Covered |

**Three-state result**: all listed deliverables are mapped; missing 0; extra 0. Tests/report are planned artifacts, not yet physically delivered. No task touches the card's exclusions.

## Mandatory review stop

This is the required soft stop after task generation. No `speckit-analyze`, implementation, tests, TuShare calls, MySQL connections, or feature-pointer changes have been performed for this slice. Continue only after the user reviews and confirms this task list.

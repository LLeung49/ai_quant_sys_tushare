# ai_quant_sys_tushare Constitution

## Core Principles

### I. Preserve the Working Research Workflow

The first-stage goal MUST be to migrate the fixed legacy project to a TuShare-compatible data
source while preserving its core user workflows. Implementations MUST compare affected behavior,
inputs, outputs, algorithms, and dependencies with the fixed legacy revision and reuse suitable
existing work within its applicable permissions. The MACD pool, both Chinese scanners, and
sector rotation's medium-term, short-term, replay, and research cockpit capabilities MUST be
preserved or have missing dependencies explicitly reported. The cockpit is read-only in phase one.

### II. Data Semantics and Safe Failure

Data consumers MUST receive explicit dates, source, adjustment basis, units, and known coverage
or missing-data status. Empty responses MUST NOT be represented as suspensions or complete data
without independent evidence. Historical membership and security status MUST NOT be inferred
from a current snapshot. Validate data before publication; failed updates MUST preserve previously
usable data, and repeat runs MUST NOT create duplicate records. Use TuShare's Shenwan index data
without silently merging it with the legacy synthetic index series.

### III. Security and Independent Operation

Credentials MUST come from environment variables or ignored local configuration and MUST NOT be
printed or committed. A previously leaked token MUST NOT be reused. The fixed legacy repository is
read-only and the legacy database MUST NOT be connected to or modified. Real database integration
MUST target the independent project database and use explicit opt-in. No remote repository,
push, deployment, or full historical download is permitted without user authorization.

### IV. Evidence-Based Verification

Default tests MUST run offline without credentials or a database. Feature changes MUST include
meaningful tests for their behavior and relevant failure paths, plus applicable regression checks.
Existing protected tests and contracts MUST NOT be weakened to make a change pass. Real endpoint
and database results MUST be reported separately from mocks, with bounded scope. Results MUST
state actual commands, outcomes, skipped checks, and remaining limitations; unconfigured or
unrun checks MUST NOT be reported as passing.

### V. Simple, Reproducible Local Development

Design MUST fit an individual research system running locally on Mac; additional infrastructure
or abstractions require a concrete project need. Python dependencies and the environment MUST be
managed with uv, with declarations and lockfile kept consistent. Phase two reserves only data
and backtesting foundations; new trading strategies and live trading are out of scope unless the
user explicitly changes the scope.

## Scope and Security Constraints

- The task brief defines the project scope and safety boundaries. The fixed legacy commit is
  `bb0f96d493f6634a08a21750d96bcdd606231926`; its code remains a read-only reference.
- First-stage security scope includes mainland A shares and exchange-traded ETFs. Permissions,
  units, historical coverage, rate limits, and data usage terms MUST be verified per endpoint;
  account points alone do not prove access.
- A-share, ETF, and index units and adjustment behavior MUST be assessed separately. Missing
  source data MUST remain visibly unavailable rather than being filled with fabricated values.
- No automated full-history acquisition, live trading, or deployment is implied by this document.

## Development Workflow and Quality Gates

- Before a slice, read `AGENTS.md`, `docs/PROJECT_BRIEF.md`, `docs/STATUS.md`,
  `docs/LEGACY_INVENTORY.md`, its raw material card, and the applicable design and guide.
  Verify prerequisite files and interfaces physically; distinguish existing code from proposals.
- Use the specified slice workflow for an authorized slice. Compare planned deliverables with its
  raw material card before implementation; record unresolved contract and permission boundaries.
- Execute the applicable checks documented in `AGENTS.md` and `docs/AiProgrammingGuide.md`.
  For a Python change these include frozen uv sync, the offline pytest suite, and Ruff lint and
  formatting checks. Mark partial, skipped, and unconfigured gates honestly.
- Evaluate protected paths and compatibility before changes; do not discard uncommitted work.
  Record actual evidence, limitations, and the next safe step in `docs/STATUS.md` each work round.

## Governance

This constitution records project engineering principles alongside the task brief and confirmed
requirements. The user's current instructions and task brief take precedence if they conflict with
this document. Proposed amendments MUST explain their motivation, affected principles and
compatibility consequences, and require user approval before adoption. Each slice review MUST
check compliance and document any unresolved exception; an exception MUST NOT silently weaken
security or validation guarantees.

The constitution uses semantic versioning: incompatible removal or redefinition of a principle
increments MAJOR; a new principle or material expansion increments MINOR; non-semantic
clarification increments PATCH. Preserve the original ratification date across amendments and
update the amendment date when content changes. The initial constitution was ratified by the user.

**Version**: 1.0.0 | **Ratified**: 2026-11-06 | **Last Amended**: 2026-11-06

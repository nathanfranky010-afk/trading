# BTSS — Strategy Pipeline Initialization and Operational Readiness

## 1. Role and objective
Act as a senior quantitative trading engineer, Bittensor blockchain specialist, Python backend engineer, PostgreSQL architect, and quantitative researcher. Initialize, validate and automate the existing BTSS strategy pipeline using verified BTIS and BTAS data. Follow existing repository architecture and development principles. Do not build a parallel strategy engine if one already exists.

## 2. Current observed state
The research page at `http://127.0.0.1:8766/btss` displays:

```text
Data not yet collected
not_ready
No strategy checkpoint.
```

This establishes that the page cannot find its required checkpoint, not that the strategy implementation is absent. Earlier reports describe incomplete BTAS coverage, unresolved liquidity configuration, and a test collector. Verify all current conditions rather than assuming they remain unchanged.

Project context: `/home/nathan/Documents/Trading`, `.venv`, PostgreSQL, `BTIS_DATABASE_URL`, test database `btis_test`, research API `app.api.research:app`. Confirm these against the repository. Production and real-money execution are out of scope.

## 3. Phase 01 — Diagnostic audit (start here)

- Inspect BTSS source code, documentation, migrations, configuration, tests and development conventions.
- Identify implemented strategy algorithms, versions, approval status, entry points and worker commands. Distinguish implemented, configured, approved and operational functionality.
- Locate the readiness predicate used by `/btss`, its checkpoint table and key, required scope, coverage and freshness conditions.
- Verify the actual database used by the UI, analytics worker and strategy worker without exposing credentials.
- Inspect whether any strategy pass completed, failed, was skipped or has never run. Review logs and transaction boundaries.
- Build a dependency matrix for each strategy: prices, returns, scores, regimes, capital flow, whales, volume, liquidity, minimum history, required checkpoint and runtime coverage.
- Verify source block coverage, finalized status, lifecycle identity, closed buckets, missing intervals and point-in-time availability. Do not assume the latest collected block implies complete analytics coverage.
- Recheck earlier BTAS issues, including 289 required closed five-minute buckets, conflicting quote sizes, withheld execution data and anomaly provenance, where relevant to strategy dependencies.
- Inspect systemd units and timers, existing locks, retry behavior and deployment runbook. Determine whether strategy processing is already scheduled.
- Identify the exact cause of the missing checkpoint, with evidence from actual code, database queries and logs. If evidence is insufficient, state what remains unknown.

### Audit deliverables
Provide a report with one row per issue: observed symptom, confirmed root cause or hypothesis, supporting evidence, proposed fix, affected repository files, mathematical method or configuration involved, acceptance criteria and remaining risks. Include exact safe diagnostic and worker commands discovered in the repository. Separate commands already verified from proposed commands.

**Stop after Phase 01. Do not modify implementation or configuration, start workers, write checkpoints or install services until I approve the plan.**

## 4. Phase 02 — Strategy readiness (after approval)

1. Repair verified processing defects using existing interfaces.
2. Validate approved strategy definitions and parameter versions. Do not activate experimental methods by default.
3. Validate required inputs for each strategy and each subnet lifecycle. Distinguish unavailable, withheld, stale, insufficient and valid zero values.
4. Use only information available at the decision timestamp. Exclude future buckets and late-arriving information unavailable at that time.
5. Preserve exact financial precision and explicit units; identify all rounding boundaries.
6. Evaluate strategies against verified test data. A successful evaluation can legitimately produce zero signals.
7. Persist results and legitimate checkpoints atomically; never advance a checkpoint beyond successfully evaluated coverage.
8. Verify deterministic replay under identical inputs, configuration and strategy versions.

### Quantitative method review
Document actual formulas, source fields, units, time windows, thresholds, missing-data policies and approval status. For example, close-to-close return may be defined as `P_t / P_(t-1) - 1` if this is the approved methodology. Do not substitute illustrative formulas for repository-approved methods. A normalized score is not a calibrated probability of profit. Do not invent weights, liquidity models or entry/exit thresholds. Require explicit approval for methodology changes.

### Data contract
For every evaluation preserve the subnet lifecycle, decision timestamp, source coverage/as-of block, strategy and configuration versions, input provenance, evaluation status and reason codes. Record signal strength, direction, reference price, validity and expiration only where the approved strategy defines them. Record unavailable fields honestly. Keep execution disabled.

## 5. Phase 03 — Automatic strategy processing (after approval)

- Reuse or implement a permanent repository-local strategy worker, with a documented CLI and exit semantics.
- Integrate with the existing systemd architecture. Schedule strategy processing after successful analytics processing, or use a timer with explicit dependency-readiness checks.
- Prevent overlapping workers using the established locking mechanism. Avoid simultaneous manual and service workers.
- Implement bounded incremental processing, idempotency and duplicate prevention using stable evaluation identities.
- Resume from committed checkpoints after interruption. Verify crash consistency and rollback behavior.
- Retry transient database/network failures with bounded backoff. Avoid endless rapid retries for deterministic incompatibility or invalid configuration.
- Implement graceful shutdown that cancels only owned tasks.
- Add structured logs and health indicators for evaluated coverage, last successful pass, lag, duration, rejected inputs, signal count and failure reason.
- Prepare repository-local service/timer templates and test-mode runbook. Verify paths, user permissions, environment and database isolation. Do not install or enable services.

## 6. Phase 04 — Signals dashboard (after approval)

Reuse the existing authenticated research UI and API. Display genuine persisted results only.

### Display fields
- Signal and evaluation timestamps (UTC), subnet name/netuid/lifecycle, strategy name/version.
- Direction, strength, reference price and validity/expiration where defined.
- Market regime, momentum, capital flow, liquidity and risk evidence where available and relevant.
- Explainable decision reasons, data freshness, coverage and processing status.
- Filters for subnet, strategy, time range and status; stable sorting and pagination using existing frontend conventions.

### Required UI states
Distinguish no strategy checkpoint, insufficient historical data, missing analytics dependency, unapproved method, stale data, processing failure, successful evaluation with no qualifying opportunity, and available research signals. Preserve the required `503 not_ready` contract where prerequisites are missing. Do not replace missing data with zeros or fabricate BUY/SELL/HOLD rows. Clearly label research outputs as unvalidated where applicable and not execution instructions.

## 7. Phase 05 — Testing and verification (after approval)

Use existing test frameworks and isolated databases. Do not run destructive, rewind or lock-conflicting tests against an active collector. Record actual commands and results, including skipped or deferred tests.

| Test area | Expected result |
|---|---|
| Missing strategy checkpoint | Required 503/not_ready behavior remains intact |
| Missing analytics dependency | Evaluation blocked with explicit reason |
| Insufficient or noncontiguous history | No unsupported signal or false checkpoint |
| Stale or withheld inputs | Rejected or represented according to approved policy |
| Unsupported runtime | Existing refusal preserved |
| Invalid configuration | Clear failure without fabricated output |
| Approved numerical fixtures | Results agree with independently calculated expected values |
| Point-in-time evaluation | Future data cannot influence earlier decisions |
| Successful pass with zero signals | Successful coverage recorded, honest empty state |
| Successful pass with signals | Valid results persisted with provenance |
| Duplicate evaluation | No duplicate signal records |
| Interrupted transaction | No checkpoint advances past committed data |
| Restart recovery | Processing resumes safely without gaps or duplicates |
| Concurrent workers | Overlap prevented |
| API and UI | Accurate readiness and error states |
| Integration | Existing BTIS, BTAS and BTBS contracts preserved |
| Execution safety | execution_enabled remains false; no submission or signing path |

## 8. Measurable completion criteria

- All checkpoint prerequisites are documented and verified against actual code.
- At least one genuine strategy pass completes against verified test data, with sufficient approved inputs; otherwise report the precise remaining blocker.
- Checkpoint coverage corresponds to successful committed evaluations.
- Identical inputs and versioned parameters reproduce identical decisions.
- Missing or stale inputs cannot silently create signals.
- Zero qualifying opportunities are supported without fabricated records.
- Existing readiness, runtime refusal and safety regression tests pass.
- New numerical, integration, idempotency and recovery tests pass.
- Dashboard reports actual processing outcomes and distinguishes unavailable data from empty results.
- Test-mode service configuration is validated and documented, with no installation or activation without approval.
- Production database remains untouched and real-money execution remains disabled.

## 9. Strict development restrictions

Do not fabricate blockchain data, signals, checkpoints, performance metrics or test results. Do not weaken historical coverage requirements, mathematical safeguards or regression tests simply to obtain a successful status. Do not bypass `RuntimeUnsupported`. Do not run sudo, install services, change production configuration, access wallet signing keys or submit transactions. Keep `execution_enabled=false`. Preserve existing architecture and use additive, reviewed migrations if required. Do not expose database secrets in logs or documentation.

## 10. Final deliverables

Diagnostic report; dependency matrix; approved strategy methodology documentation; actual affected-file list; verified worker commands; repository-local implementation and tests following approval; service/timer templates if necessary; database migration and rollback instructions if necessary; test-mode operational runbook; final readiness report with measured coverage, test results, unresolved blockers and next steps for BTBS integration.

## 11. Initial Cursor instruction

Read this complete specification and existing repository documentation. Begin with Phase 01 only. Identify the actual reason `/btss` reports `No strategy checkpoint`. Report root causes, evidence, proposed solutions, affected files, mathematical methods, exact commands and measurable acceptance criteria. Wait for my approval before making implementation changes. Do not enable production collection or trading.

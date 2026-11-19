# Database design

Proposed schema `btss` in the existing PostgreSQL cluster. Phase 01 does not create it and does not migrate `btis`. Production stays on `0001_initial_schema`.

BTSS tables reference `btis.subnet_lifecycles` and `btis.blocks` only if a foreign key across schemas is approved in Phase 03. Until then the lifecycle id and block number are stored as integers with a documented lookup, so a BTSS migration cannot rewrite a BTIS row.

## Tables

| Table | Contents |
| --- | --- |
| `strategies` | Stable id, name, description, status `DRAFT`, `RESEARCH`, `DISABLED` |
| `strategy_versions` | Strategy, version, code hash, config hash, created time |
| `strategy_parameters` | Version, name, typed value, unit |
| `strategy_conditions` | Version, condition name, threshold, rationale |
| `strategy_runs` | Version, evaluation time, data watermark, status, error |
| `strategy_signals` | Immutable id, run, lifecycle id, action, score, times, quote reference, validation status |
| `signal_factors` | Signal, factor, value, weight, contribution, source ids |
| `signal_history` | Signal, transition, reason, effective time. Append only |
| `signal_outcomes` | Signal, horizon, outcome version, gross and net scenario returns, coverage |
| `strategy_performance` | Version, interval, metrics, sample count, method name |
| `strategy_weights` | Version, factor, weight, effective time |
| `strategy_models` | Model id, strategy, family. Unused until the ML gate is approved |
| `strategy_model_versions` | Artifact hash, training metadata, feature schema |
| `strategy_execution_logs` | Run, severity, message. Evaluation logs only |
| `strategy_checkpoints` | Consumer name, finalized watermark, update time |

## Constraints

Financial amounts are `numeric`, not floating point. Times are `timestamptz` UTC. Signals are immutable: a change is a history row. Idempotency key is strategy version, lifecycle id, evaluation time, and input version. One active signal per strategy version and lifecycle is enforced by a partial unique index when that phase is approved.

`validation_status` includes `UNVALIDATED`. There is no check that allows this application to set `VALIDATED`.

Partitioning is not proposed. The warehouse has 208 blocks. A partition plan waits for a measured volume.

## Rollback

Phase 03 tests the migration on a database whose name ends in `_test`, then downgrades. `btis_test` is currently stamped `0003_btas_contracts`, which this branch cannot see. That stamp is resolved before a BTSS migration shares that database. Production `btis` is not the test target.

# Database design

Revision `0004_btss_schema` creates schema `btss` on a database that is already at `0003_btas_contracts`. Production `btis` was left on `0001_initial_schema`.

A later approved migration adds schema `btss` in the same database. It does not alter BTIS or BTAS rows. Foreign keys point at `btis.subnet_lifecycles` and, when a block is cited, `btis.blocks`. Deletes do not cascade.

Proposed tables:

| Table | Purpose |
| --- | --- |
| `strategies` | Stable id, name, description, status `DRAFT`, `RESEARCH`, `DISABLED`, or externally `VALIDATED` |
| `strategy_versions` | Version, code hash, config hash, created time |
| `strategy_parameters` | Typed parameters and units for one version |
| `strategy_conditions` | Threshold, comparison, and rationale |
| `strategy_runs` | Evaluation time, data watermark, status, error |
| `strategy_signals` | Immutable signal, lifecycle id, action, score, quote reference, `UNVALIDATED` |
| `signal_factors` | Factor name, value, weight, contribution, source ids |
| `signal_history` | Append-only transition, reason, effective time |
| `signal_outcomes` | Horizon, outcome version, gross and net scenario returns, coverage |
| `strategy_performance` | Interval metrics and sample counts |
| `strategy_weights` | Factor weights and effective time |
| `strategy_models` | Optional model family. Empty until ML is approved |
| `strategy_model_versions` | Artifact hash and training metadata |
| `strategy_execution_logs` | Evaluation log only. No submission record |
| `strategy_checkpoints` | Consumer name, finalized watermark, update time |

Amounts are `numeric` integers for rao and `numeric` for ratios. Times are `timestamptz` UTC. JSONB holds evidence beside the key columns, not instead of them.

Partitioning is not proposed. The warehouse has 208 blocks. A partition plan waits for a measured volume.

Idempotency key: strategy version, lifecycle id, evaluation block, input version. A replay updates nothing if that key exists. History rows are inserted, not overwritten.

Rollback of the future migration must drop schema `btss` and leave schema `btis` in place. That test belongs to Phase 03 on `btis_test` only.

# Data dictionary

Proposed columns. No table was created.

## strategy_signals

| Column | Unit and meaning |
| --- | --- |
| `signal_id` | Opaque unique id |
| `network` | Chain identity, for this warehouse `finney` |
| `lifecycle_id` | `btis.subnet_lifecycles.id`. Not netuid |
| `netuid` | Display only |
| `strategy_version_id` | Version row |
| `action` | `BUY`, `HOLD`, `REDUCE`, `SELL`, `NO_SIGNAL`, `BLOCKED` |
| `signal_score` | Research score. Null when blocked for a missing factor. Not a probability |
| `score_is_probability` | False unless a later approved model emits a calibrated probability |
| `as_of` | Evaluation instant, UTC |
| `expires_at` | Horizon end. Null if the strategy has no horizon |
| `reference_price_rao` | Spot TAO per alpha in rao, or null |
| `entry_quote_tao_per_alpha` | Runtime quote, or null |
| `target_scenario_price` | Scenario price, or null. Not a forecast claim |
| `invalidation_price` | Threshold that would invalidate the intention |
| `gross_scenario_return` | Ratio from the documented reward formula, or null |
| `net_scenario_return` | Quote-based net return, or null when either quote is missing |
| `data_quality` | For example `INCOMPLETE_QUOTE` |
| `status` | `CREATED`, `ACTIVE`, `EXPIRED`, `INVALIDATED`, `SUPERSEDED` |
| `validation_status` | `UNVALIDATED` |
| `execution_enabled` | False |
| `input_version` | Hash of the feature snapshot ids |
| `block_number` | Height of the inputs |
| `block_hash` | Hash at that height, when the warehouse has it |

## signal_outcomes

`gross_return` and `net_return` stay null until the horizon is available. A pending outcome is not stored as zero and is not a loss. `coverage` names the inputs that were present.

## Amounts already in BTIS

Rao integers live in `numeric(78,0)`. Ratios live in `numeric(38,18)`. BTSS uses those types for the same quantities. The dictionary in `docs/DATA_DICTIONARY.md` remains the meaning of the warehouse columns.

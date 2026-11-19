# Data dictionary

No `btss` column exists yet. The names below are the proposed meanings. Upstream columns keep the BTIS dictionary.

## strategies

| Column | Meaning |
| --- | --- |
| `id` | Stable strategy id |
| `name` | `momentum`, `mean_reversion`, `capital_flow`, `whale`, `breakout`, `rotation`, `liquidity`, `relative_value`, `fusion` |
| `status` | `DRAFT`, `RESEARCH`, `DISABLED`, `VALIDATED` |
| `validation_status` | `UNVALIDATED` until a later mission says otherwise |

`VALIDATED` is not set by a unit test.

## strategy_signals

| Column | Meaning |
| --- | --- |
| `signal_id` | Immutable id |
| `lifecycle_id` | `btis.subnet_lifecycles.id` |
| `netuid` | Copied for display. Not the identity |
| `action` | `BUY`, `HOLD`, `REDUCE`, `SELL`, `NO_SIGNAL`, `BLOCKED` |
| `signal_score` | Research score. Not a probability |
| `score_is_probability` | false |
| `as_of_block` | Cutoff. Inputs have `block_number <= as_of_block` |
| `reference_price_rao` | Spot TAO per Alpha in rao, or NULL |
| `entry_quote_rao` | Runtime quote, or NULL |
| `data_quality` | Explicit gap, such as `INCOMPLETE_QUOTE` |
| `execution_enabled` | false |
| `reasons` | Text list. Includes the blocked reason when status is blocked |

## signal_outcomes

| Column | Meaning |
| --- | --- |
| `horizon` | Named window. The row is pending until that window has closed |
| `gross_scenario_return` | Reference-price scenario. NULL when price is missing |
| `net_scenario_return` | Quote-based, after entry and exit costs, without counting a fee twice |
| `coverage` | Which inputs were present |

A pending outcome is not stored as 0 and is not a loss.

## strategy_checkpoints

| Column | Meaning |
| --- | --- |
| `consumer` | BTSS consumer name. Not `live_blocks` |
| `watermark_block` | Last block whose signals are complete |

The consumer does not update `btis.collection_checkpoints` stream `live_blocks`.

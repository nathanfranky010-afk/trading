# Integration contracts

Proposed types. No module implements them yet.

Every snapshot carries source ids, network, `subnet_lifecycle_id`, block height and hash when the source is a block, event time, `available_at`, `observed_at`, feature or model version, and a quality status. A null field stays null.

| Type | Required content |
| --- | --- |
| `MarketSnapshot` | Lifecycle, reserves, spot if observed, fee if observed, finalized height |
| `FeatureSnapshot` | Named features, version, the inputs they used |
| `SubnetIdentity` | Lifecycle id, netuid, mechanism, market kind, registration block, end block |
| `PortfolioSnapshot` | Optional. Quantity of Alpha and TAO. Missing means the intention is conditional |
| `QuoteEstimate` | Runtime quote integers, size, direction, block, quote time. Local balancer output is not a quote |
| `StrategyContext` | The snapshots above, strategy version, evaluation instant, regime label |
| `StrategyDecision` | Action, score or null, reasons, blocked reason, factor list |
| `Signal` | Immutable id, decision, validation status, `execution_enabled` false |
| `SignalFactor` | Name, value, weight, contribution, source ids |
| `SignalOutcome` | Horizon, gross and net scenario returns, coverage. Pending stays pending |

## Strategy interface

`validate_config()` fails before evaluation when a parameter is missing or out of its declared range. `required_features()` lists the names that must be non-null. `evaluate(context)` is pure. `explain(decision)` returns the factor list already on the decision. Replaying the same context and version returns the same decision id and payload.

## Actions

`BUY`, `HOLD`, `REDUCE`, `SELL`, `NO_SIGNAL`, `BLOCKED`.

`NO_SIGNAL` means the strategy ran and the gates did not fire. `HOLD` means an existing intention remains. `BLOCKED` means a required input or a hard veto failed. A blocked row may still carry the candidate action that was withheld. Downstream code must require an eligible active status before treating it as an intention to act.

`execution_enabled` is always false in BTSS.

## Upstream reads

BTSS reads `btis` through the reader role. It does not update `live_blocks` or any BTIS fact. BTAS tables are not on production, so there is no regime, score, correlation, or liquidity row to read. Until those rows exist, a strategy that requires them returns `BLOCKED` with the missing feature name.

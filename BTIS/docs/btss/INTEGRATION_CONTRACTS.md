# Integration contracts

These types are `app/strategy/contracts.py`. `UnconfiguredStrategy` accepts no parameters and returns `BLOCKED` with `no_rule_configured`. It is not a trading rule.

Every snapshot carries: source ids, network, spec version, lifecycle id, block number, block hash when the source row has one, event time, `available_at`, `observed_at`, feature version, and quality status. Netuid is informational. The lifecycle id is the identity.

| Type | Required content | If the warehouse cannot fill it |
| --- | --- | --- |
| `SubnetIdentity` | lifecycle id, netuid, mechanism, `market_kind`, `registered_at_block`, `ended_block` | Present for 129 open lifecycles |
| `MarketSnapshot` | reserves, spot, fee, block | Spot and fee are NULL. The snapshot is incomplete |
| `FeatureSnapshot` | named feature, value, as-of block, version | No feature rows exist |
| `QuoteEstimate` | direction, size, output, fee, slippage, impact, quoted block, model version | No stored quote. Do not fill from a local balancer |
| `PortfolioSnapshot` | long Alpha by lifecycle, or `synthetic=true` | Missing. Decisions that need a position return a conditional intention |
| `StrategyContext` | the snapshots above, cutoff block, config hash | Built by the caller. Evaluation does not query |
| `StrategyDecision` | action, reasons, factor values, blocked reason | Not persisted |
| `Signal` | immutable id, decision, validation status `UNVALIDATED`, `execution_enabled=false` | Not persisted |
| `SignalFactor` | name, value, weight, contribution, source ids | Not persisted |
| `SignalOutcome` | horizon, gross and net scenario returns, coverage | Not persisted. Pending is not zero and not a loss |

`QuoteEstimate` comes from a runtime quote at the snapshot height. The constant-product equation in the runtime docs is not a substitute.

Portfolio state is read-only or synthetic. BTSS does not invent a holding to justify a SELL.

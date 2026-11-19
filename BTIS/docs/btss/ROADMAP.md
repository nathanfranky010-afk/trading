# BTSS roadmap

One phase at a time. A phase starts only after it is approved. A missing price stays NULL. No phase sends a transaction.

| Phase | Deliverable | Acceptance before it can be called done |
| --- | --- | --- |
| 01 | This audit | Submitted. Warehouse span and blockers are measured. No strategy code |
| 02 | Architecture types | Contracts match `INTEGRATION_CONTRACTS.md`. Evaluation has no socket, clock, or write |
| 03 | `btss` schema on `btis_test` | Upgrade and downgrade. Production `btis` unchanged unless asked |
| 04 | Registry and eligibility | Invalid config fails before evaluation. A stop resumes from the BTSS checkpoint. `live_blocks` does not move |
| 05 | Momentum and mean reversion | Rising, flat, falling, missing, and zero-volume fixtures. No signal before warm-up. Zero variance has no z |
| 06 | Flow and whale | Emissions-only reserve growth is not a buy. Transfers and failed events are not accumulation |
| 07 | Breakout and rotation | The current bar is outside the prior range. Ties break by lifecycle id. Cash is an allowed weight |
| 08 | Liquidity and relative value | Quote fixtures. Fees are not double counted. Long-only. A missing short leg is explicit |
| 09 | Regime filter | Unknown blocks strategies that require confirmation. Transitions use only prior bars |
| 10 | Fusion | Weights, veto, exact score boundaries, and missing factors |
| 11 | Signal lifecycle | Expiry, restart, duplicate key, and SELL with no position |
| 12 | ML | Deferred while the data gate in `ML_MODEL_CARDS.md` fails |
| 13 | Monitoring | Pending outcomes are not zeros. Outcomes are not fed into the past decision |
| 14 | API and dashboard | Read-only, UTC, empty and error states, no execution control |
| 15 | Replay and BTBS handoff | Same code, historical clock, no future rows |

Phases 05 through 11 still need prices, candles, or quotes that this warehouse does not have. Schema and registry work can land before those repairs. Publishing a signal from the current 208 blocks cannot.

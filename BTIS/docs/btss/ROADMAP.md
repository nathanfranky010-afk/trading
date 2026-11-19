# BTSS roadmap

One phase at a time. A phase starts only after it is approved. A missing price stays NULL. No phase sends a transaction.

| Phase | Deliverable | Acceptance before it can be called done |
| --- | --- | --- |
| 01 | This audit | Accepted when Phase 02 was requested |
| 02 | Architecture types | Accepted when Phase 03 was requested |
| 03 | `btss` schema on `btis_test` | Accepted when Phase 04 was requested |
| 04 | Registry and eligibility | Accepted when Phase 05 was requested |
| 05 | Momentum and mean reversion | Accepted when Phase 06 was requested |
| 06 | Flow and whale | Accepted when Phase 07 was requested |
| 07 | Breakout and rotation | Accepted when Phase 08 was requested |
| 08 | Liquidity and relative value | Accepted when Phase 09 was requested |
| 09 | Regime filter | Accepted when Phase 10 was requested |
| 10 | Fusion | Accepted when Phase 11 was requested |
| 11 | Signal lifecycle | Accepted when Phase 12 was requested |
| 12 | ML | Accepted when Phase 13 was requested |
| 13 | Monitoring | Accepted when Phase 14 was requested |
| 14 | API and dashboard | Accepted when Phase 15 was requested |
| 15 | Replay and BTBS handoff | Submitted. Two candles stay a warm-up. The third candle, close 12, is a buy only when the clock includes it |

Phases 05 through 11 still need prices, candles, or quotes that this warehouse does not have. Schema and registry work can land before those repairs. Publishing a signal from the current 208 blocks cannot.

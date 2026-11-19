# BTSS requirements

Mission 03 produces explainable, versioned trading intentions for later backtesting, risk, paper trading, and execution. It does not place orders.

## In scope

- Read BTIS facts and, once they exist, BTAS research rows.
- Decide eligibility before any strategy runs.
- Evaluate versioned strategies with injected inputs. Evaluation does not read the clock, the network, or the database, and it does not write.
- Fuse eligible factors into one intention.
- Store immutable signals, factors, transitions, and later outcomes.
- Expose a localhost read-only API and dashboard after those phases are approved.

## Out of scope

Live orders, wallet signing, broadcasting, custody, leverage, and short selling. SELL means reduce an existing long Alpha position. Without a position it is an exit intention, not permission to short. No strategy is marked validated because its unit tests passed. No output is a profitability claim.

## Inherited rules

Integer or Decimal amounts. NULL stays NULL. Root is stored and is not a tradable Alpha market. Netuid is not a durable identity when a lifecycle can end. A failed extrinsic and a stake transfer are not trades. Spot candles and executed-trade candles stay separate. Closed windows only. A missing quote blocks a strategy that requires one.

## Phase 01 acceptance

This phase is documentation. It is accepted only when the readiness measurements, the gaps below, and the proposed contracts are approved. No strategy code ships in this phase.

## Gaps that block later phases

| Gap | Effect |
| --- | --- |
| No chain adapter in this tree | Quotes, spot, and new blocks cannot be collected |
| Workers do not open the database | Derived rows cannot be built by the current commands |
| No classified trades, candles, flows, or TAO/USD | Momentum, reversion, flow, whale, breakout, and rotation have no inputs |
| Spot, fee, gamma, and quote weight are null on all 25,671 pool rows | Reference price and fee checks are unavailable in the warehouse |
| About 41 minutes of blocks | Lookbacks of 12, 20, 26, and 30 bars do not have history |
| No ended lifecycle | Netuid reuse is not observed, so the identity rule is untested on live data |
| `btis_test` revision `0003_btas_contracts` is not in this branch | The schema test cannot run until that stamp is resolved without touching production |
| BTAS tables are absent | Regime, score, correlation, and liquidity outputs cannot be consumed |

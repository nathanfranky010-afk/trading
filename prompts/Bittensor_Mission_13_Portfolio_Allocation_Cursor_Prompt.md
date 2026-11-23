# MISSION 13 — Strategy Selection, Portfolio Allocation and Controlled Paper-Trading Experiments

## Role
Act as a principal quantitative portfolio researcher, Bittensor blockchain specialist, Python architect, PostgreSQL engineer, quantitative risk engineer, and trading systems developer.

## Primary objective
Design and integrate a reproducible, risk-aware strategy selection and portfolio allocation framework for the existing Bittensor TAO ↔ Alpha trading platform.

Select evidence-supported strategy candidates, allocate **virtual** capital across strategies and subnets, enforce BTRS risk constraints, and evaluate combined portfolio behavior through controlled BTPS paper-trading experiments. **No real-money trading is permitted.**

## System context
- **BTIS + BTAS:** verified market data, liquidity, analytics.
- **BTSS + BTBS:** versioned signals and validated historical results.
- **Mission 12 research:** out-of-sample evidence and robustness reports, *if implemented*.
- **Mission 13:** candidate selection, allocation, diversification, rebalancing, experiments and attribution.
- **BTRS:** mandatory risk gateway for every proposed trade.
- **BTPS:** isolated virtual portfolios and paper trading only.

Do not assume previous missions have been implemented merely because specifications exist.

## Required development modules
1. Readiness audit and upstream dependency verification.
2. Versioned strategy candidate registry.
3. Transparent strategy selection and rejection rules.
4. Portfolio construction across strategies and subnets.
5. Virtual capital allocation and unallocated TAO reserves.
6. Diversification and correlation analysis.
7. Liquidity-aware allocation and execution capacity.
8. BTRS risk budgeting and exposure enforcement.
9. Versioned rebalancing policies and turnover controls.
10. Controlled, isolated BTPS paper-trading experiments.
11. Performance attribution by strategy and subnet.
12. Fair experiment and benchmark comparison.
13. PostgreSQL persistence and audit trails.
14. Portfolio dashboard and evidence-based readiness states.
15. Explicit approval before any paper-trading promotion.

## Phase 01 — Repository and research readiness audit
**Begin here. Do not modify code.**

1. Inspect BTIS, BTAS, BTSS, BTBS, BTRS, BTPS and BTES.
2. Read existing architecture and development principles.
3. Inspect Mission 12 artifacts and findings, if available.
4. Verify strategy registry and experiment persistence.
5. Verify out-of-sample and walk-forward results.
6. Verify BTBS swap, cost and execution models.
7. Verify BTRS portfolio and position limits.
8. Verify BTPS virtual wallet and accounting functionality.
9. Inspect PostgreSQL schemas, APIs and dashboards.
10. Inventory existing portfolio construction features.
11. Identify integration gaps, blockers and tests.
12. Produce an evidence-based architecture and gap analysis.

## Phase 02 — Strategy candidate selection
After explicit approval:
1. Define versioned eligibility rules.
2. Require verified out-of-sample research evidence.
3. Require minimum historical coverage and feature availability.
4. Validate transaction costs, robustness and parameter stability.
5. Reject candidates with unresolved leakage or invalid runtime assumptions.
6. Record selection/rejection reasons and provenance.
7. Require explicit approval before BTPS promotion.
8. Never select solely on highest historical return.

## Phase 03 — Portfolio construction
1. Map strategy and subnet exposures.
2. Allocate virtual capital under weight constraints.
3. Enforce strategy and subnet concentration limits.
4. Include liquidity-aware sizing and turnover limits.
5. Estimate correlations and covariance with documented sample sufficiency.
6. Maintain unallocated TAO reserves.
7. Ensure deterministic construction and reproducibility.
8. Start with interpretable baseline allocation policies.

## Phase 04 — Portfolio optimization
Evaluate, where supported by data:
- Equal-weight allocation.
- Risk-budgeted allocation.
- Volatility-adjusted allocation.
- Constrained mean-variance optimization.
- Robust covariance estimation.
- Liquidity-constrained allocation.

Use only information available at the historical decision time. Never optimize on final holdout data. Document assumptions, regularization, numerical stability and sensitivity.

## Phase 05 — Risk integration
Enforce BTRS portfolio exposure limits, per-subnet limits, maximum strategy allocations, liquidity and price-impact constraints, drawdown protection, decision expiration, market-data freshness, runtime compatibility, emergency halt and fail-closed processing. No allocator may bypass BTRS.

## Phase 06 — Rebalancing and transaction costs
Implement versioned rebalance policies, intervals, drift thresholds, minimum trade sizes, fees, swap price impact, turnover limits, liquidity checks, deterministic decisions and audit records. Compare net results after execution costs.

## Phase 07 — Controlled paper-trading experiments
1. Create isolated virtual portfolios with reproducible initial balances.
2. Apply approved strategy combinations.
3. Require BTRS validation before every simulated trade.
4. Track positions, virtual wallets, simulated orders and fills.
5. Calculate equity and realized/unrealized PnL.
6. Preserve strategy attribution and experiment identity.
7. Ensure idempotent restart/recovery behavior.
8. Compare experimental variants on consistent conditions.
9. Never submit blockchain transactions.

## Phase 08 — Performance attribution and comparison
Calculate and independently validate net return, realized/unrealized PnL, maximum drawdown, risk-adjusted returns, strategy/subnet contributions, trading costs, turnover, concentration, diversification benefit and benchmark-relative performance. Use consistent periods, capital, valuation and costs. Report uncertainty.

## Phase 09 — PostgreSQL and dashboard
Persist strategy candidates, selection decisions, portfolio versions, allocation policies, weight history, rebalance decisions, experiment runs, attribution records, risk references, performance summaries and audit logs.

Display portfolio allocations, strategy/subnet exposure, virtual equity, risk and concentration, rebalance history, paper-trading performance, experiment comparisons, freshness/readiness and rejected-candidate explanations. Show **only verified stored results**.

## Phase 10 — Testing and acceptance
Test strategy eligibility, out-of-sample evidence, portfolio weight constraints, capital conservation, liquidity limits, BTRS enforcement, covariance math, rebalancing, fees, PnL reconciliation, reproducibility, duplicate prevention, restart recovery, database consistency, APIs, dashboard and existing regression suite.

## Measurable acceptance criteria
- Every selected strategy has verifiable research evidence and provenance.
- All decisions are point-in-time correct and free of look-ahead leakage.
- Strategy/subnet weight constraints and capital accounting reconcile.
- Liquidity, fees and price impact are modeled explicitly.
- BTRS validates every proposed paper trade.
- Rebalance decisions are reproducible and audited.
- Experiments are isolated and restart-safe.
- Attribution calculations pass independent reference tests.
- Dashboard values match persisted experiment records.
- Paper-trading promotion requires explicit approval.
- `execution_enabled=false`; signing and broadcasting remain unreachable.

## Strict development requirements
- Preserve established architecture and development principles.
- Reuse validated functionality; do not fabricate data, signals, trades or performance.
- Do not bypass runtime compatibility or BTRS checks.
- Do not use future information or optimize on final holdout data.
- Do not weaken tests to force success.
- Do not modify production databases or activate services without approval.
- Do not request private keys, sign or broadcast blockchain transactions.
- Keep `execution_enabled=false`.
- Wait for explicit approval before implementation.

## Initial Cursor Agent instruction — Phase 01 only
Read this entire specification and inspect the actual repository. Verify readiness of strategy research, portfolio construction, risk management and paper trading. Return:

1. Current functionality inventory with source-file evidence.
2. Strategy research readiness and missing data.
3. Missing components and root causes.
4. Proposed portfolio architecture and interfaces.
5. Affected files, migrations and APIs.
6. Mathematical and statistical methods.
7. Risk, concentration and liquidity constraints.
8. Measurable acceptance criteria.
9. Testing strategy and safety proofs.
10. Recommended implementation sequence.

**Do not modify code until I explicitly approve the proposed plan.**

## Next mission
**Mission 14 — Paper-Trading Performance Evaluation, Strategy Drift Detection, and Adaptive Risk Monitoring.**

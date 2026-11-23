# MISSION 18 — Multi-Strategy Portfolio Intelligence, Capital Efficiency and Risk-Adjusted Optimization

## Role

Act as a principal quantitative portfolio researcher, Bittensor blockchain specialist, Python software architect, PostgreSQL engineer, numerical optimization specialist, quantitative risk engineer, and trading systems developer.

## Primary objective

Design and integrate a reproducible portfolio intelligence and risk-adjusted capital allocation framework into the existing Bittensor TAO ↔ Alpha trading platform.

The framework must evaluate interactions between strategies and Alpha subnet exposures, estimate portfolio risk, optimize virtual capital allocation, model liquidity and transaction costs, and validate portfolio decisions through controlled out-of-sample research and BTPS paper trading.

No real-money trading is permitted.

## Target architecture

- **BTIS + BTAS:** Verified subnet prices, reserves, liquidity, flows, analytics, and data lineage.
- **BTSS + BTBS + Mission 12:** Strategy signals, historical simulations, and out-of-sample research evidence.
- **Missions 13–17:** Portfolio records, paper-trading evidence, governance, risk, and operational certification.
- **Mission 18 Portfolio Intelligence:** Correlation/covariance, capital efficiency, optimization, liquidity-aware allocation, risk budgeting, rebalancing, stress testing, and validation.
- **BTRS + Governance:** Mandatory risk and authorization gates.
- **BTPS:** Controlled virtual portfolio experiments only.

## Phase 01 — Repository and portfolio readiness audit

Before modifying code:

1. Inspect BTIS, BTAS, BTSS, BTBS, BTRS, BTPS and BTES.
2. Review established architecture and development principles.
3. Inspect Missions 12–17 artifacts and implementation evidence.
4. Verify strategy research and out-of-sample validation.
5. Inspect existing portfolio construction and allocation logic.
6. Verify BTPS virtual wallet and portfolio accounting.
7. Inspect BTRS exposure and liquidity constraints.
8. Review subnet price, liquidity and reserve data.
9. Inspect transaction cost and price-impact models.
10. Inspect PostgreSQL schemas, APIs and dashboards.
11. Identify existing numerical optimization functionality.
12. Identify missing integrations and readiness blockers.
13. Produce a detailed audit and proposed architecture.

Do not assume previous missions have been implemented successfully.

## Phase 02 — Portfolio research dataset

After explicit approval:

1. Build point-in-time strategy return datasets.
2. Align timestamps and valuation conventions.
3. Preserve strategy and subnet version references.
4. Preserve historical data provenance.
5. Handle missing and stale observations explicitly.
6. Avoid survivorship bias in subnet selection.
7. Preserve subnet lifecycle information.
8. Prevent future-data leakage.
9. Define appropriate sampling intervals.
10. Store reproducible dataset fingerprints.

Do not fill missing observations with fabricated prices or returns.

## Phase 03 — Correlation and covariance research

Implement and validate:

- Strategy return correlations
- Alpha subnet return correlations
- Portfolio covariance estimates
- Rolling correlation analysis
- Correlation regime changes
- Shrinkage covariance estimators
- Numerical conditioning checks
- Effective diversification measures
- Marginal risk contributions
- Estimation uncertainty

Handle insufficient data and unstable covariance matrices explicitly. Distinguish correlations of underlying assets from correlations of strategies that generate overlapping economic exposures.

## Phase 04 — Capital efficiency analysis

Evaluate:

1. Virtual capital utilization.
2. Unallocated TAO reserves.
3. Risk-adjusted capital efficiency.
4. Marginal contribution of each strategy.
5. Marginal contribution of each subnet.
6. Liquidity-adjusted capacity.
7. Turnover and transaction cost burden.
8. Concentration risk.
9. Portfolio drawdown contribution.
10. Sensitivity to allocation changes.

Use clearly defined mathematical metrics.

## Phase 05 — Portfolio optimization

Implement and compare appropriate approaches:

1. Equal-weight allocation.
2. Volatility-adjusted allocation.
3. Risk-budgeted allocation.
4. Constrained mean-variance optimization.
5. Robust covariance-based optimization.
6. Liquidity-constrained allocation.
7. Turnover-aware optimization.

A candidate mean-variance objective is:

```text
maximize over w: wᵀμ − λ(wᵀΣw) − Cost(w, w_previous)
subject to: Σᵢ wᵢ ≤ 1; 0 ≤ wᵢ ≤ wᵢ,max;
            BTRS risk, liquidity, turnover, and subnet exposure constraints
```

Here `w` is portfolio weights, `μ` estimated expected returns, and `Σ` the covariance matrix. Expected-return and covariance estimation uncertainty must be evaluated.

Requirements:

- Use only information available at each decision timestamp.
- Apply explicit allocation constraints.
- Preserve deterministic configurations.
- Validate numerical convergence.
- Reject infeasible optimization results.
- Document objective functions and assumptions.
- Compare against simple baselines.
- Preserve optimization experiment evidence.

Do not optimize on final holdout results.

## Phase 06 — Liquidity-aware allocation

Integrate chain-compatible TAO ↔ Alpha swap modeling.

Validate:

1. Historical pool and reserve state.
2. Runtime compatibility.
3. Price-impact calculations.
4. Transaction fee assumptions.
5. Minimum executable trade sizes.
6. Per-subnet execution capacity.
7. Allocation concentration limits.
8. Liquidity deterioration scenarios.
9. Slippage sensitivity.
10. Cost-aware allocation feasibility.

Do not assume infinite liquidity or fixed execution prices.

## Phase 07 — Portfolio risk budgeting

Integrate with BTRS:

1. Maximum portfolio exposure.
2. Maximum strategy allocation.
3. Maximum subnet allocation.
4. Correlated exposure limits.
5. Drawdown constraints.
6. Liquidity limits.
7. Volatility-based risk budgets.
8. Stale-data rejection.
9. Runtime compatibility enforcement.
10. Emergency suspension behavior.

Risk decisions must be explainable and auditable. The allocator must never bypass BTRS.

## Phase 08 — Dynamic rebalancing

Implement:

1. Versioned rebalance policies.
2. Scheduled and threshold-based rebalancing.
3. Allocation drift monitoring.
4. Turnover limits.
5. Minimum trade thresholds.
6. Cost-aware rebalance decisions.
7. Liquidity checks.
8. BTRS validation.
9. Deterministic rebalance records.
10. Restart-safe processing.

Rebalancing must not silently increase risk beyond approved limits.

## Phase 09 — Stress and market regime testing

Evaluate:

- Broad TAO market declines
- Correlated Alpha subnet drawdowns
- Sudden liquidity deterioration
- Transaction cost increases
- Volatility regime transitions
- Concentration shocks
- Strategy correlation breakdown
- Missing or stale data
- Runtime incompatibility
- Delayed or failed simulated execution

Separate historical scenarios from synthetic stress tests. Do not present synthetic scenarios as observed blockchain events.

## Phase 10 — Out-of-sample portfolio validation

Implement:

1. Chronological training and test separation.
2. Walk-forward allocation evaluation.
3. Training-only parameter estimation.
4. Frozen out-of-sample portfolio policies.
5. Appropriate purging or embargo.
6. Robustness and parameter sensitivity.
7. Transaction cost-adjusted comparisons.
8. Statistical uncertainty evaluation.
9. Multiple-testing safeguards.
10. Untouched final holdout evaluation.

Avoid repeated optimization against final test results.

## Phase 11 — Controlled BTPS portfolio experiments

Integrate with BTPS to:

1. Create isolated virtual portfolios.
2. Assign reproducible starting balances.
3. Apply versioned allocation policies.
4. Enforce BTRS before simulated trades.
5. Simulate liquidity-aware swaps.
6. Record virtual positions and fills.
7. Reconcile virtual wallet balances.
8. Attribute portfolio PnL.
9. Compare allocation policies.
10. Support deterministic recovery.

No real blockchain transactions are permitted.

## Phase 12 — PostgreSQL and dashboard

Implement or extend:

- Portfolio research dataset registry
- Correlation and covariance estimates
- Optimization experiment records
- Allocation policy versions
- Portfolio weight histories
- Risk contribution records
- Liquidity constraint evaluations
- Rebalance decision records
- Stress-test results
- Out-of-sample validation results
- BTPS experiment references
- Audit and provenance records

Dashboard requirements:

- Portfolio allocation overview
- Strategy and subnet exposure
- Correlation matrix
- Risk contribution analysis
- Capital efficiency metrics
- Liquidity and capacity indicators
- Optimization comparisons
- Rebalancing history
- Stress-test outcomes
- Out-of-sample performance
- Data freshness and readiness

Display only verified results.

## Phase 13 — Governance and controlled promotion

Integrate with Mission 15 governance:

1. Version allocation policies.
2. Preserve research evidence.
3. Validate certification compatibility.
4. Require BTRS approval.
5. Require explicit authorized promotion.
6. Prevent unapproved policy activation.
7. Prevent silent risk-limit increases.
8. Record approval scope and expiration.
9. Support safe suspension and rollback.
10. Preserve complete audit history.

A superior backtest result must not automatically activate an allocation policy.

## Phase 14 — Integration testing and acceptance

Test:

1. Point-in-time dataset construction.
2. Timestamp and valuation alignment.
3. Correlation calculations.
4. Covariance estimation.
5. Numerical optimization stability.
6. Constraint feasibility.
7. Capital conservation.
8. Liquidity and price-impact mathematics.
9. Risk contribution calculations.
10. Rebalancing accounting.
11. Out-of-sample isolation.
12. Experiment reproducibility.
13. BTRS enforcement.
14. Governance authorization.
15. BTPS accounting reconciliation.
16. Restart recovery.
17. Database consistency.
18. API and dashboard correctness.
19. Existing regression tests.

Use deterministic fixtures and independent reference calculations.

## Strict development requirements

- Preserve established architecture and development principles.
- Reuse validated components.
- Do not fabricate blockchain data, signals, results or research evidence.
- Do not bypass runtime compatibility checks.
- Do not use future information.
- Do not optimize on final holdout data.
- Do not weaken BTRS risk controls.
- Do not bypass strategy governance.
- Do not automatically promote allocation policies.
- Do not automatically increase approved exposure.
- Do not modify production databases without approval.
- Do not activate production services without approval.
- Keep `execution_enabled=false`.
- Do not request private keys.
- Do not sign or broadcast blockchain transactions.
- Wait for explicit approval before implementation phases.

## Initial Cursor instruction

Begin with **Phase 01 only**.

Inspect the actual repository and determine the readiness of portfolio research, covariance analysis, optimization, liquidity modeling, risk enforcement, and controlled paper-trading infrastructure.

Provide:

1. Existing functionality inventory.
2. Verified status of relevant previous missions.
3. Missing components and root causes.
4. Proposed portfolio intelligence architecture.
5. Affected source files and database migrations.
6. Mathematical and numerical optimization methods.
7. Risk and liquidity constraints.
8. Out-of-sample validation strategy.
9. Measurable acceptance criteria.
10. Testing plan and recommended implementation sequence.

**Do not modify code until I explicitly approve the proposed plan.**

## Mission acceptance criteria

- [ ] Portfolio research datasets are point-in-time correct.
- [ ] Correlation and covariance calculations are independently verified.
- [ ] Portfolio optimization respects all allocation constraints.
- [ ] Infeasible or unstable solutions are rejected.
- [ ] Liquidity and price impact are modeled using compatible chain state.
- [ ] BTRS enforces portfolio risk limits.
- [ ] Rebalancing accounts for costs and capital conservation.
- [ ] Out-of-sample validation prevents optimization leakage.
- [ ] BTPS experiments remain isolated and reproducible.
- [ ] Allocation policy promotion requires explicit approval.
- [ ] `execution_enabled` remains `false`.

## Next mission

**Mission 19 — Portfolio Stress Intelligence, Tail-Risk Modeling & Adaptive Capital Protection.**

Begin Mission 18 with the Phase 01 audit and await explicit approval before implementation.

# MISSION 19 — Portfolio Stress Intelligence, Tail-Risk Modeling and Adaptive Capital Protection

## Role

Act as a principal quantitative risk architect, Bittensor blockchain engineer, Python software architect, PostgreSQL engineer, statistical risk-modeling specialist, trading systems reliability engineer, and independent model validation reviewer.

## Primary objective

Design and integrate an evidence-based portfolio stress intelligence and adaptive capital protection framework into the existing Bittensor TAO ↔ Alpha trading platform.

The framework must quantify severe portfolio losses, model liquidity crises and correlated subnet shocks, validate tail-risk estimates, and enforce controlled capital protection through existing BTRS and BTPS mechanisms.

No real-money trading is permitted.

## Phase 01 — Repository and risk readiness audit

Before modifying code:

1. Inspect BTIS, BTAS, BTSS, BTBS, BTRS, BTPS and BTES.
2. Review established architecture and development principles.
3. Inspect Missions 12–18 specifications and available implementation evidence.
4. Verify current risk limits, exposure models and portfolio allocation logic.
5. Inspect portfolio accounting and valuation conventions.
6. Inspect subnet prices, liquidity reserves and historical data coverage.
7. Review current drawdown, volatility and concentration calculations.
8. Inspect historical stress and risk-model capabilities.
9. Inspect governance, approvals, certification and suspension controls.
10. Inspect PostgreSQL schemas, APIs, dashboards and worker entrypoints.
11. Identify runtime compatibility and point-in-time integrity risks.
12. Identify missing capabilities and integration blockers.
13. Produce a detailed audit and proposed architecture.

Do not assume previous missions have been implemented successfully.

**Do not modify code during Phase 01.**

## Phase 02 — Stress research dataset

After explicit approval:

1. Build reproducible historical portfolio risk datasets.
2. Align strategy, subnet and portfolio timestamps.
3. Preserve valuation currency and TAO denomination conventions.
4. Preserve finalized blockchain provenance.
5. Preserve subnet lifecycle and availability history.
6. Detect missing, stale and inconsistent observations.
7. Prevent future-data leakage and survivorship bias.
8. Preserve portfolio position and allocation snapshots.
9. Track data-quality classifications and exclusions.
10. Store immutable dataset fingerprints.

Do not fabricate missing prices, reserves, positions or returns.

## Phase 03 — VaR and Expected Shortfall modeling

Implement and compare:

1. Historical simulation VaR.
2. Historical simulation Expected Shortfall.
3. Parametric approaches where assumptions are defensible.
4. Filtered historical simulation where justified.
5. Portfolio and strategy-level tail-risk attribution.
6. Multiple confidence levels and risk horizons.
7. Rolling risk estimates.
8. Estimation uncertainty and sample adequacy checks.
9. Model diagnostics and limitation reports.
10. Independent numerical reference tests.

Specify confidence level, loss sign convention, valuation currency and holding period for every estimate.

Do not treat VaR as a maximum possible loss.

Do not claim tail-model accuracy without independent validation.

### Mathematical conventions

For portfolio loss L and confidence level α:

- VaR_α(L) = inf{ℓ : P(L ≤ ℓ) ≥ α}.
- ES_α(L) = (1 / (1 − α)) ∫[α,1] VaR_u(L) du.

Validate finite-sample quantile conventions and treatment of discrete loss distributions explicitly.

## Phase 04 — Historical and hypothetical stress testing

Implement:

1. Historical market shock replay.
2. TAO-wide drawdown scenarios.
3. Correlated Alpha subnet decline scenarios.
4. Subnet-specific collapse scenarios.
5. Volatility expansion scenarios.
6. Cross-strategy loss amplification.
7. Reverse stress tests.
8. Combined price and liquidity shocks.
9. Scenario severity and provenance records.
10. Deterministic stress replay.

Clearly distinguish observed historical events from hypothetical and synthetic scenarios.

## Phase 05 — Liquidity crisis modeling

Integrate runtime-compatible TAO ↔ Alpha swap mathematics.

Validate:

1. Historical reserve and liquidity states.
2. Stress-adjusted executable quantities.
3. Nonlinear swap price impact.
4. Transaction fee assumptions.
5. Liquidity withdrawal scenarios.
6. Exit capacity constraints.
7. Sequential trade impact.
8. Infeasible liquidation conditions.
9. Portfolio-level stressed execution costs.
10. Sensitivity to runtime changes.

Do not assume all positions can be liquidated instantly.

Do not use fixed slippage percentages as a substitute for validated swap mechanics.

## Phase 06 — Correlation breakdown and contagion

Analyze:

1. Rolling strategy correlations.
2. Rolling Alpha subnet correlations.
3. Correlation instability.
4. Concentrated economic exposures.
5. Shared TAO market factor exposure.
6. Liquidity-linked contagion.
7. Systemic shock amplification.
8. Tail dependence where supported by data.
9. Portfolio diversification breakdown.
10. Model uncertainty.

Avoid interpreting noisy correlations as established causal relationships.

## Phase 07 — Drawdown and capital-at-risk intelligence

Implement:

1. Portfolio equity high-water marks.
2. Realized and unrealized drawdown.
3. Drawdown duration.
4. Historical recovery behavior.
5. Stress-implied capital losses.
6. Concentration-adjusted loss analysis.
7. Liquidity-adjusted loss estimates.
8. Strategy and subnet loss attribution.
9. Virtual capital preservation thresholds.
10. Risk budget exhaustion indicators.

Distinguish descriptive historical metrics from uncertain forward-looking estimates.

## Phase 08 — Adaptive capital protection

Design versioned protective policies with states such as:

- NORMAL
- WATCH
- PROTECT
- SUSPEND

Requirements:

1. Explicit policy thresholds.
2. Deterministic state transitions.
3. Hysteresis and cooldown controls where justified.
4. Risk-reducing exposure ceilings.
5. Approved virtual allocation reductions.
6. Stale-data fail-closed behavior.
7. Unavailable-model fallback rules.
8. Audit records for every transition.
9. Explicit reactivation authorization.
10. No automatic increase in approved risk limits.

Protective actions must be routed through BTRS and existing governance.

Do not create a parallel risk enforcement system that bypasses BTRS.

## Phase 09 — BTRS and BTPS integration

Integrate:

1. Portfolio stress outputs into BTRS decision inputs.
2. Approved protection policies.
3. Risk budget constraints.
4. Virtual capital allocation limits.
5. Controlled BTPS exposure reductions.
6. Simulated swap feasibility checks.
7. Virtual wallet reconciliation.
8. Deterministic event and decision records.
9. Restart-safe protective actions.
10. Complete end-to-end audit traces.

Reject any action that cannot be safely evaluated.

No real blockchain transactions are permitted.

## Phase 10 — Independent model validation

Validate:

1. VaR quantile calculations.
2. Expected Shortfall calculations.
3. Confidence-level and horizon conventions.
4. VaR exception counts and clustering.
5. Conditional coverage where statistically appropriate.
6. Expected Shortfall backtesting using defensible methods.
7. Sample-size adequacy.
8. Stress scenario arithmetic.
9. Swap price-impact calculations.
10. Portfolio capital conservation.
11. Numerical stability.
12. Model sensitivity and limitations.

Use independent reference implementations or mathematically constructed test fixtures.

Do not compare an implementation only against itself.

Do not represent inadequate sample coverage as successful validation.

## Phase 11 — Operational resilience and recovery

Test:

1. Stale market data.
2. Missing liquidity observations.
3. RPC failures.
4. Runtime incompatibility.
5. Worker termination.
6. Interrupted database transactions.
7. Duplicate risk events.
8. Out-of-order observations.
9. Concurrent protective decisions.
10. Restart during simulated exposure reduction.
11. Certification invalidation.
12. Recovery and reconciliation.

Use controlled, non-destructive fault injection.

Fail closed when critical risk evidence is unavailable.

## Phase 12 — PostgreSQL and dashboard

Implement or extend:

- Risk-model version registry
- Risk dataset provenance
- VaR and Expected Shortfall estimates
- Stress scenario definitions
- Stress scenario results
- Liquidity crisis evaluations
- Correlation breakdown indicators
- Drawdown and capital-at-risk metrics
- Protective policy versions
- Protective state transitions
- BTRS decisions
- BTPS protective simulations
- Model validation evidence
- Incidents and recovery records
- Certification and governance references

Dashboard requirements:

- Portfolio tail-risk overview
- VaR and Expected Shortfall by horizon
- Stress scenario loss estimates
- Liquidity-adjusted exit capacity
- Concentration and contagion indicators
- Drawdown and virtual capital exposure
- Current protective state
- Active policy constraints
- Risk-model validation status
- Data freshness and runtime compatibility
- Incidents and recovery
- Evidence provenance

Display only verified calculations and explicitly identify model limitations.

## Phase 13 — Governance and certification

Integrate with Missions 15–17:

1. Immutable model and policy versions.
2. Explicit risk-model approval scope.
3. Independent validation evidence.
4. Certification compatibility checks.
5. Authorized protective policy activation.
6. Automatic invalidation after material changes.
7. Audit trails for approvals and revocations.
8. Safe suspension behavior.
9. Controlled reactivation.
10. No unauthorized policy escalation.

A new risk model must not automatically become authoritative because it produces lower estimated losses.

## Phase 14 — End-to-end acceptance

Test:

1. Point-in-time data integrity.
2. Historical portfolio reconstruction.
3. VaR and Expected Shortfall correctness.
4. Model backtesting and diagnostics.
5. Historical versus hypothetical scenario labeling.
6. Liquidity crisis mathematics.
7. Correlation and concentration analysis.
8. Drawdown calculations.
9. Protection state transitions.
10. BTRS enforcement.
11. BTPS accounting reconciliation.
12. Governance authorization.
13. Certification invalidation.
14. Restart and idempotency.
15. Database consistency.
16. Dashboard and API correctness.
17. Existing regression tests.
18. Execution safety.

Use deterministic fixtures, independent reference calculations and reproducible evidence.

## Strict development requirements

- Preserve established architecture and development principles.
- Reuse validated components.
- Do not fabricate blockchain data, market history or risk results.
- Do not bypass runtime compatibility checks.
- Do not use future information.
- Do not weaken BTRS limits.
- Do not bypass governance or certification.
- Do not automatically increase risk exposure.
- Do not automatically reactivate suspended strategies.
- Do not claim predictive accuracy without validation.
- Do not modify production databases without approval.
- Do not run destructive fault injection without approval.
- Do not activate production services without approval.
- Keep `execution_enabled=false`.
- Do not request private keys.
- Do not sign or broadcast blockchain transactions.
- Wait for explicit approval before implementation phases.

## Initial Cursor instruction

**Begin with Phase 01 only.**

Inspect the actual repository and determine the current readiness of portfolio stress testing, tail-risk estimation, liquidity crisis modeling, adaptive protection, risk governance and paper-trading integration.

Provide:

1. Existing functionality inventory.
2. Verified implementation status of previous missions.
3. Missing capabilities and root causes.
4. Proposed architecture.
5. Affected files and PostgreSQL migrations.
6. Mathematical models and independent validation methods.
7. Liquidity and systemic risk assumptions.
8. Adaptive protection and BTRS integration design.
9. Measurable acceptance criteria.
10. Testing plan and recommended implementation sequence.

**Do not modify code until I explicitly approve the proposed plan.**

## Mission acceptance criteria

- [ ] Risk datasets preserve point-in-time blockchain and portfolio provenance.
- [ ] VaR and Expected Shortfall calculations pass independent reference tests.
- [ ] Tail-risk estimates include model uncertainty and sample adequacy.
- [ ] Historical and hypothetical stress scenarios remain distinguishable.
- [ ] Liquidity crisis models use runtime-compatible swap mechanics.
- [ ] Portfolio contagion and concentration analyses are reproducible.
- [ ] Drawdown and capital-at-risk calculations reconcile with BTPS.
- [ ] Adaptive protection follows approved, deterministic state transitions.
- [ ] BTRS and governance cannot be bypassed.
- [ ] Missing critical risk data triggers fail-closed behavior.
- [ ] Recovery and certification invalidation are tested.
- [ ] `execution_enabled=false` remains enforced; signing and broadcasting are unreachable.

## Next mission preview

**Mission 20 — Intelligent Market Regime Detection, Strategy Adaptation & Predictive Risk Intelligence.**

Mission 20 may evaluate changing Bittensor market conditions and validated, governed predictive models for controlled paper-trading decisions. It does not authorize live trading.

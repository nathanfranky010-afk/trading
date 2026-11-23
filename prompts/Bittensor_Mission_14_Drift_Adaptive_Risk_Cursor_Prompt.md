# MISSION 14 — Paper-Trading Performance Evaluation, Strategy Drift Detection & Adaptive Risk Monitoring

## Role
Act as a principal quantitative researcher, Bittensor blockchain engineer, Python software architect, PostgreSQL engineer, statistical risk specialist, and trading infrastructure reliability engineer.

## Primary objective
Design and integrate a continuous strategy performance monitoring and adaptive risk management framework into the existing Bittensor TAO ↔ Alpha trading platform. Detect evidence-supported strategy deterioration, monitor changing market conditions, and enforce predefined risk responses during controlled paper trading. Distinguish statistically credible deterioration from normal market variability. **Real-money trading is prohibited.**

## Architecture and dependencies
- **BTIS + BTAS:** verified blockchain observations, liquidity, features, and market regimes.
- **BTSS + BTBS + Mission 12:** versioned strategies, backtests, frozen out-of-sample research evidence.
- **BTPS + Mission 13:** paper trades, virtual portfolios, capital allocations, accounting and experiment records.
- **Mission 14 monitoring engine:** performance evaluation, drift detection, drawdowns, regime and liquidity monitoring, alerting and lifecycle recommendations.
- **BTRS:** sole policy-enforcement gateway for simulated risk exposure.
- **PostgreSQL and dashboard:** persistent evidence, decisions, incidents, checkpoints and verified visualizations.

Do not assume prior missions are implemented: verify actual repository state and tests first.

## Phase 01 — Repository and operational readiness audit (AUDIT ONLY)
Before modifying any code:
1. Inspect BTIS, BTAS, BTSS, BTBS, BTRS, BTPS and BTES.
2. Review established architecture, development principles and relevant mission artifacts.
3. Verify Mission 12 and 13 implementation status and actual research evidence.
4. Verify BTPS virtual wallet, paper fills, accounting, and reconciliations.
5. Inspect BTRS policies, authorization, fail-closed behavior and enforcement interfaces.
6. Inspect strategy lifecycle state, incident handling, worker scheduling and checkpoints.
7. Review PostgreSQL schemas, migrations, APIs, dashboards and existing tests.
8. Identify reusable components, blockers, root causes and risks.
9. Propose architecture, affected files, migrations, mathematical methods and test plan.
10. Provide measurable acceptance criteria; **stop and wait for explicit approval**.

## Phase 02 — Frozen performance baselines and monitoring datasets
After explicit approval:
1. Define immutable, versioned baselines using valid out-of-sample evidence.
2. Preserve strategy ID/version, parameters, subnet, dataset version and experiment ID.
3. Preserve observation and availability timestamps and block provenance.
4. Define monitoring windows, expected distributions and minimum sample thresholds.
5. Verify accounting reconciliation before performance evaluation.
6. Exclude or quarantine stale, incomplete, duplicated or invalid observations.
7. Preserve feature lineage and historical subnet eligibility.
8. Avoid look-ahead leakage and survivorship bias.
9. Record reference uncertainty and modeling assumptions.
10. Never silently refresh a baseline using the same observations under test.

## Phase 03 — Paper-trading performance evaluation
Calculate and test net returns, realized/unrealized PnL, equity, maximum drawdown, rolling volatility, Sharpe and Sortino ratios, turnover, trading costs, strategy/subnet contribution and benchmark-relative performance. Ensure consistent capital bases, time windows, valuation conventions and transaction costs. Return `INSUFFICIENT_DATA` rather than invented statistics when sample size or coverage is inadequate.

## Phase 04 — Strategy performance drift detection
Evaluate and justify methods suited to the actual data:
- Rolling distribution and benchmark-relative comparisons.
- Sequential change detection, including CUSUM where appropriate.
- Drawdown-based and persistent cost-adjusted underperformance rules.
- Confidence intervals and dependence-aware bootstrap uncertainty.
- Trade outcome distribution changes.
- Controls for repeated monitoring and multiple hypothesis testing.
- Minimum effective sample sizes and calibrated alert thresholds.

Account for serial dependence, overlapping observations, changing exposures and nonstationarity. **A short-term loss is not automatically evidence of drift.** Keep detection evidence separate from risk-policy actions.

## Phase 05 — Feature quality and market-regime drift
Monitor price returns, volatility, liquidity, pool reserves, price impact, capital flows, feature missingness/freshness, runtime compatibility and regime transitions. Distinguish corrupted or delayed inputs from real market distribution changes. Use point-in-time comparisons only; report unsupported regimes and insufficient historical baselines explicitly.

## Phase 06 — Adaptive risk policy integration
Design versioned, deterministic, explainable BTRS policies that can maintain exposure, reduce permitted exposure, block new simulated entries, suspend strategies, or require manual review. Enforce fail-closed behavior on critical data or policy uncertainty. Record policy version, triggering evidence, decision timestamp, strategy and affected portfolio. **Automatic risk increases, reactivation and live promotion are prohibited without separate explicit approval.** No direct bypass of BTRS.

## Phase 07 — Strategy lifecycle management
Define states `CANDIDATE`, `PAPER_ACTIVE`, `WATCH`, `REDUCED`, `SUSPENDED`, `RETIRED`. Specify allowed transitions, authorization, transition reasons, evidence references, idempotency, concurrency control, restart recovery and immutable audit history. Suspended strategies cannot open new simulated positions. Reactivation requires explicit authorization.

## Phase 08 — Alerts and incident handling
Support alerts for excessive drawdown, persistent negative performance, supported drift, unexpected trading costs, liquidity deterioration, regime shifts, stale data, accounting mismatch, policy violations and worker failure. Each incident includes severity, affected strategy/portfolio, timestamps, evidence, suggested response, acknowledgment and resolution status. Deduplicate repeated alerts and avoid alarm storms.

## Phase 09 — PostgreSQL, API and monitoring dashboard
Implement or extend versioned baseline records, observations, drift test results, risk policy decisions, lifecycle transitions, incidents, checkpoints and audit records. Dashboard must show verified strategy health, observed versus reference performance, drawdown, volatility, liquidity, regimes, exposure changes, active alerts, decision history and data freshness. Clearly label synthetic fixtures and missing evidence; never fabricate trading results.

## Phase 10 — Tests and acceptance
Use deterministic fixtures and controlled synthetic scenarios to test:
1. Baseline immutability and version lineage.
2. Timestamp integrity, point-in-time correctness and no future-data leakage.
3. Return, drawdown, volatility, attribution and cost calculations.
4. Minimum sample sizes and `INSUFFICIENT_DATA` behavior.
5. False-alarm behavior and repeated-testing safeguards.
6. Missing/stale data and runtime incompatibility fail-closed handling.
7. BTRS exposure reduction and simulated-entry blocking.
8. Suspension and unauthorized reactivation rejection.
9. Duplicate transition prevention and restart recovery.
10. Database constraints, concurrency, API/dashboard correctness.
11. Existing regression and integration tests.

Report test commands, fixtures, observed results, unresolved failures and reproducibility details. Synthetic results must never be presented as live or historical trading evidence.

## Strict development requirements
- Preserve established architecture; reuse validated components.
- No fabricated chain data, signals, performance or experiment outcomes.
- No future information, hidden holdout reuse or unsupported statistical claims.
- No weakened BTRS controls or runtime compatibility checks.
- No automatic exposure increases or suspended-strategy reactivation.
- No production database migrations or service activation without approval.
- **Keep `execution_enabled=false`.**
- **Never request private keys, sign or broadcast blockchain transactions.**
- **Begin with Phase 01 audit only; no implementation changes before approval.**

## Required initial Cursor deliverable
Provide an evidence-grounded audit report containing:
1. Existing functionality inventory and proof of implementation status.
2. Root causes and priority of missing monitoring capabilities.
3. Proposed architecture and integration contracts.
4. Affected source files, tests and database migrations.
5. Mathematical and statistical methods with assumptions.
6. Data-quality rules, sample thresholds and false-alarm controls.
7. Risk policies, lifecycle transitions and approval boundaries.
8. Operational, security and compatibility risks.
9. **Measurable acceptance criteria** for each phase.
10. Ordered implementation plan with dependencies and checkpoints.

**Stop after the report and await explicit approval.**

## Mission 14 completion criteria
- [ ] Baselines are versioned and immutable.
- [ ] Paper accounting reconciles before evaluation.
- [ ] Drift methods address sample size, dependence and repeated testing.
- [ ] Stale/incomplete observations cannot create false approvals.
- [ ] Market changes are distinguished from data-quality failures.
- [ ] Risk reductions flow through BTRS.
- [ ] Suspended strategies cannot open new paper positions.
- [ ] Exposure increases/reactivation require explicit approval.
- [ ] Monitoring decisions and incidents are explainable and auditable.
- [ ] Dashboard shows only verified persisted evidence.
- [ ] `execution_enabled=false` remains enforced.

## Next mission
**Mission 15 — Strategy Governance, Experiment Reproducibility, and Paper-Trading Promotion Gates.**

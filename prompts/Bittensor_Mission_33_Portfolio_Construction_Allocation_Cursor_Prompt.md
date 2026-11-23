# MISSION 33 — Quantitative Trading Platform Strategy Selection, Portfolio Construction & Capital Allocation Robustness Certification

**Project:** Bittensor TAO ↔ Alpha Quantitative Trading Platform  
**Roadmap:** Mission 33 of proposed 40  
**Status:** Development specification, not evidence of implementation  
**Safety:** `execution_enabled=false`; no private keys, signing, broadcasting, live orders, or live-money transactions.

## 1. Mission overview

Mission 33 establishes a comprehensive Strategy Selection, Portfolio Construction, Capital Allocation & Independent Portfolio Robustness Certification Framework. It builds conceptually on Mission 31's certified historical data and Mission 32's execution-aware simulations, subject to verification of their actual repository implementation.

**Central question:** How can we construct a portfolio of TAO ↔ Alpha trading strategies that maximizes risk-adjusted research performance while respecting liquidity, concentration, correlation, capital availability, and independent risk governance?

Individually promising strategies may compete for the same TAO capital, depend on correlated subnet movements, produce conflicting signals, or experience simultaneous losses during stress. Mission 33 addresses those risks through reproducible, point-in-time-correct, execution-aware, independently validated portfolio research. Portfolio allocation recommendations are **not** live trading authorization. BTRS remains the authoritative risk gate; human governance controls activation and deployment.

## 2. Objectives

1. Independent selection of research-validated trading strategies.
2. Portfolio-level strategy eligibility and governance.
3. Risk-adjusted capital allocation across TAO/Alpha strategies.
4. Subnet diversification and concentration controls.
5. Correlation, covariance, and dependency analysis.
6. Liquidity-aware portfolio construction.
7. Execution-cost-aware allocation.
8. Turnover and rebalancing simulation.
9. Shared-capital competition and simultaneous signal resolution.
10. Drawdown, tail-risk, and stress analysis.
11. Regime-aware allocation research.
12. Walk-forward and out-of-sample portfolio validation.
13. Allocation stability and sensitivity tests.
14. BTRS-controlled budgets and exposure limits.
15. BTPS virtual portfolio reconciliation.
16. Independent portfolio robustness certification.
17. Dependency-driven certification invalidation.
18. PostgreSQL, API, dashboard, monitoring, and governance integration.

## 3. Target architecture

```text
Certified market data (Mission 31) + execution models (Mission 32)
                            |
          Strategy candidates + BTBS research evidence
                            |
             BTRS policies and capital budgets
                            v
        MISSION 33 — PORTFOLIO RESEARCH ENGINE
          | Strategy eligibility and certification
          | Return, covariance and shared exposures
          | Feasible capital allocation and optimization
          | Liquidity, price impact and turnover costs
          | Risk constraints and BTRS authority
          | Regime, stress and walk-forward validation
          | Independent certification and invalidation
                            v
          BTBS research / BTPS paper portfolios
          Governance / PostgreSQL / API / Dashboard

           NO LIVE EXECUTION — execution_enabled=false
```

The allocation engine proposes research allocations. It does not replace BTRS, self-certify results, approve deployment, or authorize trading.

## 4. Fifteen-phase development plan

| Phase | Name | Objective |
|---|---|---|
| 01 | Repository & Portfolio Readiness Audit | Verify actual implementation, data, risk, and portfolio architecture; **audit only** |
| 02 | Portfolio Contracts & Governance | Define portfolio identities, allocation states, eligibility, and approvals |
| 03 | Strategy Candidate Eligibility | Require independent research validation and relevant certifications |
| 04 | Return, Correlation & Dependency Analysis | Measure covariance, common exposures, and instability |
| 05 | Capital Budgeting & Allocation Models | Construct feasible research allocations under explicit constraints |
| 06 | Liquidity & Execution-Aware Allocation | Include swap impact, capacity, fees, and execution uncertainty |
| 07 | Concentration & Portfolio Risk Controls | Preserve BTRS authority over exposure and loss constraints |
| 08 | Portfolio Rebalancing & Turnover Simulation | Model weight changes, costs, and virtual capital |
| 09 | Regime-Aware Portfolio Research | Evaluate allocation behavior across market regimes |
| 10 | Portfolio Stress & Tail-Risk Validation | Test correlated losses and liquidity shocks |
| 11 | Walk-Forward & Allocation Stability | Evaluate out-of-sample results and sensitivity |
| 12 | Independent Portfolio Certification | Verify models, evidence, assumptions, and governance |
| 13 | PostgreSQL, API & Dashboard | Persist and expose allocations, risk evidence, and certification |
| 14 | Adversarial Portfolio Testing | Test invalid inputs, infeasibility, and simultaneous failures |
| 15 | End-to-End Portfolio Robustness Certification | Independently verify research-to-paper correctness |

## 5. Portfolio research lifecycle

1. **Load eligible strategies:** Check research evidence, certified datasets, execution models, and governance.
2. **Estimate dependencies:** Align point-in-time returns; evaluate covariance, liquidity, and common exposures.
3. **Construct candidate allocations:** Respect capital budgets, constraints, and feasibility.
4. **Apply execution and risk costs:** Model price impact, turnover, and BTRS policy.
5. **Replay portfolio history:** Preserve historical availability, positions, capital, and simultaneous signals.
6. **Test robustness:** Stress, regimes, walk-forward validation, and sensitivity.
7. **Independently certify:** Bind reviewers and evidence to exact versions and scope.
8. **Monitor and invalidate:** Detect stale assumptions, changed dependencies, and revoked evidence.

## 6. Portfolio research methodology

Research-optimal allocations are distinct from executable or risk-feasible allocations. An illustrative objective is:

$$
\max_{\mathbf{w}} \left(\mathbf{w}^{\top}\boldsymbol{\mu} - \lambda\,\mathbf{w}^{\top}\Sigma\mathbf{w} - C(\mathbf{w})\right)
$$

Here, $\boldsymbol{\mu}$ represents estimated returns, $\Sigma$ estimated covariance, $\lambda$ an approved risk-aversion parameter, and $C(\mathbf{w})$ execution and rebalancing costs. This is **illustrative**, not a mandate for mean-variance optimization. Define how capital, nonlinearity, overlapping positions, and costs are measured. Example constraints $\sum_i w_i\leq1$ and $w_i\geq0$ apply only when consistent with the repository's capital and exposure semantics. Preserve BTRS policy authority.

### Robustness dimensions

- Strategy correlation, shared subnet exposure, and unstable relationships.
- Capital competition and conflicting signals.
- Liquidity capacity, reserve-dependent price impact, and trade feasibility.
- Fees, slippage uncertainty, turnover, and rebalancing costs.
- Portfolio drawdowns, tail risk, and correlated losses.
- Regime changes, parameter perturbations, and out-of-sample evaluation.
- Certification validity, BTRS limits, and BTPS virtual-ledger reconciliation.

A favorable historical Sharpe ratio or aggregate return is insufficient for certification.

## 7. Portfolio certification

Proposed primary states: `DRAFT → VALIDATING → VERIFIED → CERTIFIED`. Additional states: `INELIGIBLE`, `INFEASIBLE`, `FAILED`, `EXPIRED`, `REVOKED`, `QUARANTINED`.

Certificates must bind portfolio identity/configuration fingerprint, included strategy versions, dataset and execution-model certifications, evaluation periods, point-in-time rules, allocation algorithm and parameters, capital/liquidity/risk assumptions, BTRS policy version, walk-forward and stress evidence, reviewer identity, scope, expiration, and invalidation triggers. Certification does not activate a portfolio or authorize live trading.

---

# CURSOR AGENT MASTER DEVELOPMENT PROMPT

## Role

Act as a principal Bittensor blockchain engineer, Python quantitative trading systems architect, PostgreSQL database engineer, quantitative portfolio researcher, risk management architect, optimization specialist, liquidity and market microstructure engineer, backtesting architect, paper-trading systems engineer, and independent portfolio validation reviewer.

## Primary objective

Design and integrate a comprehensive strategy selection, portfolio construction, capital allocation, and independent portfolio robustness certification framework into the existing Bittensor TAO ↔ Alpha quantitative trading platform.

Combine eligible research-validated strategies into reproducible, liquidity-aware, risk-governed portfolio research allocations. Account for shared capital, subnet concentration, correlated exposures, execution costs, turnover, liquidity capacity, market regimes, stress losses, parameter instability, and out-of-sample uncertainty.

Integrate with BTAS, BTSS, BTBS, BTRS, BTPS, BTES, research governance, certified data, and execution simulation **where actually implemented**. Never assume prior mission specifications were completed. Never enable live execution.

## PHASE 01 — Repository and Portfolio Readiness Audit (AUDIT ONLY)

Before modifying any code:

1. Inspect BTIS, BTAS, BTSS, BTBS, BTRS, BTPS, and BTES.
2. Review established architecture and development principles.
3. Inspect Missions 12–32 specifications and actual implementation evidence.
4. Verify strategy candidate and selection mechanisms.
5. Inspect strategy validation, certification, and governance.
6. Inspect historical return series, metrics, and point-in-time data availability.
7. Inspect existing portfolio construction and optimization code.
8. Inspect covariance, correlation, and regime analysis.
9. Inspect TAO capital accounting and Alpha position representations.
10. Inspect liquidity capacity and execution simulation assumptions.
11. Inspect BTRS risk budgets, exposure limits, and decision authority.
12. Inspect BTPS virtual wallets, positions, fills, and ledger reconciliation.
13. Inspect simultaneous strategy signals and capital competition handling.
14. Inspect backtesting and paper-trading portfolio consistency.
15. Inspect PostgreSQL schemas, migrations, APIs, dashboards, and tests.
16. Inspect agent permissions, independent validation, monitoring, and release governance.
17. Identify missing portfolio capabilities, root causes, and integration risks.
18. Produce a detailed audit and proposed portfolio architecture.
19. Recommend a phased implementation and independent certification plan.

**STOP after Phase 01. Do not change source code, migrations, configuration, or production data until the user explicitly approves the implementation plan.**

## PHASE 02 — Portfolio Contracts and Governance

After explicit approval:

1. Define portfolio identity.
2. Define portfolio configuration versions.
3. Define strategy membership contracts.
4. Define strategy eligibility states.
5. Define capital budget units.
6. Define allocation weight semantics.
7. Define exposure representations.
8. Define liquidity constraints.
9. Define risk policy bindings.
10. Define allocation lifecycle states.
11. Define certification states.
12. Define human approval boundaries.
13. Define immutable evidence requirements.
14. Define invalidation and revocation rules.
15. Define audit contracts.

Reuse verified repository conventions; avoid conflicting parallel governance systems.

## PHASE 03 — Strategy Candidate Eligibility

1. Integrate strategy candidate registry.
2. Verify research validation.
3. Check data certifications.
4. Check execution model certifications.
5. Check strategy governance state.
6. Verify historical evidence freshness.
7. Require out-of-sample evidence.
8. Verify parameter versions.
9. Check risk policy compatibility.
10. Validate strategy dependencies.
11. Detect duplicate or overlapping strategies.
12. Classify ineligible candidates.
13. Store eligibility evidence.
14. Independently verify eligibility.
15. Fail closed on missing evidence.

Do not automatically activate eligible strategies.

## PHASE 04 — Return, Correlation and Dependency Analysis

1. Align point-in-time returns.
2. Handle missing observations explicitly.
3. Normalize return frequency.
4. Normalize strategy capital usage.
5. Estimate covariance.
6. Estimate correlation.
7. Analyze shared subnet exposures.
8. Analyze common factors.
9. Evaluate regime-dependent correlations.
10. Report small-sample uncertainty.
11. Detect unstable correlations.
12. Cluster dependencies.
13. Prevent lookahead leakage.
14. Version estimation results.
15. Verify independent reference calculations.

Do not assume historical correlations remain stable.

## PHASE 05 — Capital Budgeting and Allocation Models

1. Define capital budgets.
2. Preserve TAO and Alpha capital semantics.
3. Define feasible allocation constraints.
4. Implement baseline allocation methods.
5. Implement risk-adjusted allocation models.
6. Apply constrained optimization.
7. Detect infeasible solutions.
8. Check numerical stability.
9. Use deterministic solver configuration.
10. Ensure allocation reproducibility.
11. Track optimization assumptions.
12. Resolve capital competition.
13. Define conservative fallbacks.
14. Independently verify allocations.
15. Store allocation audit evidence.

Optimizer output is not an authorized portfolio decision.

## PHASE 06 — Liquidity and Execution-Aware Allocation

1. Bind certified pool state.
2. Model trade-size-dependent price impact.
3. Include swap fees.
4. Include latency assumptions.
5. Estimate liquidity capacity.
6. Model rebalancing transaction costs.
7. Account for cross-strategy liquidity competition.
8. Support nonlinear costs.
9. Report capacity uncertainty bounds.
10. Reject infeasible allocations.
11. Test conservative liquidity scenarios.
12. Bind execution model versions.
13. Evaluate cost sensitivity.
14. Independently verify feasibility.
15. Persist execution-aware allocation evidence.

Use protocol-aware swap semantics, not generic order-book assumptions.

## PHASE 07 — Concentration and Portfolio Risk Controls

1. Enforce strategy exposure limits.
2. Enforce subnet concentration limits.
3. Enforce shared-factor exposure limits.
4. Enforce capital budgets.
5. Check drawdown constraints.
6. Check tail-risk limits.
7. Check liquidity risk limits.
8. Evaluate correlated loss scenarios.
9. Integrate BTRS policy authority.
10. Record risk decision provenance.
11. Fail closed on risk checks.
12. Track policy versions.
13. Independently verify risk decisions.
14. Escalate to human governance.
15. Audit risk records.

BTRS remains authoritative.

## PHASE 08 — Portfolio Rebalancing and Turnover Simulation

1. Track target versus actual virtual weights.
2. Define rebalancing triggers.
3. Check available capital.
4. Build execution-aware rebalance plans.
5. Attribute transaction costs.
6. Simulate swap ordering.
7. Resolve simultaneous signals.
8. Track virtual TAO balances.
9. Track virtual Alpha positions.
10. Prevent duplicate actions.
11. Handle rebalance failures.
12. Measure turnover.
13. Reconcile virtual ledger.
14. Support deterministic replay.
15. Independently validate accounting.

Never sign or broadcast blockchain transactions.

## PHASE 09 — Regime-Aware Portfolio Research

1. Define historical regime labels.
2. Enforce point-in-time regime availability.
3. Evaluate regime-specific strategy behavior.
4. Estimate regime-dependent correlations.
5. Analyze liquidity regimes.
6. Research regime-conditioned allocations.
7. Test transition scenarios.
8. Quantify regime uncertainty.
9. Validate out of sample.
10. Prevent overfitting.
11. Compare stable baselines.
12. Define conservative fallback allocations.
13. Version regime evidence.
14. Independently validate regimes.
15. Integrate research governance.

Never use hindsight-only regime labels as decision-time inputs.

## PHASE 10 — Portfolio Stress and Tail-Risk Validation

1. Simulate correlated subnet drawdowns.
2. Simulate TAO-wide shocks.
3. Test Alpha liquidity collapse.
4. Test simultaneous strategy losses.
5. Test rapid reserve movements.
6. Test execution-cost spikes.
7. Test liquidity withdrawal.
8. Test rebalancing failures.
9. Test concentration stress.
10. Calculate portfolio tail-loss metrics.
11. Evaluate recovery sensitivity.
12. Report scenario uncertainty.
13. Verify BTRS limits.
14. Independently calculate stress results.
15. Store stress evidence.

Do not certify only on favorable regimes.

## PHASE 11 — Walk-Forward and Allocation Stability

1. Use chronological training/validation splits.
2. Perform walk-forward construction.
3. Evaluate out-of-sample results.
4. Assess strategy selection stability.
5. Assess allocation weight stability.
6. Test correlation estimation sensitivity.
7. Test transaction cost sensitivity.
8. Test liquidity capacity sensitivity.
9. Perturb model parameters.
10. Evaluate regime shifts.
11. Control model complexity.
12. Guard against multiple testing.
13. Report uncertainty.
14. Independently verify reproducibility.
15. Store stability certification evidence.

Avoid hindsight selection and optimization leakage.

## PHASE 12 — Independent Portfolio Certification

1. Version certification policies.
2. Bind portfolio identity and fingerprints.
3. Bind strategy certifications.
4. Bind dataset certifications.
5. Bind execution model certifications.
6. Bind BTRS policies.
7. Preserve allocation model provenance.
8. Require walk-forward evidence.
9. Require stress and sensitivity evidence.
10. Authorize independent reviewers.
11. Enforce separation of duties.
12. Record certification decisions.
13. Support expiration and revocation.
14. Invalidate on material changes.
15. Maintain immutable audit trails.

Researchers and agents must not approve their own certification.

## PHASE 13 — PostgreSQL, API and Dashboard

Implement or extend the following, subject to repository audit and approved schema design:

- Portfolio research registry and configuration versions.
- Strategy eligibility and certification dependencies.
- Return, covariance, correlation, and shared exposure estimates.
- Capital budgets and allocation model registry.
- Candidate allocation runs and feasibility/constraint results.
- Liquidity, price impact, and execution cost estimates.
- BTRS risk policy bindings.
- Rebalancing, turnover, and cost attribution records.
- Regime research, stress and tail-risk results.
- Walk-forward validation and allocation stability metrics.
- Independent certifications, revocations, and invalidation events.
- Portfolio research incidents and immutable audit trails.

Dashboard views:

1. Portfolio research overview.
2. Eligible strategy candidates and certification dependencies.
3. Capital budgets and proposed allocations.
4. Correlation heatmap and shared subnet exposures.
5. Concentration, liquidity capacity, and execution costs.
6. Allocation feasibility and BTRS risk budgets.
7. Rebalancing and turnover.
8. Regime comparisons and portfolio stress tests.
9. Walk-forward performance and allocation stability.
10. Independent certification, invalidation, and governance history.

Clearly distinguish research allocations, approved paper portfolios, and actual live holdings.

## PHASE 14 — Adversarial Portfolio Testing

Test deterministic, isolated scenarios:

1. Invalid strategy certification.
2. Revoked dataset certification.
3. Execution model mismatch.
4. Missing return observations.
5. Unstable covariance estimates.
6. Singular covariance matrices.
7. Infeasible capital constraints.
8. Excessive subnet concentration.
9. Simultaneous conflicting signals.
10. Insufficient virtual TAO capital.
11. Severe liquidity reduction.
12. Extreme execution costs.
13. Correlated strategy losses.
14. Regime misclassification.
15. Walk-forward leakage.
16. Optimizer numerical failure.
17. Portfolio ledger imbalance.
18. Unauthorized risk override.
19. Revoked portfolio certification.
20. Missing monitoring evidence.

Do not modify production capital or execute blockchain transactions.

## PHASE 15 — End-to-End Portfolio Robustness Certification

Independently test:

1. Strategy eligibility.
2. Certified historical data.
3. Certified execution models.
4. Point-in-time return estimates.
5. Correlation and dependency calculations.
6. Capital budgeting.
7. Feasible allocation constraints.
8. Liquidity-aware sizing.
9. Execution cost accounting.
10. BTRS risk authority.
11. Portfolio rebalancing.
12. BTPS virtual ledger consistency.
13. Regime robustness.
14. Stress and tail risk.
15. Walk-forward validation.
16. Allocation stability.
17. Independent certification.
18. Certification invalidation.
19. PostgreSQL and API correctness.
20. Dashboard reporting.
21. Security and observability.
22. Existing regression tests.
23. Execution safety.

Require reproducible evidence and independent review.

## Strict engineering and governance requirements

- Preserve established architecture and development principles.
- Reuse verified strategy, data, execution, risk, and governance components.
- Never assume previous missions are implemented.
- Never fabricate returns, correlations, liquidity, or risk limits.
- Never introduce point-in-time leakage.
- Never silently change strategy or portfolio semantics.
- Never treat simulated allocations as actual holdings.
- Never assume historical correlations remain stable.
- Never allow optimizers to bypass BTRS.
- Never allow agents to approve their own allocations.
- Never automatically activate strategies or portfolios.
- Never automatically increase risk exposure.
- Never silently rewrite historical paper-trading records.
- Never make unauthorized production changes or run destructive production tests.
- Never treat missing telemetry as healthy.
- Keep `execution_enabled=false`.
- Never request private keys, sign, or broadcast blockchain transactions.
- Wait for explicit user approval before implementation phases.

## Initial Cursor instruction — execute only Phase 01

Read this entire Mission 33 document as the master specification. Inspect the actual repository and determine readiness for strategy eligibility, point-in-time returns, correlation and dependency estimation, capital budgeting, constrained portfolio construction, liquidity-aware allocation, BTRS governance, rebalancing simulation, regime analysis, stress testing, walk-forward validation, independent certification, and dashboards.

Return an audit report with:

1. Existing functionality inventory, supported by file paths and code references.
2. Verified implementation status of prior missions; distinguish specification from working code.
3. Missing portfolio capabilities and root causes.
4. Proposed architecture and integration points.
5. Affected source files and PostgreSQL migrations.
6. Strategy eligibility and certification integration.
7. Correlation, covariance, and dependency methodology.
8. Capital budgeting and constrained optimization design.
9. Liquidity and execution-aware allocation methodology.
10. BTRS risk and BTPS paper-trading safeguards.
11. Walk-forward, stress, and sensitivity validation plan.
12. Independent testing and certification plan.
13. Measurable acceptance criteria; derive numerical targets from actual evidence or obtain approval.
14. Recommended implementation sequence and explicit approval gates.

**Do not modify any code until the user explicitly approves the implementation plan.**

---

## 9. Mission acceptance checklist

- [ ] Actual repository architecture and prior mission implementation are audited.
- [ ] Only eligible, independently validated strategies enter portfolio research.
- [ ] Portfolio returns and dependencies enforce point-in-time correctness.
- [ ] Capital allocations respect feasible budgets and constraints.
- [ ] Liquidity, price impact, fees, and rebalancing costs are incorporated.
- [ ] Subnet concentration and shared exposures are measured.
- [ ] BTRS remains authoritative over all proposed allocations.
- [ ] BTPS virtual balances, positions, and simulated actions reconcile.
- [ ] Stress tests include correlated losses and liquidity deterioration.
- [ ] Walk-forward and out-of-sample testing assess selection and allocation stability.
- [ ] Independent certification binds data, strategies, execution, risk, and model dependencies.
- [ ] `execution_enabled=false`; no live transactions or unauthorized activation.

## 10. Mission 34 preview

**Mission 34 — Quantitative Trading Platform Adaptive Strategy Monitoring, Portfolio Drift Detection & Continuous Allocation Governance**

Mission 34 will focus on monitoring strategy and portfolio behavior over time, detecting performance degradation, correlation drift, liquidity changes, model instability, and deviations between expected and observed paper-trading outcomes. It will introduce evidence-based reassessment and conservative allocation invalidation while preserving independent approval and BTRS authority.

The proposed roadmap continues toward **Mission 40 — Final System Acceptance & Project Closure**.

**Final instruction:** Begin with Phase 01 — Repository and Portfolio Readiness Audit only. No code changes before explicit approval.

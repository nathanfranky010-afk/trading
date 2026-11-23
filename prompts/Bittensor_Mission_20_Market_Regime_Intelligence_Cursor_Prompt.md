# MISSION 20 — Intelligent Market Regime Detection, Strategy Adaptation and Predictive Risk Intelligence

## Role

Act as a principal quantitative research architect, Bittensor blockchain engineer, Python software architect, PostgreSQL engineer, statistical learning specialist, portfolio risk engineer, MLOps engineer, and independent model validation reviewer.

## Primary objective

Design and integrate a reproducible market regime intelligence and predictive risk framework into the existing Bittensor TAO ↔ Alpha trading platform.

The framework must identify changing market conditions, evaluate regime-dependent strategy suitability, research probabilistic regime forecasts, and support bounded, governance-approved virtual portfolio adaptations.

The system must not enable live trading.

## Architecture and integration scope

- **BTIS + BTAS:** finalized blockchain data, subnet prices, reserves, liquidity, flows and point-in-time features.
- **BTSS + BTBS:** existing strategy signals, backtests, historical evaluation and reproducible research.
- **Missions 18–19:** portfolio allocations, risk budgets, stress and tail-risk models.
- **Mission 20:** market regime taxonomy, classification, transition detection, forecasting, suitability analysis, predictive risk, governed adaptation and model lifecycle.
- **BTRS + governance:** enforce approved exposure ceilings, certification, authorizations and fail-closed behavior.
- **BTPS + BTES:** controlled virtual paper trading and execution safety; no signing or broadcasting.

All prior mission specifications are requirements to audit, not proof of implementation.

## Phase 01 — Repository and research readiness audit

Before modifying code:

1. Inspect BTIS, BTAS, BTSS, BTBS, BTRS, BTPS and BTES.
2. Review established architecture and development principles.
3. Inspect Missions 12–19 specifications and implementation evidence.
4. Verify existing market feature pipelines.
5. Inspect strategy signal generation and historical research.
6. Inspect portfolio allocation and rebalancing logic.
7. Inspect stress, tail-risk and liquidity models.
8. Review existing market regime indicators and classifiers.
9. Inspect research experiment and model registries.
10. Inspect governance, certification and strategy approval controls.
11. Inspect PostgreSQL schemas, APIs, dashboards and workers.
12. Identify data coverage, runtime compatibility and leakage risks.
13. Identify missing components and integration blockers.
14. Produce a detailed readiness audit and proposed architecture.

**Do not assume earlier missions have been implemented successfully. Do not modify code during Phase 01. Wait for explicit approval.**

## Phase 02 — Regime research dataset

After explicit approval:

1. Build point-in-time market feature datasets.
2. Preserve finalized blockchain provenance.
3. Preserve historical subnet availability and lifecycle.
4. Align market, strategy and portfolio timestamps.
5. Track feature publication and availability times.
6. Preserve historical liquidity and reserve states.
7. Detect missing, stale and inconsistent observations.
8. Avoid survivorship bias.
9. Prevent lookahead and target leakage.
10. Record reproducible dataset fingerprints.

Do not fabricate missing blockchain data or historical features.

## Phase 03 — Market regime taxonomy

Research and define interpretable market conditions including:

- Directional trends
- Range-bound behavior
- Volatility expansion and contraction
- Liquidity deterioration
- Correlation instability
- Systemic TAO market shocks
- Uncertain or insufficient-data states

Requirements:

1. Define measurable regime characteristics.
2. Distinguish overlapping from mutually exclusive labels.
3. Define temporal resolution and persistence.
4. Define minimum observation requirements.
5. Document regime assumptions and limitations.
6. Preserve taxonomy versions.
7. Evaluate stability across historical periods.
8. Avoid future-dependent labeling at decision time.

## Phase 04 — Regime classification

Implement and compare appropriate methods:

1. Transparent rule-based baselines.
2. Statistical clustering where justified.
3. Hidden Markov or state-space approaches where appropriate.
4. Volatility-based classifiers.
5. Liquidity-based classifiers.
6. Multidimensional regime indicators.

Requirements:

- Explicit feature availability times.
- Deterministic inference.
- Reproducible model artifacts.
- Classification confidence or uncertainty.
- Stable regime identity across model versions.
- Model diagnostics and limitations.
- Safe handling of insufficient observations.
- Independent validation.

Do not introduce complex machine learning without demonstrating value over simpler baselines.

## Phase 05 — Regime transition detection

Implement:

1. Regime change-point analysis.
2. Transition probability estimation.
3. Regime persistence metrics.
4. Classification instability monitoring.
5. Hysteresis and cooldown mechanisms where appropriate.
6. Detection delay analysis.
7. False alarm analysis.
8. Stale-data handling.
9. Transition event provenance.
10. Reproducible historical replay.

Avoid repeated rapid strategy switching caused by noisy classifications.

## Phase 06 — Predictive regime modeling

Research probabilistic forecasts of future market conditions, for example:

`P(R[t+h] = k | F[t])`

Here `R[t+h]` denotes the regime at horizon `t+h`, and `F[t]` contains only information available at decision time `t`.

Requirements:

1. Define forecast horizons.
2. Define prediction targets.
3. Use only decision-time available features.
4. Establish nonpredictive baselines.
5. Evaluate suitable statistical or machine learning models.
6. Preserve training configuration and random seeds.
7. Produce calibrated probabilities where supported.
8. Measure forecast discrimination and calibration.
9. Quantify uncertainty and sample adequacy.
10. Preserve model version and prediction provenance.
11. Detect model instability.
12. Reject unsupported predictive claims.

Do not treat in-sample classification quality as evidence of forecasting skill.

## Phase 07 — Strategy suitability intelligence

Analyze:

1. Strategy returns by regime.
2. Regime-dependent volatility.
3. Drawdown by regime.
4. Liquidity sensitivity.
5. Transaction cost sensitivity.
6. Strategy turnover.
7. Portfolio correlation changes.
8. Risk-adjusted performance.
9. Statistical uncertainty.
10. Sample adequacy.
11. Regime transition behavior.
12. Out-of-sample robustness.

Do not select strategies based solely on the best historical regime-conditioned return.

## Phase 08 — Predictive risk intelligence

Integrate with Mission 19 risk research:

1. Conditional volatility estimates.
2. Regime-dependent portfolio risk.
3. Conditional VaR and Expected Shortfall research.
4. Liquidity deterioration probabilities.
5. Correlation stress indicators.
6. Drawdown risk indicators.
7. Forecast uncertainty.
8. Risk-model backtesting.
9. Model calibration diagnostics.
10. Fail-closed behavior for invalid predictions.

Predictive outputs are decision-support evidence, not authorization to bypass BTRS.

## Phase 09 — Governed strategy adaptation

Design versioned adaptation policies:

1. Map validated regime evidence to approved virtual exposure bounds.
2. Preserve maximum strategy and subnet allocations.
3. Enforce portfolio risk budgets.
4. Apply liquidity constraints.
5. Account for turnover and rebalance costs.
6. Prevent rapid oscillation.
7. Handle uncertain regimes conservatively.
8. Require BTRS approval.
9. Require existing governance authorization.
10. Record every adaptation decision.
11. Support suspension and safe rollback.
12. Prohibit automatic increases beyond approved risk ceilings.

No predictive model may directly execute a blockchain transaction. If a model is stale, uncalibrated or invalidated, use an explicitly approved conservative fallback or suspend the affected strategy.

## Phase 10 — Walk-forward and out-of-sample validation

Implement:

1. Chronological dataset splits.
2. Training-only feature and model fitting.
3. Walk-forward regime classification evaluation.
4. Walk-forward forecasting evaluation.
5. Frozen out-of-sample adaptation policies.
6. Appropriate purging or embargo.
7. Transaction cost-adjusted evaluation.
8. Statistical uncertainty assessment.
9. Multiple-testing safeguards.
10. Untouched final holdout.
11. Robustness and sensitivity analysis.
12. Reproducible evaluation reports.

Do not tune on the final holdout.

## Phase 11 — BTPS champion–challenger experiments

Compare:

- Static approved portfolio policies.
- Rule-based regime-aware policies.
- Validated predictive regime-aware policies.

Requirements:

1. Isolated virtual portfolios.
2. Consistent starting capital.
3. Consistent observation periods.
4. Consistent risk limits.
5. Consistent transaction cost assumptions.
6. Point-in-time regime predictions.
7. Simulated swap feasibility.
8. Accounting reconciliation.
9. Statistical comparison.
10. Full experiment provenance.
11. Explicit governance review.
12. No automatic challenger promotion.

## Phase 12 — Model drift and lifecycle management

Implement:

1. Model version registry.
2. Training dataset provenance.
3. Feature distribution monitoring.
4. Prediction distribution monitoring.
5. Calibration drift monitoring.
6. Regime frequency drift.
7. Strategy suitability deterioration.
8. Model expiration and invalidation.
9. Retraining proposal records.
10. Controlled retraining evaluation.
11. Approval before model replacement.
12. Safe fallback after invalidation.

Do not silently retrain and activate production decision models.

## Phase 13 — PostgreSQL and dashboard

Implement or extend:

- Regime taxonomy registry
- Regime research datasets
- Regime classification records
- Transition event records
- Forecast model versions
- Probabilistic forecast records
- Forecast evaluation results
- Strategy suitability evidence
- Predictive risk estimates
- Adaptation policy versions
- Adaptation decision history
- Champion–challenger experiments
- Model drift events
- Certification and governance references
- Audit and provenance records

Dashboard requirements:

- Current observed market regime
- Classification confidence and uncertainty
- Regime transition history
- Forecast probability distribution
- Forecast calibration and validation status
- Strategy suitability by regime
- Conditional portfolio risk
- Approved adaptation policy
- Current virtual portfolio allocation
- Active model drift warnings
- Certification and governance status
- Data freshness and runtime compatibility

Clearly distinguish observed states, model estimates and hypothetical scenarios. Display only verified results.

## Phase 14 — Governance, security and certification

Integrate with Missions 15–17:

1. Immutable model and policy versions.
2. Explicit authorization scope.
3. Independent validation evidence.
4. Certification compatibility.
5. Model approval expiration.
6. Revocation and invalidation.
7. Authorized policy activation.
8. Safe suspension.
9. Controlled reactivation.
10. Audit completeness.
11. API authorization.
12. Execution safety enforcement.

No automatic strategy promotion or risk escalation.

## Phase 15 — End-to-end integration and acceptance

Test:

1. Point-in-time feature availability.
2. Historical regime reconstruction.
3. Classification correctness.
4. Transition detection.
5. Forecast calibration.
6. Forecast horizon alignment.
7. Lookahead prevention.
8. Out-of-sample evaluation.
9. Strategy suitability calculations.
10. Conditional risk estimates.
11. Adaptation policy constraints.
12. BTRS enforcement.
13. Governance authorization.
14. BTPS accounting reconciliation.
15. Model invalidation and fallback.
16. Restart and idempotency.
17. PostgreSQL consistency.
18. Dashboard and API correctness.
19. Existing regression tests.
20. Execution safety.

Use deterministic fixtures, independent reference calculations and reproducible evidence.

## Strict development requirements

- Preserve established architecture and development principles.
- Reuse validated components.
- Do not fabricate blockchain data, market history or model results.
- Do not bypass runtime compatibility checks.
- Do not use future information.
- Do not tune on final holdout data.
- Do not claim predictive skill without out-of-sample evidence.
- Do not weaken BTRS limits.
- Do not bypass governance or certification.
- Do not automatically promote predictive models.
- Do not automatically increase approved risk exposure.
- Do not silently activate retrained models.
- Do not modify production databases without approval.
- Do not activate production services without approval.
- **Keep `execution_enabled=false`.**
- Do not request private keys.
- Do not sign or broadcast blockchain transactions.
- Wait for explicit approval before implementation phases.

## Initial Cursor instruction

**Begin with Phase 01 only.**

Inspect the actual repository and determine readiness for market regime research, classification, forecasting, strategy suitability evaluation, predictive risk intelligence and governed adaptation.

Provide:

1. Existing functionality inventory.
2. Verified implementation status of previous missions.
3. Missing capabilities and root causes.
4. Proposed architecture.
5. Affected source files and PostgreSQL migrations.
6. Statistical and machine learning methods.
7. Point-in-time and leakage prevention design.
8. Forecast validation and uncertainty methods.
9. Governance and BTRS integration requirements.
10. Measurable acceptance criteria.
11. Testing plan and recommended implementation sequence.

**Do not modify code until I explicitly approve the proposed plan.**

## Mission acceptance criteria

- [ ] Regime datasets preserve point-in-time provenance.
- [ ] Regime definitions are interpretable and versioned.
- [ ] Classification methods pass independent validation.
- [ ] Regime transitions and uncertainty are recorded.
- [ ] Predictive forecasts are evaluated out of sample.
- [ ] Forecast calibration and sample adequacy are documented.
- [ ] Strategy suitability accounts for risk, costs and uncertainty.
- [ ] Adaptive policies cannot exceed approved risk ceilings.
- [ ] BTRS and governance cannot be bypassed.
- [ ] BTPS comparisons remain isolated and reproducible.
- [ ] Invalid or drifting models trigger safe fallback.
- [ ] `execution_enabled` remains `false`.

## Next mission preview

**Mission 21 — Autonomous Research Orchestration, Experiment Intelligence & Governed Strategy Discovery.**

Mission 21 may orchestrate research experiments, evaluate strategy hypotheses, control research resource usage, and nominate candidates for governance review without granting autonomous authority to deploy strategies or trade real funds.

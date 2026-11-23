# Mission 07 — Bittensor Trading Risk System (BTRS)

## Cursor master development specification

**Status:** Proposed mission; implementation has not been verified.  
**Scope:** Risk research, policy evaluation, backtesting integration, and future paper-trading interfaces.  
**Safety:** `execution_enabled=false`; no transaction signing or live orders.

## 1. Role and mission

Act as a senior quantitative risk engineer, Bittensor blockchain specialist, Python architect, PostgreSQL engineer, and test engineer. Inspect the existing Trading repository before proposing changes. Preserve its established conventions and reuse existing BTIS, BTAS, BTSS, and BTBS components.

Design a deterministic, explainable, fail-closed BTRS that evaluates proposed TAO ↔ Alpha trades against approved risk policies. The engine returns **APPROVE**, **REDUCE**, or **REJECT**, but never submits trades.

Do not assume earlier missions are implemented merely because their specifications exist.

## 2. Upstream and downstream boundaries

| System | Expected role | Integration check |
|---|---|---|
| BTIS | Verified chain state, reserves, trades, runtime provenance | Confirm coverage, freshness, runtime support |
| BTAS | Volatility, liquidity, correlation, regime, capital flows | Confirm method approval and checkpoint readiness |
| BTSS | Versioned candidate signals | Confirm timestamp, inputs, expiry, and strategy version |
| BTBS | Historical replay and portfolio accounting | Confirm deterministic portfolio and execution interfaces |
| BTRS | Risk decisions and audit evidence | New mission |
| Future BTPS | Virtual order evaluation | Define interface only |
| Future BTES | Real execution | Explicitly out of scope |

If any dependency is missing, report it as a blocker rather than manufacturing values or bypassing checks.

## 3. Required functional modules

1. **Policy engine:** immutable, versioned policies and decision precedence.
2. **Position sizing:** risk-budget, no-leverage, cash and fee-aware caps.
3. **Capital allocation:** global, subnet, strategy and asset limits.
4. **Portfolio exposure:** gross/net exposure and aggregate commitments.
5. **Stop-loss policy:** modeled exit conditions; no guaranteed fills.
6. **Take-profit policy:** configurable research-only exits.
7. **Drawdown protection:** peak-to-trough portfolio controls.
8. **Liquidity risk:** quote validity, reserve depth, price impact and slippage.
9. **Volatility risk:** estimates with documented windows and sample requirements.
10. **Correlation risk:** aligned returns, concentration and missing-data safeguards.
11. **Whale activity risk:** use only verified BTAS evidence.
12. **Market regime risk:** avoid forced classifications when coverage is insufficient.
13. **Risk scoring:** transparent factors, weights, and uncertainty flags.
14. **Alerts and audit:** structured violation events and traceable decisions.
15. **Risk dashboard:** current policies, rejected signals, exposure, freshness and incidents.

## 4. Mathematical methodology to propose for approval

Document formulas, units, assumptions, sample requirements, and edge cases before implementation.

### 4.1 Risk-budget position sizing

For portfolio equity `E` (TAO), fractional risk budget `r`, and modeled stop distance `d > 0`:

`risk_budget_tao = E * r`  
`unconstrained_position_tao = risk_budget_tao / d`

Final permissible size must also respect available cash, per-trade caps, aggregate exposure, fees, quote capacity, and modeled adverse execution. A stop cannot guarantee loss is limited to the budget.

### 4.2 Portfolio exposure

`gross_exposure = sum(abs(position_value_i))`  
`net_exposure = sum(signed_position_value_i)`  
`subnet_weight_i = position_value_i / portfolio_equity`

Specify how Alpha is marked in TAO, and how stale or missing marks cause rejection.

### 4.3 Drawdown

`peak_equity_t = max(equity_0, ..., equity_t)`  
`drawdown_t = (peak_equity_t - equity_t) / peak_equity_t`

Define valuation cadence, treatment of missing prices, and daily loss reset time.

### 4.4 Volatility and correlation

Define return convention, observation interval, annualization assumptions if used, sample standard deviation, aligned rolling Pearson correlation, and minimum valid observations. Do not use forward-looking observations.

### 4.5 Liquidity and price impact

Use the historical runtime-specific execution/quote model verified by the repository. Distinguish spot price, expected average fill price, transaction fees, slippage and price impact. Reject quotes if reserves, metadata, timestamps or supported runtime evidence are missing.

### 4.6 Composite risk score

Propose normalized factors and approved weights; never imply the score is a calibrated probability of loss without validation. Explicitly describe missing-factor handling and when a decision must be rejected.

## 5. Decision contract

Propose a typed request/response interface compatible with existing project conventions. Each decision should include:

- Unique decision ID and idempotency key
- Signal ID, strategy name/version, subnet lifecycle ID and netuid
- Requested trade direction and amount, permitted amount, denomination
- Portfolio snapshot ID, source timestamps, block number and runtime spec
- Policy ID/version, evaluated limits and input provenance
- `APPROVE | REDUCE | REJECT`, machine-readable reason codes and explanations
- Expiry timestamp, evaluation timestamp and immutable audit reference

**Decision precedence:** critical invalid/missing/stale inputs → REJECT; breached hard limits → REJECT; otherwise reduce to the most restrictive valid size when policy permits; APPROVE only when every mandatory check passes. A zero-sized reduction must be REJECT. Define concurrency and reservation semantics so simultaneous approvals cannot oversubscribe capital.

## 6. Data model and API design

Inspect actual schemas first. Propose only necessary migrations, such as versioned risk policies, assessments, portfolio exposure snapshots, limit violations and immutable audit events. Avoid duplicate tables already present in BTBS or BTSS.

Use PostgreSQL transactions, stable identifiers, explicit decimal precision, uniqueness constraints, and safe migration rollback plans. Do not apply migrations to production.

Propose read-only dashboard endpoints and a non-executing risk evaluation endpoint, with authorization and rate limits consistent with the existing application. Never expose secrets or private keys.

## 7. Phased development roadmap

### Phase 01 — Audit and architecture (START HERE; no implementation changes)

1. Inventory repository structure, conventions, tests and documentation.
2. Inspect BTIS/BTAS/BTSS/BTBS data contracts and readiness gates.
3. Verify actual portfolio accounting, quote, and strategy interfaces.
4. Trace current environment and database configuration without exposing secrets.
5. Identify existing risk code and reuse opportunities.
6. List missing inputs, mathematical methods requiring approval, and runtime limitations.
7. Propose architecture, schema, API contracts, exact affected files, tests and migration plan.
8. Produce a root-cause report distinguishing verified facts from hypotheses.
9. Stop and request approval for Phase 02.

### Phase 02 — Policy and position sizing (after approval)

Implement deterministic policy validation, typed contracts, position sizing, exposure checks, and reason codes. Add numerical and boundary tests.

### Phase 03 — Portfolio and market risk (after approval)

Integrate validated drawdown, volatility, correlation, liquidity, regime and whale indicators. Enforce missing/stale-data rejection.

### Phase 04 — Persistence, observability and dashboard (after approval)

Add audited decisions, metrics, alerts, dashboard read models, and recovery-safe idempotency.

### Phase 05 — BTSS/BTBS integration and stress testing (after approval)

Validate historical replay and signal-to-risk workflows; test simultaneous candidates, crashes, restart recovery, unsupported runtimes, and data gaps. Prepare paper-trading interface only.

## 8. Testing requirements

- Exact Decimal arithmetic and rounding; zero/negative/NaN/overflow inputs rejected.
- Position sizing respects every limit and cannot exceed available unleveraged capital.
- Missing, stale, inconsistent, or unsupported runtime data fails closed.
- Approved policy version is immutable and recorded on each decision.
- Correlation and volatility use only point-in-time aligned observations.
- Duplicate requests are idempotent; concurrent requests cannot oversubscribe capital.
- Liquidity estimates use verified runtime-specific mechanics.
- Deterministic replay yields identical decisions for identical inputs.
- Database persistence and audit records survive restart.
- Dashboard distinguishes no data, zero exposure, stale data, and processing errors.
- Existing BTIS, BTAS, BTSS and BTBS regression tests remain green.
- `execution_enabled=false`; no signing, broadcast, order placement or production mutations.

## 9. Measurable acceptance criteria

| ID | Criterion | Evidence required |
|---|---|---|
| AC-01 | All upstream dependencies inventoried and readiness gaps identified | File paths, commands, and audit report |
| AC-02 | Every decision includes policy version, provenance and reasons | Schema tests and sample redacted record |
| AC-03 | Missing/stale critical data always rejects | Parameterized negative tests |
| AC-04 | Position sizing obeys cash, risk and exposure limits | Boundary and property tests |
| AC-05 | Concurrent candidate evaluation cannot oversubscribe capital | Concurrency test |
| AC-06 | Calculations match independently derived reference examples | Numerical fixtures with tolerances |
| AC-07 | Identical inputs produce identical decisions | Reproducibility tests |
| AC-08 | Unsupported runtime mechanics cannot produce approved quotes | Runtime rejection tests |
| AC-09 | Audit and database recovery are consistent | Restart and transactional tests |
| AC-10 | Relevant regression suite passes; failures are reported, not hidden | Exact test commands and counts |
| AC-11 | No production changes or real trades | Configuration review and execution-path inspection |

## 10. Mandatory report format

For **every** remaining issue, report:

1. **Symptom:** observed behavior and evidence.
2. **Root cause:** confirmed cause with file/line, SQL query or log evidence; otherwise mark *unconfirmed*.
3. **Proposed solution:** alternatives, preferred approach and tradeoffs.
4. **Affected files:** exact existing paths and proposed new paths.
5. **Mathematical methods:** formulas, units, assumptions, thresholds, edge cases and approval status.
6. **Acceptance criteria:** objective pass/fail checks and test commands.
7. **Risk and rollback:** potential regressions and safe reversal plan.

Include a dependency/blocker matrix, phased plan, open questions, and explicit approval gate.

## 11. Non-negotiable safety constraints

- Do not execute `sudo`, install services or enable production collection.
- Do not modify production databases or existing secrets.
- Do not generate fabricated prices, fills, risk scores or checkpoints.
- Do not silently treat missing values as zero.
- Do not weaken readiness, runtime compatibility or existing tests.
- Do not introduce new strategy mathematics without approval.
- Do not implement transaction signing or real-money execution.
- Keep `execution_enabled=false` throughout.
- Do not proceed beyond Phase 01 without explicit approval.

## 12. Initial Cursor Agent instruction

> Read this document as the master specification for Mission 07. Audit the repository and existing BTIS, BTAS, BTSS and BTBS integrations. Begin **Phase 01 only**. Report verified root causes, proposed solutions, exact affected files, mathematical methods, measurable acceptance criteria and blockers. Do not change implementation code, configuration, production data or system services. Keep `execution_enabled=false`. Wait for my approval before Phase 02.

## 13. Mission completion definition

BTRS is complete only after the approved phases are implemented and tested, every mandatory risk check is enforced, audit evidence is reproducible, integration tests pass, and the system remains incapable of real-money execution. Historical and simulated performance do not guarantee future outcomes.

**Next planned mission:** BTPS — Bittensor Trading Paper System.

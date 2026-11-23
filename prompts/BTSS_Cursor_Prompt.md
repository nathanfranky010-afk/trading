# Mission 03 — Bittensor Trading Strategy System (BTSS)
## Master development specification for Cursor

## 1. Role, objective and scope
Act as a senior quantitative researcher, blockchain engineer, Python architect, database engineer and machine-learning engineer. Develop BTSS as a reproducible, point-in-time strategy research and signal generation system for TAO ↔ Alpha markets. Consume BTIS market data and BTAS analytical outputs; do not duplicate their collectors or analytics. Produce explainable, versioned, testable trading intentions for future BTBS (backtesting), BTRS (risk), BTPS (paper trading) and BTES (execution).

This mission does not authorize live orders, wallet signing, transaction broadcasting, custody, leverage or short selling. SELL means reducing an existing long Alpha position; without an available position it is an exit intention, not permission to short. All strategies are experimental until independently validated. Optimize for net TAO returns while also reporting USD exposure where verified FX data exists.

## 2. Initial Cursor instructions
Inspect the complete repository, Git status, existing project rules, BTIS/BTAS specifications, migrations, interfaces, dependencies and tests before changing code. Preserve working functionality. Identify whether the upstream systems are operational, their actual schemas and data coverage, and whether required features are point-in-time correct. Do not assume that an earlier mission is complete. Verify Bittensor runtime-specific pricing, fee, staking, unstaking and quote mechanisms using official documentation and runtime metadata; record sources and versions. Never invent endpoints or events. If network access or evidence is unavailable, document the blocker and isolate the unverified adapter.

Perform Phase 01 only on the initial invocation. Deliver readiness audit, gap analysis, proposed architecture, interface contracts, schema design, risk register, roadmap and acceptance criteria. Wait for explicit approval before each subsequent phase. Do not install system packages, modify production databases, push commits or make destructive changes without permission.

## 3. Technology and development standards
Use the existing stack where compatible: Ubuntu 22.04 amd64, Python 3.10+, PostgreSQL, SQLAlchemy 2, Alembic, Pydantic, asyncio, FastAPI, pytest, pandas/NumPy. Prefer existing dependency management and linting conventions; pin compatible dependencies. Optional ML libraries must be justified and isolated. Follow clean architecture, SOLID, typed interfaces, dependency injection, structured logs, transactional writes, deterministic computation and modular tests. Use Decimal or integer base units for authoritative amounts; floating point is acceptable for statistical features with documented tolerances. Use UTC and explicit units. Avoid premature distributed infrastructure.

## 4. Architecture and integration contracts
Data flow: BTIS → BTAS → BTSS feature adapter → eligibility filter → strategy registry → individual strategy evaluation → regime filter → signal fusion → entry/exit lifecycle → PostgreSQL/outbox → read-only API and dashboard. BTBS consumes the same strategy interfaces and point-in-time data through a historical clock; no separate implementation of strategy rules.

Define typed contracts: MarketSnapshot, FeatureSnapshot, SubnetIdentity, PortfolioSnapshot, QuoteEstimate, StrategyContext, StrategyDecision, Signal, SignalFactor, SignalOutcome. Every snapshot carries source IDs, chain/network identity, subnet lifecycle identifier, block hash/height where applicable, event time, available_at, observed_at, feature version and quality status. Netuid alone is not a durable identifier if reused. Portfolio state is read-only or synthetic; if missing, return conditional intentions instead of pretending holdings exist.

A strategy exposes validate_config(), required_features(), evaluate(context), and explain(decision). Evaluation must not perform network calls, wall-clock reads, database writes or execution. Inject clock and data adapters. Persist configuration hash, code version, input snapshot references, deterministic decision ID and output. Evaluation must be identical when replaying identical inputs.

## 5. Common market eligibility and mathematical conventions
Before evaluating any strategy, require active tradable subnet lifecycle, complete required inputs, minimum history, fresh finalized state, positive reserves, reliable executable quote and configured liquidity/cost limits. Reject stale, incomplete, unsupported or inconsistent inputs with explicit reasons; distinguish NO_SIGNAL, HOLD and BLOCKED. Never convert null to zero implicitly.

Use P = TAO per Alpha; simple return = P_t/P_(t-k)-1; log return = ln(P_t/P_(t-k)); net flow = observed trading TAO inflow minus observed trading TAO outflow. Separate emissions, protocol adjustments and liquidity changes from trade flows. Use closed windows and availability timestamps, not future data. Use rolling statistics based on prior observations for anomaly thresholds. Avoid divide-by-zero; require sufficient observations. Document whether volatility uses sample standard deviation and annualization assumptions. Quote-based net return = (estimated TAO proceeds after exit costs - total entry TAO cost)/total entry TAO cost. Do not double count fees or price impact already embedded in quotes. Do not assume a constant-product formula applies across all runtime versions.

## 6. Functional modules

### M01 — Strategy management engine
Implement registry, immutable strategy versions, typed parameter schemas, activation states (DRAFT, RESEARCH, DISABLED, VALIDATED externally), scheduling, dependency declarations and deterministic evaluation. Configure timeframes, lookbacks, thresholds, cooldowns, universe and feature requirements. Store per-strategy run status and errors; one failed strategy must not corrupt others. Never assign VALIDATED based on unit tests alone. Acceptance: invalid parameters fail before evaluation; replay yields identical outputs; disabling a strategy prevents new signals.

### M02 — Momentum strategy
Hypothesis: persistent relative price strength with trading participation may continue. Inputs: closed price candles, EMA fast/slow, returns, relative volume, net flow, liquidity. Research defaults: EMA 12/26, 24-bar return, volume ratio >1.5, positive net flow; configurable and unvalidated. Entry candidate when fast EMA exceeds slow EMA and return/volume/flow gates pass. Exit when trend reverses, flow weakens or holding horizon expires; use hysteresis to reduce churn. Record each indicator and threshold. Acceptance: rising, flat, falling, missing and zero-volume fixtures; no signal before warmup.

### M03 — Mean reversion strategy
Hypothesis: temporary deviations may revert in stable regimes. Compute z=(P-rolling mean)/rolling standard deviation using previous closed observations; optionally use median/MAD or Bollinger Bands. Research defaults: 30-bar lookback, entry z <= -2, exit z >= -0.25, invalidate z <= -3 or adverse regime. Require liquidity, no material negative flow shock, and a range-bound regime. A stop is an intention, not a guaranteed fill. Acceptance: zero variance returns unavailable; persistent downward trend is rejected by regime gate; threshold boundaries tested.

### M04 — Capital flow strategy
Consume BTAS observed trade-related net flow, gross inflows/outflows, flow momentum and reserve-normalized flow. Example factor: net_flow / opening_TAO_reserve for the same interval; do not normalize by a later reserve. Require configurable multi-window confirmation (e.g. 15m and 1h positive flow), positive flow acceleration or percentile threshold, and sufficient volume. Exit on persistent flow reversal or weakening. Record observed versus inferred movements separately. Acceptance: emissions-only reserve growth cannot trigger buy; missing intervals block evaluation; aggregated values reconcile with underlying trades.

### M05 — Whale behavior strategy
Use verified successful on-chain trades, wallet-level net accumulation, concentration, transaction size relative to opening liquidity, and unique wallet participation. Research hypotheses: repeated accumulation may precede strength; distribution may precede weakness. Use robust thresholds and avoid counting multiple events for the same economic operation. Do not assume separate addresses share ownership or infer private identities. Require independent price/flow confirmation; flag concentration and possible manipulation rather than claim intent. Exit/reduce candidates for sustained distribution. Acceptance: failed transactions, duplicate events and non-trade transfers do not contribute to trade accumulation.

### M06 — Breakout strategy
Compute prior N-bar high/low excluding the current bar. Example entry: closed price exceeds prior 20-bar high, with relative volume >1.5 and positive trade flow. Optionally require confirmation bars or retest. Exit on failed breakout, trailing reference threshold or maximum holding period. Distinguish state-based price candles from executed-trade candles; never mix without documented policy. Acceptance: current bar excluded from range; wick-only and stale candle scenarios tested; confirmation cannot use future bars.

### M07 — Subnet rotation strategy
Rank eligible subnets using historical relative strength, normalized trade flows, volume, cost and risk penalties. Research defaults: top 3 candidates, periodic 4h evaluation, rank hysteresis and minimum score gap before rotation. Produce target weights or conditional intentions, not orders. Include cash/TAO as an eligible allocation; do not force full investment. Estimate both exit and entry costs and reject rotations lacking sufficient expected advantage under scenario assumptions. Treat inferred wallet rotation as inference. Acceptance: no selection of inactive or reused subnet identity; ties deterministic; turnover and missing universe handled.

### M08 — Liquidity analysis strategy
Analyze executable buy/sell quotes for configurable sizes, pool depth, quote age, price impact and total round-trip costs. Evaluate scenario-based opportunity viability, not a promise of profit. Consume verified quote adapters with runtime version and fee breakdown. Never infer unlimited tradability from reference price. Enforce configurable maximum impact and minimum liquidity; return BLOCKED if required quotes unavailable. Acceptance: larger hypothetical sizes tested against verified quote fixtures, fees not double counted, zero reserves and stale quotes rejected.

### M09 — Statistical arbitrage strategy
Research relative-value deviations among economically related subnets using synchronized historical returns, correlations, residuals and optionally cointegration tests with stationarity checks. Fit parameters only on training windows; apply out-of-sample. Example spread = log(P_A) - beta*log(P_B) with fitted beta. Use rolling residual z-score and pair stability gates. Since shorting is not assumed available, implement long-only relative rotation or cash allocation; do not label it risk-free arbitrage. Adjust for multiple testing and transaction costs. Acceptance: time alignment, unstable beta, broken relationships and unavailable short leg handled explicitly.

### M10 — Market regime filtering
Consume BTAS regime output or implement strategy-local mapping of verified inputs only when missing upstream functionality is approved. Regimes: bullish, bearish, range-bound, high-volatility, low-liquidity, unknown. Regime confidence/quality must be explicit. Define configurable strategy-regime compatibility and conservative handling of UNKNOWN. Hysteresis prevents rapid switches. Acceptance: regime transitions are causal; conflicting labels follow documented precedence; unknown regime blocks strategies requiring confirmation.

### M11 — Multi-strategy signal fusion
Normalize directional factors to a documented 0–100 or signed scale. Example research weights: price momentum 20%, capital flow 25%, whale behavior 20%, volume 15%, technical indicators 10%, liquidity 10%. Avoid double counting correlated factors; distinguish directional evidence from execution viability. A liquidity failure is a hard veto, not merely a low score. Example score = sum(weight_i * factor_i)/sum(weights) for complete inputs. Missing required factors block; optional missing factors only renormalized under explicit policy with coverage output. Illustrative thresholds: >=80 STRONG_BUY, >=65 BUY, >=40 HOLD, >=20 SELL, otherwise STRONG_SELL. Map sell to reduction of long exposure only. Score is not a probability. Acceptance: monotonicity, exact boundaries, conflict arbitration, veto precedence, missing factors and deterministic ranking tested.

### M12 — Entry and exit signal generation
Create versioned lifecycle: CREATED, ACTIVE, EXPIRED, INVALIDATED, SUPERSEDED; observed outcomes tracked separately. Actions: BUY, HOLD, REDUCE, SELL, NO_SIGNAL, BLOCKED. Emit proposed entry reference/quote, target scenario, invalidation threshold, holding horizon, cooldown, cost assumptions and rationale. Use unique idempotency keys including strategy version, subnet lifecycle, evaluation time and input version. Keep signal history immutable. Existing active signals are superseded or invalidated according to policy; no duplicate notifications. Exit logic includes trend reversal, strategy invalidation, time stop, target and adverse price threshold. For a long scenario, reward/risk = (target-entry)/(entry-stop) only if target > entry > stop; calculate net scenario ratios separately. No guaranteed stop execution. Acceptance: lifecycle transitions, restart, duplicates, no-position sell, clock expiry and risk gates tested.

### M13 — Machine learning strategy (optional, gated)
Do not enable until historical coverage and quality are sufficient and approved. Begin with transparent baselines (logistic regression, regularized linear models) before tree models or neural networks. Define target as future executable net return or calibrated probability of exceeding a documented cost hurdle over a fixed horizon. Use point-in-time feature snapshots, chronological train/validation/test splits, walk-forward evaluation, purge/embargo for overlapping labels, pipelines fitted only on training data, and untouched final test window. Avoid leakage from future normalization, revisions, subnet selection and outcome data. Track model artifact hash, feature schema, sample coverage, training dates, hyperparameters, seed, metrics, limitations and drift. Report calibration where probabilities are used, turnover and cost sensitivity; compare to simple baselines. No automatic production promotion. Acceptance: leakage regression tests; reproducible training; incompatible feature version rejected; disabled fallback when model or data unavailable.

### M14 — Strategy performance monitoring
Track signal counts, coverage, latency, invalidation, realized forward reference returns, hypothetical executable net returns when quotes exist, and missing outcome rates. Separate hypothetical outcomes from actual fills (none in BTSS). For overlapping signals, do not imply portfolio returns; full portfolio metrics belong to BTBS. Report sample sizes, timeframes, uncertainty, regime/subnet breakdown, baseline comparisons, drift and stale data. Use immutable outcome definitions and wait until horizon data becomes available. Acceptance: pending outcomes not classified as losses or zero; revisions audited; outcomes never fed back into past decisions.

### M15 — Trading signal dashboard
Reuse existing BTAS frontend conventions; if none exists propose a minimal read-only interface and request approval before adding a framework. Views: strategy registry/status, active signals, subnet ranking, factor explanations, history and invalidations, regime, data freshness, quote assumptions, monitoring metrics and experiment versions. Display UNVALIDATED/SIMULATED explicitly; differentiate reference price and net quote. Filter by subnet lifecycle, action, strategy/version, time and status. Never provide a live execution button. Acceptance: pagination, empty/stale/error states, UTC display, provenance and read-only permissions.

## 7. Database design
Reuse upstream tables through read-only repositories; create a dedicated btss schema if consistent with existing architecture. Proposed tables (adapt names to repository conventions):

| Table | Required content |
|---|---|
| strategies | stable ID, name, description, status |
| strategy_versions | strategy FK, version, code hash, config hash, created_at |
| strategy_parameters | version FK, typed validated parameters, units |
| strategy_conditions | version FK, condition definition, threshold and rationale |
| strategy_runs | version FK, evaluation time, data watermark, status, error |
| strategy_signals | immutable ID, run FK, subnet lifecycle, action, score, timestamps, quote reference, validation status |
| signal_factors | signal FK, factor name, value, weight, contribution, source references |
| signal_history | signal FK, transition, reason, effective time |
| signal_outcomes | signal FK, horizon, outcome version, gross/net scenario returns, coverage |
| strategy_performance | version FK, interval, metrics, sample counts, methodology |
| strategy_weights | version FK, factor, weight, effective date |
| strategy_models | model ID, strategy FK, model family |
| strategy_model_versions | model FK, artifact hash, training metadata, feature schema |
| strategy_execution_logs | run FK, severity, message, context; evaluation only |
| strategy_checkpoints | consumer, finalized watermark, update time |

Use foreign keys, uniqueness constraints, checks, indexes on subnet/time/action/status, transactional append-only history, checkpoint atomicity, idempotent upserts and migrations. Document partitioning only where justified by measured volume. Store JSONB for flexible evidence, not as a substitute for normalized key fields. Store exact numeric financial values and UTC timestamptz. Make migrations reversible where safe; test rollback on disposable databases. Do not overwrite BTIS/BTAS records.

## 8. Signal contract example
Illustrative only; use schema validation and explicit nulls for unavailable values.

```json
{
  "signal_id": "example-001",
  "network": "example-network",
  "netuid": 64,
  "subnet_lifecycle_id": "example-lifecycle",
  "strategy": "multi_factor",
  "strategy_version": "0.1.0",
  "action": "BUY",
  "signal_score": 87.5,
  "score_is_probability": false,
  "as_of": "2026-01-01T12:00:00Z",
  "expires_at": "2026-01-01T13:00:00Z",
  "reference_price_tao_per_alpha": "0.125",
  "entry_quote_tao_per_alpha": null,
  "target_scenario_tao_per_alpha": "0.145",
  "invalidation_price_tao_per_alpha": "0.118",
  "gross_scenario_return_pct": "16.0",
  "gross_reward_risk_ratio": "2.8571",
  "net_scenario_return_pct": null,
  "data_quality": "INCOMPLETE_QUOTE",
  "status": "BLOCKED",
  "validation_status": "UNVALIDATED",
  "execution_enabled": false,
  "reasons": ["positive flow", "momentum", "required quote unavailable"]
}
```
An action in a blocked record is merely an underlying candidate; downstream consumers must require an eligible active status. Include input IDs, runtime/config versions and block provenance in the actual schema.

## 9. Runtime, API and operations
Expose read-only endpoints for health, strategy registry, versions, signals, factor explanations, outcomes, performance, data coverage and runs. Reuse existing API conventions; paginate, filter, validate and return consistent errors. Bind localhost by default. No endpoints for signing or broadcasting. Strategy scheduling should use finalized data watermarks and completed intervals; one worker per partition or database locking to avoid duplicate evaluations. Retry transient failures with bounded exponential backoff and jitter; handle permanent errors explicitly. Record lag, stale inputs, failure count, evaluation duration, queue backlog and memory usage. Provide graceful shutdown, checkpoint recovery and systemd configuration if consistent with existing deployment. Use least privilege, secret environment variables, .env.example without credentials and protected logs. No private keys required.

## 10. Research and testing standards
Implement unit tests for all formulas, bounds, insufficient history, null handling, extreme values and parameter validation; golden fixtures for verified quote and event adapters; integration tests against isolated PostgreSQL; replay determinism and restart tests; concurrency and idempotency tests; API contract and permission tests; point-in-time leakage tests including revised data and delayed availability; subnet lifecycle reuse; cost sensitivity, missing data and regime transitions. Use synthetic fixtures clearly marked and verified historical samples where available. Never report unrun tests as passing. No blockchain writes during testing. Compare candidate rules against hold-TAO, eligible buy-and-hold and simple momentum baselines; full portfolio validation deferred to BTBS. Avoid tuning on test data. Report meaningful limitations and confidence rather than promising profitability.

## 11. Suggested project layout
```text
btss/
  domain/          # contracts, strategy interface, lifecycle
  config/          # validated configuration
  adapters/        # BTIS/BTAS read-only adapters
  strategies/      # independent strategy implementations
  engine/          # scheduler, eligibility, fusion, evaluation
  signals/         # lifecycle, evidence, outcomes
  models/          # optional ML training/inference
  repositories/    # persistence interfaces and implementation
  api/             # read-only routes
  monitoring/      # health and metrics
  tests/           # unit, integration, replay, fixtures
  docs/
```
Adapt to existing repository rather than creating redundant packages or services.

## 12. Implementation roadmap and acceptance gates
| Phase | Deliverable and exit criteria |
|---|---|
| 01 | BTIS/BTAS audit: document actual interfaces, coverage, quality and blockers; no implementation. |
| 02 | Architecture: approved contracts, dependency boundaries, data flow, strategy configuration and lifecycle. |
| 03 | Database: migrations, constraints, isolated DB integration tests. |
| 04 | Core engine: deterministic registry/evaluation, eligibility gates, checkpoint recovery. |
| 05 | Momentum and mean reversion: documented rules and boundary fixtures. |
| 06 | Flow and whale strategies: reconciled trades, deduplication and provenance. |
| 07 | Breakout and rotation: causal windows, deterministic rankings and cash option. |
| 08 | Liquidity and relative-value strategies: verified quote costs, long-only feasibility. |
| 09 | Regime filtering: documented compatibility, unknown-state handling. |
| 10 | Signal fusion: validated weights, veto precedence and explainability. |
| 11 | Entry/exit lifecycle: expiry, invalidation, idempotence, no-position handling. |
| 12 | ML research: only if data gate approved; chronological splits and leakage tests; otherwise document deferral. |
| 13 | Performance monitoring: horizon outcomes, coverage and baseline comparisons. |
| 14 | API/dashboard: read-only routes, freshness and unvalidated labels. |
| 15 | Integration and operational testing: full replay, restart, security, docs and BTBS handoff. |

For each phase report modified files, commands run, actual test results, migration impact, acceptance criteria status, unresolved blockers and next phase proposal. Stop for approval. Do not claim completion when a gate fails. 

## 13. Required documentation
Maintain README and docs: REQUIREMENTS, ARCHITECTURE, INTEGRATION_CONTRACTS, DATA_DICTIONARY, DATABASE_DESIGN, STRATEGY_SPECIFICATIONS, MARKET_CALCULATIONS, SIGNAL_LIFECYCLE, RESEARCH_METHODOLOGY, ML_MODEL_CARDS, API_REFERENCE, TESTING, SECURITY, DEPLOYMENT, PROGRESS, KNOWN_LIMITATIONS, BTBS_HANDOFF. Include exact equations, units, assumptions, source references, config defaults, examples, test commands and decision records. Preserve prior architecture documents.

## 14. BTBS handoff deliverables
Provide deterministic strategy library, versioned configurations, point-in-time input contract, historical replay adapter contract, signal schema, verified quote adapter interface, scenario fee/cost assumptions, eligibility and invalidation rules, documented baseline strategies and fixtures. BTBS must evaluate the same code using a simulated clock and portfolio, with no future data. No strategy may be labeled profitable or production-ready solely on BTSS outputs.

## 15. Reusable Cursor phase prompt
> Review @BTSS_Cursor_Prompt.md, the approved architecture, docs/PROGRESS.md and existing source. Implement only the explicitly approved phase. Reuse BTIS and BTAS interfaces; preserve working behavior. Verify external interfaces, document assumptions, implement tests and run them, update docs and report real results, modified files, risks and acceptance gates. Do not perform destructive changes, execute real trades or proceed to subsequent phases. Wait for approval.

## 16. Start now
Perform Phase 01 only. Present upstream readiness, actual data fields and coverage, gaps, strategy feasibility, proposed architecture and schema, phased acceptance criteria and unresolved questions. Do not begin implementation until approved.

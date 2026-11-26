# BTSS — Manual and AI-Driven Strategy Configuration, Learning and Development

> Cursor Agent master specification | Goal A | Research and paper trading only

## 1. Mission and execution instructions

Transform BTSS into a configurable, versioned, reproducible strategy research platform. A person must be able to define a hypothesis and numbers through a settings interface. The system must save that configuration, evaluate it against eligible stored data, and retain its UNVALIDATED status. AI must be able to propose and optimize configurations under explicit research constraints once the existing data gate passes. Neither pathway authorizes paper execution or live trading.

**Start with Phase 01 only.** Perform a read-only repository audit, produce the specified findings and implementation plan, then stop for explicit user approval. No source edits, migrations, package installation, configuration changes, worker restarts, database writes, training jobs, or production changes during Phase 01. After approval, implement the remaining phases in dependency order, with tests and evidence at each milestone. Do not treat this document as evidence that the implementation already exists.

The following baseline comes from the user's repository investigation, not independent inspection. Verify actual field names, types, bounds, contracts, and file locations before implementation. All proposed API paths, schemas, lifecycle labels, and algorithms below are illustrative unless verified in the repository. Reuse existing project conventions rather than creating competing systems.

## 2. Reported current state and blockers

- The signals page only filters stored signals; it does not configure strategies.
- The strategy pass calls `validate_config` with an empty map; strategies run on their class research defaults.
- `strategy_parameters` has a database shape but no writer.
- Strategy classes already reject invalid parameters before evaluation.
- The settings form for saving a new `RESEARCH` version does not exist.
- Liquidity quote sizes and minimum reserve have no defaults. Liquidity is not registered because these are missing. Maximum price impact is required at evaluation time but the publisher does not supply it.
- Hold-TAO and buy-and-hold accept no parameters.
- The registry refuses `VALIDATED`; human review can record evidence while the strategy row stays `UNVALIDATED`.
- `app/strategy/ml.py` refuses to fit. Reported blockers: missing spot or execution prices, observed span of 208 blocks, empty features and TAO/USD data, and missing outcome horizon. The reported span is not an approved minimum training length.
- A generated rule must be a new unvalidated configuration of an existing field, with its configuration hash and training window recorded, not an automatically deployed new formula.
- Historical ingestion and automatic runtime adaptation are separate workstreams. Preserve existing Job 1 and all checkpoints if still applicable; verify their current state rather than assuming old snapshots remain current.

## 3. Scope and architecture

```text
Human hypothesis + parameters              AI-assisted proposal / bounded optimizer
             |                                          |
             +-------------------+----------------------+
                                 v
                 BTSS configuration registry
              immutable RESEARCH versions / provenance
                                 |
                BTSS saved-config evaluation worker
                                 |
                    UNVALIDATED research signals
                                 |
                BTBS independent evaluation / evidence
                                 |
               Existing human review and governance
                                 |
           Separate approved paper-eligibility decision
                                 |
                     BTRS risk authorization
                                 |
                     BTPS virtual execution

                 BTES live execution remains disabled
```

| Mode | Hypothesis/formula | Parameters | Current mission scope |
|---|---|---|---|
| Manual | Human selects existing definition and writes hypothesis | Human | Implement |
| AI-assisted | Human selects existing definition | AI proposes; human may edit/save | Implement safe proposal workflow; no live LLM integration assumed |
| Automatic optimization | Existing versioned definition | Bounded learning/search | Build infrastructure; real learning only after gate passes |
| Automatic strategy discovery | AI proposes new hypotheses/formulas | AI proposes | Future reviewed research, not executable in this mission |

Distinguish strategy definition, parameter configuration, evaluation result, validation evidence, and execution authorization. Selecting a configuration for research does not approve a strategy or signal. AI may generate research candidates, but cannot approve its own outputs.

## 4. Strategy parameter inventory

Use the existing `validate_config` contracts as the source of truth. UI labels here are descriptive, not verified code keys. Record all real parameter keys, types, units, defaults, bounds, cross-field constraints, enum values, and validation messages. Do not expose fixed rules as mutable parameters unless the existing contract supports them.

| Strategy | Human-configurable candidate fields | Reported research defaults | Fixed rule / special dependency |
|---|---|---|---|
| Momentum | Fast EMA; slow EMA; return lookback; minimum volume ratio | 12; 26; 24 bars; 1.5 | Positive observed net flow required |
| Mean reversion | Lookback; entry z; exit z; invalidation z | 30 bars; -2; -0.25; -3 | Entry z <= -2; exit z >= -0.25; invalidation z <= -3 at defaults |
| Capital flow | Short window; long window; minimum flow | 15 min; 1 hour; 1 rao | Preserve exact flow units and window semantics |
| Whale behavior | Reserve-relative activity threshold; minimum trades | 1% of opening reserve; 2 trades | Use observed opening reserve; never fabricate it |
| Breakout | Prior candle lookback; minimum volume ratio | 20 prior candles; 1.5 | Positive observed net flow required |
| Rotation | Top N; rotation interval | 3 names; 4 hours | Preserve ranking, tie handling, eligible universe |
| Relative value | Entry z; minimum correlation | -2; 0.5 | Correlation is measured; its threshold is configurable |
| Regime filter | Consecutive confirmations; allowed regimes for each strategy | 2; range_bound for mean reversion; bullish for momentum | Confirm these are editable before exposing them |
| Fusion | Optional factor selection | One of six factors may be optional; verify default selection | Fixed weights 20,25,20,15,10,10; fixed bands 80,65,40,20 |
| Liquidity | Quote sizes; minimum reserve; maximum permitted price impact (placement to verify) | None for the required inputs | Publisher currently omits price-impact input; incomplete strategy must not register/evaluate |
| Hold-TAO | None | Empty configuration | Benchmark |
| Buy-and-hold | None | Empty configuration | Benchmark |

### 4.1 Parameter and mathematical integrity

- Momentum: verify positive integer EMA lengths and fast < slow, actual return and volume-window semantics, and exact strict/inclusive comparisons. The default volume condition is above 1.5, not necessarily >= 1.5.
- Mean reversion: preserve current z-score formula, variance convention and missing/zero-variance behavior. A conventional formula is `z = (x - mean) / standard_deviation`; verify implementation, threshold ordering and precedence where entry and invalidation overlap.
- Capital flow: verify window units and valid combinations. Use integer rao for on-chain amounts and exact unit conversions. Do not invent an observed flow to satisfy a threshold.
- Whale behavior: distinguish a fraction from percentage points; verify how the opening reserve, trade count and activity threshold are calculated.
- Breakout: exclude the current candle from the prior-candle reference if required by existing semantics; prevent future observations. Preserve positive observed net-flow condition.
- Rotation: verify supported intervals, top-N range, universe eligibility and deterministic ranking/ties.
- Relative value: validate correlation thresholds according to actual contract. Never let a user type a fictitious observed correlation; the threshold and observed metric are separate.
- Regime: use supported labels only, preserve the repeated-label confirmation requirement. If a rule is fixed, show it read-only.
- Fusion: preserve factor order, weights, bands and missing-factor handling; identify actual factor names in audit. Do not label the score as a probability. Expose only the optional-factor field if supported. Changing weights or bands is a new strategy-definition version, not a routine parameter edit.
- Liquidity: require nonempty quote sizes and minimum reserve; confirm quote denomination, numeric representation, bounds, and required execution context. Determine whether max price impact is configuration, evaluation context, or a separately approved policy field. Never insert an arbitrary fallback. A threshold is not a measured price impact. Supply block-pinned quotes and actual inputs from the proper producer. Register only a complete valid configuration under existing rules.
- Benchmarks: reject unsupported fields; use the exact parameterless contract.
- Global: sell without a stored long remains `NO_SIGNAL`. Preserve all existing signal direction, position, flow, and missing-input rules.
- Never substitute reserve ratio for authoritative runtime price. Respect runtime-specific fees, swap mechanics, units and data completeness.

## 5. Settings interface and proposed data contracts

### 5.1 Pages and workflows

| Page | Required functionality |
|---|---|
| Strategy Library | Definition, version, hypothesis, fixed rules, parameters, dependencies, lookback, readiness |
| Strategy Settings | Schema-driven editor, human hypothesis, defaults, validation, save RESEARCH version |
| Configuration History | Immutable versions, parent, origin, diff, hash, select for research |
| Strategy Research | Select configuration and eligible historical range; run; view outcomes and refusals |
| AI Learning | Readiness blockers, permitted parameters/bounds, objective, windows, horizon, budget, seed, method |
| AI Candidates | Candidate configurations, experiment evidence, lineage, compare, explicit research selection |
| Strategy Comparison | Manual/AI/benchmark comparisons with matched data and costs |
| Strategy Review | Existing human review, evidence and independent eligibility status |
| Signals | Preserve filtering; add configuration identity, evaluation context and refusal detail |

Use existing UI layout, frontend stack, auth, routes, and accessibility conventions. A settings page is not a signal list. Render a strategy-specific form from backend field descriptors. Separate editable parameters, read-only formula constants and observed market inputs. Required blanks must be visible, not auto-filled. Show field and cross-field errors; backend validation remains authoritative. Show loading, errors, empty states, saved/unsaved changes, version conflicts and unavailable data. Label all configuration values as research settings, not profitable recommendations.

### 5.2 Manual configuration example (illustrative keys)

```yaml
name: Momentum Research v1
strategy: momentum
hypothesis: Positive momentum supported by increased volume and observed net inflow may identify persistent price movements.
development_mode: manual
parameters:
  fast_ema: 12
  slow_ema: 26
  return_lookback: 24
  minimum_volume_ratio: 1.5
configuration_status: RESEARCH
validation_status: UNVALIDATED
```

Map these labels to the actual repository contract; do not copy invented keys into production. The example matches the reported defaults. Saving a configuration does not start training, validate a strategy, arm a paper account, or execute a trade.

### 5.3 Machine-readable field descriptor

Proposed attributes: canonical key, label, description, scalar/list/enum type, unit, required, default or explicit absence, bounds, inclusivity, step or precision, allowed enum values, cross-field constraints, editable flag, optimization eligibility, schema version. Include read-only fixed rules and a separate description of evaluation-time inputs. Use server-side `validate_config` to normalize and validate each complete parameter map. Reject unknown keys where required by contract; do not permit a silent fallback from malformed values to defaults.

### 5.4 Configuration record and versioning

Reuse `strategy_parameters` and existing registry abstractions where appropriate. Proposed record attributes:

- Configuration ID; strategy ID and exact definition version; configuration version; parameter-schema version.
- Normalized complete parameter map; deterministic configuration hash; hypothesis; display name.
- Origin (`HUMAN`, `AI_ASSISTED`, `OPTIMIZER`, or existing equivalent); parent configuration; creator/service identity; creation time.
- Research lifecycle state and independent validation state; evaluation-selection reference maintained separately where appropriate.
- Experiment ID, dataset ID, training and evaluation windows, outcome horizon, method, objective and seed for generated candidates.

Hash canonical, typed, deterministically serialized parameters together with the relevant strategy/schema identity; specify numeric representation, ordering, unit normalization and hash algorithm. Do not hash volatile timestamps into the semantic configuration hash. Preserve actual parameters used even if future defaults change. Use immutable versions; concurrent updates must not overwrite a saved version. A research selection must pin a specific configuration and definition version, not a mutable latest pointer during an evaluation. Do not delete configurations referenced by signals or experiments.

### 5.5 Proposed API capabilities (route names to verify)

| Operation | Example contract |
|---|---|
| List definitions | GET /btss/strategies |
| Read schema and defaults | GET /btss/strategies/{id}/schema |
| Validate parameters without persistence | POST /btss/strategies/{id}/configurations/validate |
| Save immutable research version | POST /btss/strategies/{id}/configurations |
| Read configuration / history | GET /btss/configurations/{id}; list by definition |
| Select version for research | Explicit authorized selection operation |
| Run manual evaluation | Submit pinned configuration + eligible range |
| Read ML readiness | Read-only report with all gate reasons |
| Create optimization experiment | Submit validated search space, objective, windows and budget |
| Read experiment / candidates | Results, status, lineage, failures and evidence |
| Cancel experiment | Authorized bounded cancellation; preserve completed results |

Use actual router conventions, authorization, request schemas, response/error models, idempotency and pagination. Reject unauthorized state transitions. No API may set `VALIDATED` or enable live execution as a side effect of saving research parameters.

## 6. Worker and research integration

Current reported pattern: `strategy.validate_config({})`.

Target conceptual pattern (not actual function signatures):

```python
configuration = repository.load_selected_configuration(strategy_id, evaluation_context)
parameters = strategy.validate_config(configuration.parameters)
market_inputs = build_verified_evaluation_context(evaluation_context, configuration)
result = strategy.evaluate(market_data=market_inputs, config=parameters)
repository.persist_research_result(result, configuration_id=configuration.id,
                                   configuration_hash=configuration.hash)
```

- Explicitly resolve a selected immutable configuration per strategy and run. If the project supports initial default research configurations, persist the normalized defaults as identifiable versions after approval; do not silently use class defaults when the selected version is missing or invalid.
- Use correct historical/realtime context, contiguous complete data, committed analytics watermarks, and exact feature lookbacks. Historical evaluation does not create a fake `live_blocks` checkpoint.
- Distinguish missing market features from absent human parameters. Record refusal reasons without fabricating values.
- Persist the exact config ID, hash, definition version, evaluation/data identity, block/time range and evidence with signals. Keep idempotency scoped to configuration and context so distinct versions are not incorrectly deduplicated.
- Pin configurations throughout each evaluation; changes apply only at a defined research boundary. Use atomic state transitions and restart-safe processing. Preserve worker throughput and existing ingestion jobs.
- A controlled fixture should demonstrate that changing a valid parameter changes an appropriate result; use a fixture deliberately constructed near the decision boundary. Do not promise different signals on every dataset.

## 7. AI learning and optimization design

### 7.1 Data gate — mandatory

Inspect `app/strategy/ml.py`. Preserve the existing gate; do not weaken it, bypass it with another optimizer, or relabel incomplete research as training-ready. Build a read-only readiness service that returns actual required fields, observed coverage, missing fields, sample counts, earliest/latest times, continuity, feature lookbacks, outcome horizon, and exact refusal reasons.

Reported blockers: missing spot/execution prices, only 208 observed blocks, empty features, missing TAO/USD, undefined outcome horizon. Derive minimum requirements from the actual gate plus strategy lookbacks, outcome horizons, and evaluation protocol; do not invent a universal number of blocks. Show readiness in the UI. Recheck eligibility when a training job starts and pin its dataset. Test-only synthetic fixtures may exercise the learning path in isolation but must never mark real data ready or certify a real strategy.

### 7.2 Human controls for optimization

A user must choose the parent config, editable search fields, locked fields, bounds, steps or discrete values, cross-field constraints, objective, outcome horizon, train/validation/test windows, cost/slippage model, method, seed, trial and resource budget, and stopping rules. Search spaces must be validated against actual strategy validators. Never optimize immutable formula constants in this mission.

Example research bounds, **not approved limits or trading recommendations**: fast EMA 5–25, slow EMA 20–100, return lookback 12–72, volume ratio 1.1–3.0. Enforce fast < slow and every existing constraint. A human may lock any editable field. An AI-assisted suggestion must be validated server-side and clearly attributed; it may not directly change the selected configuration.

### 7.3 Initial algorithms and future scope

| Method | Role |
|---|---|
| Grid search | First deterministic baseline for small discrete spaces |
| Seeded random search | First baseline for larger spaces, with recorded seed and budgets |
| Walk-forward evaluation | Required temporal evaluation protocol, not a search algorithm |
| Bayesian optimization / genetic search | Later, after reproducible baselines |
| Supervised/unsupervised learning | Data-gated research, separate evidence and model versions |
| LLM research assistant | Propose hypotheses and explain experiments; human review; no arbitrary code execution |
| Reinforcement learning | Advanced future research, not immediate scope |

Generate valid combinations; bound resource use; log rejected/failed trials, not only winners. Support pause/cancel or safe termination as appropriate; persist status and experiment results. Use an isolated research worker and authorized budgets. Never install services, purchase model/API access, or start paid training without authorization.

### 7.4 Objectives and mathematical evaluation

Use verified BTBS methods where available. Proposed objective: `J(theta) = R_net - lambda * D_max - gamma * T`, where R_net is net return after modeled costs, D_max is nonnegative maximum drawdown, T is normalized turnover, and coefficients are explicitly configured and dimensionally consistent. This is an example, not the existing formula or a mandatory default.

- Net return: use consistent portfolio valuation and treatment of external flows. No external flows in a closed simulation unless modeled explicitly.
- Drawdown: for positive running peak equity P_t, `D_t = (P_t - E_t) / P_t`; maximum across eligible times. Define zero/invalid equity behavior.
- Sharpe/Sortino: specify return frequency, benchmark or risk-free/target return, variance/downside estimator and annualization assumptions; report undefined when denominators or sample size are inadequate.
- Profit factor: gross positive P&L divided by absolute gross negative P&L under consistent cost attribution; handle no-loss/no-trade cases explicitly.
- Turnover: define traded notional and equity normalization, units and time horizon. Count trade/fill samples and transaction costs.
- Compare to hold-TAO and buy-and-hold on matched periods, starting capital, data, fees and valuation conventions. Report sample size, data gaps, sensitivity to parameter perturbations, and cost assumptions.
- Use runtime-appropriate simulated executable prices, fees, liquidity and slippage; do not confuse spot with executable price. No synthetic inputs in real acceptance.

### 7.5 Temporal correctness and overfitting protection

Use time-ordered train/validation/test partitions, not random shuffle across market time. Walk forward with expanding or rolling training windows. Fit transformations using training data only. Purge/embargo overlapping labels where the horizon would cross boundaries; require matured outcomes. Do not leak future prices, features, subnet universe membership, or future runtime semantics into decisions. Reserve a final holdout for independent evaluation and do not repeatedly tune against it. Persist number of trials, unsuccessful experiments, split definitions, dataset fingerprint, code version, seed, cost model, and objective version. Compare robustness across periods and small parameter changes. Do not claim a statistically reliable edge merely because a candidate won a search.

### 7.6 AI candidate lifecycle

A candidate is a new immutable RESEARCH configuration with UNVALIDATED status. Persist parent ID, normalized parameters, config hash, origin, experiment ID, method, seed, code/definition versions, objective, dataset fingerprint, training and evaluation windows, horizon, trial metrics, failure details and timestamps. Candidate creation must not overwrite human configurations, auto-select a winner for operational evaluation, or authorize paper trading. Human review may select a candidate for further research. A separately approved policy would be required for any automated research selection; it still cannot approve strategy or execution.

### 7.7 Future strategy discovery

Level 1 (now): optimize parameters of existing formulas. Level 2 (future): versioned composition of existing strategies/filters, with explicit allowed operators, data dependencies, validation and tests. Level 3 (future): AI proposes new mathematical hypotheses and definitions for reviewed implementation. Never execute unrestricted generated Python, SQL, shell commands, or arbitrary model output. New formulas require independent review, a new definition version, deterministic tests and data-readiness checks.

## 8. Implementation phases — Cursor Agent task sequence

### Phase 01 — Read-only strategy inventory and repository audit

Locate every strategy implementation, registry, validator, schema, persistence model, repository, API, frontend component, worker, migration and test. Trace the exact call graph from strategy selection to parameter resolution, evaluation, signal persistence, review evidence and downstream consumers. Locate the reported empty-map call and the missing writer for `strategy_parameters`. Verify the inventory in Section 4 against every actual strategy. For each field record exact key, type, units, required/default status, bounds, constraints, feature dependencies, evaluation context and optimization eligibility. Identify fixed formula constants separately. Investigate the liquidity registration and omitted price-impact input. Inspect `app/strategy/ml.py`, including actual refusal conditions and dataset assembly. Verify current governance and why the registry refuses `VALIDATED`. Identify any conflict with existing paper signal eligibility; propose a separate governance decision rather than silently changing it.

Deliver an audit report containing:

1. Current architecture and call graph, with exact file paths, function names and line references.
2. Complete machine-readable parameter inventory, including unknowns and differences from Section 4.
3. Root cause and proposed fix for each settings, persistence, worker, liquidity, learning and governance blocker.
4. Existing versus missing functionality matrix, actual database schema and migration implications.
5. Actual feature dependencies and minimum readiness requirements by strategy and learning method.
6. Proposed schema, API contracts, UI states, versioning and worker integration.
7. Mathematical methods, experiment protocols and provenance model.
8. Impact on BTIS, BTAS, BTBS, BTRS, BTPS and BTES.
9. Affected files, implementation sequence, test matrix and measurable acceptance criteria.
10. Approval requirements, unresolved issues and explicit decisions needed from the user.

**STOP. Wait for explicit implementation approval.** Read-only investigation is not implementation completion.

### Phase 02 — Machine-readable parameter schemas

Implement a central schema mechanism using existing strategy contracts. Expose all and only valid editable fields and required defaults. Represent fixed rules and evaluation-time inputs separately. Validate schema/validator consistency using parameterized tests. Check type coercion, invalid booleans/numbers, nonfinite values, unknown keys, bounds and cross-field errors according to actual contracts. Do not duplicate incompatible validation logic between frontend and backend.

### Phase 03 — Configuration persistence

Implement a transactional writer and reader using `strategy_parameters` or the verified existing abstraction. Add only necessary approved migrations. Save complete normalized parameters, immutable definition/config versions, hypothesis, provenance and deterministic hash. Test write/read round trips, duplicate requests, rollback, concurrency and legacy compatibility. Preserve historical records. Do not bulk rewrite signals or mark anything validated.

### Phase 04 — Strategy settings API

Implement schema retrieval, server-side validation, creation, history, comparison, research selection and evaluation interfaces as appropriate. Add auth and status transition controls. Test malformed requests, missing fields, unauthorized users, conflicting versions and reproducible configuration retrieval. Return actionable field-level errors and explicit readiness failures. Use real repository methods; do not return mock settings as stored data.

### Phase 05 — Human strategy settings interface

Build the settings UI described in Section 5. Populate reported defaults from the actual backend, render required blanks and read-only formulas, capture hypothesis and editable numbers, and save a new RESEARCH configuration. Verify the liquidity inputs and contract before enabling it. Support no-parameter benchmark forms. Provide a clear review of values, units, rules and changes before saving. Demonstrate UI-to-API-to-database persistence followed by reload and comparison.

### Phase 06 — Immutable versions and lineage

Implement history, parent linkage, origin, version diffs, selection and reproducible readback. Preserve old parameter values when defaults or definitions change. Pin exact versions in evaluation records. Test concurrent saves and references to old versions. Do not conflate research selection, human evidence review, strategy validation or paper permission.

### Phase 07 — Strategy worker configuration integration

Replace unconditional empty-map validation with explicit saved-config resolution. Validate and pass exact normalized parameters. Supply legitimate evaluation-time context, including liquidity policy inputs through the correct source. Persist configuration identity and refusal details with signals. Define explicit behavior for unconfigured strategies, legacy research defaults and incomplete contexts. Test distinct configs, restart recovery, idempotency, pinned snapshots, missing inputs and fixed-rule preservation.

### Phase 08 — Manual research evaluation

Implement selection of saved configurations and eligible stored ranges, with point-in-time features, run IDs, data identities and evidence. Verify that human research can run when its own data requirements are satisfied, even while ML remains blocked. Keep research results and generated signals unvalidated. No need to wait for full ingestion to develop and test this software; actual evaluation must respect real data readiness. Test chronological replay and refusal on gaps or insufficient warm-up.

### Phase 09 — ML data-readiness management

Expose exact gate checks from `app/strategy/ml.py`; ensure all real automatic optimization/training entry points honor them. Identify required prices, feature coverage, TAO/USD, horizon and minimum samples. Report every missing prerequisite and measured coverage. Recheck on execution and pin eligible data. Test each blocker and combinations of blockers. Do not fake readiness or alter gates to force an experiment.

### Phase 10 — AI optimization settings

Implement settings for bounded parameter search, locked fields, method, objective, horizon, windows, costs, seeds and trial/resource limits. Validate all combinations against actual contracts, including cross-field feasibility. Display blocked learning clearly. AI-assisted recommendations may be drafted and saved as research proposals without training; they must not claim learned performance if no training occurred. No automatic changes to active research settings.

### Phase 11 — Automated parameter optimization

After approval, implement bounded grid search and seeded random search using existing evaluation/backtesting capabilities. Enforce the data gate, deterministic candidate generation, temporal splits, cost assumptions and full trial logging. Isolated eligible fixtures may test the functionality. Real training remains disabled while prerequisites are missing. Verify deterministic replay of candidates and metrics with pinned data and seed, and prevent optimization of locked fields or formulas. Include cancellation and resource limits.

### Phase 12 — AI candidate registry

Persist candidates as new RESEARCH versions, with complete provenance as in Section 7.6. Show parent, differences, training/evaluation windows, objective, metrics and uncertainty. Reject invalid outputs. Do not overwrite or auto-approve human configurations. Test lineage, duplicate generation, experiment failures and retrieval after restart.

### Phase 13 — Independent evaluation and comparison

Integrate BTBS for reproducible comparisons of human and AI configurations with benchmark strategies. Use consistent data, costs, warm-up, execution assumptions and valuation. Separate training, validation and holdout results. Show trade count, risk metrics, costs, drawdown and robustness. Report insufficient evidence or undefined metrics explicitly. Do not force trades or select a winner merely to pass acceptance.

### Phase 14 — Human review and paper-eligibility integration

Preserve the reported restriction against registry `VALIDATED` status. Integrate existing human review evidence without automatically changing strategy or signal status. Trace the paper signal acceptance contract and propose any necessary independent approval/eligibility mechanism separately, requiring explicit governance approval. Do not weaken `app/paper/signal.py`, BTRS, account arming or live-execution protections to make this mission pass. A candidate, selected configuration or favorable backtest is not a paper authorization.

### Phase 15 — Functional acceptance and regression testing

Execute the test matrix in Section 9. Provide independent evidence of the working software, actual data readiness, remaining operational blockers, and no regression to ingestion or governance. Separate fixture acceptance, actual manual evaluation acceptance, and real-data automatic learning acceptance. Report blocked steps accurately. Do not claim actual training succeeded if the data gate remains closed.

## 9. Acceptance matrix

| ID | Test / measurable acceptance | Expected evidence |
|---|---|---|
| A01 | Inventory covers all 12 named strategies/filters/benchmarks, with actual registry differences documented | Audit and validator-backed schema tests |
| A02 | Every displayed default and unit matches backend contract | Schema snapshots and tests |
| A03 | Human can enter hypothesis and valid parameters, save and reload | UI/API/database round trip |
| A04 | Invalid, missing required, unknown or inconsistent parameters rejected according to contract | Negative API and validator tests; no write |
| A05 | A new save creates an immutable version; old versions remain unchanged | DB assertions, version history |
| A06 | Config hash deterministic for identical canonical typed inputs and definition identity | Hash tests including key order and changed values |
| A07 | Worker uses selected saved values, not unconditional defaults | Call trace and controlled fixture near threshold |
| A08 | Every new research signal records exact config and definition identity | Persisted evidence and query tests |
| A09 | Fixed net-flow rules, no-long sell refusal, fusion constants and score semantics preserved | Existing and added regression tests |
| A10 | Liquidity cannot register/evaluate with absent required values; valid full context works | Missing and valid-context cases |
| A11 | Hold-TAO and buy-and-hold obey no-parameter contract | API/validator tests |
| A12 | Missing or stale feature/context inputs are refused without fabrication | Failure-path tests and refusal codes |
| A13 | Every existing ML gate still blocks actual training when unmet | Tests for each gate, real readiness report |
| A14 | Search field locks, bounds, cross-field constraints and budget enforced | Optimizer constraint tests |
| A15 | Grid/seeded random optimization works reproducibly on isolated eligible fixtures | Trial manifests, seeds, result comparison |
| A16 | Time splits and outcome horizons prevent future leakage | Boundary and deliberate leakage regression tests |
| A17 | AI candidates persist with full provenance, separate from human versions | Registry and lineage assertions |
| A18 | Training and holdout metrics separately visible; costs and benchmarks consistent | Independent BTBS evidence |
| A19 | No auto-validation, execution authorization or unauthorized activation | Negative transition/API/worker tests |
| A20 | Restart, duplicate requests, concurrency and rollback preserve state | Integration/fault injection tests |
| A21 | Job 1, historical records, checkpoints and other workers preserved | Before/after authorized evidence; no destructive tests |
| A22 | `execution_enabled=false`; no keys, signing, broadcasting or live orders | Configuration and execution-boundary regression tests |
| A23 | Actual manual research uses eligible stored data if available | Pinned real-data run or explicit BLOCKED report |
| A24 | Real automatic optimization runs only when every gate passes | Actual experiment evidence or explicit BLOCKED report |

### Definition of done

- Software acceptance: a human configuration is actually saved, selected and consumed by the worker; schema and versioning are functional; isolated optimizer tests generate reproducible, unvalidated candidates with provenance.
- Operational manual research: real stored data satisfies the applicable strategy requirements and a reproducible evaluation is demonstrated, otherwise BLOCKED with exact reasons.
- Operational AI learning: actual existing gate and approved experiment requirements are met, otherwise BLOCKED. Do not substitute synthetic results for real-data evidence.
- Paper eligibility and real execution are not completion requirements for this BTSS mission. Existing restrictions remain intact.

## 10. Mandatory safety and engineering constraints

- Maintain `execution_enabled=false` and existing live signing/broadcasting prohibitions. No private keys, real orders, wallet funding or real-money trades.
- No unauthorized strategy/signal validation, policy changes or account arming. Review evidence and research selection do not imply approval.
- No fabricated data, missing-value substitutions that misrepresent observations, false performance claims, or bypassed gates.
- Preserve existing mathematical definitions, numerical precision, immutable history, provenance, data completeness and point-in-time semantics.
- Do not overwrite human configurations, execute arbitrary AI code or automatically deploy new formulas.
- No destructive production tests, data resets or worker interruptions without explicit authorization. Preserve Job 1 and existing ingestion/analytics checkpoints.
- No source, dependency, configuration, database or process changes during Phase 01. Obtain explicit approval before implementation.

## 11. Final implementation report format

For each phase report status (`NOT_STARTED`, `IN_PROGRESS`, `PASS`, `FAIL`, `BLOCKED`, or existing equivalent), changed files and functions, root causes addressed, implementation decisions, schema/migration details, commands actually run, test counts and outcomes, measured results, evidence locations, remaining limitations and next required approval. Distinguish verified repository facts from assumptions and proposed targets. Include API/UI usage, configuration setup, learning readiness, reproducibility and rollback instructions. Never claim a test or action was executed without evidence.

## 12. Recommended development order

Build human parameter configuration first: schemas, writer, versioned settings and worker integration. In parallel with authorized data ingestion, build AI readiness, experiment configuration and candidate infrastructure using isolated tests. Enable real parameter learning only after existing readiness gates pass. Consider strategy composition and discovery as later reviewed missions, not unrestricted self-modifying production code.

## 13. Initial Cursor prompt

Read this entire Markdown specification. Execute Phase 01 ONLY. Verify the actual BTSS repository and enumerate every human-configurable parameter, fixed rule and evaluation-time input. Trace `strategy_parameters`, the empty-map `validate_config` call, liquidity registration/context, `app/strategy/ml.py`, research status and existing review restrictions. Provide exact root causes, affected files and lines, mathematical methods, proposed changes, API/UI contracts, database migration plan, tests and measurable acceptance criteria for both manual and automated strategy configuration. Do not modify the repository or database. Preserve all ingestion jobs and checkpoints. Keep learning gated, all strategies/candidates UNVALIDATED and live execution disabled. Stop and wait for explicit approval before implementation.

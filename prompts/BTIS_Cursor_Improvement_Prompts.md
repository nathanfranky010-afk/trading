# BTIS Cursor improvement prompts

**Objective** · Use historical and real-time Bittensor observations to evaluate the universe of roughly 128 Alpha subnets, rank suitable candidates, and validate short-term strategies through paper trading.

Use one prompt at a time in the refactored `Trading` directory. Start with **Prompt 1**. Prompts 3 and 4 require evidence from the earlier data work. Prompts 5–7 can use deterministic fixtures while data work is in progress.

Paste the shared instructions and then the selected prompt into Cursor.

## Shared instructions

```text
Work in the current BTIS project. Read .cursor/rules/btis.mdc, the latest
entries in docs/PROGRESS.md, and docs/BTIS_Architecture_and_Control_Audit.md.
Check the actual source and current test environment before accepting any
archived status, spec version, coverage number, or service path as current.

The task is research and paper simulation. Keep execution_enabled false.
Use only read-only chain APIs and explicitly test-scoped warehouse and
fixture environments. Keep signing, key material, broadcast, and live
order submission outside this implementation. Preserve transaction
rollback and idempotency in worker and API paths. Protect PostgreSQL
credentials, account tokens, provider keys, and private runtime logs.

First report the current code path, root cause, affected files, dependency
and data contracts, proposed mathematical methods, and measurable tests.
Then implement this prompt, verify its normal entry points, and report the
actual commands, test counts, excluded cases, measured run conditions,
and remaining evidence. Keep NULL distinct from observed zero. Store
rao as integer exact values and serialize exact amounts as strings.
Use lifecycle ID, UTC, block hash, runtime spec, and data/model version
for chain-derived research. Preserve existing API contracts. Identify
each migration, deployment action, and credential dependency separately.
```

## Prompt 1 · Repair the trusted historical and live data boundary

```text
Goal: Make a trusted block and runtime coverage map that the collector,
analytics, strategy, backtest, and readiness host agree on. Follow
app/collectors/blocks/{catchup,service,store}.py,
app/collectors/historical/{blocks,coverage,jobs}.py,
app/blockchain/{adaptation,runtimes,spec_gate,market}.py,
app/workers/{live,analytics,backfill}.py, and app/api/readiness.py.

1. Use current test warehouse checkpoints, stored block/header hashes,
   collection jobs, runtime compatibility decisions, and publisher
   evidence. Report separate contiguous intervals, gaps and exact next
   resumes. Report wall clock, stored head, finalized head if observed,
   and the last time each derived stream advanced.
2. Trace persisted runtime acceptance from collector process to independent
   analytics, strategy, readiness, and historical replay processes. Use
   one verified metadata fingerprint and applicable parser profile. Test
   the archived compatible-497 scenario with fixtures, a changed read
   set, two compatible profiles and a truly unsupported version.
3. Measure archive RPC time per method, timeout/load-shed rate, live and
   archive block commit rate, and catch-up feasibility. Reuse supported
   batch read capabilities and bound archive concurrency separately from
   finalized-live work. Commit in order after parent verification with
   retry from the first unstored height. Honor source rate limits.
4. Publish coverage and runtime status with usable history at each height.
   Make restart/resume, throttling, and unknown-versus-unobserved causes
   legible in readiness output.

Accept when an intentional missing block and a runtime mismatch block all
dependent windows, recovery resumes without skipped or duplicated heights,
and all independent readers agree on the same accepted/refused identity.
Show five-minute and hourly measurements, with p50/p95 RPC and retries.
Compute backlog ETA using the positive difference between observed store
rate and observed chain growth. Mark ETA unavailable if that difference
is nonpositive. Keep production configuration and execution untouched.
```

## Prompt 2 · Publish a reproducible decision dataset

```text
Goal: Publish an immutable point-in-time decision identity for the
observed Alpha universe. Start with app/analytics/{derived,pipeline,
publish,scoring}.py, app/processing/{flows,trades,wallets,candles}.py,
app/strategy/{coverage,publish}.py, app/application/market_desk.py,
app/infrastructure/market_desk.py, and config/base.yaml.

1. Discover lifecycle membership at the decision height and preserve
   exclusions and missing observations. Validate root, registration,
   deregistration, netuid reuse, a missing identity or pool observation,
   and a fixture with 128+ Alpha lifecycles. Report ranks and omissions
   for the entire discovered cohort.
2. Publish feature and score rows with the stable decision block/hash,
   input checkpoint versions and earliest missing evidence. Capture
   declared lookback, observed bucket coverage, spot basis, reserve,
   user flow, volume, emitter contribution, and whale observation
   provenance. Distinguish the data publication time and the decision
   block. Keep joins point-in-time and versioned.
3. Reuse the current scorer, including the midrank percentile and
   weighted contributions. Add a per-decision manifest and record the
   gates. Keep outputs null or explicitly excluded when prerequisites
   fail. Resolve score version ties deterministically for old data.
4. Bound analytics write batches and keep data plus its stage checkpoint
   atomic. Use the application's ports for query-side access. Demonstrate
   recovery when a batch crashes after its first write or gets retried.

Accept when 128+ lifecycles pass membership and pagination tests and a
golden decision is identical after replay, unaffected by future inserts,
survives version changes, and accounts for every discovered lifecycle.
On a representative test warehouse, report p50/p95 pipeline latency
and verify the candidate snapshot goes through at most a fixed number
of database round trips. Add indexes only when a before/after plan and
write-impact estimate support them.
```

## Prompt 3 · Validate the ranking and short-term strategy economically

```text
Goal: Test whether a predeclared rank shortlist predicts executable
short-term outcomes after costs. Use verified inputs from prompts 1
and 2. Inspect app/analytics/scoring.py, app/strategy/, app/backtesting/
{runner,metrics,robustness}.py, runtime_quote.py, and the existing
walk-forward and data manifest mechanisms before adding code.

1. Define decision time, eligible set, top-k, risk constraints, and
   exact decision/entry/exit delays. Establish separate 15m, 1h and 4h
   forward hypotheses. Persist dataset, feature and strategy versions,
   input windows, and disqualification reasons.
2. Build purged chronological folds. Freeze the candidate screen and
   strategy on train data. Purge overlapping forward-label windows
   before test and document any embargo. Include ended and newly
   registered lifecycles on their historical membership dates.
3. Compare paired eligible outcomes with TAO cash, eligible buy-and-hold
   and a plain momentum/liquidity baseline. Match date range, order
   size, trade delay, cost and guard assumptions across all comparisons.
   Model matched entry and exit quotes at exact supported sizes and
   heights. Record fees by asset and distinguish price impact,
   refusal, and non-observation.
4. Use rank IC and net top-k excess returns to assess selection. Report
   per-fold net P&L, drawdown, turnover, exposure, fill/refusal rate,
   and block-bootstrap uncertainty. Include sensitivity to delay, size,
   additional fees and liquidity. Report every tested configuration and
   keep the held-out final slice untouched until the decision rule is
   fixed.

Accept when adding later blocks does not change an earlier decision,
frozen folds replay deterministically, invalid windows and missing quotes
produce no fills, and every outcome is linked to its score and run
manifest. Leave unknown strategy efficacy unlabeled if samples or costs
cannot support it. Do not mark a version validated from this analysis.
```

## Prompt 4 · Make paper approval and simulation verifiable

```text
Goal: Make a reviewed candidate traceable from evidence to an authorized
paper fill or a specific refusal. Read app/api/{app,btps_page}.py,
app/auth/, app/paper/{settings,worker,policy,replay,signal}.py,
app/risk/{decision,paper,store}.py, and app/strategy/validation.py.

1. Trace the current signal, expiry, strategy approval, paper worker,
   policy, stored quote, execution plan and ledger. Report where version
   and time identity are captured and how defaults are resolved.
2. Separate research selection, strategy-version review, individual
   signal review, paper arming, and simulation. Base authorization on
   the authenticated actor. Persist a specific reason and expected
   revision for important actions. Keep exact UTC expiry visible.
3. Use exact-size runtime-compatible quotes for the corresponding block
   and direction. Keep rao and fee asset exact. Apply the current
   default-deny risk gates for expired or revoked signals, missing
   liquidity, unknown price impact, unavailable quote evidence and
   missing approved policy. Record a paper outcome or refusal for each
   eligible attempt under its own idempotency identity.
4. Make the UI distinguish Save, Arm, Approve version, Revoke version,
   Request review, Validate, Reject and Revoke signal. Add contextual
   preview, pending, success and failure states. Preserve explicit
   confirmations for paper state transitions with material effects.

Accept when duplicate requests and concurrent worker attempts produce one
order outcome and one ledger effect, unauthorized actors and stale
revisions have no effect, and replay can reconcile opening TAO, orders,
positions, fees and closing equity. Test expiry and revocation between
review and processing. Every account and outcome has execution_enabled
false. Use fixtures for the scenarios.
```

## Prompt 5 · Complete the trader-facing screens and controls

```text
Goal: Develop the original Market Desk into a coherent screen-to-paper
research workflow. Read the control inventory in
docs/BTIS_Architecture_and_Control_Audit.md and frontend/src/{App.svelte,
PriceChart.svelte,market.ts,desk.css}. Continue with Svelte and
TypeScript, Canvas for bounded price data, and the authenticated FastAPI
host. Benchmark the public discovery and chart interactions at Taostats
using original UI components and styling.

1. Retain the decision cut and lifecycle when going from Subnet screen
   to Signals, Backtests, Data health and Paper log. Explain the rank,
   show factor coverage and transition events, and add read-only
   provenance links. Label TAO/alpha basis, spot versus executed bars,
   observation time, metric window and source in every chart or table.
2. Complete the screen controls: search name or exact netuid, status,
   minimum reserve, stable ordering, clear, previous and next, selected
   row, range buttons, candle/line buttons, chart cursor, score/signal
   buttons, manual refresh, auto-refresh, and recovery. Keep typed
   query state and deliberate focus. Avoid full document reloads for
   read-only filters and refreshes. Add shareable filter state and
   recovery for expired sessions, stale data, a changed decision,
   an empty cohort, and upstream unavailability.
3. Expand the selected-lifecycle evidence with exact reserve, observed
   executed volume, user flow, whale evidence, and stored size-specific
   quote cost only where the API can verify the same-block and window
   constraints. Keep the plot gaps, price units, and timing distinct
   from quote results. Maintain an accessible table and keyboard
   alternative for chart inspection.
4. Improve secondary pages one at a time. Give risk verdict filters,
   simulation-run selection, comparison, version settings, login,
   and token administration the validation and state behavior called
   out in the audit. Retain legacy routes until their clients migrate.

Accept when desktop and 390px mobile browser tests cover every new or
changed control, 128+ lifecycles are searchable, browser Back and reload
recover the agreed state, keyboard focus is stable, and a missing value
cannot be mistaken for a zero, eligible score, or successful fill.
The demo visibly uses fictional data and never blends into live mode.
```

## Prompt 6 · Finish the Microsoft-aligned worker and host boundary

```text
Goal: Extend the existing Clean Architecture boundary across the data
read, research request, and worker execution paths. Compare behavior
with the Azure Architecture Center Web-Queue-Worker, Queue-Based Load
Leveling, and Health Endpoint Monitoring guidance. Start with
app/{application,infrastructure,api,workers}, app/database/locks.py,
app/monitoring/, deployment/systemd/, and docs/DEPLOYMENT_RUNBOOK.md.

1. Map commands and queries to the application use case, infrastructure
   port, and host. Keep bulk processing and block reads out of the web
   request. Extract one route group at a time with equivalent contracts.
   Keep the tested Python engine and PostgreSQL schema available.
2. Measure a real request that requires durable asynchronous processing,
   such as a range replay. Reuse the current job model where it has the
   required transitions. When a broker is justified, add a versioned
   job identity, transactionally consistent job/outbox publication,
   retry budget, dead-letter handling and operator-visible status. A
   duplicate or out-of-order delivery must have predictable effects.
3. Add database-ready and process-live health signals with separate
   semantics. Include worker heartbeat, stage watermarks, lag histograms,
   and redacted structured errors. Validate managed startup, stale schema
   rejection, least-privilege warehouse roles, process restarts, and a
   non-root service path.
4. Document local and optional Azure mapping with compute and storage
   sizes based on measurements. Include a roll-forward/rollback plan
   that preserves checkpoints and control state.

Accept when a slow replay leaves market reads responsive, a worker crash
is safely retried, a database outage changes readiness independently of
process liveness, and the same staged rollback can be rehearsed. Show
the dependency graph, contracts, test evidence and measured contention.
```

## Prompt 7 · Measure and prepare a verified paper release

```text
Goal: Produce a reproducible release candidate for the refactored desk
and paper workflow. Start from the current audit verification record
and the archived baseline failures. Run a representative PostgreSQL
test warehouse, a local browser profile and an authorized paper-only
staging configuration. Work through the existing tests, migrations,
frontend build, readiness, and paper lineage reports.

1. Resolve baseline scanner failures with call-aware defensive checks
   that distinguish bounded SQL reads and read-only quote lookups from
   actual signing or submission capabilities. Add positive assertions
   for the read-only boundary. Verify keyboard navigation, focus recovery,
   and accessible labels on both the desktop and mobile layouts.
2. Record integration and migration checks against a clean test
   warehouse and one supported existing schema. Reproduce runtime
   compatibility, coverage gaps, permission failure, and concurrent
   publication. Include a rollback reproduction on a test copy.
3. Report off/on refresh interactions, 16/128/256+ lifecycle fixtures,
   missing data, visible vs background refresh, and response latency.
   Target <=35 KiB gzip initial JS, LCP <=2.5 s and CLS <=0.1 on a
   declared profile. Measure p95 local filter-to-paint <=100 ms and
   p95 warehouse-backed snapshot <=500 ms at declared cardinality.
   Record response sizes, query plans and connection overhead.
4. Trace a paper replay and an independently observed paper period
   using fixed approval and policy evidence. Record candidate coverage,
   actual and refused fills, net returns, correlated uncertainty,
   risk events, and policy state. Keep zero fills and unmeasured
   outcomes explicit.

Accept with a versioned result, exact commands and environment, baseline
comparison, fault rehearsal, review links, known limits, and a signed-off
paper-only readiness decision. Leave live execution disabled.
```

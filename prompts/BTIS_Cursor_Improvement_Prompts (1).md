# BTIS Cursor improvement prompts

**Starting point** · The `Trading/` project inside your original `Trading(1).zip`.

**Objective** · Use historical and real-time Bittensor data to screen the roughly 128-subnet Alpha universe, identify suitable candidates, and evaluate short-term entry and exit rules through paper trading.

Paste the shared instructions and one numbered prompt into Cursor. Start with **Prompt 1**. The first three prompts establish the data, backend, and screening contracts. The frontend can use deterministic fixtures while live coverage is being repaired. Paper-review screens should follow the contracts in Prompt 6.

The uploaded project has Python/FastAPI, PostgreSQL, separately run workers, and server-rendered research pages in `app/api/`. The application-layer interfaces and Svelte frontend described below are implementation targets. Archived status and test counts are starting evidence. Establish current status from the working repository and an approved test environment.

## Shared instructions

```text
Work on the BTIS source extracted from Trading(1).zip. Read
.cursor/rules/btis.mdc, the latest entries in docs/PROGRESS.md, existing
tests, and the source files relevant to this prompt.

Before editing, explain how you will evaluate this mission. Walk the
normal entry point through its inputs, rules, database and visible output.
Identify the root cause, affected files, evidence, failure modes, and
measurable acceptance criteria. For market data, verify time, finalized
height/hash, runtime spec, lifecycle, coverage, and units. For strategies,
verify economic assumptions, reproducibility, and look-ahead prevention.
For UI, assess each control's purpose, state, input, behavior, feedback,
keyboard access, and result.

Implement the selected mission and verify its entry points. Report the
changes, mathematical methods, commands, baseline comparison, test
results, skipped coverage, and remaining blockers. Label archived facts,
fixture results and current warehouse observations by their source.

Keep execution_enabled false. Use read-only chain access and test-scoped
fixtures or an approved test warehouse. Keep keys, signing, broadcasting,
and live order submission outside this work. Protect credentials and
tokens. Use exact integer rao, UTC timestamps, finalized block identity,
and lifecycle ID. Keep missing observations distinct from observed zero.
Preserve existing callers' contracts and retry or rollback behavior.
```

## Prompt 1 · Restore trustworthy historical and live coverage

```text
Goal: Establish the exact history that ranking, strategy, and backtesting
can safely use. Start with app/collectors/blocks/, app/collectors/historical/,
app/blockchain/{adaptation,runtimes,spec_gate,market}.py,
app/workers/{live,analytics,strategies,backfill}.py,
app/analytics/pipeline.py, and app/api/readiness.py.

1. Trace finalized ingestion, ordered storage, archive jobs, and downstream
   watermarks. Use stored height/hash and parent links to report distinct
   contiguous intervals, gaps, first missing heights, and job resume
   positions. Give each snapshot a measurement time and environment.
2. Trace stored runtime compatibility decisions into each independent
   process. Investigate the archived spec-497 case: the collector records a
   compatible decision, the runtime binding is process-local, and some
   consumers check the frozen seed set. Verify what applies in this checkout.
   Apply a shared verification rule for the persisted read-set fingerprint,
   decoder and runtime provenance. Refuse unsupported or changed read sets.
3. Attribute live and archive time to RPC methods, retries, timeouts,
   load shedding, and warehouse commits. Profile the existing catch-up
   gather batch. Evaluate supported batch reads and bound archival load
   independently of live work. Commit in order, with retries resuming
   from the first uncommitted height. Respect provider limits.
4. Show the earliest cause of a blocked ranking or strategy window in
   readiness. Measure analyzer, strategy, and collection checkpoints
   separately. Keep a complete latest segment usable when its required
   warm-up is verified, and expose the older hole explicitly.

Acceptance: A missing block, broken ancestry, or unknown runtime cannot
produce a falsely continuous input window. A compatible runtime fixture
passes consistently across independent processes. Restart and throttling
fixtures resume exactly once without skipping a height. Report p50/p95
RPC latency, retries, and net committed blocks/minute. Calculate catch-up
ETA only when sustained commits exceed observed chain growth.
```

## Prompt 2 · Refactor the backend using Microsoft architecture guidance

```text
Goal: Introduce a clear API → application → persistence boundary and
preserve the existing Bittensor and research behavior. Use Microsoft's
Clean Architecture and Azure Web-Queue-Worker guidance. Start with
app/api/{app,main,research,service,dashboard}.py, app/database/,
app/workers/, and the current auth and deployment entry points.

1. Map the existing FastAPI hosts, request/session boundaries, data models,
   analytics logic, and background processes. Record the existing HTTP
   status, JSON payload, auth, and CLI contracts before moving code.
2. Keep Python, SQLAlchemy, and PostgreSQL for this phase. Define a
   framework-independent subnet-screening use case and a read port. Put
   data access in a warehouse adapter. Keep FastAPI routing, auth, request
   validation, and response encoding in the web layer. Wire them at the
   research host. Reuse current read logic and model types where contracts
   permit. Apply the pattern to one route group, starting with screening.
3. Keep ingestion, backfill, analytics, strategies and paper work in their
   existing worker boundaries. Use the current scheduled-worker style.
   Separate web latency from worker execution. Use durable job state
   for a later asynchronous replay request if justified by workload.
   If adopting a broker, prove transactionally consistent publication,
   idempotent consumption, bounded retries, and visible failed jobs.
4. Define process liveness, warehouse readiness, data freshness and
   per-worker lag separately. Verify managed startup checks occur in the
   right order. Use a read-only warehouse transaction for the new market
   reads. Ensure pages that perform authorized paper mutations keep their
   separate role and test-database checks.

Acceptance: The screening use case can run with a fake read adapter and
imports neither FastAPI nor SQLAlchemy. Existing API/auth/CLI contracts
have regression evidence. The market request performs zero chain RPC
calls and cannot write warehouse data. A worker pause leaves last
committed data readable with an explicit stale status. Document the
dependency graph and a local rollout. Propose Azure services only
where they address a measured requirement.
```

## Prompt 3 · Make subnet screening point-in-time and explainable

```text
Goal: Return a complete, reproducible picture of observed Alpha markets
as of a published decision. Inspect app/api/{app,dashboard}.py,
app/analytics/{derived,pipeline,scoring}.py, app/processing/{flows,trades,
wallets,candles}.py, app/database/models/, and config/base.yaml.

1. Audit /v1/rankings/opportunities and the legacy dashboard. Verify
   the scored-only result set, row cap, and latest-reserve lookup in
   the original source. Design an additive market-screen contract with
   complete cohort counts and stable pagination. Keep legacy behavior
   available for current callers.
2. Key a published decision by network, block height/hash, score version,
   and input watermarks. Resolve lifecycle membership as of that height.
   Include every observed active Alpha lifecycle, with ranked, excluded,
   and unscored states and reasons. Keep root outside the tradable Alpha
   cohort. A reused netuid must retain separate historical identities.
3. Read spot, reserve, closed candles, flows, factors, and signals within
   their published boundaries. Record units, provenance and observation
   time. Reconcile net user flow, emissions, transfers, volume, and
   reserve changes separately. Bind score components and reserve checks
   to the exact published block. Return explicit missing-evidence states.
4. Reuse the current gated scoring method first. Verify percentile
   midranks, factor weights, eligibility checks, cadence, and lookback
   in code and configuration. Attach model/config identity, coverage
   ratios, headline rationale, exact reserve and relevant absences.
   Preserve required as-of facts across retries and version changes.

Acceptance: A 128+ lifecycle fixture is fully navigable. Include inactive
and reused IDs, root, excluded and unscored rows, an unsupported score
version, and a newer spot/reserve/metadata record. Prove later inputs
cannot change a pinned earlier decision. Test coverage, mixed-version
defense, deterministic ordering, and a snapshot change during inspection.
Measure the bounded query count and inspect PostgreSQL query plans before
adding indexes. Preserve API precision when values exceed JavaScript's
safe integer range.
```

## Prompt 4 · Test the candidate shortlist and entry/exit rules

```text
Goal: Determine whether a frozen shortlist and short-term entry/exit rules
produce useful paper outcomes after costs. Start with app/analytics/scoring.py,
app/strategy/{configuration,publish,validation}.py, app/backtesting/
{runner,metrics,robustness}.py and app/backtesting/execution/runtime_quote.py.

1. Define the decision timestamp, eligible cohort, top-k rule, risk
   policy, entry/exit trigger, holding horizon, and decision-to-fill
   delay. Version these inputs with the dataset and runtime. Use 15m,
   1h, and 4h as separate hypotheses where coverage permits.
2. Use chronological walk-forward folds. Freeze selection parameters on
   train data. Purge overlapping forward labels and document any embargo.
   Preserve subnets that joined or left within each fold and account for
   missing observations and refused paper orders. Save a replay manifest.
3. Compare with TAO cash, eligible buy-and-hold, and a simple
   momentum/liquidity rule under matching period, order size, fees,
   quote, delay, and eligibility assumptions. Use block- and size-specific
   stored quotes when available. Record slippage or price impact, fees by
   asset, failed exits, and every inability to simulate a fill.
4. Report Spearman rank IC, top-k excess net return, net P&L, drawdown,
   turnover, exposure, fills/refusals, and uncertainty by fold and
   liquidity band. Use a block or clustered bootstrap for dependent
   observations. Run cost, size and timing sensitivity. Log all tried
   configurations and reserve a final holdout for the frozen rule.

Acceptance: Later blocks cannot change a past candidate or decision.
Replaying the same manifest reproduces ranks, signals, and simulated
accounting. Failed input or quote gates yield an explicit refusal.
Show sample counts and uncertainty for every result. Keep untested or
insufficiently sampled strategies in research state.
```

## Prompt 5 · Build a fast, original subnet research frontend

```text
Goal: Build a market desk for screening, inspecting, and navigating to
paper research. Use Svelte 5, TypeScript, Vite, and Canvas for bounded
chart data. Start from the original server-rendered research pages and
their auth/API contracts. Add the frontend as a new surface in the
working checkout and keep the existing research entry points available.

Benchmark Taostats' public subnet table and chart workflows, including
name/netuid search, sortable markets, column density, chart interval,
representation, and cursor. Capture the evidence and purpose of each
borrowed interaction convention. Create an original BTIS visual design.
Use the BTIS paper workflow for navigation and terminology.

Specify and implement these interactions independently:
- Navigation: Market Desk, Signals, Backtests, Paper Log, and Data Health.
  Explain each destination and preserve the selected lifecycle context.
- Search: Match names and exact numeric or SN-prefixed netuids. Search
  the full observed snapshot. Show a useful empty state and clear action.
- Status filter: All, Ranked, Excluded, Unscored. Preserve cohort totals
  and reveal data and eligibility reasons when an excluded row is opened.
- Minimum TAO reserve: Parse exact rao. Validate precision, prevent
  invalid filter input from showing a misleading result set, and explain
  what happens to missing reserves.
- Sort: Rank, exact reserve, and netuid with stable ties. Expose the
  current order in the table or control. Keep units in headings.
- Clear: Restore defaults and focus search. Disable at defaults.
- Previous and Next: Preserve filters, show range and total, and disable
  at the ends. The bounded visible page is independent of cohort size.
- Subnet row: Open evidence by lifecycle ID. Mark the selected row and
  move focus appropriately on mobile. Show selection and snapshot identity.
- Data cards: Show stored head, actual decision height/time, ranked count,
  and coverage/age. Distinguish observed chain data, gaps, and stale data.
- Refresh and auto-refresh: Update data without a page reload. Surface
  loading, stale last-good data, 401, and service errors. Cancel stale
  requests. Refresh a visible tab and retain selection and focus.
- 1h, 4h, and 24h chart buttons: Label range and candle interval separately.
  Use closed observations up to the published decision. Preserve gaps.
- Candle/line buttons: Change only representation. Show the active
  state and separate spot, executed-trade, and quote data by basis.
- Chart cursor: Show time and exact price evidence. Include a keyboard
  control and a textual alternative to Canvas.
- Score factors / research signals: Show weights, contributions, quality,
  version, action and review status, and UTC expiry where available.
- Retry / reload: Recover based on the actual error. Refresh a superseded
  snapshot before rereading the selected lifecycle. Route 401 to sign-in.
- Demo mode: Label synthetic data at the top and keep it separate from
  the authenticated warehouse view.

Acceptance: All controls work by keyboard and pointer. Test desktop and
390px layouts, empty/waiting/stale/read-error/expired-sign-in states,
and 128+ rows. Use a reproducible browser profile and aim for initial JS
<=35 KiB gzip, LCP <=2.5s, CLS <=0.1, and p95 local filters <=100ms.
Record conditions, payload, and actual timings. Verify API latency
independently on a representative test warehouse. The product is
paper research and exposes no live order control.
```

## Prompt 6 · Make paper review and simulation auditable

```text
Goal: Trace a screened candidate to a reviewed signal and an authorized
paper fill or a specific refusal. Start with app/api/{app,btps_page}.py,
app/auth/, app/paper/{settings,policy,worker,replay,signal}.py,
app/risk/{decision,paper,store}.py, and app/strategy/validation.py.

1. Trace strategy-version approval, individual signal review and expiry,
   the simulated account and worker state, policy, direction and size,
   quote, fill/refusal, and ledger. Show which inputs are required for
   each transition. Use the authenticated actor for review provenance.
2. Specify and test distinct controls for Save paper settings, Arm
   paper worker, Approve version, Revoke version, Request review,
   Validate, Reject, and Revoke signal. Each action should show the
   exact entity, allowed state, effective changes, persisted identity,
   confirmation when consequential, pending state, and refusal reason.
3. Inventory the paper form inputs: mode, run ID, name, opening TAO,
   order size, risk budget, stop distance, max spot age, max drawdown,
   historical start/end, and expiry. Give units, ranges and dependencies.
   Expose each existing requirement checkbox for pool reserve, expiry,
   stored quote, regime, correlation, volatility, and drawdown evidence
   with the policy version and actual gate behavior.
4. Use verified runtime-compatible quotes for the exact simulated size,
   direction and block. Record costs and previously committed outcome
   identity. Verify risk defaults, expiry and revocation, exactly-once
   ledger effect under retry, and safe worker stop/resume.

Acceptance: Repeated or concurrently submitted actions create one
allowed transition and at most one ledger effect. Role, expiry, policy,
quote and lifecycle mismatches refuse with visible causes. The resulting
ledger reconciles opening TAO, holdings, costs and ending value. Tests
cover paused/stopped/armed states, replay versus live-observed paper,
malformed inputs and concurrent review. Keep execution_enabled false.
```

## Prompt 7 · Audit the original screens down to individual controls

```text
Goal: Improve each existing research surface systematically. Audit the
actual HTML, handlers, and code-generated controls in app/api/. For each
element, record file and route, what it reads or mutates, source/watermark,
role, label, default, constraints, activation, pending/disabled state,
empty/stale/error/success feedback, focus, mobile behavior, and a test.
Enumerate dynamic fields from their schema. Use the following as a
starting inventory and verify missing or renamed elements in code.

- layout.py and home.py: Skip, wordmark, Home, Readiness, Analytics,
  Signals, Settings, Simulations, Learning, Compare, Risk, Paper, Dry
  Run, Admin, Sign out, home destination cards, and timed reload.
- dashboard.py: Window, Minimum reserve, Rank by, Refresh, lifecycle
  picker, Apply, pass-status disclosure, and data-withheld states across
  price, reserve, flow, correlation, regime, whale, opportunity and alerts.
- btss_page.py: Subnet, Action, Strategy, Validation, From, To, Apply,
  action/all shortcuts, Next, and strategies disclosure. Keep cursor
  and filter identity consistent and preserve the selected lifecycle.
- btss_settings_page.py: Strategy details, Learning, Comparison,
  Hypothesis, Origin, window/factor controls, schema-driven fields,
  Reviewed, Check, Save, Select, Version, Start block, End block,
  Run research. Review Check and Save separately. Report what selection
  changes and clarify coverage before a range run.
- Learning: Strategy, Parent version, Method, Seed, Budget, axis field,
  Low, High, Step, locked field, Objective, Record blocked search, and
  Cancel. Validate search bounds, reproducibility, and the blocked state.
- btbs_page.py: Strategy, netuid, Status, From, To, Filter, run links,
  per-run comparison checkboxes, Compare selected, and comparison
  detail links. Explain compatible controls, sample sizes, and refusals.
- btrs_page.py and btes_page.py: All and each verdict filter, decision
  ID links, order ID links, and disabled execution/audit states.
- btps_page.py: Account selector, each settings field and gate, each
  review action, worker state and invalid/expired cases from Prompt 6.
- readiness.py: Earliest failed prerequisite, checkpoints, runtime
  compatibility, freshness, incidents, and worker state.
- auth_web.py: Username, Password, Sign in, return target, Sign out,
  token User, Name, Days valid, Create token, and each Revoke action.
  Preserve role checks, local return targets, and one-time secret display.

Prioritize controls that affect correctness, auditability, or the speed
of the screen-to-paper workflow. Move from generic errors to relevant
actionable feedback. Keep reads shareable where useful and validate
all writes on the server. Design visually distinct BTIS screens using
the public Taostats workflows as a benchmark for market inspection.

Acceptance: Deliver a matrix with one row per control or generated
field family, plus one clear test per important state transition. A user
can trace a subnet from rank to signal, simulation and risk/refusal
evidence. Desktop, mobile, and keyboard paths remain usable. Sensitive
states require the correct authenticated role, and expired sessions
have a recoverable route.
```

## Prompt 8 · Verify the result against the original project

```text
Goal: Produce a reproducible test report for the completed scope. Capture
the baseline on the original checkout and rerun the same suite and
environment after each change. Use fixture environments and an authorized
PostgreSQL test warehouse.

1. Record dependency versions, schema revisions, baseline failures,
   changed behavior, and skipped tests. Distinguish functional errors
   from environment-dependent tests and broad static scanner flags.
   Preserve explicit defensive tests for read-only chain and paper safety.
2. Verify both fresh and supported existing test schemas. Test migration
   and rollback if changes require a migration. Verify runtime fingerprint
   handling, gaps, later blocks, netuid reuse, exact rao, repeatable reads
   under concurrent publication, and old client compatibility.
3. Measure the real db-backed snapshot/API, worker lag, and browser
   performance separately. Use 128+ subnets, realistic history, cold
   and warm runs, scoped authentication, and named browser conditions.
   Target p95 snapshot <=500ms initially and report the actual plans and
   overhead before changing database indexes or cache behavior.
4. Rehearse a paper replay with fixed rules and approved test policy.
   Reconcile chain evidence, score, signal review, quote, refusal or fill,
   and final accounting. Report coverage, fees, net results, uncertainty,
   and limits of the evaluation.

Acceptance: Provide exact commands and evidence for each test result.
Call out gaps that prevent a paper-readiness decision. Separate verified
software behavior from measured strategy results and assess paper
readiness against the agreed, versioned acceptance criteria.
```

## Design references

- [Microsoft Learn · Common web application architectures](https://learn.microsoft.com/en-us/dotnet/standard/modern-web-apps-azure-architecture/common-web-application-architectures)
- [Azure Architecture Center · Web-Queue-Worker architecture](https://learn.microsoft.com/en-us/azure/architecture/guide/architecture-styles/web-queue-worker)
- [Taostats · Public subnet screener](https://taostats.io/subnets)
- [Taostats · Subnet chart controls](https://taostats.io/docs/understanding-taostats/subnets/subnet-trading-view-chart)
- [Svelte overview](https://svelte.dev/docs/svelte/overview) and [Vite production builds](https://vite.dev/guide/build)

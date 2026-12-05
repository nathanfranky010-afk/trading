# BTIS Cursor prompt pack

Run each prompt with **Shared instructions**. Prompts 01–02 extend the delivered code. Prompts 03–09 close the evidence gaps in dependency order. Prompt 10 covers remaining interface parity and may run on fixtures while data collection is being repaired.

## Shared instructions

```text
Work in the Bittensor Trading Intelligence System repository. Read .cursor/rules/btis.mdc, the latest relevant entries in docs/PROGRESS.md, the existing tests and the named implementation files. The target is to screen the observed Alpha subnet universe, using historical and newly finalized on-chain data, then demonstrate reproducible short-term paper entries and exits. Treat 128 as a sizing fixture and an expectation to reconcile, and derive actual membership at each decision from lifecycle evidence. Keep execution_enabled false in every process and schema. Use a disposable _test database for all writes in this task. Use read-only on-chain observations only where explicitly available to the repo. Keep amounts in integer rao, preserve NULL and coverage states, and pin network, block, hash, runtime, lifecycle, and model/config versions where relevant.

Implement the named scope through the normal commands and routes. Prefer existing rules, fixtures, migrations and service entry points. Preserve compatibility for unaffected callers. Report the root cause, files changed, quantitative definitions, exact verification commands and results, and each remaining blocker. Label fixture, historical, and current runtime evidence by its source. Record measured results only.
```

## 01 — Establish a reproducible baseline

```text
Work on pyproject.toml, README.md, migrations/env.py, deployment/, .vscode/, tests/test_auth.py and tests/test_service_recovery.py. Set up a reproducible Python dependency lock with the SDK and PostgreSQL adapter, and retain the existing frontend lockfile. Document the actual ASGI entry points and CLI commands, disposable PostgreSQL role bootstrap and Alembic revision discovery. Make test fixtures create the checkpoints/data required by each assertion. Replace owner-specific service paths with portable configuration while preserving test-mode protection. Reconcile broad static signing scans with the actual read-only quote and SQL boundaries through scoped checks of the outbound adapter.

Acceptance criteria

A fresh checkout installs with both locks, migrates a fresh UTF-8 PostgreSQL _test database to the repository head, and runs the route, worker and accounting suites with an exact pass/fail/skip record. The deployment templates verify on a representative fixture host. A refused startup explains the missing dependency. Record route methods, paths, statuses, JSON envelopes, cookie behavior and worker CLI results as the compatibility baseline. Carry over existing test evidence with the exact database and fixture assumptions.
```

## 02 — Complete the Microsoft-aligned backend refactor

```text
Extend the delivered FastAPI composition root and candidate application port in app/api/app.py, app/api/*_routes.py, app/application/candidates.py and app/infrastructure/candidates.py. Follow Microsoft's Clean Architecture dependency direction. Organize by collection/coverage, market analytics, strategy, simulation, risk/paper and operations. Put dependency-free rules and values in domain modules and use cases plus input/output ports in application modules. Implement Postgres, Bittensor SDK, and clock adapters on the outside. Compose the dependencies at existing ASGI/CLI entry points. Start with coverage and risk/paper state changes. Preserve existing schemas and both ASGI hosts. Keep one writer for each checkpoint, unit of work, or ledger.

Replace direct ORM queries in web handlers incrementally using typed reads and explicit command results. Keep the existing test factory injection and route contracts. Use transactions to publish evidence and the owning checkpoint together. Add an import dependency check for each migrated module and code/contract parity checks for integer values, UTC, 400/401/403/404/409/422/503 behavior and auth roles. Measure before considering a separate queue service or platform rewrite.

Acceptance criteria

HTTP and CLI invoke the same use cases. A fake repository runs each migrated rule without FastAPI, SQLAlchemy or the SDK installed. Postgres integration tests cover rollback, repeated request IDs and concurrent job claims. No lost route or schema ownership change, no duplicate state transition, and no live execution path.
```

## 03 — Make collection coverage and runtime support trustworthy

```text
Inspect app/workers/{live,backfill}.py, app/blockchain/{sdk,runtimes,adaptation,retrieval}.py, app/collectors/blocks/{service,catchup,store}.py, app/collectors/historical/{blocks,jobs,coverage}.py and app/collectors/subnets/discover.py. Implement a read-only continuity report that gives verified genesis, earliest/latest height, maximal parent-linked segments, explicit missing ranges, unsupported/quarantined heights, source counts, exact live checkpoint hash, backfill job cursor and separate per-capability runtime states. Discovery must handle registration, deregistration and reused netuids at the event height. Reconcile root as excluded and list observed active Alpha lifecycles and expected-but-unobserved IDs where canonical discovery supplies that evidence.

Measure live and archive rates separately using the existing batched runtime reads. Record latency and error count per RPC, retry budget, checkpoint age, commit throughput and provider load-shedding. Apply bounded concurrency/backpressure and durable partial progress to the archive path. Preserve matching-hash idempotency and the runtime probe gate. Make both CLI and status views consume the same decoder evidence. Preserve earlier live/backfill anchors and job cursors.

Acceptance criteria

A fixture spans a gap, restart, provider timeout, root, new registration, recycled netuid, and compatible/incompatible runtime transitions. Report exact missing bounds, zero conflicting parent links admitted and zero double-counted blocks. Regression check that overlapping historical/live reads agree at hash and lifecycle. For an authorized read-only trial publish 24h sample counts and p50/p95 per stage. Track net backlog drain as processed blocks/s minus new finalized blocks/s for head catch-up. ETA becomes unavailable when net drain is nonpositive. Keep collection readiness, feature readiness and quote readiness separate.
```

## 04 — Build a decision-grade subnet screener

```text
Work on app/application/candidates.py, app/infrastructure/candidates.py, app/api/candidates.py, app/analytics/{pipeline,derived,scoring,liquidity}.py, app/processing/{trades,candles,flows}.py and frontend/src/routes/. Use the two existing board views and lifecycle drill-down. Tie candidate eligibility and score to one committed snapshot with a canonical block hash and explicit model identity. Report every observed active Alpha lifecycle as ranked, excluded, or unscored, with reasons and input provenance. Add freshness and runtime capability fields, a clear zero-vs-gap legend, and distinguish exact pool observations from historical analysis projections. Store decision-ready manifests with feature and quote availability deadlines.

Keep the heuristic percentile composite versioned. Compare it against simple same-window momentum, flow and liquidity-filtered baselines. For each shortlisted lifecycle at each configured size, attach both-direction quote evidence, impact, freshness and estimated round-trip costs. Show raw factors plus contribution. Add bounded time-series data for spot, executed candles/volume, normalized net flow, whale hits and price/volume anomalies. Keep root, protocol emissions, fees and transfers separate. Report 1h/24h change only on complete closed histories. Add USD only where a fresh, point-in-time TAO/USD observation exists, leaving historical features in their native units.

Acceptance criteria

Fixture with 128 Alpha candidates, root, a reused netuid, a gap, a measured zero and a candidate outside rank 100. Each Alpha lifecycle appears once. Apply search, reserve and eligibility filters before any page cap. Same-height version variants produce one consistent model per response. A late quote or reserve cannot change a prior snapshot. Missing quote/feature coverage creates an explicit state, and every drill-down uses the same snapshot key. Benchmark board and detail queries on representative table sizes before adding indexes.
```

## 05 — Align strategy inputs with historical decisions

```text
Use app/strategy/{publish,coverage,contracts,replay,eligibility,schema,lineage}.py and app/backtesting/{runner,warehouse}.py. Make a shared, versioned, point-in-time decision input builder for replay and forward paper. Use the same lifecycle discovery, closed-bucket policy, portfolio state, quotes, validated parameters and decision clock. Supply observed flow trades, whale evidence, opening-window reserve and eligible rotation universe only when those facts exist. Require the inputs of each enabled rule explicitly. Treat a missing dependency and an observed zero/empty sample as different states. Keep audit baselines and unsupported strategy rules visible with reasons.

Begin with hold-TAO, a like-for-like buy-and-hold baseline, and one simple short-horizon strategy family. Configure candidate entry and exit horizons as research hypotheses. Record size, entry trigger, time exit, invalidation/stop, max holding time, and what happens when the exit quote disappears. Evaluate fills at the first eligible later block after the decision latency assumption. Order events within a height deterministically when evidence permits.

Acceptance criteria

Same fixture decision, lifecycle, evidence, configuration and portfolio produce equal live-context and replay action, reasons and feature identity. A future row does not change an earlier decision. A missing block or dependency stops the affected rule without inflating coverage. Historical closed lifecycles reappear in the correct earlier windows. A stale quote or absent exit records the refusal and open exposure.
```

## 06 — Prove quote fidelity and comparable backtests

```text
Work on app/backtesting/{runner,warehouse,compare,metrics,walk}.py, app/backtesting/execution/runtime_quote.py, app/backtesting/validation/preflight.py, and app/workers/backtest.py. Inventory parser, quote, simulation and database runtime constraints independently. Add quote parity per supported runtime using existing capture fixtures and documented block-hash-pinned read-only calls. Exact integer amounts must reconcile fee asset, gross debit, net credit, quote timestamp/height, direction, size, model version and rounding. Cover buys and sells. Withhold unknown fills and report fill/pending/rejected and missing-quote counts. Reuse the same settlement rules for paper.

Freeze dataset, lifecycle universe, cost model, capital, order size, quote policy, seed, training and holdout before comparison. Use chronological walk-forward with purging/embargo suitable for overlapping outcome horizons. Compare to hold-TAO, buy-and-hold and a simple ranking baseline. Report mean/median net TAO returns, drawdown, exposure, turnover, fill rates, rejected reasons, executed round trips, concentration and sensitivity to doubled modeled costs, delay and lower liquidity. Use a time-block bootstrap or a justified dependency-aware alternative where sample depth supports it. Treat a completed zero-fill run as a coverage diagnostic.

Acceptance criteria

Reproduced output is byte-stable apart from declared observation metadata. Missing/unsupported/stale/incorrect-direction quotes yield zero fills and explicit reasons. A restart repeats no fill. Compare refuses mismatched data vintage, universe, clocks, sizing or model for performance conclusions. Output includes OOS trade count and uncertainty. User-selected minimum sample/performance gates come from a predeclared experiment manifest. Until then report insufficient evidence.
```

## 07 — Gate paper trading and reconcile both sides of the ledger

```text
Inspect app/paper/{account,settings,boundary,worker,replay,signal}.py, app/risk/{decision,paper,store}.py and app/strategy/validation.py. Distinguish draft virtual account funding from ready-to-process. Require the documented human research approval, reviewed version and signal, allowed account mode, eligible clock and a versioned risk policy at simulation activation and again at use. Use actual evaluation time for forward paper and a replay clock for historical. Bind review actor to the authenticated principal. Use the existing pause/resume/stop services where appropriate. Present Save settings and paper activation as different commands.

Use explicit idempotent order/attempt keys. Recheck permission, quote, available cash and data age in the same transactional unit as fill, release of reserves, equity snapshot and checkpoint. Use signed net P&L in TAO; record TAO/alpha input and fee units separately. Enforce configured limits for risk, reserve, exposure and drawdown when applicable. Record estimates and observed outcomes with lineage. Design exit behavior so an entry halt does not hide an open holding or quietly create an unpriced exit.

Acceptance criteria

A fixture completes an approved BUY and later SELL, with exact TAO/alpha ledger reconciliation and zero double charges. Approvals, revocations and expiry races fail closed. Tests cover retry, concurrent worker attempts, paused/stopped accounts, missing quote, stale data, spending reserved cash, and insufficient coverage. Default fixture accounts remain paused until permitted. Historical and forward ledgers cannot be confused. execution_enabled stays false for every stored order and result.
```

## 08 — Make review controls authoritative and accessible

```text
Work on app/api/auth_web.py, app/auth/, app/api/{strategy_routes,paper_routes,research_http}.py, legacy form renderers, and matching frontend controls. Define a role/capability matrix for viewing, draft config edits, running research, approving/revoking, paper activation and token administration. Enforce it server-side across HTML/JSON command paths. Use authenticated actor identity, server-side request validation, reliable session expiry, CSRF defenses appropriate to cookie-auth writes, bounded form/JSON bodies and safe messages with correlation IDs. Treat token results as single reveal, avoid logging raw tokens and show explicit disabled/expired/revoked statuses. Preserve deliberate same-origin development behavior through the frontend gateway. Separate config validation from save and research selection from independent approval.

Acceptance criteria

Logged-out, viewer, researcher/authorized reviewer and admin requests match the documented matrix. Replays and duplicate submits produce one intended state transition. Pending, invalid, over-limit, unavailable, and stale results keep form data, focus and per-field errors. Every command returns its changed entity, status, and next permissible action. Keyboard flows and screen-reader names cover sign-in, confirmation, edit, review, pause, and destructive token revoke. Gate compatibility with the committed route baseline.
```

## 09 — Measure operations before certifying results

```text
Inspect app/monitoring/{freshness,health,status,incidents}.py, app/workers/{live,analytics,strategies,paper}.py, deployment/ and app/api/readiness.py. Use a single operational status contract with source timestamp, chronological horizons, checkpoint evidence, sample age and exact blocker. Track finalized-lag blocks and seconds, warm-up remaining per rule, archive cursor/retry-at, quote coverage by side, duplicate conflicts and paper ledger divergence. Bounded work must keep recent usable snapshots available while history catches up. Store run results and restoration evidence only after real drills on the test environment.

Acceptance criteria

Demonstrate restart, transient archive failure, a blocked runtime, a gap recovery, a DB restart and a paper pause on test data. Chart/report p50/p95 measured delay on each stage for a 24h authorized observation. Separate liveness, database availability, data freshness, readiness to screen and paper eligibility. Missing telemetry renders UNKNOWN. Setup doc shows how to operate the latest commit with the real role and environment prerequisites.
```

## 10 — Finish the high-performance frontend

```text
Continue the delivered SvelteKit/TypeScript workspace in frontend/. Follow the Taostats workflow for a dense subnet table, scoped filters, switchable covered views, row-to-chart drill-down, and clearly denominated metrics. Use BTIS typography, controls, colors and layout. Keep provenance and candidate decision evidence near the numbers. Read backend data exclusively via stable DTOs. Keep the primary table server-rendered, share filters via URL, preserve focus/scroll on updates, lazy-load charts, and begin with bounded polling for visible tabs. Design loading, stale, unavailable, insufficient and zero-value states as separate flows.

Migrate remaining controls using the audit inventory: Analytics and readiness, Signals and settings, Simulations and comparison, Risk, Paper, Dry run, and Admin. Use an original visual design. Add links from candidate to exact-version signal and from signal through risk, paper order, fill and ledger. Retain covered 24h volume and the point-in-time currency display. Add eligible pool/quote views and additional units only when the contract supports them. Keep diagnostics and assurance panels discoverable from their owning navigation. Build keyboard and no-JavaScript read/filter paths using semantic tables/forms. Use a chart data-table fallback, visible focus, current labels and textual status. Do not put an order, wallet or external market data workflow on a read-only page.

Acceptance criteria

Every inventory row has a parity check or an explicit replacement behavior and stable locator. Test 128 rows at 1440px and 375px, zoom, keyboard, chart gaps, feed outage, closed session, missing fields and repeated clicks. Establish budgets from a reproducible mobile-profile benchmark: initial board JS ≤100 KiB gzip excluding on-demand chart; LCP ≤2.5 s, INP ≤200 ms, CLS ≤0.1 at p75 once field instrumentation exists; candidate API p95 ≤250 ms on a declared load and data profile. Report production-build, environment, sample count and p50/p95 separately. Add larger list optimizations only with a measured bottleneck.
```

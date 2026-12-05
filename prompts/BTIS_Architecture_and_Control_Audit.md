# BTIS architecture and control audit

**Reviewed** November 27, 2026 · Uploaded `Trading(1).zip` · Bittensor TAO ↔ Alpha research and paper trading

## Decision

Build the system around **a reproducible decision at a published block**. First discover the observed Alpha lifecycles. Then establish coverage, liquidity, and timing for each lifecycle. Rank the eligible cohort, attach candidate-specific evidence, and validate a short-term strategy separately with a chronological paper replay.

The new Market Desk implements the screening and evidence portion. Its backend adopts an application core with explicit ports, a PostgreSQL adapter, and an authenticated web host. Existing scheduled workers remain the processing boundary. The frontend uses **Svelte 5, TypeScript, Vite, and Canvas** and an original layout. Live order execution remains disabled.

The strongest limiting evidence in the archive is the gap between historical collection and the live range. A faster UI cannot supply unobserved inputs. **Cursor prompt 1** establishes the trusted ranges and checks runtime compatibility across processes. **Prompts 2–4** turn that coverage into a decision dataset and a credible paper-trading evaluation.

## Evaluation framework

| Lens | Evaluation method | Evidence required |
| --- | --- | --- |
| Universe and data coverage | Trace source, finalized height, runtime decoder, contiguous parent hashes, lifecycle, and stream checkpoint. Measure freshness and gaps for each decision window. | Published collection intervals, source and hash provenance, eligible/excluded/unscored counts, missing bucket reasons and repeatable range checks. |
| Selection and validation | Reconstruct point-in-time features, re-create rank order, test net forward returns on frozen unseen folds, and compare with cost-matched controls. | Stable cohort and model version, rank components, no future observations, complete cost and refusal accounting, dispersion across folds and liquidity bands. |
| Backend design | Follow the same decision from HTTP to storage and then back through the independent writers. Check storage ownership, retry, isolation, authentication, and failure propagation. | Dependency direction, bounded query plan, idempotent replay, fail-closed behavior, cross-process runtime evidence. |
| Screen and control | Evaluate every authored interaction by the decision it supports, what it changes, input limits, keyboard behavior, what happens when disabled, and how the result is verified. | Source-level control inventory, browser interaction checks, and explicit waiting, empty, delayed, unavailable, and expired states. |
| Benchmark and performance | Compare the publicly visible screening and chart workflows. Use browser and query measurements for performance and controlled replay for economic outcomes. | Public feature evidence, named measurement conditions, executable budgets, and a reproducible strategy run for any performance claim. |

Taostats is a public workflow benchmark. The public evidence shows market discovery and inspection features. Relative trading returns, drawdowns, capital, and execution costs require comparable private strategy records and remain unestablished in this review.

## Code and architecture

Microsoft describes an application core that owns abstractions, infrastructure that implements them, and a web host that composes the application. Its Azure guidance gives a scheduled worker and a queue-driven worker as options for background work, depending on the trigger. Existing BTIS jobs already use schedules, advisory locks, and durable PostgreSQL checkpoints. A managed queue is a future fit for durable user-submitted replay or backfill jobs if those workloads require independent retry and scaling. Python, the Bittensor SDK, and PostgreSQL remain the working stack. [Microsoft Clean Architecture](https://learn.microsoft.com/en-us/dotnet/standard/modern-web-apps-azure-architecture/common-web-application-architectures) · [Azure Web-Queue-Worker](https://learn.microsoft.com/en-us/azure/architecture/guide/architecture-styles/web-queue-worker)

```mermaid
flowchart TD
    A["Market Desk browser"] --> H["Authenticated research host"]
    H --> U["Screening use case"]
    U --> P["Read port"]
    I["Warehouse adapter"] -. implements .-> P
    I --> D["PostgreSQL"]
    C["Live collector and backfill"] --> D
    W["Analytics and strategy workers"] --> D
    T["Backtest and paper workers"] --> D
```

| Layer | Files and responsibility | Delivered behavior |
| --- | --- | --- |
| Application | `app/application/market_desk.py` defines a typed read port, snapshot, evidence, and screening state. | The application imports standard library modules only. A decision identity pairs the block and score version. State and counts are computed from facts passed by the adapter. |
| Infrastructure | `app/infrastructure/market_desk.py` reads the existing schema through SQLAlchemy. | A fresh PostgreSQL request session begins in repeatable-read, read-only mode. The candidate query joins the score, bounded identity, and exact-block pool rows across the entire observed cohort. It selects the current percentile version at a tie and supports the known legacy identity version. |
| HTTP | `app/api/market_desk.py`, `app/api/app.py`, and `app/api/research.py` attach the desk to the authenticated host. | `GET /v1/market-desk` returns the current cut and candidates. `GET /v1/market-desk/{lifecycle_id}` takes `as_of_block`, optional `score_version`, and `window`. A moved snapshot returns 409 so the browser can refresh. Warehouse failure returns 503 and numbers that must stay exact are decimal strings. The managed research host checks its environment file before resolving database settings. |
| UI | `frontend/src/App.svelte`, `PriceChart.svelte`, `market.ts`, `demo.ts`, and `desk.css`. `app/api/market_desk_static/` contains the build. | Same-origin API calls via the existing gate. Component-scoped updates, ten visible table rows, a selected-lifecycle chart, and bundled local assets. The offline preview uses explicitly labeled fictional data. |
| Workers | `app/workers/{live,backfill,analytics,strategies,backtest,paper}.py` and their feature packages. | The website reads stored data. Existing worker entry points publish or consume data and keep their own scheduling and transaction policies. No schema migration is needed for the desk. |

The cut uses the newest supported scoring row at or below both the stored live and score checkpoints. The score checkpoint can advance between scoring intervals, so a lower decision block can be legitimate. When a score cannot be selected, the screen uses the stored live height for discovery and withholds scores. It reports observed Alpha lifecycles at the chosen block, including exclusions and missing score rows. The cohort requires `first_seen_block <= as_of`, `registered_at_block <= as_of`, and either an open lifecycle or `ended_block > as_of`. Root is outside the candidate universe. The observed total can differ from 128.

Spot and TAO reserve use the selected height exactly. Five-minute pool spot candles use fully elapsed buckets and the published candle watermark. A missing bucket leaves a gap on the chart. The signal panel uses the latest signal block for that lifecycle bounded by the decision and strategy checkpoints. Signal review status reflects the stored review at query time. A replay must reconstruct historical review transitions from immutable event times. Factor contributions use the exact decision and score version.

## Findings by subsystem

| Priority and subsystem | Observed cause and effect | Affected files | Next evidence and acceptance |
| --- | --- | --- | --- |
| P0 · Historical continuity | The archive distinguishes recent live collection from an older historical segment. A filled live checkpoint can coexist with a hole in the stored span. Each short-term feature needs a complete declared input window. | `docs/PROGRESS.md`, `app/collectors/blocks/{catchup,store}.py`, `app/collectors/historical/{blocks,coverage,jobs}.py` | Publish gap intervals and per-lifecycle completeness at a target block. Replay through an intentionally removed block and show that coverage stops, then verify idempotent repair and a contiguous usable window. |
| P0 · Runtime compatibility by process | Archived notes describe runtime 497 as a persisted compatible decision on the test collector. Runtime profiles are process-local once bound. The readiness module uses the frozen seed set, and the standalone analytics startup does not hydrate persisted compatible profiles. Correctly collected blocks can therefore appear unusable downstream. | `app/blockchain/{adaptation,runtimes,spec_gate}.py`, `app/workers/analytics.py`, `app/analytics/pipeline.py`, `app/api/readiness.py`, backtest runtime checks | Independent processes agree on the same stored runtime decision with matching metadata fingerprints. A changed or unknown read set refuses decoding and never advances dependent checkpoints. |
| P0 · Archive throughput | Catch-up schedules a batch of 24 bundles with a single gather. A failed bundle can postpone progress on the entire batch. The project records archive load-shedding. Per-block pool and price calls need attribution by endpoint and runtime spec. | `app/collectors/blocks/{catchup,service}.py`, `app/collectors/historical/blocks.py`, `app/blockchain/market.py`, `app/collectors/historical/jobs.py` | Measure effective blocks per minute including retries and compare with observed chain growth. Record p50/p95 per RPC method, timeout rates, ordered commits, and exact resume cursor. Retain finalized-live capacity while using a separately bounded archive budget. |
| P0 · Atomic publication and latency | The analytics command calls `publish`, runs the pipeline, and commits once after the pass. Savepoints localize a failure but earlier successful steps are invisible until the outer commit. The strategy worker waits on the candle, flow, and whale watermarks. | `app/workers/{analytics,strategies}.py`, `app/analytics/{publish,pipeline}.py`, `app/strategy/{coverage,publish}.py` | Record ingestion, warehouse, analytics, and strategy lag separately. Evolve bounded publication with checkpoint and rows committed together. Show crash recovery, retry safety, and downstream readers honoring the minimum parent watermark. |
| P0 · Screening completeness | Legacy `/v1/rankings/opportunities` filters out unscored rows and defaults to 100. The legacy dashboard caps scored rows and looks up the latest reserve per row. This can mix a newer reserve with an older score and hide excluded rows. The desk corrects those semantics on its new endpoints. | `app/api/{app,dashboard}.py`, `app/infrastructure/market_desk.py`, `app/analytics/{scoring,derived}.py` | Exercise all 128 fixtures without truncation. Verify active-at-block identity, reuse of netuid, a newer reserve, two score versions, future scores, and distinct excluded versus unscored outcomes. Protect existing legacy consumers during any later migration. |
| P1 · Candidate methodology | The existing scorer uses a 24h lookback, a 5-minute input bucket, and one aligned decision per twelve buckets by default. It has configurable cohort, activity, reserve, freshness, and quality gates. Those choices need validation against the intended short holding periods. | `config/base.yaml`, `app/analytics/{derived,scoring}.py`, `app/strategy/{configuration,publish}.py` | Freeze as-of features and a rank manifest per replay, compare rank persistence and cost-adjusted top-k outcomes at 15m/1h/4h, and measure how conclusions change across liquidity cohorts and runtime eras. |
| P1 · Flow, volume, whale, and price semantics | The processing code distinguishes user flow, protocol emissions, reserves, and wallet events. A per-pool movement can be interest, liquidity activity, or noisy attribution. A spot candle and a filled trade price describe different observations. | `app/processing/{flows,trades,wallets,candles}.py`, `app/analytics/derived.py`, `app/database/models/schema.py` | Reconcile existing definitions on hand-audited blocks. Keep transfer, rotation, emission, net user flow, executed volume, and spot movement separate in UI and model features. Preserve unknown facts as null. |
| P1 · Liquidity and execution modeling | Scoring uses observed reserves and relative factors. Fill feasibility depends on direction, size, available runtime semantics, quote age, and fees. Stored quote mismatches can leave legitimate-looking signals without an executable paper scenario. | `app/backtesting/execution/runtime_quote.py`, `app/risk/{decision,paper}.py`, `app/paper/{worker,signal,replay}.py` | Test exact-size entry and exit quotes across multiple subnets and spec eras. Record quote failures, spread/impact, fees by asset, settlement assumptions, round-trip cost, and trade refusal counts. |
| P1 · Strategy validation | A score, a strategy signal, validation, and an authorized paper fill are separate states in the source. Archived notes describe no validated strategy and research settings with blocked training. Parameter versioning exists. Comparable, sealed out-of-sample runs are the missing evidence. | `app/strategy/{publish,configuration,validation}.py`, `app/backtesting/{runner,metrics,robustness}.py`, `app/api/{btbs_page,btss_settings}.py` | Persist train/gap/test ranges and fixed comparisons, run paired benchmarks on identical risk and market assumptions, and report eligibility, costs, net performance, uncertainty, and zero-fill periods. |
| P1 · Paper policy and state changes | Paper settings, worker arming, strategy review, and signal review use existing test-only routes. The older form puts several consequential review actions together. A typed reviewer label and policy toggles need authenticated attribution and clear lifecycle rules. | `app/api/{app,btps_page}.py`, `app/paper/{settings,policy,worker}.py`, `app/strategy/validation.py` | Show a saved-versus-active version, enforce server-side actor roles, record actual actor and reason, use idempotent transitions, and test unapproved, blocked, expired, revoked, raced and repeated actions. |
| P1 · Auth and read-role separation | Research pages combine public market observations with protected settings and token operations. The same application wires these surfaces. Service environment validation occurred after research URL resolution before this refactor. | `app/api/{auth_web,research,app}.py`, `app/auth/{cookies,service,tokens}.py`, `app/workers/service.py` | Confirm authenticated viewer/operator/admin permissions, preserve test-only writes, protect token secrets from caching and history, and verify the new desk through a dedicated read-only DB role on a test warehouse. |
| P1 · Warehouse query cost | Candidate lookup is now a set-based query. The adapter still discovers the newest score through an as-of sort, and the existing score composite key begins with lifecycle. Growing historical tables can affect the plan. | `app/infrastructure/market_desk.py`, `app/database/models/btas.py`, `app/database/models/schema.py`, `app/api/research.py` | Use representative stored cardinalities and `EXPLAIN (ANALYZE, BUFFERS)` to choose an as-of index or maintained publication pointer. Measure first and warm database access separately from browser rendering. |
| P2 · Operational evidence | Older pages have numerous evidence panels and important states, but no shared progression from candidate to paper refusal. Health displays and archived mission reports should be tied to current warehouse facts and recent test evidence. | `app/api/{home,readiness,btbs_page,live_view}.py`, `app/monitoring/`, `deployment/systemd/`, `docs/PROGRESS.md` | Trace one lifecycle from head to data gate to a reviewed simulation and its fill/refusal. Show independent web liveness, DB readiness, worker heartbeat, stage lag, and the earliest missing input. [Azure Health Endpoint Monitoring](https://learn.microsoft.com/en-us/azure/architecture/patterns/health-endpoint-monitoring) |

`docs/PROGRESS.md` dated November 26 records test-mode collection at boot through cron, starting from checkpoint 9,587,022 and using a stored compatible spec 497 decision. Earlier entries describe historical data ending at 9,521,465 and a separate newer live span. The archive documents these observations at their recorded times. Current chain coverage, active strategies, and deployment health were outside the available test environment.

## Mathematical evaluation

| Measure | Method | Decision use |
| --- | --- | --- |
| Contiguous coverage | Count observed, finalized, supported, parent-linked blocks or closed published buckets over the exact required interval. Track coverage per lifecycle and input stream, with first missing evidence. | Withhold a candidate when a required input cannot be proven. Exchange price data can be a distinct reference and carries its own timestamp and source. |
| Freshness and backlog | `lag_blocks = finalized_head − published_height`. Record ingestion lag, derived-stage lag and observation age independently. If observed store rate is greater than chain growth, `ETA = backlog / (store rate − chain growth)`. | Surface recovery limits and delay. The desk's 90-minute score-age label is informational. Research admission and paper expiry have their own gates. |
| Rank | Existing continuous factors use `100 × (midrank − 1) / (N − 1)`. Regime has a configured mapping. Stored score is the sum of weighted contributions. Default weights are 25% flow, 20% momentum, 15% whales, 15% volume, 10% liquidity, 10% fundamentals, and 5% regime. | Explain why a lifecycle entered the shortlist. Monitor tie handling, cohort size, factor availability, and rank turnover. The 0–100 score represents research priority. |
| Inputs | Momentum uses `ln(last close / first close)` over a complete window. Net user flow, whale imbalance and user trade volume are scaled by the starting pool reserve under the current method. Use the actual feature identity and available observation timestamps. | Examine stability across reserve and runtime cohorts. Log exclusions and their factor-level reasons so survivorship and missingness can be audited. |
| Cost-adjusted target | Price a matched entry and exit at the simulated eligible blocks, with stored runtime-compatible quotes for the exact block, direction, and size, plus applicable fees by asset and delay assumptions. For an isolated round trip, `net_return = (TAO received − TAO invested − additional TAO costs) / TAO invested`. | Compare tradable forward outcomes. Refuse missing quote, expiry, or risk evidence. Count refusals in eligibility and fill-rate denominators. |
| Ranking evidence | Compute Spearman rank correlation with cost-adjusted forward outcomes by decision and top-k excess net return against simple eligible baselines. Summarize median, tails, dispersion, and cohort/trade counts. | Measure whether rank is predictive and economically actionable across market conditions. |
| Strategy evidence | Chronological walk-forward with a purge at least as long as the label horizon when labels overlap and an embargo as needed. Freeze features, weights, and thresholds before each test fold. Use blocked or clustered bootstrap intervals to respect dependence. | Compare identical periods, candidate eligibility, size and fees against TAO cash, buy-and-hold, and simple rule baselines. Report net P&L, maximum drawdown `max_t(peak_t − equity_t)`, turnover, exposure, accepted and refused orders, and uncertainty. |

A release decision requires predeclared coverage, latency, loss and uncertainty limits on the same versioned dataset and a prospective paper period. Record who approved each threshold. A short sample or zero fills can support an operations check and leaves strategy efficacy unmeasured.

## Taostats control benchmark

Scope covers public subnet discovery, price inspection, and the adjacent data views that inform those tasks. The source is a point-in-time public view and its help pages.

| Public affordance | Decision it supports | BTIS design decision |
| --- | --- | --- |
| Search by subnet or netuid | Locate a market by its familiar identifier. | Match names and exact netuids in the local observed cohort. Select details by lifecycle ID to handle registry reuse. |
| Subnet row, rank, and sortable market columns | Move from scanning to inspection, using price, relative performance, volume, market cap, liquidity, and tags. | Use stored research rank by default with explicit reserve and netuid ordering. Place exact-block spot, reserve, rank, exclusion and unscored reasons together. Add extra measures only when their same-block semantics are verified. |
| TAO/USD currency selector | Let explorer readers switch valuation basis. | Keep TAO/Alpha as the primary research basis. A future USD toggle needs a timestamped independent TAO/USD basis and visible missing-feed state. |
| Root and inactive filters | Toggle inclusion in an explorer inventory. | Use the active observed Alpha cohort for rank and review historical or root context through a separate view of the same lifecycle model. |
| Rows selector and navigation | Control table density and move through long lists. | Use bounded pages with explicit row counts and search across the entire retrieved snapshot. |
| Column customization | Personalize the visible metrics within a large screener. | The initial table has five essential columns. Future optional columns should retain units, a consistent default, and persisted preferences with reset. |
| Emissions split controls and top-emissions chart legend | Inspect network mechanisms and distribution. | Include emissions context in factor evidence. Add a dedicated drilldown for attribution only after it is reconciled. |
| Total-price and deregistration views, immune toggle, registration and pagination | Research network structure and potential universe changes. | Use start/end lifecycle and as-of eligibility in the main screen. A later coverage panel can expose lifecycle history for backtests. |
| Chart interval and representation selectors | Change time resolution or price encoding. | Distinguish range from bucket size. The desk's 1h, 4h, and 24h windows show closed 5-minute bars with candle or close-line modes. |
| Chart cursor, zoom controls, drawing tools, and persistent preferences | Inspect exact timestamps and price values with a familiar chart workflow. | Use a pointer or keyboard cursor and readout. Advanced zoom and overlays are future interaction work when a replay or analysis action needs them. |
| Homepage transfers, staking transactions, blocks and spec | Verify the raw events behind reported activity. | Use database coverage and event links in an evidence drilldown. Avoid treating a generic transfer as Alpha capital flow. |
| Sale, wallet, staking and portfolio links | Route users to adjacent explorer and investor actions. | Link to BTIS signals, backtests, paper log, and data health. Display paper-only state in the product chrome. |

[Taostats subnet list](https://taostats.io/subnets) · [Taostats subnet field glossary](https://docs2.taostats.io/concepts/subnets/) · [Taostats chart guide](https://taostats.io/docs/understanding-taostats/subnets/subnet-trading-view-chart) · [Taostats homepage guide](https://taostats.io/docs/understanding-taostats/taostats-pro/homepage)

## Uploaded UI control inventory

The inventory follows the authored research HTML routes in `app/api/`. It covers conditional controls by role, query state, and data availability. The OpenAPI viewers represent framework-generated developer surfaces. The page and API contracts in the uploaded copy are available alongside the new desk.

### Navigation, analytics, and signals

| Route and element | Current behavior and finding | Improvement and acceptance |
| --- | --- | --- |
| Global · Skip to content | Focus-only anchor to the body. | Preserve it. The first Tab shows it and Enter places focus at main content. |
| Global · BTIS wordmark / Home | Links to `/`; Home repeats the brand destination. | Keep one predictable home destination and mark the current route in text and style. |
| Global · Readiness | Opens stage-level data and operations evidence. | Label the trader link **Data health** and focus the first stale stage on drilldown. |
| Global · Analytics | Opens multiple market diagnostics. | Use it for deep diagnostics. Offer the new screen as the fast entry point. |
| Global · Signals | Opens strategy output and validation state. | Preserve the selected lifecycle and block context in navigation. |
| Global · Settings | Opens versioned strategy configuration. | Put it in research administration and display the selected config version on arrival. |
| Global · Simulations | Opens stored runs and many evidence sections. | Lead with run list, comparable controls and latest eligible run details. |
| Global · Learning | Opens a blocked optimization workflow. | Show why it is blocked, its gate evidence and the job's recorded state. |
| Global · Compare | Opens research comparison. | Surface fixed comparison controls before result metrics. |
| Global · Risk | Opens stored risk verdicts. | Link to the candidate, signal, versioned policy and paper refusal from one record. |
| Global · Paper | Opens account and review workflow. | Keep paper mode prominent and place mutation controls behind roles. |
| Global · Dry run | Opens disabled execution and order-event evidence. | Label it as diagnostics and place it under Operations. |
| Global · Admin | Role-gated token view. | Retain the admin-only routing and make administration secondary to trader navigation. |
| Global · Sign out | GET clears the session cookie. | Use an intentional sign-out control with a server-checked request and predictable signed-out focus. |
| Home · destination cards | Each card duplicates a route and makes fresh warehouse reads. Includes Analytics, Signals, Simulations, Risk, Paper, Dry run and Readiness. | Preserve meaningful status at each destination. Test that one unavailable stage leaves the others navigable. |
| Home · 12-second refresh | Meta reload refreshes all visuals and can lose position or focus. | Refresh isolated data when the view is visible. Prove stable focus and selected state. |
| Home · Live charts and recent blocks | Server charts display stored spot, buys/sells, counts and history. Missing values leave gaps. | Label exact source height for each chart. Link chart selections to stored facts. Preserve real gaps through rounding. |
| Analytics · Window | Changes the plotted aggregation period. | Show units and separate aggregation interval from history range and model lookback. |
| Analytics · Minimum reserve | Filters the legacy rank output after individual latest-reserve lookups. | Use exact integer comparison against the matching-block reserve. Mark a missing reserve and validate the TAO input. |
| Analytics · Rank by | Rank and score ordering under one legacy result set. | Apply deterministic ties. Expose the selected order accessibly and retain visible exclusions. |
| Analytics · Refresh | Selects a full-page refresh cadence. | Use a visible-tab background refresh. Pause auto refresh while editing any form. |
| Analytics · Subnet picker | Picks lifecycle details from the server-generated list. | Search exact netuid or name and show lifecycle start. Test a reused netuid. |
| Analytics · Apply | Sends GET with all filters and rerenders. | Keep a shareable filter URL and preserve focus. A loading/error state should explain progress. |
| Analytics · Pass status | Expands diagnostic checkpoints and gates. | Show the first blocker automatically and allow drilldown per stream. |
| Analytics · Charts, tables, and pending rows | Spot and executed candles, liquidity, flows, whales, regime, correlation, scores, alerts and analysis use separate availability gates. | Label basis, window, provenance, watermark and missingness independently. Confirm quote, reserve, P&L and percent units with fixtures. |
| Signals · Subnet | Selects a lifecycle. | Carry the desk selection into the filter and keep the lifecycle key on links. |
| Signals · Action | Filters BUY/HOLD/REDUCE/SELL/NO_SIGNAL/BLOCKED. | Give each state a readable label and ensure held or blocked data is visible. |
| Signals · Strategy | Filters by stored registry ID. | Display friendly name plus strategy version in results. |
| Signals · Validation | Filters stored review state. | Distinguish pending, approved, expired, rejected, revoked and unvalidated with text. |
| Signals · From (UTC) | Parses a timestamp to bound source signal time. | Require an explicit time zone and validate inline. |
| Signals · To (UTC) | Applies end of range. | Preserve the form on invalid or inverted ranges and explain inclusivity. |
| Signals · Apply | Reloads with filters. | Reset cursor to the first result and preserve filter state in the URL. |
| Signals · Action counts and All | Replaces the action filter with a summary shortcut. | Keep counts and list on the same snapshot and announce the selected filter. |
| Signals · Next page | Advances the existing cursor. | Keep deterministic key ordering, filter identity and a reversible navigation history. |
| Signals · Strategies disclosure | Expands registry and coverage context. | Include version, watermark, readiness and a link to the exact stored configuration. |
| Signals · Result and coverage content | Shows persisted signals, outcomes, factors, ranges and quality states. | Link the proof chain to the candidate score, source block, review and paper decision. Provide a useful empty result after valid filters. |

### Settings, research, and simulations

| Route and element | Current behavior and finding | Improvement and acceptance |
| --- | --- | --- |
| Settings library · Strategy link | Opens an individual strategy and its fields/history. | Label selected and latest versions separately. Empty state should explain whether defaults are in effect. |
| Settings library · Learning link | Opens optimization evidence and controls. | State the blocked prerequisite on arrival. |
| Settings library · Comparison link | Opens candidate/control comparison. | Display matching period, cost, and data identity first. |
| Strategy settings · Hypothesis | Required free text supports version lineage. | Trim and validate length server-side. Preserve entered text after an error. |
| Strategy settings · Origin | Selects configuration provenance. | Show source and parent relationship on each saved version. |
| Strategy settings · Window checkboxes | Choose strategy-specific windows. | List individual units and whether history exists for each. Validate required combinations in UI and server. |
| Strategy settings · Factor checkboxes | Select configured factors. | Display active and missing input data for every factor and the version weight rules. |
| Strategy settings · Dynamic Boolean fields | Toggle rule-specific flags. | Label effect and invalid dependencies per field. Show default versus edited value. |
| Strategy settings · Dynamic scalar or multi-value fields | Accept strategy-specific numeric, list, or text parameters. | Render names, units, bounds and errors from the schema. Test blank, default, invalid and edge inputs for each strategy schema. |
| Strategy settings · Reviewed | Records an explicit acknowledgement. | Describe what is being reviewed against the version shown. Keep actor attribution server-side. |
| Strategy settings · Check | Parses/checks the candidate draft. | Show a field-level normalized diff. Prove no saved version or selection changed. |
| Strategy settings · Save | Stores research configuration through the existing versioning rules. | Save exact normalized fields and parent identity, show the created version, and handle conflicting revisions. |
| Strategy settings · Select | Changes the version consumed by future strategy research. | Show current and proposed version and immutable decision history. Confirm persisted selection and review status separately. |
| Strategy settings · Version | Chooses a version for a range evaluation. | Make pinned immutable version, coverage and required history visible on selection. |
| Strategy settings · Start block | Enters beginning of evaluation range. | Confirm integer range and warm-up availability at the start. |
| Strategy settings · End block | Enters final evaluation height. | Confirm published coverage and `end >= start`, with the first missing block or candle. |
| Strategy settings · Run research | Starts an evaluation via the existing research POST when permitted. | Move expensive requests behind a durable job boundary if workload demands it. Return job identity, queued/running/result states, and deduplication evidence. |
| Learning · Strategy | Chooses the optimization family. | Use the supported registry and label eligibility. |
| Learning · Parent version ID | Pins a parent for a proposed search. | Use a filtered version picker and verify strategy ownership. |
| Learning · Method | Selects grid or random. | Display search size and deterministic seed policy per method. |
| Learning · Seed | Seeds the proposal order. | Refuse invalid seeds and test repeatability. |
| Learning · Budget | Caps the planned combinations. | Set an approved cap and show how many combinations are admissible. |
| Learning · Field / axis | Identifies the parameter to tune. | Bind to a valid schema field with its bounds. |
| Learning · Low | Provides lower endpoint of a search axis. | Verify schema floor and inclusive semantics. |
| Learning · High | Provides upper endpoint. | Verify schema ceiling and monotonic order. |
| Learning · Step | Sets grid increment. | Require positive step and prove bounded combination enumeration. |
| Learning · Locked field | Declares a field to keep fixed. | Prevent a field from being both tuned and locked. Show fixed value and source. |
| Learning · Objective | Records the unresolved objective input under current governance. | Require a versioned, reviewed objective and a holdout protocol before optimization. |
| Learning · Record blocked search | Stores evidence for a blocked request. | A clear label and a confirmation state must say it recorded a plan with no optimized result. |
| Learning · Cancel | Cancels eligible stored experiments. | Show current state and actor, test replayed requests, and prevent mutation of terminal outcomes. |
| Comparison page · Evidence rows | Read-only research candidate comparisons with stored controls and limitations. | Provide paired outcomes, uncertainty and refusal counts once matched records exist. |
| Simulations · Strategy | Narrows stored runs. | Add version and immutable manifest hash context. |
| Simulations · Netuid | Narrows by subnet. | Resolve an explicit lifecycle for historical windows and display ID to the user. |
| Simulations · Status | Filters planned, running, completed, failed or cancelled. | Keep failure reason next to status and link corresponding evidence. |
| Simulations · From | Bounds stored run time. | Enforce UTC and validate before submit. |
| Simulations · To | Applies upper run time. | Detect inverted ranges and keep form values. |
| Simulations · Filter | Submits run filters. | Keep prior selection when valid and update current count. |
| Simulations · Run ID link | Opens one run with equity, drawdown, trades, warnings, folds, trials and evidence. | Display opening/ending coverage, fees and orders. Use drilldowns for secondary assurance panels. |
| Simulations · Compare selection checkbox | Marks runs for comparison. | Explain minimum two and compatible policy requirements before submit. |
| Simulations · Compare selected | Compares named stored runs and their controls. | Explain incompatible lineages and avoid leader labels when controls differ. Test preserve selection and order. |
| Simulations · Compare result run link | Opens the stored run from a paired result. | Carry return-to-comparison state and manifest identity. |
| Simulations · Evidence panels | Displays stored metrics, P&L, trades, replay, manifest, portfolio and many mission evidence sections. | Prioritize metrics with units and sample sizes. Collapse supporting records into named evidence groups and retain access to originals. |

### Risk, paper, dry run, and accounts

| Route and element | Current behavior and finding | Improvement and acceptance |
| --- | --- | --- |
| Risk · All filter | Clears the active verdict. | Use an accessible active state and clear cursor. |
| Risk · Approve verdict filter | Shows stored APPROVE verdicts. | Show policy version and observed inputs next to each verdict. |
| Risk · Reduce verdict filter | Shows stored REDUCE verdicts. | Show original and permitted size in TAO. |
| Risk · Reject verdict filter | Shows stored REJECT verdicts. | Show the primary refusal reason and missing evidence. |
| Risk · Decision ID | Opens a single decision. | Link actual signal, live/replay scope, policy and associated paper order. |
| Paper · Account link | Shows simulated account, ledger, position and order details. | Show account mode and replay identity in the selector. Keep the ledger and order watermarks. |
| Paper · Mode | Chooses the existing live-observed or historical replay paper path. | State which controls apply and reject malformed combinations server-side. |
| Paper · Run ID | Identifies a simulated run. | Treat the identifier as idempotency context and require a distinct run for a distinct configuration. |
| Paper · Name | Labels the paper account. | Validate user input and bind a safe display label. |
| Paper · Opening TAO | Sets simulated starting capital. | Parse to integer rao and enforce the versioned policy. |
| Paper · Order size | Chooses a configured quote size. | Display exact-size availability for both directions and reason when it is missing. |
| Paper · Risk budget | Optional policy input. | Show explicit units and rejected/absent states. Require approved values when used by the policy. |
| Paper · Stop distance | Optional paper loss input. | Label the unit and verify range and decay semantics. |
| Paper · Max spot age | Configures max age in blocks for the risk gate. | Show the stored and requested cap and how many blocks old the observation actually is. |
| Paper · Max drawdown | Optional decline limit in TAO. | Label the version, numeric precision and source equity. |
| Paper · Replay start | Sets historical range start. | Show coverage and required history before submission. |
| Paper · Replay end | Sets the replay endpoint. | Refuse inverted or truncated ranges with precise blocker evidence. |
| Paper · Require pool reserve | Makes the existing reserve gate mandatory. | Describe what reserve observation is compared and persist the policy revision for the order. |
| Paper · Require signal expiry | Requires stored expiry. | Withhold operation for missing or expired required evidence and include the UTC timestamp in the verdict. |
| Paper · Require stored quote | Enables the exact-block, direction and size gate. | Report unavailable, mismatched and stale quotes with reason codes and no synthetic fill. |
| Paper · Require regime | Gates on stored regime evidence. | Show model version and eligibility semantics per regime. |
| Paper · Require correlation | Gates on a sufficiently observed coefficient. | Show sample count, correlation basis, window and withholding reason. |
| Paper · Require volatility | Gates on sufficient spot returns. | Show sample count, units and window when enabled. |
| Paper · Require drawdown inputs | Gates on valid current and peak equity. | Show both source values and the resulting drawdown. |
| Paper · Arm paper worker | Saves running or paused state as part of settings. | Make activation intentional with an authenticated role and verify readiness first. Test paused, stopped, already running and replay cases. |
| Paper · Save paper settings | Persists settings on the test-only path. | Show normalized changes and the resulting policy revision and worker state. Test repeated submission. |
| Paper · Version ID | Chooses the version being reviewed. | Resolve a stored version with hypothesis, data and manifest identity. |
| Paper · Reviewer | Takes a reviewer label. | Use the authenticated actor as the audit authority and preserve any display label as descriptive. |
| Paper · Evidence | Takes supporting review text. | Display stored review IDs and require sufficient cited evidence on action. |
| Paper · Approve version | Applies strategy-version approval. | Require the allowed prior state, permission, evidence, and explicit confirmation. |
| Paper · Revoke version | Revokes a strategy version. | Require reason, explain downstream blocked work, and keep the audit trail immutable. |
| Paper · Signal ID | Locates a signal review. | Show the signal's canonical lifecycle, version and decision block. |
| Paper · Expiry | Accepts a local date/time value. | Require explicit UTC or an offset and show active expiry and staleness. |
| Paper · Request review | Creates a review request. | Present pending status with duplicate-safe acknowledgement. |
| Paper · Validate | Validates the reviewed research signal under the test guard. | Protect by actor role and verify expiry and version evidence. Test invalid and previously reviewed states. |
| Paper · Reject | Reviews the signal as rejected. | Require a reason and show resulting paper refusal state. |
| Paper · Revoke signal | Revokes previously reviewed signal state. | Confirm exact signal and state change, then prove later processing refuses the revoked record. |
| Dry run · Order ID | Opens the disabled-order event and lifecycle view. | Show canonical identity, refusal, unsigned evidence, and state history. |
| Readiness · System evidence | Displays check results, worker samples, freshness and incidents. | Put earliest actionable cause, data age and exact watermark first. Preserve independent liveness. |
| Login · Username | Accepts credential identifier. | Preserve autocomplete and focus and use standard accessible inputs. |
| Login · Password | Accepts an obscured credential. | Allow password-manager entry. Keep failed responses generic and preserve input safety. |
| Login · Sign in | Posts same-origin form and applies account checking and lockout. | Verify session success, safe local redirect, failed limit behavior and visible server unavailability. |
| Login · Redirect target | Hidden local return location. | Enforce safe relative navigation and test refusal of external and invalid targets. |
| Admin · User | Selects token owner. | Verify role and display selected user before creation. |
| Admin · Name | Labels token. | Keep server length rule and allow distinguishable labels. |
| Admin · Days valid | Sets expiration. | Use explicit bounded policy and show the resulting expiry. |
| Admin · Create token | Creates the token and shows its value once. | Keep one-time reveal, use no-store, and verify logs and browser history omit the token value. |
| Admin · Revoke token | Revokes selected token. | Confirm exact identity, audit actor and expiry, and prove repeated requests yield one terminal state. |

## New Market Desk control specification

| Element | Behavior and verifiable state |
| --- | --- |
| Skip link | First keyboard stop. Focus moves to the main heading region. |
| Brand | Returns to the research home in integrated mode. Moves to the top in the offline preview. |
| Market desk | Anchors to main content. Carries the current-page attribute. |
| Signals | Opens legacy signal history from the authenticated integrated desk. |
| Backtests | Opens stored simulations. |
| Paper log | Opens the paper accounts and review surface. |
| Data health | Opens research readiness and warehouse evidence. |
| Preview nav · Subnet screen | Jumps to the candidate table. |
| Preview nav · Research evidence | Jumps to the candidate evidence panel. |
| Mode indicator and demo banner | Text identifies paper research or fictional demo data. The demo has no warehouse request. |
| Auto-refresh | Integrated button toggles a 60-second check while the tab is visible. Aria-pressed exposes the selected state. |
| Refresh data | Re-reads snapshot and selected evidence. Disabled while the snapshot request is in flight. On an error the last retrieved snapshot remains visible with an error message. |
| Sign in link | Appears on 401 and returns via the existing safe route. |
| Stored-chain card | Uses the stored live checkpoint and its UTC block time, independent of chain-head claims. |
| Decision/discovery card | Shows the actual decision block or discovery height and the known lag from stored head. |
| Ranked / observed card | Shows discovered count and split between ranked, excluded and unscored. |
| Screening status | Text plus status color distinguishes waiting, incomplete, delayed and published. |
| Find a subnet | Searches names and exact netuids across the snapshot. Entering `SN17` resolves netuid 17. |
| Status | All, Ranked, Excluded or Unscored. Clears pagination when changed. |
| Minimum reserve | Parses up to nine decimal places into BigInt rao. Invalid input displays an error and withholds filtered matches. Unknown reserves fail a nonempty filter. |
| Order by | Rank, descending exact reserve or netuid. Keeps stable ordering and updates the relevant column's sort state. |
| Clear | Resets all screen filters and selection order, returns to page one and focuses search. Disabled in the default filter state. |
| Table scroll region | Keeps the outer mobile width stable. Keyboard users can focus and scroll the table region. |
| Subnet button | Uses the lifecycle key, sets the detail panel and exposes the selected state. Mobile selection moves focus to the evidence section and scrolls it into view. |
| Rank, spot, reserve and score cells | Present observed values, TAO units, score or status, exact reserve on inspection, and explicit blanks for withheld data. |
| Previous | Moves up one page and disables on the first page. |
| Next | Advances one page and disables on the last page. |
| Result count | Announces visible range and filtered cohort size. Counts are independent of any shortlist or logical network cap. |
| Evidence identity | Shows current name, netuid, lifecycle ID, rank state and source spot. Excluded or unscored selections show the cause. |
| 1h | Requests twelve 5-minute buckets in the selected decision range. |
| 4h | Requests forty-eight buckets. Default range. |
| 24h | Requests up to 288 buckets. |
| Candles | Draws OHLC from observed spot-state bars. |
| Line | Draws closes with explicit breaks at gaps. |
| Canvas cursor | The pointer readout displays OHLC or the missing state at the selected time. |
| Chart slider | Native range input supports arrow keys. It announces timestamp and exact observed close. |
| Evidence recovery · Reload snapshot | Appears on 409 and fetches the newer decision cut before retrying. |
| Evidence recovery · Retry evidence | Refetches the current evidence after a non-409 failure. |
| Score factors | Shows factor weights and weighted contributions. Missing contribution renders unavailable. |
| Research signals | Shows stored action, review state, source block and expiry. A blank expiry is explicitly unavailable. |
| Open signal history | Opens the existing lifecycle-filtered signal page in the authenticated app. |
| Footer | Identifies stored Bittensor observations and the disabled live execution boundary. |

## Frontend performance and verification

Svelte compiles the UI into browser code. Vite builds the static assets, and Canvas renders up to 288 five-minute buckets with one chart surface. The API serves snapshot and selected evidence separately. Filtering 128 rows locally is small enough for an inexpensive comparison, while only ten rows at a time become table DOM. [Svelte documentation](https://svelte.dev/docs/svelte/overview) · [Vite production build](https://vite.dev/guide/build)

| Item | Observed or proposed evidence |
| --- | --- |
| Static assets | See the verification record below. Bytes are gzip-compressed source estimates, independent of server transfer encoding. |
| Interactions | Measure search to paint, selection to evidence, and refresh to updated state at 128+ lifecycles. Verify mobile, keyboard, missing candles, errors, expiry labels and the ability to recover. |
| Release targets | Use a defined mid-tier device and 4× CPU profile at 128+ lifecycles. Target initial JS ≤35 KiB gzip, LCP ≤2.5 s, CLS ≤0.1, and p95 local filter-to-paint ≤100 ms. Target p95 warehouse-backed snapshot ≤500 ms after representative PostgreSQL query planning. These are acceptance targets. |
| Latency source | Distinguish browser paint, authentication, database queries and all worker watermarks. Trace a slow chart to the stage responsible before changing polling or adding cache. |
| Queue adoption | A durable queue is appropriate for user-requested asynchronous jobs once a job is needed. Design idempotency with retries, consistent message publication and observable completion. [Azure Queue-Based Load Leveling](https://learn.microsoft.com/en-us/azure/architecture/patterns/queue-based-load-leveling) |

### Verification record

| Check | Result |
| --- | --- |
| Svelte and TypeScript | `npm run check` returned **0 errors and 0 warnings**. `npm run build` produced local JS and CSS. |
| Production asset sizes | **29,562 bytes (28.9 KiB) JS** and **3,741 bytes (3.7 KiB) CSS**, gzip-compressed locally. |
| Chromium desktop and 390px mobile | Standalone demo loaded 128 fictional lifecycles. Tested exact search, filters, sort, pagination, selection, chart ranges, line/candle switch, keyboard cursor, factor and signal views, mobile focus and manual refresh. |
| Integrated browser fixture | The built assets loaded through the actual FastAPI research routes and a seeded SQLite adapter fixture. Tested chart and signal data, auto-refresh toggle, snapshot advancement recovery (409), last good snapshot on 503, and the sign-in prompt on 401. |
| Local browser timings | Chromium 158 headless on the local 128-row demo at 1440px with 4× CPU throttling. One measured load had LCP **432 ms** and initial layout shift **0**. Across 24 scripted search transitions the p95 duration to the second animation frame was **49 ms** and the total observed layout-shift value was **0.036**. These are local fixture measurements. |
| Backend regression tests | All **3** new tests passed. Covered as-of reserve and identity, repeated netuid, exclusion vs. unscored, unpublished scores, mixed score versions, candle/signal boundaries, 409/404/422 responses, GET only, and auth rejection. |
| Full Python suite | Uploaded source **346 passed / 7 failed / 474 skipped**. Refactored source **350 passed / 6 failed / 474 skipped**. The managed research startup check now passes. The remaining failing test names were present in the baseline. Four inspect source tokens and flag existing SQL calls, read-only quote terminology, or imports. Two require the target systemd paths/dependencies or a PostgreSQL test URL. The legacy broad scan also flags the new adapter's SQLAlchemy SELECT calls. The safety suite remains a release gate. |
| Deployment and data | PostgreSQL execution plans, transaction isolation with concurrent writers, service deployment, warehouse coverage, and economic strategy results require separately verified environments and observations. The uploaded database credentials and chain state were outside this review. |

The browser and backend fixtures validate the software path. Real candidate quality requires a complete on-chain data window, a verified runtime reader, and the out-of-sample work in the prompts.

## Reproduction

The ZIP contains the full source snapshot with the new components and the built desk. Extract it into a working directory and open it in Cursor. Run the existing authenticated research app with its test warehouse configuration and open `/market-desk`. See the new top section of `README.md` to rebuild. The standalone HTML opens with a fictional 128-subnet dataset and can be used without a database. The smoke-test fixture and the preview use only simulated data.

The source package excludes the uploaded private environment configuration, repository internals, runtime logs, and generated caches. It retains the intentional redaction fixture and source tests. Existing local service configuration is provisioned separately on the user's machine. The project ZIP contains the audit and Cursor prompts in its `docs` and `prompts` folders.

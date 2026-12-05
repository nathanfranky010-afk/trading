# BTIS trading project audit

**Objective.** Use historical and newly finalized Bittensor data to screen the Alpha subnet universe, then make and evaluate short-term paper entries and exits. The completed refactor covers the research HTTP structure and a working market-to-subnet drill-down. The Cursor prompt pack covers the remaining data, strategy, simulation, paper and interface work in dependency order.

## 1. Analytical framework

| Question | Method | Evidence that passes |
|---|---|---|
| Can I trust the market data? | Trace chain ingestion, discovery, storage, backfill, partitioning and derived checkpoints. Compare finalized, stored and evaluated heights. Check intervals and parent hashes across runtime transitions. | Named block range, genesis, coverage by dataset and lifecycle, explicit gaps, spec capability and measured freshness. |
| Do the right subnets rise to the top? | Reconstruct eligibility and ranking at one point in time. Test missing inputs, ties, root, reused netuids, late observations and quote availability. Read every component of the score and compare simple baselines at the same size. | The active universe reconciles. A ranked row has evidence, and each omitted or excluded row has a reason. |
| Does a signal lead to an interpretable outcome? | Trace one signal version through review, sizing, order eligibility, buy/exit quote, fill and ledger. Replay the same decision inputs. Compare after costs and with controlled data vintage. | Timestamped entry and exit, both sides of the quote, exact net TAO, reconciled cash and Alpha, reproducible refusals, comparison on a sealed holdout. |
| Does the UI help me do that work? | Inventory all registered pages and inspect the control markup and handlers. Inspect populated and empty branches. Run representative interactions in a real browser and observe validation, role, keyboard and mobile behavior. | Every navigation link, filter, action, dropdown and disclosure has a job, a handler or URL, an observable result and a recovery state. |
| Can the implementation evolve safely? | Follow imports and transaction ownership from API and CLI to domain, stores and adapters. Compare Microsoft’s Clean Architecture guidance, then check latency and UI payloads on a reproducible fixture. | Existing entry points and contracts survive. Application rules can be tested independently of HTTP, PostgreSQL and the chain SDK. |

## 2. Scope and evidence

- **Archive.** Reviewed `Trading(1).zip`, main reference `12571ef6b60ead2d319aa6748ef881782a97dfc6`. The archive has 253 Python application files, 473 Python test files and 343 Alembic revision modules. No database dump or winning interface reference was supplied. The review traces all research page families and control definitions, including conditional actions. Findings beyond the tested paths are identified as source findings.
- **Historical records.** The latest archived progress entry is November 26, 2026. It describes a test-mode collector startup from block 9,587,022 and a stored compatible decoder for 497 following the prior failure. The November 25 notes describe Job 1 at cursor 9,521,466, with the previously observed backfill ending at 9,521,465 and the first live block at 9,584,699. Those two historical observations leave 63,233 intervening heights. These are archived readings at different times. The report cannot establish whether that interval or the later head is currently covered. See the newest Goal A entries in `docs/PROGRESS.md`.
- **Trading evidence.** Run 80 completed with seven `no_quote` refusals and zero fills. Run 82 recorded one quoted buy/sell round trip and −0.019248739 TAO net on 100 TAO, approximately −1.925 bps. The two records use different quote policies and have too few fills for a strategy ranking. There is no verified “best-performing project” in the archive. See `docs/btbs/PERFORMANCE_AUDIT.md`, `SIMULATIONS.md` and `METRICS.md`.
- **Verified in isolation.** Applied revisions through `0343_btss_lineage` to a fresh UTF-8 PostgreSQL 16 database. The initial 25-test run had 24 passes and one fixture-dependent failure. The delivered focused suite passed 29 tests, including candidate regressions and the auth fixture repair. An offline broad comparison showed the same seven failures on both snapshots, with 346 passes/474 skips initially and 347 passes/475 skips after the change. The failures covered existing static scans, machine-specific service assumptions and an unset test database. The runs describe the isolated review environment.
- **Browser.** Chromium exercised the 128-subnet candidate board, both data views, TAO/USD, URL filters and reset, pinned drill-down, chart range/disclosure, manual and timed refresh requests, keyboard skip link, 375px layout, no-JavaScript filtering, sign-in/out, and selected legacy controls including settings Check, paper form refusal, and token creation/revocation against local fixture users. It inspected 16 legacy page or view variants. Controls conditional on absent historical or review rows were traced in source. The audit used fixture data for all application results.
- **Local performance.** Seven navigations to the production-build board with 128 synthetic rows measured median TTFB 43 ms and median first contentful paint 180 ms. The maximums were 68 ms and 232 ms. The 11 initial JavaScript resources totaled 44,028 gzip bytes (43.0 KiB). uPlot loads on the detail route. Local repeat navigations on a desktop fixture establish a baseline. Field LCP, INP, CLS, and production-size warehouse/API latency remain unmeasured.

## 3. What matters first

| Priority | Evidence and root cause | Trader impact | Fix and acceptance |
|---|---|---|---|
| P0 | `app/blockchain/runtimes.py` and `adaptation.py` separate builtin decoder profiles and persisted compatible decoders. `app/api/{dashboard,readiness,btes_page}.py` and monitoring paths still use the static spec set in places. Quote settlement and unsigned call support are explicitly 491–493. | A collector can recognize a runtime while pages or fill simulation still block. A green ingest result only describes collection. | Publish one capability report for decoder, analytics, historical quotes and dry run. Give spec, last known valid block, evidence and fallback status. Add test cases for a compatible persisted spec and an unsupported one. |
| P0 | Backfill and live have separate anchors. `collectors/historical/blocks.py:73` batches archive reads and commits returned heights one by one. `blockchain/retrieval.py` requires runtime pool state, spot and fee reads. Current archive throughput and continuous coverage are unverified. | Partial history and warm-up undermine comparison of subnets. Wide bursts can spend provider capacity without committing a complete batch. | Manifests with explicit gaps, sources, per-side quote coverage, and block/hash validation. Benchmark provider latency and retry budgets. Test progress preservation after an interrupted batch and measure current live vs archive net drain separately. |
| P0 | Analytics uses a pipeline-level outer commit, `pipeline.py:_run` bounds on present unsupported rows and buckets skip unusable spans. Verify continuity across all earlier windows independently of the highest block. Several helper and readiness paths use different clocks. The configured scoring lookback is 24h and score cadence is 12 × 5m. `paper/readiness.py` currently estimates 2,305 valid 5m closes for full regime/scoring warm-up under the default seven baseline windows. | A frequent page refresh can still show an hourly screen of an older dataset. A score can be missing even after prices collect. | Measure contiguous per-rule readiness and age. Publish live head, completed closed feature bucket and scored block separately. Commit bounded batches atomically, preserve nulls and invalidate only the dependent windows after corrected data arrives. |
| P0 | The original `dashboard.py:_View.rankings` capped 100 before reserve filtering and used an unbounded latest reserve per lifecycle. `app/api/app.py` originally selected max score height across versions. | A lower-ranked but liquid candidate can disappear, and a future reserve can change the interpretation of an older rank. | The delivered board resolves one score version/height, joins point-in-time data, and filters all observed rows. Verify 128 observed, valid candidate outside top 100, same-height multi-version determinism, and stale/missing/future reserve behavior. Add historical hash identity, coverage manifest and quote-adjusted shortlist next. |
| P0 | `strategy/coverage.py:18` ignores missing upstream marks. `strategy/publish.py` enumerates current open subnets before walking decision heights and its context leaves trade/whale/rotation inputs incomplete. `backtesting/runner.py` re-evaluates the strategy at its replay clock using warehouse context. | A later-closed subnet can vanish from historical evaluations, and equivalent research/live inputs can generate different actions. | Use one input builder and lifecycle snapshot per decision. Verify replay/forward parity and no future-dependent input. Tests distinguish data-blocked from evaluated no-op. |
| P0 | `backtesting/execution/runtime_quote.py` has a runtime list narrower than the collector. Backtest preflight and model constraints also have runtime assumptions. `paper/signal.py` and `risk/paper.py` read quotes via separate paths. Docs record limited quote coverage. | A BUY result without an executable-sized EXIT is weak evidence. Foreshortened cost models can hide fees or liquidity loss. | Validate both quote directions per runtime and share settlement evidence between replay and paper. Assert integer reconciliation, no speculative fills, immutable lineage and a clean round trip with latency sensitivity. |
| P0 | `paper/account.py:35` can open a virtual account without `ResearchApproval`. The arming checkbox changes a worker's stored state. `paper/worker.py:100` supplies the stored signal time to proposals in its real-time pass. `workers/paper.py` exposes a one-pass CLI and pause/resume/stop. | A configured or armed account can be mistaken for an approved or running simulation. The forward clock can understate signal age. | Separate funding, activation, worker heartbeat and fill authorization. Use a real evaluation clock for forward paper. Recheck expiry, review, cash, quote and ledger state transactionally. Test pause/retry/concurrency and revocation. |
| P0 | In `auth_web.py`, admin route guards cover the admin/docs prefixes. The legacy strategy/paper command handlers rely on the sign-in gate, same-origin checking and the test-database name. `_apply_review` takes the reviewer from the form. | Users and operator evidence can be confused in a shared environment. | Put each conceptual command behind an explicit role/capability and derive actor from the session. Verify the viewer/admin/reviewer matrix with no side effects for refused commands. Persist audit intent and result. |
| P1 | `btbs_page.py` builds all 29 report sections up front with direct read helpers. Signal history runs per displayed signal and chip counts are separate queries. Home calls large readiness and chart reads, then refreshes the document every 12s. | A busy read surface can increase query and rendering load and displace focus during review. | Benchmark query count and request percentiles under fixture load, batch child reads, fetch report sections on demand and preserve focus/scroll during updates. No-script filters and links still work. |
| P1 | `README.md` still describes Phase 02 and empty schema. Service files use owner-specific paths. The Python dependency ranges have no lockfile in the archive. `docs/mission40/READINESS_AUDIT.md` records missing operational and closure evidence. | A developer may run the wrong database, service, command or test and misread prototype evidence. | Portable runbook, pinned dependencies, reproducible setup, capability health endpoints, restart/rollback fixtures, and a verified data/strategy/paper readiness report. |
| P2 | `strategy/ml.py:56` always refuses the fit. `btss/learning` stores blocked searches and `btss/compare` lists chosen configurations. | Optimization UI exists before a measured training or outcome dataset exists. | Establish labels, loss, sample bounds, feature clock, and holdout design first. Preserve the blocked state until the data contract passes. |

## 4. Screens and individual controls

In the tables, current behavior refers to the original archive unless the row explicitly says **delivered**. GET filters and read links use query parameters. POST actions are identified individually. An empty table, chart or metric is covered below as a display element even when it has no control.

### Shared shell, Home and Readiness

| Element | Operation or source | Finding and expected improvement |
|---|---|---|
| Skip to content | `layout.py:page`, `#content` | Keep the first keyboard stop and focus the main region. The delivered Svelte shell passed the Tab → Enter test. |
| Wordmark and Home | Links to `/` in the research host | Both return to the overview. Keep deliberate back/refresh semantics and mark the active route for assistive technology. |
| Readiness link and card | `GET /readiness` | Retain a direct path to freshness and blockers from any context. No repair operation is implied. |
| Analytics link and card | `GET /dashboard` | Reads market aggregation and coverage. The new board provides a separate Subnet markets entry. |
| Signals link and card | `GET /btss` | Card can say only whether a strategy marker exists. Show available-through height and newest usable signal time independently. |
| Settings | `GET /btss/settings` | Opens all strategy definitions. Distinguish config permission, selected version and review state. |
| Simulations link and card | `GET /btbs` | “Runs available” is weaker than “has quoted fills.” Show the exact run status and recent evidence. |
| Learning | `GET /btss/learning` | Keep link and blocked reason together. |
| Compare | `GET /btss/compare` | This is a configuration view. Give it that label until comparisons are wired to matched results. |
| Risk link and card | `GET /btrs` | Route reads sorted decisions. Card presence can refer to old rows. Surface as-of and status. |
| Paper link and card | `GET /btps` | Account existence, worker state, open position and eligibility are separate. |
| Dry run link and card | `GET /btes` | Use the label for unsigned preparation and show the stored result, upstream dependencies and expiry. |
| Admin | `GET /admin`, only visible to signed-in admins | Keep permission in the backend, show where user lifecycle is administered, and retain navigation back. |
| Sign out | `GET /logout` currently deletes cookie and redirects | Move to an explicit same-origin POST when compatibility has been mapped. Do not place auth commands on focus or prefetch. |
| Account/role and page status | `layout.py` context and labels | Keep visible current user and role, point-in-time state, document titles and semantic region labels. |
| Latest block/spec/count/time | `live_view.py:_status` | Text says collector is writing when a checkpoint exists. Use sampled heartbeat, committed height, finalized lag and exact observed gaps. |
| 8 spot cards | Largest absolute rao price change between first/last observed samples in a rolling stored window | Preserve gaps and show starts/ends and percent change separately. Root can appear here as reference. Large absolute change across unequal prices is a display sort. |
| Classified buys/sells and collector counts | `live_view.py:_classified,_collector,_stake_charts` | Show denominator, separate trades from events and extrinsics, show unavailable periods. Distinguish real zero from incomplete classification. |
| Latest stored blocks table and auto reload | `live_view.py:_recent`, `layout.py:page` | Show source and canonical hash with time, remove repeated whole-page reload on the high-traffic path. |
| Systems/checks/Operations/Freshness/Incidents/Workers | `readiness.py`, `monitoring/{freshness,status,incidents}.py` | Show status, timestamp, evidence, affected span and next diagnostic side by side. Integration tests currently render a hardcoded no-stored-result check. Verify main system and worker cadence thresholds separately. |

### Analytics and the delivered market workspace

| Element | Operation or source | Finding and expected improvement |
|---|---|---|
| Subnet selector | `lifecycle_id` in `GET /dashboard` | Uses open lifecycles. Preserve lifecycle-aware labels and provide an explicit historical selector when needed. |
| Window | `window` 5m/15m/1h/4h/24h/7d/30d | Some panels use the chosen window while rankings use their configured lookback and whales/anomalies use latest events. Label each scope on screen and grant only applicable options. |
| Minimum reserve (TAO) | `min_tao_reserve` | Delivered fix validates finite values exactly and applies the filter before capping. Keep reserve age and observed source visible. |
| Rank by | `rank` or `score` | These largely agree by design. Show model, tie rule, available liquidity/price sorts and missing-last behavior. |
| Refresh | Off, 30s, 60s or 5m as meta reload | Replace document reload with refresh of the visible data. Keep freshness separate from each refresh request. |
| Apply | GET `/dashboard` | Keep URL-backed state, field errors and a reset. In the original, reserve/score sort affect global rankings even when an individual subnet view is selected. Make scope clear. |
| Pass status disclosure | `dashboard.py:_passes`, admin-only | Show safe summaries to readers and details to admins. Track freshness by upstream and distinguish a completed pass from a current one. |
| Market overview table | Liquidity by selected closed bucket | Label it as observed TAO reserve and show lifecycle coverage/denominator. |
| Global capital flow table | 15 largest absolute net rows and covered zero/withheld counts | Add both flow directions and quote-relative interpretation. A transfer or emission may move reserves without a user market buy. |
| Whale table | Latest 50, with threshold and wallet label | Scope by block/time, show computed benchmark and source. Add lifecycle and event drill-down. |
| Anomaly table | Stored event and methodological evidence | Show baseline size, reference period, affected lifecycle and source. Cap false-positive impact by distinguishing rare movement from poor coverage. |
| Rankings and subnet detail link | Score, rank, lifecycle, reserve | The delivered change adds all covered ranked rows and links in the legacy page and a full board with excluded and unscored rows. Keep candidate-to-signal deep links in the next phase. |
| Correlations and regimes | Configured windows, regime labels, evidence | Show synchronized sample overlap, label age, volatility baseline and missing inputs. Use server-derived status for waiting modules. |
| Spot chart and OHLC table | Stored pool prices | Original SVG compresses missing candles by dropping them. Use the original time/block grid and exact table. The delivered spot drill-down breaks gaps. |
| Executed-trades chart and table | Trade candles, buy/sell TAO, counts | “No trades” is insufficient when classification failed. Carry coverage/quarantine flags into each bucket. Keep market spot and executions separately labeled. |
| Subnet flows/reserves/whales/anomalies | Lifecycle-scoped sections | Add shared pinned context. The original reserve chart uses recent stored blocks, while candle/flow displays use configured time buckets. |
| Liquidity and score history | Quotes, factor values and rank history | Tie quotes to direction, size, block and runtime. Batch impact observations. Bound and index score history, and show the exact model identity. |
| **Delivered** Subnet name/ID | `q` on the Svelte board | Native search and GET shareable state. Support exact-netuid and case-insensitive name matching in long-term search if user workflow calls for it. |
| **Delivered** Minimum reserve | `min_tao_reserve` in v2 | TAO input, integer threshold at the same snapshot. Test blank, zero, minimum rao and invalid value. |
| **Delivered** Sort by | `sort` rank/score/reserve/price/netuid | Stable missing-last order with lifecycle tie-break. Distinguish rank from display order. |
| **Delivered** Show | `include_unranked` | Default all, with a ranked-only option. On the collected view, ranked-only intentionally has no matching rows because that dataset has no score. |
| **Delivered** TAO and USD | Display currency links preserve filters | USD values use one TAO/USD observation available by the snapshot and no more than one hour old. If no qualifying observation exists, the board explains why USD values are withheld. Price changes remain in TAO. |
| **Delivered** Data view | `view=scored` or `view=collected` | Two evidence clocks. Use labels and separate stored/score watermark. |
| **Delivered** Apply filters and Reset | GET / with fields and link to / | URLs preserve selected state. Read/filter remains usable without JavaScript. |
| **Delivered** Auto refresh and Refresh snapshot | Checkbox schedules visible-tab fetches every 15s, button issues one fetch | In-flight guard and timeout. Session expiry clears the displayed board. On transient errors, show the last loaded snapshot with a status message. |
| **Delivered** Subnet row link and Back | `/subnets/<lifecycle>?at=…&version=…`, filter-aware board URL | Keeps lifecycle and evaluated version. Closed or unavailable snapshot returns a named state. |
| **Delivered** 60/120/300 blocks | Three detail links bound to the same snapshot | Selected range is marked, graph loads on demand, exact observations disclosure works without JS. Drag-to-zoom is chart-local. |
| **Delivered** Rankings and evidence panes | Counts, point-in-time score, table, chart, raw factors | 1h/24h return uses closed 5m buckets with complete 13/289 close counts. 24h volume displays covered user flow turnover for 288 closed buckets. The chart visually interpolates only between adjacent observed blocks. Several legacy pages remain linked from the new workspace. |

### Signals, Settings, Learning and Comparison

| Element | Operation or source | Finding and expected improvement |
|---|---|---|
| Subnet, Action, Strategy, Validation | Four `GET /btss` selectors | Preserve the full state taxonomy. The legacy filter accepts only UNVALIDATED and VALIDATED although review supports pending/rejected/revoked/expired. Add a lifecycle-aware full list and searchable strategy/version selectors. |
| From and To (UTC) | `from`, `to`, inclusive requested time range | Document offset and cutoffs, preserve values on error, separate unknown, reversed and open-ended ranges. |
| Apply | GET `/btss` | Check old and empty filters, page reset and repeated behavior. Keep controls visible for recoverable filter errors. |
| All and action chips | All, BUY, HOLD, REDUCE, SELL, NO_SIGNAL, BLOCKED. Counts drive whether displayed | Keep filters and date context. Distinguish “no opportunity” vs “no input” in count breakdown. Group the query instead of counting each action individually. |
| Strategies disclosure | Stored registry summary | Empty registry renders its message. Show active version, model, evidence and config entry. |
| Next page | Cursor link in `btss_page.py` | Sort by analyzed decision time with stable tie-break. The current sort uses signal ID. Add Previous or cursor history, preserve filters and prevent skipped/duplicated rows across data refresh. |
| Signal rows | Times, lifecycle, config fingerprint, action, score, validation, data quality, history, reference price, expiry, factors, reason and short ID | Add a detail link with full ID and accessible factor/history/outcome data. Distinguish a signal's candidate score from rule score. Batch histories and expose the risk/paper links. |
| Settings strategy links and Learning/Comparison links | `/btss/settings/<name>`, `/btss/learning`, `/btss/compare` | Existing library hides several subtleties behind a common UNVALIDATED label. Display saved, selected and approved counts independently. |
| Hypothesis, Origin and Reviewed | Form fields in `btss_settings_page.py:_form` | Hypothesis and origin are provenance. A local reviewed checkbox acknowledges intent. Keep the user’s input after field errors and have review identify the actual actor. |
| Check | POST `action=check` | Current preview requires Reviewed and the browser requires Hypothesis. Make pure validation independently available and show canonical JSON/diff with no write. |
| Save | POST `action=save` | Current version 0 can be updated until a stored signal pins it. Show exact saved ID and draft/lineage state. Avoid “selected means validated” implications. |
| Select | POST `action=select` with version ID | Only visible on eligible history rows. Show what the selection changes, confirm scope and recheck permission/optimistic concurrency. |
| Version, Start block, End block | Research range form | Bound ranges, check ownership and coverage before dispatch, show estimated work and watermark limits. |
| Run research | POST `action=range` | Present unique job/state and reason. Existing precheck counts stored heights and needs analytics marks. Parent hashes and watermark alignment need explicit evidence. Keep manual range separate from the automatic checkpoint. |
| Fixed rules, Evaluation inputs, History and Review | Display sections on strategy detail | Keep version history immutable after use, report missing evaluation dependencies and make the units visible near fields. |
| Strategy, Parent version id | Learning form text inputs | Validate that the parent belongs to the selected strategy, and use bounded stored selections for existing candidates. |
| Method, Seed, Budget | Grid/random, deterministic seed, integer evaluations | Surface exact reproducibility and budget limits before using the control. |
| Field, Low, High, Step, Locked field | Optimization search axis and exclusions | Render typed options from the strategy schema. Validate overlap and explain the count of legal combinations. |
| Objective | Text input expecting blank | Confusing while objectives are unset. Show explicit blocked evidence and enable entry only when a defined versioned objective exists. |
| Record blocked search | POST `action=experiment` | Records a blocked experiment. Show ID, reason and that fit was refused. |
| Cancel | POST `action=cancel` on eligible experiment | Show what state can be cancelled and audit the transition. Preserve any completed evaluation rows. |
| Configurations comparison | `/btss/compare`, no local controls | It shows selected canonical JSON and mentions latest run. Add side-by-side selection/diff and validated simulation manifest links only after the comparisons agree. |

#### Per-strategy editable fields

All fields below flow through `strategy/schema.py`, `btss_settings_page.py:_parameters` and rule-level `validate_config`. Each field should have an accessible name, native unit, expected range, sample requirement, field-level result, and whether it is eligible for optimization.

| Strategy | Individual controls and check |
|---|---|
| Hold TAO and Buy and hold | Parameterless by design. Render fixed behavior and selection evidence. |
| Momentum | Fast EMA and Slow EMA require ordered lengths. Return lookback controls the closed-bar move. Minimum volume ratio compares against the prior mean. |
| Mean reversion | Lookback uses prior closes. Entry z, Exit z and Invalidation z need tests for ordered thresholds, zero variance and regime labels from the publisher. |
| Capital flow | Fifteen-minute and one-hour windows are separate checkbox choices. Minimum volume is integer rao. Verify that observed trade legs reconcile to the supplied flow window. |
| Whale | Reserve fraction is a ratio. Repeated trades requires a positive count. Show whether qualifying flow and spot context actually exist. |
| Breakout | Prior candles and Minimum volume ratio should explain the prior-high boundary, bar completeness and price basis. Test closed-bar behavior. |
| Rotation | Top names, Interval, Minimum score gap. Validate the selected cadence and show the actual eligibility universe. Keep ties deterministic. |
| Relative value | Entry z and Minimum correlation. Separate training and evaluation samples, preserve missing-leg and long-only constraints. |
| Regime | Confirmations and Allowed labels map. Use a typed label editor or validated JSON and explain precedence. |
| Fusion | Six optional-factor checkbox options. Expose each contribution and which factors are still required. Test the liquidity veto independently. |
| Liquidity | Quote sizes list and Minimum reserve are required and in rao. Keep quote size units and side visible. Show that max impact is evaluated from explicit policy input. |
| Machine learning | Enabled checkbox and Feature schema. The true path is refused in the archive. Show the data gate next to the field before allowing model workflows. |

### Simulations, Risk, Paper and Dry run

| Element | Operation or source | Finding and expected improvement |
|---|---|---|
| Strategy, Subnet, Status, From, To | `GET /btbs` filters | Use lifecycle-aware historical filter, UTC labels, chronological order, range tips and safe version labels. Preserve filters through detail and comparison. |
| Filter | `GET /btbs` | Distinguish empty warehouse, no matches and no eligible history. Add URL-backed reset and pagination. |
| Run link | `/btbs?run=ID` from history or comparison | Detail currently follows all assurance sections. Give the run top priority and keep direct URL, manifest and return flow. |
| Compare checkboxes | One per visible run, `compare` repeated in query | Keep selected order and IDs, require at least two distinct and compatible runs, and surface missing IDs explicitly. |
| Compare selected | GET multiple IDs | Current HTML compares range, subnet, capital and order size. Also enforce data vintage, strategy config, costs, quote and clock policy. Reports of unmatched runs can show differences while withholding conclusions. |
| Run summaries and charts | Status, equity, drawdown, metrics, timestamps and warnings | “Completed” and “quoted fills” are independent. Mark zero-fill runs, realized/unrealized accounting, timing, quotes and primary deviations. Include semantic chart data. |
| Detail tables | Controls, orders, actual fills, decisions, positions, folds/trials and manifests | Add lineage from order to decisions and costs, relevant sample thresholds, explicit unknown marks and exact reproducibility. |
| Research, Portfolio, Monitor, Certification, Operations, Portfolio intelligence, Stress, Regime, Research orchestration, Release, Learning, Agents, Quality assurance, Observability, Disaster recovery, Security assurance, Performance, Release engineering, Historical data, Execution simulation, Portfolio construction, Allocation monitoring, Research lifecycle, Integration, Operational reliability, Security acceptance, Release candidate, Project closure | Read sections in `btbs_page.py` and `btbs_read.py` | All 28 report categories are secondary to run history. Retain evidence and links under side navigation. Read panels on demand, and distinguish empty, rejected, withheld and independently accepted evidence. |
| All, APPROVE, REDUCE, REJECT | `GET /btrs?verdict=…` chips | Keep active filter styling on All too, add search and clear, address exact reason and position/quote state. |
| Risk decision ID link | `GET /btrs?decision=…` | Preserve verdict context and link signal/version and paper attempt. Show requested and permitted sizes, cash, violations, evidence time/expiry and policy identity. |
| Paper account link, Portfolio, Equity, Orders, Alerts, Replay | `GET /btps?account=…` | Add exact ledger entry connection, real/risk-based valuation timestamp, alpha units, unrealized P&L reason, fill/attempt link and pagination. A stored holding snapshot can differ from current ledger balance. |
| Simulation mode | `mode` HISTORICAL_REPLAY or REALTIME_PAPER | Provide mode-specific copy and hide irrelevant range fields. Show captured evaluation clock and data prerequisites. |
| Run identity and Account name | Text inputs | Keep immutable canonical identifiers separate from editable display labels. Validate input server-side and display errors next to fields. |
| Opening TAO | Virtual deposit, exact rao | Verify precision and idempotency. Show the exact amount already credited before saving an existing account. |
| Order size | Configured sizes TAO | Show exact quote availability for candidate, block and direction. Sells are sized in Alpha. Distinguish request, permitted size, and fill. |
| Risk budget and Stop distance | Optional fractions used jointly | Show example conversion, numeric bounds and when the missing configuration blocks an entry. |
| Require pool reserve | `enforce_reserve` | Identify which pool reading and age the rule uses. |
| Require signal expiry | `require_expiry` | Identify whether a live evaluation clock has passed the recorded expiry. |
| Require a stored quote | `require_quote` | Distinguish flag from the fill path that requires a trusted observation regardless of policy. |
| Require a regime | `require_regime` | Show runtime/model version and current label. |
| Require correlation | `require_correlation` | Show observation minimum and sample overlap. |
| Require volatility | `require_volatility` | Show sample size/window and estimator. |
| Require drawdown inputs | `require_drawdown` | Show current/peak equity and explain the halt. |
| Maximum spot age and Maximum drawdown | Whole blocks and decimal TAO | Label 0 and blank behavior, convert with exact integer precision and expose the guard in decision review. |
| Replay start and end | Explicit inclusive block range | Validate available range, hashes, quotes and supported runtime. Show which checks prevent activation. |
| Arm the paper worker | `arm` changes stored state during Save | Separate activation and save. Show requested status, heartbeat, paused/stopped and next action independently. |
| Save paper settings | POST `/paper/settings` | Map fields to stored account/policy and redirect. Preserve values on errors and guard against two state transitions on duplicate submit. |
| Version id, Reviewer, Evidence | Shared review fields | Use a stored entity picker, derive reviewer from principal, keep evidence required for version decisions. |
| Approve version | POST `action=approve` | Write scoped approval id and reason, enforce role and display the specific effect. |
| Revoke version | POST `action=revoke_strategy` | Explicit affected version, require evidence, demonstrate next simulation refuses an ineligible signal. |
| Signal id and Expiry | Shared review fields, datetime-local expiry | Link a real stored signal and display review status. Emit explicit UTC with consistent parsing. Current server treats naive times as UTC. |
| Request review | POST `action=request` | Show exact pending signal and preserve review lineage. |
| Validate | POST `action=validate` | Require current approved version and an unexpired review. Show next paper eligibility check. |
| Reject | POST `action=reject` | Record why a pending signal is refused and show current review state. |
| Revoke signal | POST `action=revoke_signal` | Confirm identity and show effect on unfilled requests, open positions remain visible. |
| Pause, Resume, Stop | Existing CLI, no equivalent controls on legacy page | Add role-checked idempotent paper commands after correct worker states and clocks are verified. |
| Dry-run order link | `GET /btes?order=…` only when a row exists | Keep unsigned request, validation decision, expiration, event queue and audit trace readable. No transaction action is present in the original. |
| Dry-run status, Upstream, Orders, Queue, Validation, Expiration, Audit | `btes_page.py` reads stored checkpoints, decisions and orders | Show distinct missing-data, incompatible-runtime and expired paths. Provide exact links to risk and run identity without exposing secret material. |

### Authentication, Admin and API explorer

| Element | Operation or source | Finding and expected improvement |
|---|---|---|
| Username and Password | Native fields with autocomplete | Preserve username on error. Never return password. Show sign-in errors in an accessible state. |
| Sign in | POST `/login`, safe local next, 303/401/429 | Verify redirect, authorized session and rate limit. In the delivered two-port development setup, the same host name shares the session. |
| User selector | Enabled identities for token issuance | Validate target state server-side as well as rendering it. |
| Name | Required token label | Trim, cap and show error inline. Use one display identity for token/audit rows. |
| Days valid | Blank maps to configured default | Apply a positive bounded lifetime and show effective expiry before create. |
| Create token | POST `/admin/tokens` | Single reveal. Avoid caching the token response. Provide a deliberate copy action and confirmation feedback. |
| Revoke | POST `/admin/tokens/<id>/revoke` | Confirm scope, show already revoked or expired states, and preserve idempotency. |
| User and token tables | `auth_web.py:_admin_document` | Status and expiry should reconcile with user disable and session lifecycle. CLI remains the identity administration entry point in this archive. |
| Swagger and ReDoc | `/docs`, `/redoc`, `/openapi.json` in each appropriate host | Generated discovery/try controls depend on OpenAPI. Inspect method and role boundaries on each mutating action. Keep docs distinct from runtime readiness. |

## 5. Backend and frontend decisions

**Backend.** Microsoft’s Clean Architecture sets the dependency direction from infrastructure and UI toward the application core. Its architecture guidance offers several deployment styles. For this repository, use the existing Python/FastAPI applications and PostgreSQL as a modular system, with explicit worker entry points. The SDK already implements the Bittensor adapter and the archive has hundreds of Python tests and migrations. A platform reimplementation would require a separate parity effort for those contracts.

- `app/api/app.py` is now a composition root. Market, strategy, simulation, paper/risk and operations handlers live in their own routers.
- `app/application/candidates.py` contains the candidate read port and filters. `app/infrastructure/candidates.py` implements the PostgreSQL read and builds one committed snapshot. The v2 market HTTP adapter uses the port. The legacy 503 dashboard also uses the 12-second refresh interval as intended.
- The legacy rankings API honors its score checkpoint and selects a single model at the selected height. The legacy dashboard uses the new full-universe filtering logic. Legacy SQL-heavy renderers, auth commands, workers and persistence still need the remaining boundary extraction in Cursor Prompt 02.
- Existing schema/migrations and worker CLI bindings are usable in the delivered project. Verification used a local test environment.

**Frontend.** Taostats informed the dense subnet list, price, change, volume and liquidity fields, and the market drill-down. The delivered BTIS workspace uses an original visual design with SvelteKit, TypeScript, a server-rendered native table, scoped refresh and lazy-loaded uPlot. This stack selection follows the current workload. The local measurements cover the deployed slice. Further controls, authenticated production hosting, full historical ranges, time-specific USD returns and cost-aware candidate evidence have acceptance criteria in Cursor Prompt 10.

| Taostats workflow idea | Delivered BTIS behavior | Remaining evidence needed |
|---|---|---|
| Active market list | Full observed Alpha lifecycle list, search, sort, reserve filter and unranked state | Canonical coverage reconciliation at block hash and explicit unknown membership. |
| Price/momentum/volume/liquidity metadata | TAO per Alpha, 1h and 24h return, covered 24h user turnover and TAO reserve. USD conversion requires a recent stored observation and shows its source. | Add time-specific FX for USD returns, circulating-supply market capitalization and executable-size quote impact. |
| Follow a subnet into a chart | Point-in-time detail, chart ranges, exact data, score evidence | Add executed candles, flows, quotes, volatility and data provenance links to the same detail key. |
| Browse a live view | Collected and scored views, both watermarks and refresh | Publish collector heartbeat age and separate real-time availability indicators and operator alarms. |

### Quantitative rules for the next phases

- **Coverage.** In a known inclusive unique-height interval, missing = last height − first height + 1 − count. Use maximal parent-linked segments for the actual continuity gate. Report per-hour or per-dataset coverage and missing bounds in addition to total count.
- **Comparable signals.** Use (100(r-1)/(N-1)) for existing mid-rank factor percentiles with tie-averaged (r) and (N) eligible observations. Apply the stored score as (sum w_i p_i/100). Existing weights are 25% flow, 20% momentum, 15% whale behavior, 15% volume, 10% reserve-based liquidity, 10% fundamentals and 5% regime. Freeze eligibility and weights per experiment. This heuristic ranks research inputs. Cost-adjusted return is a separate evaluated quantity.
- **Trading costs.** For an exact round trip, record gross TAO debit, net TAO credit, fees by asset, execution quote vs reference spot, actual fill delay and invalidation. Net TAO round-trip return = (net TAO received − gross TAO debited)/gross TAO debited. Do not deduct a fee twice if it is already in the observed quote. Bittensor distinguishes own-order price impact from intervening price movement. Pin implementation and fixtures to the relevant runtime.
- **Sizing and reporting.** Existing risk budget caps requested quote size at `floor(equity_rao × risk_budget / stop_distance)` alongside other applicable limits. Max drawdown is peak-to-trough loss on the chosen equity series. Unpriced assets leave marked equity incomplete. Track closed trades, fill/refusal shares, realized TAO and uncertainty with a predeclared out-of-sample protocol.
- **Latency.** Separate finalize→commit, commit→closed features and decision→eligible quote. Use p50/p95 with sample count and a declared measurement window. For catch-up to a moving head estimate backlog divided by processed minus incoming blocks per second when positive. Track fixed historical backfill separately.

### References

- [Microsoft Learn — Common web application architectures](https://learn.microsoft.com/en-us/dotnet/architecture/modern-web-apps-azure/common-web-application-architectures)
- [Microsoft Azure Architecture Center — Architecture styles](https://learn.microsoft.com/en-us/azure/architecture/guide/architecture-styles/)
- [Taostats — Subnets](https://taostats.io/subnets)
- [Taostats — Subnets page guide](https://taostats.io/de/docs/understanding-taostats/subnets/subnets)
- [SvelteKit — Page options](https://svelte.dev/docs/kit/page-options)
- [Bittensor Docs — Staking and pools](https://www.bittensor.com/docs/concepts/staking-pools)
- [Web Vitals](https://web.dev/articles/vitals)
- [W3C — Understanding WCAG 2.2](https://www.w3.org/WAI/WCAG22/Understanding/)

# Goal A — Functional Paper-Trading Enablement

## Cursor Agent master specification

**Priority:** P0 — functional recovery. **Scope:** historical replay and real-time paper trading only. **Initial authorization:** read-only Phase 01 audit; implementation requires explicit approval. This specification is based on reported findings, not an independent repository inspection. Proposed schemas, states and performance targets must be reconciled with existing conventions.

## 1. Objective and reported baseline

Modify the existing Python/PostgreSQL Bittensor research platform so that BTIS → BTAS → BTSS → BTBS → BTRS → BTPS produces legitimate simulated TAO/Alpha orders, fills and reconciled portfolios. Preserve BTES live-execution isolation. Deliver working software, not merely reports, tables or dashboards.

| Item | Reported state |
|---|---|
| Database | `btis_test` |
| Stored blocks | 505, inclusive range 9,520,961–9,521,465 |
| History | Approximately 1.7 hours, spec 491 only |
| Historical Job 1 | Running toward 9,573,396 |
| Current checkpoint | `live_blocks` absent |
| Signals/accounts/orders/fills/risk decisions | All zero |
| Signal gate | `app/paper/signal.py::propose` refuses non-VALIDATED signals |
| Publisher | Writes UNVALIDATED only; no promotion workflow reported |
| Risk policy | `btrs-policy-v2`, default deny; expiry, quote, regime, correlation, volatility, drawdown limit and risk budget required |
| Risk runtime allowlist | 491–493 |
| Live execution | `execution_enabled=false`; no signing or broadcasting |

More blocks alone cannot fix the missing lifecycle. Develop the paper engine using isolated fixtures while ingestion continues. Do not assume 505 blocks suffice for any strategy or risk lookback. Do not assume previously specified missions were implemented.

## 2. Non-negotiable constraints

- Keep `execution_enabled=false` everywhere it represents live execution. No keys, signing, broadcasting, live orders, real wallet mutations or real-money transactions.
- Preserve BTRS as the risk authority; no bypass, fabricated inputs, forced fills, manual SQL status promotion or automatic strategy approval.
- Preserve Job 1, existing records and checkpoints. No destructive tests, process interruption or unauthorized production changes.
- No future-data leakage, silent gap skipping, fake live checkpoints or unverified price formulas.
- Use deterministic integer units or explicitly rounded decimal arithmetic. Preserve provenance, immutable decision evidence and reproducibility.
- Phase 01 is read-only. Stop and obtain explicit approval before implementation, migrations, dependency changes or process changes. Obtain separate authorization for policy activation, strategy approval and account arming.

## 3. Target architecture and operating modes

```text
BTIS verified blocks/events/pool state
  -> BTAS committed features
  -> BTSS raw research signals
  -> BTBS approved strategy evidence + signal eligibility workflow
  -> BTRS risk authorization
  -> BTPS virtual order / swap / ledger / portfolio
  -> research API and dashboard
BTES live execution: disabled and unreachable from paper path
```

HISTORICAL_REPLAY uses an isolated virtual clock, verified historical ranges and replay-specific checkpoints. REALTIME_PAPER consumes fresh finalized data. Neither mode can access a live execution adapter. Reuse existing interfaces where possible; do not create duplicate systems unnecessarily.

## Phase 01 — Read-only repository audit

1. Inventory actual modules, migrations, configuration, workers, tests, routes and dependencies. Identify implemented, partial, placeholder and missing functions.
2. Trace blockchain → analytics → signal → validation → risk → order → fill → ledger → portfolio. For every transition document file/function/line, input/output schema, state, transaction boundary, authorization, failure reasons and tests.
3. Inspect `app/paper/signal.py`, `propose`, its callers, signal publisher, status constraints, strategy approvals and promotion mechanisms. Reproduce the unvalidated refusal using safe isolated evidence.
4. Inspect why analytics depends on `live_blocks`. Identify historical range readiness, gap checks, candle warm-up, strategy and risk lookbacks, checkpoint semantics and actual minimum data requirements.
5. Trace every `btrs-policy-v2` requirement to its producer, mathematical method, units, time context, configuration, validation and missing-input behavior. Identify hardcoded runtime assumptions.
6. Inspect account creation/arming, virtual capital, order states, quotes, simulation, fee/slippage calculations, balance reservation, ledger, reconciliation, concurrency and idempotency.
7. Inspect runtime compatibility manager and actual supported runtime identities. Verify that paper execution cannot call signing/broadcast interfaces.
8. Verify reported database counts with read-only queries. Do not run expensive diagnostics against active workers without assessing impact. Do not interrupt Job 1.

### Mandatory audit report

Provide verified architecture; complete call graph; root cause of every blocker with source references; existing-versus-missing matrix; data readiness and minimum lookbacks by strategy; signal lifecycle; risk input dependency matrix; simulation and accounting methods; affected files; migration and rollback proposals; API/worker changes; regression plan; measurable acceptance criteria; remaining external dependencies. Separate observations from hypotheses. Mark unavailable evidence explicitly.

**STOP after Phase 01. Wait for explicit user approval.**

## Phase 02 — Separate paper authorization from live execution

After approval, implement explicit simulation modes and a dedicated paper authorization boundary if missing. Preserve existing live flag semantics. Paper records must carry mode, account and run identity. Reject real wallet identifiers where inappropriate. Do not require a key or signed transaction for simulation. Add tests that fail if any signing/broadcast adapter is invoked. Paper enablement must not imply account arming or risk approval.

## Phase 03 — Data readiness and checkpoints

Distinguish highest stored height, verified finalized height, contiguous historical ranges, current ingestion checkpoint, replay watermark, analytics-complete watermark and strategy-ready watermark. Compute readiness from actual dependency windows, including candles, indicators, volatility, correlation and regime. Account for gaps, incomplete fields and runtime boundaries. For nested lookbacks, calculate dependency depth rather than blindly taking the maximum of unrelated windows. Publish only committed complete data. Permit verified historical replay without a fake `live_blocks` record. Preserve independent ingestion and replay progress.

Acceptance: gaps and insufficient warm-up block eligibility; a complete historical fixture works without live checkpoint; restart preserves durable progress; no checkpoint crosses missing required data.

## Phase 04 — Historical replay engine

Implement selectable verified range, isolated account, simulated market clock, chronological processing, pause/resume/stop and deterministic run identity. Pin dataset, strategy, policy, decoder and simulator versions. Features and decisions use only information available at simulated decision time. Execution uses an eligible subsequent observation under an explicit latency rule; never use that observation to revise the earlier signal. Missing quotes cause documented refusal or deferral. Persist replay progress atomically with effects or use a verified idempotent recovery protocol. Separate replay records from real-time records.

Acceptance: repeated identical runs produce identical economic results; interruption and resume do not duplicate orders or ledger entries; future observations cannot affect earlier decisions.

## Phase 05 — Analytics and risk features

Implement missing required features: OHLCV, volume, TAO/Alpha flows, whale activity, reserves, authoritative spot prices, liquidity, returns, volatility, correlation, regime and valuation inputs. Derive requirements from actual strategies and policy. Define candle boundaries, missing observations, units and annualization conventions. Use bounded transactions where justified; commit outputs and checkpoints atomically. Preserve runtime semantics and emission/fee fields. Never substitute reserve ratios for authoritative runtime prices without verified equivalence. Invalidate affected features when source evidence changes.

Mathematical candidates to verify against repository requirements: return r_t = P_t/P_(t-1)-1; realized volatility = sample standard deviation of returns with explicitly documented horizon; Pearson correlation on aligned returns with adequate observations and nonzero variance; drawdown = 1 - equity/peak equity. Undefined metrics remain unavailable, not zero. Document regime methodology and version.

Acceptance: hand-calculated fixtures match; incomplete windows refuse; no lookahead; restart and duplicate processing preserve results.

## Phase 06 — Strategy validation

Separate strategy definition/version, backtest evidence, independent review, approval and individual signal eligibility. Require reproducible evaluation, explicit entry/exit rules, data coverage, fees, slippage, drawdown, robustness and appropriate out-of-sample tests. Record dataset and code versions, criteria, reviewer, approval scope and revocation. Do not force a strategy to pass or certify one on insufficient history. Synthetic fixtures are test-only and cannot activate operational strategies. Approval is human-authorized; research agents cannot self-certify.

Acceptance: insufficient evidence blocks approval; revoked or mismatched strategy versions cannot authorize new signals; reproducible validation evidence is available.

## Phase 07 — Signal validation lifecycle

Adapt existing states to an auditable lifecycle: UNVALIDATED → VALIDATION_PENDING → VALIDATED, with REJECTED, EXPIRED and REVOKED where appropriate. Publisher continues producing raw signals. Implement a service that checks approved strategy version, feature completeness, time context, runtime compatibility, expiry, evidence and approval validity. Record actor, policy, timestamps, input hashes and reason codes. Use atomic conditional transitions and protect against concurrent validation/revocation. Implement authorized human review where required. Automatic eligibility checks are allowed only under an explicitly approved deterministic policy for previously approved strategies; they are not automatic strategy approval. No approve-all endpoint or SQL shortcut. Update `propose` only as needed to consume legitimate validated signals.

Acceptance: valid fixture traverses the normal workflow; invalid/expired/revoked signals refuse; repeated validation is idempotent; unauthorized promotion fails.

## Phase 08 — Paper risk policy and context builder

Inspect whether to extend `btrs-policy-v2` or introduce a dedicated paper policy. Preserve default deny. Build legitimate context from committed features, block-pinned quotes, account state and strategy evidence. Map every existing requirement: expiry, quote, regime, correlation, volatility, drawdown and risk budget. Record policy version, inputs, decision, reason and authorized quantity.

Expose configurable initial virtual capital, maximum order size, position exposure, subnet concentration, portfolio exposure, daily turnover, drawdown, slippage, minimum liquidity, quote freshness, signal expiry, volatility/correlation constraints, regime restrictions and risk budget. Do not invent or activate thresholds. Require explicit approval. Define valuation basis, denominators, time windows, rounding and limit-breach behavior. Evaluate projected exposure including reserved balances and outstanding orders. Recheck expiry, account state and relevant risk conditions at execution; prevent concurrent orders from exceeding shared limits.

Acceptance: each missing input and breached limit has a distinct refusal; valid isolated fixture receives bounded authorization; unapproved policies cannot execute; concurrent orders cannot overspend risk budget.

## Phase 09 — Runtime-compatible risk evaluation

Replace unnecessary numeric allowlist coupling with verified runtime identity and capability evidence, subject to approved compatibility policy. Require chain identity, metadata/runtime identity, required fields, economic semantics and supported simulation model. Unknown or incompatible runtime remains fail-closed. Do not accept a runtime merely because its version is higher. Test historical versions and future compatible/incompatible upgrade fixtures, including execution versus post-state decoding boundaries. Preserve authoritative runtime spot prices.

Acceptance: verified supported runtime works; unknown semantics refuse; compatible future runtime follows approved registration policy without arbitrary allowlist edits.

## Phase 10 — Paper accounts and arming

Implement isolated virtual accounts with configurable virtual TAO capital, assigned approved strategies/policy, available/reserved balances and Alpha positions by subnet. Proposed states: CREATED, CONFIGURED, ARMED, PAUSED, STOPPED, CLOSED. Require explicit arming and support emergency pause/disarm. Initialize capital once with an auditable ledger entry. Never create or fund a real wallet. Define behavior for pending orders on pause, disarm and close; recheck account state before fills.

Acceptance: duplicate initialization cannot mint capital; unarmed/paused accounts refuse; concurrent reservations cannot make available balance negative; account isolation holds.

## Phase 11 — Virtual TAO/Alpha swap simulation

Support TAO→Alpha and Alpha→TAO, reductions, closure, rejection, expiry and partial fills only if justified by model. Use block-pinned observations, runtime-specific swap mechanics, fees, liquidity, price impact, slippage, latency, integer precision, minimum amounts and authorized quantity. Distinguish spot price from executable average price. Do not assume all pools use constant product. If verified for a particular pool, an illustrative constant-product output is y*dx_eff/(x+dx_eff), with runtime-specific fees and rounding; do not use this formula outside verified applicability. Compare simulator quotes against authoritative read-only runtime quotes where available. Define how repeated simulated trades consume virtual liquidity and avoid unrealistic reuse of the same market depth. Never mutate chain state.

Persist order/account/run/strategy/signal/risk decision/quote IDs, runtime identity, execution block, input/output amounts, fees and fee asset, slippage, execution price, status and model version. Define slippage benchmark and direction for both swap directions. Enforce authorized quantity and freshness at fill time.

Acceptance: deterministic buy and sell fixtures match independently calculated quantities and fees; insufficient liquidity, stale quotes, excessive slippage and unsupported models refuse; no negative balances.

## Phase 12 — Virtual ledger and portfolio accounting

Maintain virtual TAO cash, Alpha positions, reservations, cost basis, realized/unrealized P&L, fees, equity, exposure, drawdown and history. Choose and document cost basis (e.g. weighted average if consistent with existing design). Use deterministic units and rounding. Atomically commit fills and ledger effects. Unique idempotency keys prevent duplicate economic effects. Reconcile orders, fills, ledger, balances, positions and valuations. For TAO-denominated equity, sum virtual TAO cash and Alpha positions valued using eligible TAO/Alpha marks; document treatment of reservations, stale marks and fees. Do not double count reserved cash or fees. Missing marks make valuation incomplete rather than silently zero.

Acceptance: opening capital plus ledger movements reconciles exactly in integer units; buy/sell round trip reconciles fees and P&L; injected transaction failure rolls back consistently; duplicate fill delivery has zero extra effects.

## Phase 13 — Automated orchestration

Implement restart-safe worker for both modes: verify readiness → consume committed analytics → generate signal → validate eligibility → obtain quote and build risk context → BTRS authorization → reserve funds/create virtual order → recheck execution conditions → simulate fill → atomically persist ledger → value portfolio → reconcile and checkpoint. Use stable idempotency keys, bounded retries for transient failures and explicit terminal reasons for permanent failures. Respect account arming, revocation and pause. Avoid starvation of ingestion workers. Never allow one malformed signal to silently terminate the entire pipeline. Preserve audit logs and operational metrics.

Acceptance: full fixture lifecycle runs automatically after authorized setup; restart at each durable boundary does not duplicate effects; permanent failures do not loop indefinitely.

## Phase 14 — API and dashboard

Extend existing research UI/API rather than create an unrelated application. Provide authorized account creation, capital configuration, strategy review/assignment, policy proposal/approval, signal review, arming/disarming, replay and real-time start/pause/stop, and views of signals, risk decisions, refusal reasons, orders, fills, balances, positions, P&L, drawdown and reconciliation. Show historical/current ingestion separately, feature readiness, required versus available lookback, data freshness, runtime compatibility and explicit blockers. Clearly label simulated mode and fixture data. No live activation control. Enforce server-side authorization; UI controls are not security boundaries.

Acceptance: API and dashboard reflect actual committed records; unauthorized mutations fail; missing prerequisites are visible; no fabricated performance or mock data represented as operational.

## Phase 15 — Functional acceptance

### A. Deterministic software acceptance

Use isolated synthetic history with known expected features, test-only approved strategy and policy, virtual account and valid quotes. Exercise normal validation and risk workflow, buy and sell, fees, slippage, ledger, valuation, restart and duplicate delivery. Assert expected quantities and exact accounting invariants. Fixtures cannot activate operational strategies or policies.

### B. Negative-path acceptance

Test missing history, gaps, incomplete features, unvalidated/expired/revoked signals, revoked strategy, unapproved policy, missing risk metrics, insufficient balance, concentration/turnover/drawdown/slippage breaches, unsupported runtime, stale quotes, unarmed accounts, duplicate orders, concurrent reservations and attempted live execution. Assert no unauthorized ledger effects.

### C. Real historical replay acceptance

Require verified continuous range with sufficient warm-up and independent validation history, approved strategy, approved policy, armed account and point-in-time quotes. Run complete replay. Report eligible signals, risk approvals/refusals, orders, fills, fees, P&L and reconciliation. If no eligible signals occur, report zero honestly; do not manufacture a trade. If prerequisites are absent, mark BLOCKED.

### D. Real-time paper acceptance

Require restored current finalized ingestion, verified runtime, fresh committed analytics, approved strategy/policy and armed account. Run for an agreed observation period (proposed initial target 24 hours). Measure ingestion/analytics lag, decision latency, worker errors, restarts, order/fill counts and reconciliation. Zero eligible signals is a legitimate outcome; do not claim observed execution if no fills occur. Mark missing prerequisites BLOCKED.

### E. Live isolation acceptance

Prove `execution_enabled=false`, no key access, no signing/broadcasting, no real wallet mutations, and no reachable live execution interface from paper mode. Test negative paths without sending transactions.

## 4. Configuration proposal (not approved)

```yaml
trading:
  mode: paper
  paper:
    enabled: true
    account_arming_required: true
    strategy_validation_required: true
    risk_authorization_required: true
    simulated_execution_only: true
  live:
    execution_enabled: false
    signing_enabled: false
    broadcasting_enabled: false
```

Adapt to existing configuration; this is not a drop-in patch. Actual capital and limits must be supplied and approved by the user. Do not infer approval from illustrative UI values.

## 5. Delivery and acceptance matrix

| Gate | Required evidence |
|---|---|
| Data readiness | Verified ranges and dependency-specific warm-up; no fake live checkpoint |
| Validation | Normal audited signal transition and approved strategy evidence |
| Risk | Complete legitimate context, approved policy and bounded decision |
| Account | Authorized arming, isolated virtual capital and reservations |
| Execution | Deterministic buy/sell fixtures with correct quotes, fees and slippage |
| Accounting | Exact ledger reconciliation, zero duplicate economic effects |
| Recovery | Restart tests and durable checkpoints |
| Historical operations | Actual verified replay evidence or explicit BLOCKED status |
| Real-time operations | Actual observation evidence or explicit BLOCKED status |
| Safety | Zero signing/broadcasting/live execution |

Report software acceptance, historical operational acceptance and real-time operational acceptance separately. Passing existing tests or displaying a dashboard is not sufficient. No forced fills. Report each gate PASS/FAIL/BLOCKED with evidence, commands, test names, measured values and unresolved issues.

## 6. Final deliverables

Provide implementation summary, exact modified files, migrations and rollback instructions, configuration schema, API documentation, verified worker startup commands, account setup, strategy and risk approval instructions, replay and real-time runbooks, automated test results, functional evidence, reconciliation evidence, remaining blockers and monitoring. Do not invent commands before inspecting actual entrypoints. Include root cause, solution, affected files, mathematical methods and measurable acceptance criteria for each issue.

## 7. Parallel workstreams and immediate instruction

A: preserve Job 1 and restore current ingestion/runtime compatibility. B: implement paper functionality after audit approval using isolated fixtures. C: integrate and verify with actual data when prerequisites exist. Do not wait for all history to download before developing the software. Do not run operational paper accounts until authorized.

**Cursor: execute Phase 01 only now.** Verify the reported state, especially `app/paper/signal.py`, publisher, missing validation transition, `btrs-policy-v2`, historical readiness, account arming and simulation. Return a concrete implementation proposal with exact source references and tests. Stop for explicit approval. Goal A is a working paper-trading application, not merely a research database.

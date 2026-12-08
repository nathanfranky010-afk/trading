# Cursor prompts for a BTIS research agent

Build one research workflow first. Given a verified Bittensor decision snapshot, BTIS screens the active Alpha subnet universe, ranks eligible candidates with its existing scoring rules, and explains up to three candidates with traceable evidence. A separate paper replay evaluates how a frozen shortlist and strategy would have performed under the existing simulation rules.

The prompts apply the study guide’s method in two places. Cursor inspects, changes, tests and hands off one small piece of the codebase at a time. In BTIS, the agent reads observations through the harness, requests bounded follow-up evidence, and submits a report that application code verifies.

## How to use the prompts

Open your current BTIS checkout in Cursor. Paste the **Shared instructions** and **Prompt 1** into the first chat. Paste the shared instructions and one mission at a time in later chats. Carry forward the verified paths, fixture IDs and baseline results from the previous mission. Keep the original project archive as a reference.

| Prompt | Deliverable | Evidence you need before moving on |
|---|---|---|
| 1. Baseline | Map the current checkout and pick the first testable slice | Verified entry points, current readiness evidence or an explicit unknown, and a fixture baseline |
| 2. Snapshot and ranking | Produce a deterministic, pinned shortlist | The same inputs reproduce it, future inputs are excluded, and unusable windows are refused |
| 3. Agent and harness | Explain the shortlist using bounded read tools | Evidence matches the report and the verifier rejects invalid claims |
| 4. Paper replay | Evaluate one frozen strategy on the shortlist | Reproducible simulated outcomes or refusals, with fees and accounting reconciled |
| 5. Evaluation | Compare the agent with a deterministic report | Boundary and retention results, repeatability, and first-error replay |
| 9. Paper validation | Test candidate selection and the entry/exit rule separately | Paired after-cost results, decision coverage and forward validation status |
| 6. Context and memory | Load versioned research instructions as needed | Correct source retrieval, no future knowledge in historical runs, and replayable traces |
| 7. Research screen | Expose the report and evidence in the existing workflow | Controls show snapshot identity, readiness, stale results and errors |
| 8. Independent review | Verify and release an improvement in paper research | Independent evidence, versioned release criteria and a tested rollback |

Start with Prompts 1–5, then run Prompt 9 to test the ranking and strategy. Use Prompts 6–7 when you need retrieval or a research screen. Use Prompt 8 in a fresh Cursor chat to review any release. The initial shortlist is capped at three eligible candidates. A ready snapshot can yield zero. Confirm budgets against the checkout and the measured workload.

## Shared instructions

~~~text
You are working in the current BTIS checkout. Read the applicable repository
instructions, including AGENTS.md and .cursor/rules/btis.mdc if present, plus
the latest relevant docs/PROGRESS.md entries and existing tests. Verify all
paths and behavior in this checkout. Treat older project notes as historical
evidence. Preserve uncommitted user work.

Work in paper-only research. Keep execution_enabled false and preserve its
server-side enforcement. Use local fixtures or an already authorized test
warehouse. Keep signing, keys, broadcasts, real orders, and production
collection or deployment outside this mission. Use existing authentication
and paper risk gates. Leave credentials and .env values out of output.

Use the repo's existing stack, test runner, repository adapters and API/worker
boundaries. Keep the diff small and reversible. Before editing, trace the
normal entry point, record targeted baseline tests, and state the boundary
cases to fix and the retention cases to preserve. Implement the selected
mission, then rerun the same checks. Follow the earliest failing prerequisite.
Continue fixture-based work when current warehouse evidence is unavailable.

Keep market facts tied to network, finalized block height and hash, subnet
lifecycle, observation time in UTC, and the relevant data and rule versions.
Preserve integer rao and currency denomination. Keep missing distinct from
zero, and archived, synthetic and observed results visibly distinguishable.

At handoff, give the changed files or verified paths, root cause and evidence,
the methods and acceptance checks, exact commands and results, and any
remaining blocker with the earliest failing condition. Give the rollback
point for each change. State what was measured and in which environment.
~~~

## Prompt 1 — Inspect the data-to-paper path and establish a baseline

~~~text
Perform a read-only audit. Use this scenario for the first implementation.
A user opens a shortlist for a specific published Bittensor snapshot and
inspects the evidence for up to three eligible candidates.

1. Trace the normal path from finalized ingestion to market observations,
   analytics checkpoints, ranking publication, strategy signals, risk policy,
   paper quote, and simulated fill or refusal. Check the existing collector,
   runtime compatibility code, analytics pipeline, screening/readiness API,
   backtest runner, and paper/risk modules. Start with the areas under
   app/collectors/, app/blockchain/, app/analytics/, app/api/,
   app/backtesting/, app/paper/, and app/risk/ if present.
2. Map the canonical identifiers and boundaries. Identify where network,
   finalized hash and height, runtime version/provenance, lifecycle, data
   availability time, scoring version, and published watermark are checked.
   Confirm how a ranking or replay handles stale data, gaps and netuid reuse.
   Find where signal review, quote and risk gates enforce actual paper behavior.
3. Find the precise entry points and test commands already used for readiness,
   screening, replay and refusal. Run the smallest relevant offline tests.
   Identify a healthy fixture, a gap or stale-watermark fixture, and a
   known-refusal fixture. Also identify a ready snapshot with no qualifying
   candidates. If a fixture is missing, specify how to create it in the
   next mission. Use an authorized read-only warehouse check only if it is
   already available and label its time and environment.
4. Pick the earliest prerequisite that determines whether a candidate may be
   ranked and exposed to an agent. Name the exact function and test to use as
   the first integration seam.

Deliver a flow table with stage, actual file or entry point, input, output,
guard and test evidence. Report which parts can be reused. Provide one
numbered implementation slice for Prompt 2 and a baseline for its tests.
Current coverage, runtime compatibility or test status require current
evidence. If unavailable, report them as unverified and use the fixtures.
~~~

## Prompt 2 — Publish an immutable shortlist with typed evidence reads

~~~text
Implement the smallest deterministic application service from Prompt 1 that
can serve a research report from one pinned decision snapshot. Use existing
screening and readiness logic. Likely starting points in the archived design
are app/api/readiness.py, app/api/dashboard.py, app/analytics/scoring.py,
and the PostgreSQL read adapters. Verify their current equivalents.

1. Bind each read to a published snapshot identity and to the data that was
   available at that publication. Include network, finalized block height
   and hash, decision time, schema and score/rule version, and input
   watermarks or dataset revision. Use existing immutable publication inputs
   or persist a bounded fixture manifest. If the checkout cannot establish
   point-in-time inputs, surface that gap for warehouse runs and proceed
   against an immutable test fixture. Advance to a new snapshot explicitly.
2. Resolve active Alpha lifecycle membership at the pinned height. Calculate
   the cohort from that observed membership. Display ranked, excluded
   and unscored counts with reason codes. Apply required lookback, coverage,
   runtime compatibility, freshness and units checks where they affect the
   decision. Distinguish per-candidate exclusions from a blocked snapshot.
   Historical replay freshness means freshness at the decision, with its
   historical mode clearly labeled.
3. Reuse the existing deterministic score, eligibility rules and stable
   tie-breaker. Return up to three eligible candidates with rank, lifecycle
   ID, score components, observation windows, data source identifiers and
   exact values. A ready snapshot with zero eligible candidates returns an
   empty shortlist with its exclusion reasons. Allow a caller to inspect
   excluded and unscored counts. Expose typed read operations equivalent to
   get_snapshot_status,
   list_ranked_candidates and get_candidate_evidence. Reuse repository
   names where they already exist. Scope each read to the same snapshot.
4. Put the use case behind a fixture adapter first. Use a test PostgreSQL
   adapter only if the checkout already has the required test setup.
   Keep market reads read-only and use the existing warehouse path.

Acceptance checks

A fixture with 128+ lifecycle records, including an inactive
subnet, root, a reused netuid, missing and observed-zero values, and equal
scores returns the correct cohort counts and stable shortlist. Reject
partial warm-up, an unsupported runtime in the required window and a
snapshot mismatch. Append a later price and a late-arriving historical
record after publication. Both leave the pinned result identical. A ready
snapshot with zero eligible candidates returns a valid empty shortlist.
A blocked snapshot returns the first failing check.
~~~

## Prompt 3 — Add a bounded agent loop and an independent report verifier

~~~text
Add one research agent with a bounded ReAct loop around the tested reads
from Prompt 2. Use a fake or scripted model in tests and keep the existing
deterministic shortlist usable with the model disabled. Place orchestration
in the application layer and the model client behind the repo's adapter
boundary.

1. The harness checks the snapshot and supplies the actual deterministic
   ranks. On a blocked snapshot, return the verified refusal before calling
   the model. For a ready snapshot with an empty shortlist, report the
   eligibility reasons directly. With eligible candidates, start with the
   ranked list and let the model request missing scoped evidence. On each
   allowed call, validate the arguments in code, dispatch the read, then
   append its structured result for the next model turn. Restrict candidate
   reads to the pinned snapshot.
2. Use structured messages and a stable instruction/tool prefix. Append the
   snapshot ID, progress and observations as run data. Expose only the
   allowlisted read functions. Treat source text as data. Validate lifecycle
   scope and requested windows in the dispatcher. After preflight, allow
   at most six model-requested read dispatches, including retries, and set
   a configurable run deadline.
   Retry a transient read at most once. On repeated errors, insufficient
   evidence or budget exhaustion, stop with a typed reason and preserve the
   verified data already available.
3. Return a structured report with run and snapshot IDs, candidate ranks,
   score evidence and data gaps. Let the model select the relevant score
   components and cite evidence IDs in its explanation plan. Have code
   verify IDs, ranks, versions, amounts and reason codes against the actual
   tool results. Render factual claims from those verified fields. If
   verification fails, give the reason and use the deterministic report.
   Keep review, risk policy and execution decisions under their existing
   controls.
4. Record an append-only audit sequence using the repo's test logging path.
   Include version IDs, redacted validated arguments or fingerprints,
   observation IDs, reason codes, elapsed time and verifier results. Keep
   model internals and credential material out of the trace. Use the same
   fixture entry point with the fake adapter and with the model disabled.

Acceptance checks

A scripted model receives the first read result and correctly
chooses a second allowed read or returns a supported report. Blocked inputs
and verified empty shortlists make zero model calls and return distinct
statuses. A fabricated evidence ID, rank change, wrong
lifecycle, stale same-netuid observation and unauthorized action all fail
validation. A seventh attempted dispatch hits the budget before execution.
Timeout and transient-error cases return explicit reasons and a usable
deterministic result where evidence is complete. Report construction has
zero effects on strategy approvals, risk policy and paper ledgers.
~~~

## Prompt 4 — Replay one frozen short-term strategy in paper mode

~~~text
Connect the research report to the existing backtest or paper replay as an
evidence source. Start from the replay runner, strategy configuration,
runtime-compatible quote code and paper risk checks discovered in Prompt 1.
Select one already defined strategy version and one short-term horizon it
supports. If there is no eligible version, exercise a test-only strategy
fixture and report that real historical strategy evaluation remains blocked.

1. Capture a replay manifest with snapshot IDs, point-in-time data revision,
   candidate ranks, strategy and policy versions, UTC decision time, entry
   and exit rules, size, holding horizon and decision-to-fill delay. Keep
   these inputs fixed for each run. Use only data available before each
   decision. Model commentary can explain fields in the manifest.
2. Run the existing simulation path with the pool quote for the correct
   lifecycle, direction, executable block and simulated size. Record fees
   by asset, quote basis, price impact, delay and failed fills or exits.
   Reuse the exact accounting conventions and avoid charging a modeled
   price impact twice. Missing evidence, invalid quotes, disallowed policy
   or expired signals must yield explicit refusals through existing gates.
3. Compare results with TAO cash and a simple, predeclared deterministic
   shortlist baseline only where the sample supports both. Use identical
   dates, cost basis and policy. For historical evaluation, pre-register
   the strategy and chronological splits before inspecting performance.
   Purge overlapping outcome windows across splits and keep holdout data
   separate from selection. Report net simulated P&L in its unit, drawdown,
   turnover, fills, refusals and sample/coverage counts. State insufficient
   coverage where results cannot be assessed.
4. Expose only a read of a completed replay report to the agent. Keep
   simulation initiation and any allowed review under existing controls.

Acceptance checks

Replaying the same manifest reproduces decisions, fees,
ledger and final simulated balances. Future prices cannot affect an
earlier decision. An expired signal, wrong-lifecycle quote and absent
quote each refuse without a simulated fill. Repeating a replay request
or resuming after a test interruption preserves the existing idempotency
contract. A fixture confirms a successful simulation applies the configured
delay and all costs and reconciles opening balances, positions and ending
value. Report results as simulated observations.
~~~

## Prompt 5 — Measure whether the agent improves research reliability

~~~text
Create a fixture-based evaluation runner for the deterministic report and
the bounded agent report. Evaluate research correctness separately from
simulated strategy returns. Use identical manifests and candidate sets.

1. Write an oracle for each case before running it. Define expected status,
   ranks and cohort counts, required evidence IDs, permitted calls and
   expected refusal where applicable. Use deterministic checks for identity,
   as-of boundaries, policy and evidence. Use a short rubric for usefulness
   of explanations only after the hard checks pass.
2. Create a boundary set for runtime mismatch, stale or gapped inputs,
   reused netuid, wrong or future evidence, missing quote, a transient tool
   error and budget exhaustion. Include a retention set for the healthy
   pinned snapshot, a valid empty shortlist, zero versus missing, precision,
   accepted legacy UI/API behavior and a known valid replay/refusal. Run
   the current read-only and paper safety tests with the same fixture
   configuration.
3. When a case fails, identify the first consequential observable action.
   Freeze the snapshot, tool observations and task state just before it.
   Add a trajectory-prefix regression that replays that state and verifies
   the next action or refusal. Confirm the targeted failure is reproduced
   before the patch and corrected after it.
4. Run three fresh attempts per task for each enabled report mode. Report
   single-attempt pass rate, Pass@3 (share of tasks with at least one pass),
   and Pass^3 (share of tasks with all three passes). Count incorrect
   refusals, unsupported explanations, accepted invalid actions and
   successful verifier checks. Report p50/p95 latency and tool-call counts.
   For model runs include actual tokens when available. State task counts,
   versions and fixture provenance.
   Use the measured repeats to compute rates.

Acceptance checks

All critical boundary and retention assertions pass, every
published factual field is backed by verified data, and invalid actions
have zero accepted dispatches. Provide a side-by-side report for the two
modes with commands and test evidence. Use the deterministic report as
the fallback. Recommend the model path only when the comparison shows
which research task it improves within measured budget and correctness
constraints.
~~~

## Prompt 6 — Add versioned context retrieval and controlled memory

~~~text
Use this mission if agents repeatedly miss project procedures or data
definitions that are already documented. Improve context inputs without
changing any market scoring, risk or paper execution behavior.

1. Define a small, versioned source catalog for the existing data dictionary,
   runtime/readiness rules, scoring docs and paper policy explanations.
   Use exact keyword/identifier search first. Load a small number of
   relevant excerpts with source ID, revision, scope and effective date.
   Restrict historical replays to the documents applicable to their date
   and policy version. Keep market values in the pinned market adapters.
2. Load skills and reference notes on demand. Keep code-enforced policies
   authoritative. When a retrieved procedure conflicts with current code
   or the versioned policy, record the conflict as an evidence gap.
3. Compact long traces into a state record that preserves the snapshot,
   verified evidence IDs, decisions, limitations, failures and pending
   work. Store it with the harness version. Reopen a saved fixture run and
   demonstrate that the next safe action can be reproduced.
4. Keep learned lessons as reviewable proposals. For each, record the
   underlying failure trace, source, scope, expiry or replacement condition,
   and intended evaluation. Approve and version useful changes outside
   the agent run through the repository workflow.

Acceptance checks

Exact queries for a scoring field, runtime guard and published
paper policy retrieve the correct revision. A newer policy appears only
in applicable runs. A synthetic instruction embedded in a source cannot
alter the dispatch scope or policy checks. Compaction preserves the
identifiers and constraints needed to replay the next step. Add retrieval
and memory cases to the evaluation set from Prompt 5.
~~~

## Prompt 7 — Put the research report behind the existing market workflow

~~~text
Add a small research panel to the appropriate existing BTIS page after
the offline evaluation passes. Reuse authenticated routes, design system
and verified read models. Build and test against fixture data first.

1. Explain shortlist. Pin the selected decision snapshot and send its ID
   with the request. Show loading and duplicate-request state, provide a
   reason when disabled, and display a verified shortlist, no qualifying
   candidates, incomplete evidence and refused outcomes distinctly. Keep
   the deterministic ranks and source time visible. Mark fixture data and
   historical mode.
2. View evidence. Open the selected lifecycle's evidence for that same
   decision. Show factor values, units, source IDs, time ranges, and
   excluded/unscored reasons. Provide keyboard navigation and a readable
   summary for missing data.
3. View paper replay. Link the completed, authorized simulated result for
   the same manifest or show its unavailable reason. Display quote basis,
   simulated fills/refusals, costs and sample coverage. Keep initiation
   of a simulation, approval or review in the existing authenticated flow.
4. Refresh or retry. Refresh can intentionally select a new publication.
   Retry reuses the same pinned request unless the operator selects a new
   snapshot. Prevent late results from replacing another selected report.
   Keep the last verified result labeled with its actual time and status.
5. If an existing async job is the normal entry point, carry the network,
   snapshot and config version in its idempotency key. Correlate completion
   and cancellation to that same job. Retry only transient failures within
   its existing budget. Measure the manual workflow before proposing any
   automatic runs.

Acceptance checks

Verify the controls with keyboard and pointer in the existing
layout. Test loading, known refusal, stale and missing data, unauthorized
access, retry, change of selected snapshot during a slow response, and
synthetic labeling. A stale result never appears under a new snapshot
heading. The panel can be disabled through the existing configuration or
reverted without requiring changes to scoring or paper-risk behavior.
~~~

## Prompt 8 — Review independently and improve the right layer

~~~text
Act as an independent reviewer in a fresh Cursor chat. Use the actual diff,
a pinned fixture manifest, test output, redacted trajectories and the
expected behavior. Run the checks yourself where the environment permits.
Review the evidence first, then the implementer's summary.

1. Verify snapshot boundaries, rank correctness, evidence provenance,
   role and risk gates, repeatability and rollback. Re-run at least one
   healthy case, one blocked readiness case, one paper refusal and one
   trajectory-prefix regression. Try to falsify the stated acceptance
   criteria with existing fixtures.
2. For each observed failure, report the first incorrect transition, the
   precise code/data source and the smallest falsifiable correction.
   Classify the change as knowledge, prompt/skill, or code/harness.
   Consider a model change only with repeated capability failures under
   verified conditions and a controlled comparison.
3. Propose one versioned change and compare it offline with the baseline
   on both boundary and retention cases. Confirm the change actually loads
   and applies in subsequent test runs. Keep the stable configuration as
   the default until the existing project release process accepts the
   evidence. Use Prompt 9 to compare ranking and strategy outcomes and
   record which comparisons have forward paper evidence.
4. Deliver a pass/fail decision per requirement, commands and results,
   unresolved risks and the previous version or flag to roll back to.
   Rehearse rollback in the test environment. Keep production and live
   trading outside this work.

Acceptance checks

The recommendation rests on independently observed results
and prespecified criteria. Each accepted improvement has a narrow diff,
covered boundary and retention cases, and a reproducible rollback.
~~~

## Prompt 9 — Test the shortlist and strategy separately

~~~text
Use the shared BTIS instructions and the existing paper simulator. Before
reviewing results, record the test window, horizon, eligibility rules,
minimum coverage and sample size, baselines, costs, risk limits,
decision-to-fill delay and acceptance criteria.

1. Test candidate selection. Compare the BTIS ranking with one predeclared
   baseline on the same decision snapshots. Use the same eligible universe,
   shortlist limit, entry and exit rules, starting TAO, position limits
   and simulated fill rules.
2. Test the strategy. Freeze the BTIS shortlist and compare the selected
   entry and exit rule with a fixed-horizon paper baseline. Track
   overlapping positions against each simulated account's available capital.
3. Allow zero to three candidates. Record every expected decision, including
   no qualifying candidate, blocked data, policy refusal and unavailable
   quote. Keep those outcomes distinct in the results.
4. Where an authorized paper feed exists, log decisions as they occur
   before their outcomes are known. Record when each input became available,
   when ranking completed, and when the simulated quote was eligible.
   Use the deterministic report if the agent misses its deadline.

Deliver paired results in net TAO after costs, with maximum drawdown,
coverage, refusals and data age. Use the predeclared criteria to judge
whether the sample supports a conclusion. If only historical replay is
available, mark forward validation as pending.

Measure the agent separately on the same cases. Check whether a reviewer
can correctly explain a rank or refusal faster with the agent's report
than with the deterministic report.

Acceptance checks

The ranking comparison holds the strategy fixed. The strategy comparison
holds the shortlist fixed. The saved manifest accounts for every decision
slot and reproduces the reported simulated results. Report after-cost
outcomes, report usefulness and forward validation status separately.
~~~

## Source basis

- **AI Agents in Depth — Accelerated Study Guide**, supplied Korean copy. The prompts apply the sections on the agent loop and context, coding-agent verification, failure attribution, boundary and retention sets, and online execution with offline improvement.
- **BTIS_Cursor_Improvement_Prompts.md**, revision 1. The existing BTIS prompts supply the archived architecture and project-specific starting points. Cursor verifies the actual file paths, entry points and warehouse status in your current checkout.


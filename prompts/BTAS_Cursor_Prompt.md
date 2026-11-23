# Mission 02 --- Bittensor Trading Analysis System (BTAS)

## Master prompt for Cursor Agent

Act as a senior quantitative researcher, blockchain engineer, Python architect, PostgreSQL engineer and dashboard developer. Extend the existing BTIS project with BTAS, a read-only analytical subsystem for TAO/Alpha markets. Transform validated market data into explainable research rankings, market intelligence and alerts. Do not implement live trading, signing, or automated order execution.

## 1. Integration and engineering principles

-   Inspect the existing repository, Cursor rules, BTIS architecture, schemas, migrations, tests and documentation before editing.
-   Reuse existing collectors, repositories, indicators and feature pipelines. Do not duplicate BTIS functionality or create a separate database without approval.
-   Proposed stack: Python, PostgreSQL, SQLAlchemy, Alembic, Pandas/NumPy, FastAPI, Pytest, Ubuntu 22.04. Reuse the existing frontend if present; otherwise propose a dashboard stack for approval.
-   Follow modular architecture, typed interfaces, dependency injection, configuration-driven parameters, structured logging and transactional, idempotent writes.
-   Verify actual Bittensor runtime semantics and data availability; never invent API endpoints, fields or pricing formulas.
-   Preserve existing working functionality. Do not modify production databases, install system-wide dependencies or execute destructive commands without approval.

## 2. Prerequisite: BTIS readiness audit

Verify finalized-block coverage, historical gaps, data freshness, subnet lifecycle identity (including netuid reuse), source provenance, successful transaction decoding, units, price accuracy, pool reserves, trade classification and TAO/USD coverage. Confirm checkpoints and restart recovery. Produce a readiness report with measured coverage, limitations, blocking issues and repair proposals. Do not mark untested functionality as passing. Block affected analytical modules when data is insufficient; do not substitute zero for missing data.

## 3. Functional modules

### Module 01 --- Global market analysis

Calculate TAO/USD performance, Alpha market breadth, advancing/declining subnet counts, aggregate executed volume, net trading flows, volatility, liquidity distribution and concentration. Separate observed values from estimates. Avoid double counting internal flows. Support 5m, 15m, 1h, 4h, 24h, 7d and 30d windows where coverage permits.

### Module 02 --- Subnet analysis

Evaluate every eligible tradable subnet using price performance in TAO and USD, pool reserves, liquidity, observed supply, emissions, volume, drawdown, age, owner activity and available fundamental evidence. Track historical lifecycle identity and exclude nontradable root markets. Keep delisted subnets in historical research. Record source and freshness for each fundamental metric; do not invent missing fundamentals.

### Module 03 --- Technical analysis

Reuse BTIS features or implement missing validated indicators: SMA, EMA, RSI, MACD, Bollinger Bands, ATR, realized volatility, momentum, relative strength and VWAP when executed trade data is sufficient. Detect trend, breakouts and potential support/resistance using explicit methods. Keep state-price candles distinct from execution candles. Record lookback, warm-up requirements, parameters and indicator versions. Avoid using unfinished candles as completed observations.

### Module 04 --- Capital flow analysis

Measure gross buy/sell TAO volume, net trading inflow, flow acceleration, relative flow strength and persistent accumulation/distribution. Normalize by pool liquidity and historical baselines. Separate emissions, protocol changes and liquidity adjustments from executed trades. Label wallet-level subnet rotation as inferred unless directly observed. Reconcile aggregates with underlying transactions.

### Module 05 --- Whale behavior analysis

Analyze large public wallet transactions, net accumulation, distribution, subnet entry/exit, owner activity and concentration. Use configurable absolute, percentile and liquidity-relative thresholds. Distinguish successful executed trades from transfers and other stake movements. Preserve transaction evidence; do not infer common ownership or intent as fact. Deduplicate events and track confidence.

### Module 06 --- Liquidity and execution-cost analysis

Estimate executable TAO-to-Alpha and Alpha-to-TAO prices for configurable trade sizes (initial research examples: 0.1, 1, 5, 10 TAO or equivalent Alpha). Include verified pool mechanics, fees, price impact and round-trip costs. Keep modeled slippage separate from realized execution deviations. Record block, model version, assumptions and quote freshness. Flag stale, thin or unsupported markets. Never broadcast transactions.

### Module 07 --- Subnet correlation analysis

Calculate rolling Pearson and Spearman correlations using aligned returns, not raw price levels. Support configurable windows, minimum observations and missing-data policies. Analyze Alpha/TAO and Alpha/USD separately; evaluate TAO/USD exposure. Produce correlation matrices and optional clusters. Avoid treating correlation as causation.

### Module 08 --- Market regime analysis

Classify global and subnet conditions as bullish, bearish, sideways, high-volatility or uncertain using documented, configurable trend, breadth, volatility and flow rules. Keep volatility as a separate dimension where useful. Record model confidence, evidence and transition times. Use only information available at the classification timestamp. Treat regime labels as hypotheses, not forecasts.

### Module 09 --- Opportunity scoring and ranking

Develop an explainable, versioned research-priority score from 0 to 100. Use initial configurable research weights:

  Factor                  Weight
  --------------------- --------
  Capital flow               25%
  Price momentum             20%
  Whale behavior             15%
  Trading volume             15%
  Liquidity                  10%
  Subnet fundamentals        10%
  Market regime               5%

Score = sum(weight × normalized factor score) / 100, with weights expressed as percentages and factors on a 0--100 scale. Define factor direction, robust normalization, outlier handling, minimum sample sizes and missing-data policy. Report data coverage separately; do not silently renormalize weights when inputs are missing. Apply configurable eligibility gates for stale data, missing history, insufficient liquidity and excessive estimated costs. Publish factor contributions, exclusions, score version, rank, timestamp and evidence. Scores are research priorities, not probabilities of profit or trading instructions. The initial weights are hypotheses and must be evaluated later in BTBS using out-of-sample tests.

### Module 10 --- Trading dashboard

Provide global overview, sortable subnet rankings, TAO/Alpha candlesticks, executed volume, capital-flow heatmap, whale activity, liquidity/cost estimates, correlation matrix, regime indicators, anomalies and historical performance. Support timeframe, subnet and liquidity filters; show UTC timestamps, freshness, units, coverage, score explanations and error/empty states. Use read-only APIs and avoid exposing secrets. No buy/sell execution controls.

## 4. Database and API

Inspect existing BTIS tables before proposing migrations. Reuse authoritative data and introduce only necessary analytical tables or materialized views, such as market_overviews, subnet_analysis_snapshots, liquidity_estimates, subnet_correlations, market_regimes, opportunity_scores, score_components and analysis_alerts. Include network/subnet lifecycle identifiers, observation and availability timestamps, source references, model/configuration versions and uniqueness constraints. Use exact numeric types for authoritative financial values and UTC timestamps. Partition/index only where justified; use incremental computation and benchmark queries.

Extend the existing read-only API with market overview, subnet analysis, technical indicators, flows, whale analysis, liquidity estimates, correlations, regimes, opportunity rankings, score explanations, alerts and coverage endpoints. Verify route conventions, pagination, time range limits, filtering and validation. Add OpenAPI documentation and bind local services to localhost by default.

## 5. Scheduling, alerts and reliability

Define configurable refresh intervals based on finalized data, workload and data freshness. Use incremental jobs, persistent checkpoints, retry/backoff, bounded concurrency and idempotent writes. Ensure analytics cannot starve BTIS ingestion. Detect stale inputs, failures and lag. Deduplicate alerts, configure cooldowns, and include evidence and timestamps. Provide structured logs and health metrics. Do not send external notifications without approval.

## 6. Quantitative research controls

Prevent look-ahead bias, survivorship bias and data leakage. Maintain point-in-time feature availability, historical subnet identity and versioned formulas. Never fit normalization using future observations. Distinguish gross from cost-adjusted hypothetical returns. Export reproducible point-in-time CSV/Parquet datasets with manifests and source coverage for future BTSS/BTBS. Do not claim profitability from descriptive analytics.

## 7. Testing and acceptance criteria

Implement unit, integration, API, database, performance and recovery tests using synthetic fixtures and verified sample data. Test missing/stale inputs, reused netuids, failed/nested transactions, non-trading reserve changes, zero denominators, indicator warm-up, correlation alignment, score weight validation, deterministic rankings, duplicate alerts and restart recovery. Cross-check analytical outputs against underlying records and hand-calculated fixtures. Verify that ingestion continues during analytical workloads. Test point-in-time correctness with future-data perturbation. Agree measurable freshness, coverage and performance targets after inspecting BTIS. Report actual test commands/results and unresolved failures; never fabricate results.

## 8. Incremental implementation roadmap

  -------------------------------------------------------------------------------------------------------
  Phase                               Deliverable
  ----------------------------------- -------------------------------------------------------------------
  01                                  BTIS readiness audit, requirements and architecture

  02                                  Analytical data contracts, configuration and necessary migrations

  03                                  Global market and subnet analysis

  04                                  Technical analysis

  05                                  Capital flow and whale behavior analysis

  06                                  Liquidity and execution-cost analysis

  07                                  Correlation and market regime analysis

  08                                  Opportunity scoring and explanations

  09                                  Read-only API and alerts

  10                                  Trading dashboard

  11                                  Scheduling, monitoring and performance optimization

  12                                  Integration validation and BTSS/BTBS handoff
  -------------------------------------------------------------------------------------------------------

Complete only one approved phase at a time. Define acceptance criteria before implementation; run tests, document results and stop for approval after each phase.

## 9. Documentation

Maintain existing project documentation and create or extend docs/btas/REQUIREMENTS.md, ARCHITECTURE.md, BTIS_READINESS.md, DATA_CONTRACTS.md, ANALYTICAL_METHODS.md, SCORING_MODEL.md, LIQUIDITY_MODEL.md, API_REFERENCE.md, DASHBOARD.md, TESTING.md, ROADMAP.md, PROGRESS.md and KNOWN_LIMITATIONS.md. Document formulas, units, data sources, availability, assumptions, configuration, and reproducibility instructions.

## 10. Initial instruction to Cursor

Perform Phase 01 only. Inspect the repository and current BTIS implementation. Produce a readiness audit, gap analysis, proposed architecture, module boundaries, schema changes, data contracts, dashboard proposal, implementation sequence and measurable acceptance criteria. Identify unresolved questions and blockers. Do not begin implementation or modify existing application code or databases until I approve the plan.

## Reusable prompt for subsequent phases

Implement the next explicitly approved BTAS phase from the roadmap. Read the existing source, Cursor rules, BTIS/BTAS documentation and progress records first. Confirm prerequisites, state the scope, reuse existing components, implement only the approved phase, run relevant tests, and update documentation. Report changed files, migration implications, actual test results, acceptance criteria, assumptions, risks and unresolved limitations. Do not proceed to the next phase without approval.

## Long-term mission sequence

BTIS (data) → BTAS (analysis) → BTSS (strategy) → BTBS (backtesting) → BTRS (risk) → BTPS (paper trading) → BTES (execution).

BTAS ends with explainable, reproducible analysis and feature exports, not live trade signals or order execution. The existing repository and current SDK capabilities have not been independently inspected in preparing this specification; Cursor must verify them in Phase 01.

# Research workflow baseline — Prompt 1

Audit of this checkout before the Prompt 2 shortlist. The audit itself does not change scoring, risk, or paper behavior. `docs/research-agent/SPEC_V2.md` is the source of truth. Measured on 6 December 2026. No warehouse URL was set in the environment, so the scoreable-subnet count below is from a read-only look at the local `btis_test` database, which is empty.

## Owner decisions (decided, not open)

Decided on 6 December 2026 (America/New_York):

- Missions 21, 24, and 25 are replaced by this workflow. The retirement slice is a later change in this series. This baseline does not drop tables and does not touch CollectionJob 109.
- The default language model is Grok 4.7 through xAI, and the owner changes it without a code edit. Prompt 1 and Prompt 2 do not add a network client. The draft keys are listed below and stay out of `config/base.yaml` until Prompt 5.

## What this checkout already does

A pinned screen exists. `GET /v1/market/screen` calls `market_screen` in `app/application/market_screen.py` through `SqlMarketScreen`. It keeps the block, the hash, and the score version, and it does not read a later pool row. Root and ended lifecycles stay in the counts. A reused netuid keeps its own lifecycle id.

The legacy route `GET /v1/rankings/opportunities` still calls `screen` and `screen_one` in `app/application/screening.py`. `SqlScreeningReader.ranked` takes the highest `as_of_block` in `opportunity_scores`. `latest` takes the newest score for one lifecycle. `screen_one` uses `latest` unless the caller passes `pin_block`, `pin_version`, and `pin_revision`.

`store_scores` in `app/analytics/scoring.py` used to overwrite the row at `(lifecycle_id, as_of_block, score_version)`. Prompt 2 stops that overwrite. The score identity, the factor weights, and the gates in that file are unchanged. `SCORE_VERSION` is `btas-score-pctrank-v1`.

`execution_enabled` is forced false on a paper worker and on a replay run (`app/paper/worker.py`, `app/paper/replay.py`). `app/risk/decision.py` returns `execution_enabled` false. Policy version in that file is `btrs-policy-v2`. The paper worker refuses a database whose name does not end in `_test`.

Config loads non-secret defaults from `config/base.yaml` and secrets from the environment (`app/config/loader.py`). YAML rejects secret-shaped keys. `pyproject.toml` has no model SDK.

Lookback: `ScoringSettings.lookback_buckets` is `86400 // 300 = 288`. `docs/btas/KNOWN_LIMITATIONS.md` says 289 buckets. This workflow follows the code and uses 288.

Chain fee: `app/blockchain/parse.py` uses denominator `65535` and a default rate of `33` inside `fee_matches`. That default is not a chain storage read. `config/chain_settings.yaml` records the fee, the subnet limit, immunity, registration, lock rules, and the emission rule as null.

Minimum TAO reserve used by scoring is `btas.scoring.min_reserve_tao` = 100. Eligibility reuses that number.

## Scoreable subnets

Read-only, database `btis_test`, Alembic revision `0349_pool_lifecycle_index`, 6 December 2026. `subnet_lifecycles` count is 0. `blocks` has no head. Ranked, excluded, unscored, and root counts are unverified. There is no contiguous block range to score.

## Flow

| Stage | Entry | Input | Output | Guard | Test |
|---|---|---|---|---|---|
| Finalized blocks | `app/collectors/blocks/store.py` | Chain blocks | `btis.blocks` | Spec gate before a decode is trusted | Collector tests, not re-run here |
| Lifecycle | `app/collectors/subnets/discover.py` | `NetworksAdded` | `subnet_lifecycles` | No hard subnet cap in code | Not re-run here |
| Scores | `app/analytics/derived.py` then `store_scores` | Closed buckets at one block | `opportunity_scores` | Missing factor excludes. Append-only after Prompt 2 | `tests/test_btas_scoring.py` (database test skips without `BTIS_TEST_DATABASE_URL`) |
| Pinned screen | `market_screen` | Block, hash, score version | Counts and rows | Hash mismatch, unknown version | `tests/test_market_screen.py` |
| Legacy rank | `screen` / `screen_one` | Stream checkpoint | Latest stored rows | 503 / 409 gates kept | `tests/test_screening_boundary.py` |
| Research shortlist | `get_snapshot_status` | Publication revision | Up to 3 eligible names, or a typed block | Check order in `CHECK_ORDER` | `tests/test_research_snapshot.py` |
| Paper replay today | `app/paper/replay.py` `step` | Signal block | Attempt row | Quote lookup is the signal block. `execution_enabled` false | `tests/test_btbs_replay.py` not re-run in this slice |
| Risk | `app/risk/decision.py` `evaluate` | Policy v2 | APPROVE, REDUCE, or REJECT | Drawdown halt when configured | Existing risk tests kept |

## Prompts 2 to 4 against this checkout

Prompt 2, before this slice: the pinned screen and the stable rank tie-break existed. Pinned evidence reads, append-only publications, eligibility, chain-settings versions, and a saved fixture did not. Those are in this slice.

Prompt 3: `app/paper/replay.py` fills from the quote on the signal block. There is no signal-to-fill delay, no pool-share cap, no sticky kill record, and no `DEREGISTRATION_SETTLEMENT` in the replay files opened for this audit. `settle_quote` in `app/backtesting/execution/runtime_quote.py` already records the fee by asset and does not add a second impact. `price_impact` is slippage over size and stays null when slippage was not stored. This slice does not build Prompt 3.

Prompt 4: `app/backtesting/shortlist.py`, `walk.py`, `metrics.py`, and `montecarlo.py` already have fold embargo, Spearman correlation, drawdown, Sharpe, and `stress_cost`. Hit rate and average win and loss already exist on `Performance` (`win_rate`, `average_win_tao_rao`, `average_loss_tao_rao`). `capacity` on that report is always `None`. Deflated Sharpe and a pre-registration file are not in the tree yet. This slice does not build Prompt 4.

## First slice that was implemented

1. Failing-style tests for a pinned read and an append-only revision (`tests/test_research_snapshot.py`).
2. `store_scores` no longer updates a stored row. `seal_stored_block` writes the next publication.
3. Migration `0350_score_publications`, guarded, with a downgrade. The table is not partitioned.
4. `get_snapshot_status`, `list_ranked_candidates`, and `get_candidate_evidence`.
5. Eligibility `shortlist-eligibility-v1` from `config/base.yaml` `research`.
6. `config/chain_settings.yaml` and `tests/fixtures/market/`.

The legacy route is unchanged when `pin_block` is omitted.

## Retirement inventory (not performed here)

Exclusive tables, safe to export and then drop on a `_test` database only:

- Mission 21: `research_campaigns`, `research_hypothesis_registries`, `research_workflows`, `research_budgets`, `research_experiments`, `research_statistics`, `research_priorities`, `research_candidates`, `research_champions`, `research_reproductions`, `research_promotions`, `research_recoveries`. Modules `app/backtesting/research_orchestration.py`. Migrations `0081` through `0092`. Page section "Research orchestration". Tests `tests/test_mission21_*.py`. Docs `docs/mission21/` and `prompts/Bittensor_Mission_21_Autonomous_Research_Orchestration_Cursor_Prompt.md`.
- Mission 24: `agent_contracts`, `agent_coordinators`, `agent_provenance`, `agent_research`, `agent_validations`, `agent_adversarial`, `agent_risk_reviews`, `agent_aggregations`, `agent_decisions`, `agent_permissions`, `agent_reproductions`, `agent_reliability`. Module `app/backtesting/research_agents.py`. Migrations `0117` through `0128`. Page section "Agents". Tests `tests/test_mission24_*.py`. Docs `docs/mission24/` and the Mission 24 prompt.
- Mission 25: `qa_contracts`, `qa_benchmarks`, `qa_evidence`, `qa_statistics`, `qa_independence`, `qa_reliability`, `qa_security`, `qa_drift`, `qa_packages`, `qa_lifecycles`, `qa_incidents`, `qa_governance`. Module `app/backtesting/research_qa.py`. Migrations `0129` through `0140`. Page section "Quality assurance". Tests `tests/test_mission25_*.py`. Docs `docs/mission25/` and the Mission 25 prompt.

Shared, and not in the drop list: `research_datasets`, `research_hypotheses`, `research_approvals`, `backtest_runs`, `backtest_validation_folds`, `backtest_optimization_trials`, `certification_results`, `promotion_requests`, and the paper-release and learning tables from migrations `0093` through `0116`. `app/backtesting/research_lifecycle.py` (Mission 35, `m35-*`) imports `AgentContract` and `ResearchCampaign`. Those imports have to be removed before a drop. Other importers found in this checkout that still count those tables: `paper_release.py`, `platform_acceptance.py`, `project_closure.py`, `release_engineering.py`, `security_acceptance.py`, `zero_trust.py`, `disaster.py`, `learning.py`, `observability.py`, `operational_validation.py`, and `app/api/btbs_read.py`.

CollectionJob 109 is not in the drop list. `deployment/systemd/btis-research.service` stays.

`JOB_ID = 109` in `research_orchestration.py`. `TEMPLATES = "hold_tao,buy_and_hold,momentum,mean_reversion"`. `app/backtesting/learning.py` imports `TEMPLATES`, so a superseded module has to keep that name.

## Draft model settings (not added)

Prompt 5 will add these. They are not in `config/base.yaml` in this slice, and there is no network client.

- `research_agent.enabled` default false
- `research_agent.provider` default `xai`
- `research_agent.api_style` default `responses`
- `research_agent.base_url` default `https://api.x.ai/v1`
- `research_agent.model` placeholder `grok-4.7`
- `research_agent.temperature` default `0`
- `research_agent.max_tokens`, `timeout_seconds`, `connect_timeout_seconds`
- `research_agent.max_calls_per_run` default `6`
- `research_agent.max_retries_per_read` default `1`
- `research_agent.run_deadline_seconds`, `max_tokens_per_run`
- `research_agent.config_version` such as `research-agent-model-v1`

Environment: `BTIS_XAI_API_KEY`, with `XAI_API_KEY` accepted later as an alias. The key is never written into the repo. `app/config/loader.py` already refuses secret-shaped YAML keys. A blank `BTIS_XAI_API_KEY=` line belongs in `.env.example` in Prompt 5, not in this slice.

## Proposed eligibility defaults

Recorded in `research` in `config/base.yaml` as `research-snapshot-v1`. Not measured results.

- Shortlist cap 3
- Minimum reserve 100 TAO, the same number scoring already uses
- Minimum age 7200 blocks (about one day at a 12 second block)
- Maximum round-trip impact 0.05 at a reference size of 1 TAO
- Deregistration risk is a flag, not an exclusion
- Near-bottom count 16, used only when immunity is known. Immunity in the chain-settings file is null, so the flag stays null

## Commands run for this baseline

- `tests/test_research_snapshot.py`, `tests/test_config.py`, `tests/test_screening_boundary.py`, `tests/test_market_screen.py`: passed.
- `tests/test_btas_scoring.py`: the database test skipped because `BTIS_TEST_DATABASE_URL` is unset. The other tests in that file passed.
- Alembic upgrade, downgrade to `0349_pool_lifecycle_index`, and upgrade again on `btis_research_test`. Update and delete on `score_publications` were rejected. Upgrade of `0350` on `btis_migrate_refused` raised before creating the table. `btis_test` was left at `0349_pool_lifecycle_index`.

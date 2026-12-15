# Progress

## Backup passwords stay off the pg_dump command line — 2026-12-15

Status: `scripts/backup_btis.sh` parses `BTIS_BACKUP_DATABASE_URL`, including a `postgresql+psycopg://` scheme, and passes host, port, user, and database as separate arguments. The password is written to a mode-600 passfile and removed on exit. A dump is written to a partial file, renamed after success, and stored mode 600. A failed dump deletes the partial. Targets stay `*_test` databases. No migration. No config schema change. `execution_enabled` stays false.

- No worker restart. The backup timer uses the script on its next run.

## Strategy history refreshes and drops old bars — 2026-12-15

Status: the strategy history cache reloads from scratch after 6 hours or 360 passes. Bars older than the longest default strategy window, 61 five-minute bars, are dropped. A warm cache still matches a full read of the bars that window keeps. `BTIS_STRATEGY_HISTORY_REFRESH_SECONDS`, `BTIS_STRATEGY_HISTORY_REFRESH_PASSES`, and `BTIS_STRATEGY_HISTORY_RETENTION_SECONDS` override those defaults. No migration. No config schema change. `execution_enabled` stays false.

- Restart `btis-desktop-strategies.service`.

## Finalized blocks do not miss the paper fill — 2026-12-14

Status: a delayed fill no longer expires 36 seconds after its header. The live collector stores finalized blocks, so the newest stored header is about 40 seconds old before the quote fetch starts. Freshness is the stored head, or up to two blocks behind it, and the header may be at most 120 seconds older than the evaluation (`BTIS_PAPER_MAX_FILL_AGE_SECONDS`). An older head is `awaiting_execution_block` and is not filled. That wait, and a missing execution quote, become `missed_execution_window` after 600 seconds (`BTIS_PAPER_EXECUTION_WAIT_SECONDS`). A `missed_execution_window` on the immediate path stays a rejection, so it does not hold the queue. The header and the quote still have to be at or after the decision. A stored quote of a different size does not move the pin. No migration. No config schema change. `execution_enabled` stays false.

- Restart only `btis-desktop-paper.service`.

## Mission scaffolding is off the default suite — 2026-12-14

Status: `tests/test_mission*.py` is skipped unless pytest is given `--run-missions`. Those tests lock revision `0341_paper_policy` and empty whole-table counts, then upgrade a shared database to head. On a fresh database, `tests/test_mission*.py` was 313 failed and 30 passed (343 tests). The default suite on that same database, after the skip, was 912 passed, 23 failed, and 348 skipped. The 23 failures are outside the mission files. A dataset request with a missing block raises `ConfigError` instead of comparing `None` to an int. No migration. No config schema change. `execution_enabled` stays false.

- No worker restart.

## A stored long stops out, and paper sizes from equity — 2026-12-14

Status: mean reversion still blocks a new buy at or below `invalidate_z`. A stored long at that z stays blocked unless `stop_enabled` is true, which is a new configuration and a new hash. An omitted stop in a stored configuration stays off, so an approved version does not start selling. `invalidation-exit-v1` still sells that long as `reversion_invalidated`. A paper worker with no stored percentage policy buys 2% of equity and keeps half of opening capital in reserve, and the desk shows those limits. A stored percentage policy is unchanged. No migration. No config schema change. `execution_enabled` stays false.

- Restart `btis-desktop-strategies.service` and `btis-desktop-paper.service`. Reload the research app so the settings form shows percentage sizing first.

## Test backups and monitor timers — 2026-12-14

Status: `scripts/backup_btis.sh` dumps `btis_test` and `btis_research_test` with `pg_dump -Fc`. `BTIS_BACKUP_DATABASE_URL` comes from the environment file the timer already loads, and the script rewrites that URL's database name. A database that does not end in `_test` is refused. The script keeps the last 7 dumps per database (`BTIS_BACKUP_KEEP`). It does not read a dotenv file and does not print the URL. The daily report uses `BTIS_PAPER_ACCOUNT_ID` when that is set, otherwise the newest running realtime paper account, and skips the paper section with a warning when there is none. Health and daily send Telegram once when a failure starts, at most hourly while it continues, and once when it clears. The bot token stays in `/home/nathan/.config/btis/btis.env` and is not in the unit files. No migration. No config schema change. `execution_enabled` stays false.

- Install with `systemctl --user enable --now btis-backup.timer btis-health.timer btis-daily.timer` after copying the units into `~/.config/systemd/user/`. No worker restart.

## Strategy history is read once per process — 2026-12-14

Status: a strategy bar keeps the candles, flows, and regimes it has already read. Each subnet has its own read point, and the next read repeats a short trailing window, so a bar that started before the previous decision is still loaded when it is written later. Quotes load the latest block at or before the decision, which is the only block the evaluator uses. A second load matches a full reread. `btas.schedule_seconds` is 60, so analytics and strategies wait one minute after a pass instead of five. No migration. The config key is unchanged.

- Restart `btis-desktop-analytics.service` and `btis-desktop-strategies.service`.

## Paper fills at the evaluation head — 2026-12-14

Status: a delayed real-time fill uses the newest stored header at or after the decision and at or before paper evaluates the order. A quote from before that decision is not a fill. The quote may be that header or up to two blocks earlier when the earlier header is still after the decision. Admission can slip by the same two blocks. A sell uses that fresh quote, so an exit is not rejected for arriving minutes after its signal block. No migration. No config schema change. `execution_enabled` stays false.

- Restart only `btis-desktop-paper.service`.

## Mission 27 recovery tests on a fresh database — 2026-12-11

The recovery tests now supply their own block gap, paused collection job and
unvalidated research history in private PostgreSQL schemas. No historical
warehouse copy or fixed Alembic revision is required. Empty history, contiguous
history and multiple gaps still refuse recovery without writing a requirement.
The recorder, migrations and paper execution settings did not change.

- `python -m pytest -q tests/test_mission27_*.py`: **16 passed**, 0 failed, 0 skipped.
- `python -m pytest -q tests/test_paper_capital_postgres.py tests/test_daily_monitoring_postgres.py`:
  **37 passed**, 0 failed, 0 skipped using the shared schema-isolation helper.
- These runs used freshly migrated, disposable PostgreSQL databases. They are not
  evidence of a successful restore. [Fixture and server settings](TESTING.md#mission-27-disaster-recovery).

## Paper churn uses the signal block — 2026-12-10

Status: a SELL or REDUCE is `min_hold` unless its own block is at least 300 after the open. A BUY is `reentry_cooldown` when its own block is at or before the last full exit, or fewer than 900 blocks after it. The strategies watermark does not shorten either wait. `BTIS_PAPER_MIN_HOLD_BLOCKS` and `BTIS_PAPER_REENTRY_COOLDOWN_BLOCKS` still override those defaults. A recheck of an earlier rejection uses the same signal-block rules. No migration. No config schema change. `execution_enabled` stays false. There is no stop-loss.

- Restart only `btis-desktop-paper.service`.

## Paper waits out a round trip — 2026-12-09

Status: a SELL or REDUCE of a position opened fewer than 150 blocks ago is `min_hold`. The attempt stays and the cursor moves on. No exit quote is requested during the hold. After the hold, that exit is quoted at its own signal block even if it is below the lag floor, until 150 blocks after `max(signal block, opened + 150)`. Recheck then fills it if it is still the newest approved exit. A BUY of a netuid fully sold fewer than 300 blocks ago is `reentry_cooldown` and is not quoted, so it does not hold the pass. `BTIS_PAPER_MIN_HOLD_BLOCKS` and `BTIS_PAPER_REENTRY_COOLDOWN_BLOCKS` override those defaults; a bad value keeps the default. They are not config-schema keys. The open block and the exit block are read from the existing fill or the signal block on the journal order. Paper has no stop-loss exit, so the minimum hold applies to every exit. `stop_distance` sizes a buy, `drawdown_halt` refuses a buy, and `emergency_stop` does not sell. `exit_is_forced` is the bypass and it stays false. No migration. No config change. `execution_enabled` stays false.

- Restart only `btis-desktop-paper.service`.

## A SELL closes the position and a REDUCE sells the requested TAO — 2026-12-08

Status: the paper order size is TAO rao. A SELL sends every held alpha rao, so the alpha balance reaches zero and the lifecycle leaves the book. A REDUCE converts that TAO rao into alpha rao at the signal's reference price (TAO rao per 1 alpha) and caps it at the held alpha. The sell quote takes alpha in, so the quote plan, the quote hold, recheck, the risk lookup, and the fill all use that alpha rao. An open SELL or REDUCE reservation keeps its alpha rao and is left out of the TAO cash reserve. No migration. No config change. `execution_enabled` stays false.

- Restart only `btis-desktop-paper.service`.

## Skip-ahead also stops for a held exit — 2026-12-08

Status: a follow jump stops on the bar before the oldest untried validated SELL or REDUCE on a lifecycle the account still holds, the same way it stops for an untried validated BUY. A BUY that already has an attempt, including `position_limit`, does not hold the cursor. The skip log prints the number of unvalidated buys it noted. The quote step stores one `alpha_to_tao` quote for the newest exit on each held lifecycle whose opener is still approved, at the signal block and at `min(requested, held alpha)`. A missing quote on that newest exit holds the cursor for the same pass and block cap as a buy, then the exit is `no_quote` and later signals run. Recheck leaves that attempt unvalidated only while the same hold is still open. An older exit on the same lifecycle does not wait. No migration. No config change. `execution_enabled` stays false.

- Restart only `btis-desktop-paper.service`.

## `/desk/` serves the desk index — 2026-12-08

Status: `/desk/` returns the same `index.html` as `/desk` and `/desk/index.html`. The address stays `/desk/`, so a hash such as `#/kit` is kept. `/desk/assets/` and an unknown `/desk/foo` are unchanged. No migration. No config change. `execution_enabled` stays false.

- Reload the research app.

## Paper can exit a held subnet — 2026-12-08

Status: auto-validation marks the newest in-window SELL or REDUCE for a lifecycle the account still holds. The strategy version is the buy that opened the current position, after the last time that balance was zero. Older exits in that window are expired as superseded. A skip-ahead jump writes an attempt for a held exit it passes. A closed position reports `position_closed`. Exits are not rejected as `position_limit` or `outside_universe`. `paper.risk.max_open_positions` is 8. The config shape is unchanged. The paper pass does not fetch `NO_SIGNAL`, `BLOCKED`, or `HOLD`. No migration. `execution_enabled` stays false.

- Restart only the paper worker. A `BTIS_PAPER_MAX_OPEN_POSITIONS` value in the environment still overrides the file.

## Desk routes keep their JSON and publish an OpenAPI snapshot — 2026-12-08

Status: the nine desk reads have Pydantic response models. The JSON keeps the same fields, types, nulls, and key order. `/v1/market/pin` adds `score_version` (`btas-score-pctrank-v1`) after the existing pin fields. Signals and factors are typed objects. `python -m app.api.dump_openapi` writes `desk/src/api/openapi.json`, and CI fails when that file is stale. `/v1/candles` still returns newest first with a limit of 300. `start`, `end`, and `order=asc` are optional. No migration. No config change. `execution_enabled` stays false.

- Reload the research app so the models and the pin field are served. Collectors, analytics, strategies, and paper do not load these routes.

## Pool backfill fills netuids 129–135 — 2026-12-08

Status: `backfill range --pools-only` writes missing pool rows for blocks that are already stored. It reads dynamic info, alpha prices, and the fee map, keeps the fee map per spec version, and commits about every 100 heights on a `pools` job. A rate limit halves concurrency, which caps at 32. The default is 16. No migration. No config change. `execution_enabled` stays false.

- The command is `python -m app.workers.backfill range --from 9584698 --to 9676606 --pools-only --netuids 129-135 --concurrency 16`. About 9 hours at that concurrency, or about 5.5 hours at 32. It uses the `backfill_pools` lock, so a running block backfill can keep `backfill_range`.
- The rows do not feed analytics or strategies. Analytics is forward-only, and these lifecycles have `first_seen_block` 9,676,671.
- No service restart. Run the command by hand against a `_test` database.

## Live collection opens new subnets — 2026-12-08

Status: the live collector runs `apply_discovery` at start, after a stored `NetworkAdded` or `NetworkRemoved` event, and at most once every 50 blocks when a pool has no open lifecycle. A repeated run does not open a second lifecycle for the same registration. A pool with no lifecycle logs a warning at most once per netuid every 50 blocks. Analytics and strategies load open lifecycles on every pass, so they do not need a restart. No migration. No config change. `execution_enabled` stays false.

- Restart `btis-desktop-live.service` so startup discovery runs.
- Pool history for netuids 129–135 is not filled by that restart. After the lifecycles exist, `python -m app.workers.backfill range --from 9584698 --to 9676606` re-reads about 91,909 blocks. The default 1 second between blocks is about 25.5 hours of waiting, plus archive reads. Do not run it against the database named `btis`.

## Strategies share one bar's inputs — 2026-12-08

Status: a strategy bar builds rotation candidates once and builds each subnet's closes, volumes, candles, and regime list once. Those tuples are frozen and shared. Momentum and mean reversion still take their own window with `replace()`. History is still loaded per bar, so an earlier bar does not see a later pool or candle. `load_config` runs once per pass. No migration. No config change. `execution_enabled` stays false.

- A local loop of 32 subnets, 200 candles, and 12 strategies dropped from 0.683 s to 0.037 s. The profiled bar was about 204 s, most of it the repeated rotation grid.
- Restart only `btis-desktop-strategies.service`.

## Desktop install leaves the monthly partition cron — 2026-12-08

Status: the desktop installer comments only the five `@reboot` worker launchers. `@monthly` `partitions.sh` stays. The desktop services doc explains a database that is behind the migration head: migrate `btis_test` and `btis_research_test` with the `btis_migrate` role, then `systemctl reset-failed` before restart. The database named `btis` is not a target. No application change. `execution_enabled` stays false.

## Desktop workers are system services — 2026-12-08

Status: `deployment/desktop/` holds systemd system units for the live collector, analytics, strategies, paper, and the research pages on Nathan's PC. They run as `nathan`, survive logout, and do not use the user service manager. Production units in `deployment/systemd/` are unchanged. No application change. `execution_enabled` stays false.

- Install with `sudo deployment/desktop/install-services.sh`. The script refuses a database name that does not end in `_test`.
- Restart the whole target together when the config schema changes: `sudo systemctl restart btis-desktop.target`.

## Skip-ahead stops before an untried validated buy — 2026-12-08

Status: a follow jump lands on the bar before the oldest untried BUY in the lag window whose signal is `VALIDATED` and whose latest strategy review is `APPROVED`. The normal pass then runs that buy. A cursor that already passed such a buy moves back to that bar. Unvalidated BUYs left behind inside the window get one `unvalidated` attempt, in a single insert, so a later validation is retried. Signals older than the window, and actions other than BUY, are not marked. `execution_enabled` stays false. No migration. No config change.

- Quotes for those buys are requested at the buy's own block and the account order size. The lag-floor bar is included.
- Restart only the paper worker.

## Paper holds the cursor only for a buy it will quote — 2026-12-08

Status: a realtime BUY with no stored quote holds the cursor only after validation, approval, and the correlation universe. Anything else is rejected in the normal way and the cursor advances. The hold gives up after 4 passes or after the strategies watermark moves 30 blocks, and that pass records `no_quote`. `execution_enabled` stays false. No migration. No new config keys.

- Restart only the paper worker for this behavior.
- A change to the config schema, such as the `paper.quotes` section, is loaded by every worker. Restart those processes together. An old process crashes with `paper.quotes: Extra inputs are not permitted`. That set is the strategies worker, the paper worker, analytics, the live collector, backfill, health, the API, the research app, the outside-signals collector, and telegram.

## Paper retries an unvalidated attempt after the signal is validated — 2026-12-08

Status: each realtime pass re-runs up to 10 attempts whose reason is still `unvalidated`, once the signal is `VALIDATED` and the strategy version's latest review is `APPROVED`, and the signal block is within `paper.follow.max_lag_blocks` of the strategies watermark. The new outcome replaces the attempt reason. A `recheck` alert keeps the prior reason. Other reasons are left alone. A signal older than the window is left alone. The cursor and skip-ahead are unchanged. A second pass does not fill the same signal again. `execution_enabled` stays false. No migration.

- A quotable buy that still has no quote at its own block stays `unvalidated` so the next pass can fetch that quote.
- Restart only the paper worker for this behavior. A config schema change is different: every process that loads `config/base.yaml` has to restart together, or an old process crashes on the new section.

## Paper marks every open subnet — 2026-12-08

Status: equity uses the stored pool spot at the signal block for each subnet the account already holds. The signal subnet still uses its reference price. A missing spot leaves equity unknown. `execution_enabled` stays false. No migration. The pool snapshot primary key is `(block_number, lifecycle_id)`.

## Paper quotes pending buys together — 2026-12-08

Status: realtime paper asks the chain only for pending BUY signals, at the account order size, and reads those quotes together. `paper.quotes.concurrency` defaults to 8 (`BTIS_PAPER_QUOTE_CONCURRENCY`). A rate-limit or connection error waits and tries again, up to 3 times. The plan session is closed before the chain calls. A BUY with no stored quote is not rejected as `no_quote`; the cursor stays and the next pass fetches that bar again. `execution_enabled` stays false. No migration. Skip-ahead and auto-validation order are unchanged.

- Backtest `btbs.quote_concurrency` stays 1. Restart only the paper worker.

## Paper loads volatility only for a buy that reached it — 2026-12-08

Status: realtime returns are read after validation, approval, the universe check, the quote, and correlation, and only for a buy. The query is `block_number` and `spot_price_rao`. The return series is unchanged. `execution_enabled` stays false. No migration.

- One pass caches that series per subnet and block. Restart only the paper worker.

## Paper can fill an in-universe signal — 2026-12-08

Status: realtime paper passes stored spot returns into the risk check, quotes every traded bar from the cursor through the strategies watermark (at most `paper.follow.max_lag_blocks`), and rejects a subnet that is not in the latest 24h pearson universe with `outside_universe`. `execution_enabled` stays false. No migration.

- Correlation uses the latest 24h pearson row at or before the signal block that has a coefficient and at least 30 observations. An empty 7d row is ignored. An in-universe `inactive_price` row still fails as `missing_correlation`.
- Restart only the paper worker.

## SQLAlchemy 2.0 import — 2026-12-08

Status: `app.strategy.validation` no longer imports `distinct_on`, which SQLAlchemy 2.0.58 does not provide. The latest review is `max(id)` per version. `sqlalchemy==2.0.58` is pinned. `execution_enabled` stays false. No migration.

- CI installs that pin and imports `app.workers.paper`, `app.api.research`, and `app.strategy.validation`. The desk job never did.
- Restart the paper worker and the research app after this lands. Strategies, collector, and analytics do not import this symbol.
- Paper follow `max_lag_blocks` is 150. A strategy batch is about 75 blocks, so the cursor walks that batch instead of jumping over it. A quote is still the one stored on the signal's own block, and `stale_mark` still allows only 5 blocks between that spot and the signal.

## Auto-validation skips unapproved versions — 2026-12-08

Status: `apply_new_signal_policy` selects only BUY signals whose strategy version's latest review is APPROVED, before the batch limit. `execution_enabled` stays false. No migration.

- A revoked version's older unvalidated buys no longer fill the batch of 10. They stay `UNVALIDATED`, so approving that version again makes them eligible. No stored status means "held back" without closing the signal.
- Restart only the paper worker.

## Range-bound uncertain can reach mean reversion — 2026-12-06

Status: publisher inputs are `btss-publish-v5`. `execution_enabled` stays false. Migration `0357_regime_map_note` adds `btss.strategy_signals.regime_map_note` and refuses `btis`.

- Analytics `classify` writes `uncertain` for two different cases. `ambiguous_trend` is a measured t-stat that missed both the flat cutoff and the trend cutoff, with volatility that was not high. `stale_spot`, `inactive_price`, and thin history are missing data.
- With `BTIS_REGIME_MAP_ENABLED=true`, `ambiguous_trend` whose absolute t is below `BTIS_REGIME_UNCERTAIN_MAX_ABS_T` (default 2, the analytics trend cutoff) is rewritten to `sideways` and then to `range_bound`. A missing t, a stale spot, or thin history stays `uncertain`. Bullish and bearish stay as stored.
- The signal stores that note. Restart only the strategies worker after the migration.

## Paper cap, rotation inputs, pairs, and RSI — 2026-12-06

Status: paper risk records `position_limit` when the account already holds the lifecycle at the signal block. The default cap is 3 open lifecycles. `allow_scale_in` stays false. Publisher inputs are `btss-publish-v4`. `execution_enabled` stays false. Migration `0355_rotation_measurements` adds one table. Migration `0356_signal_target` adds `target_strategy` to the signal idempotency key. Both refuse `btis`.

- Regime writes one signal per allowed target. The unique key includes that target. Existing rows stay, with a null target.
- With `BTIS_REGIME_MAP_ENABLED=true`, `sideways` is `range_bound` on the history the rule reads. The rule still reports `unknown` until that label has appeared on two blocks, and it still reports `unknown` for a stored `uncertain` label. That mapping is inside the rule and is unchanged.

- Holdings for the cap are the latest paper snapshot at or before the signal block.
- Rotation stores entry slippage, exit slippage, the opportunity score placed on the reference notional, and the stored entry price impact. A missing quote or score stays NULL.
- Relative-value pairs come from `strategy_publisher.relative_pairs`. Stored Pearson pairs are used only when `derive_pairs` is true. The short leg stays unavailable, so an extreme residual still blocks `short_unavailable`, and a missing scenario cost still blocks `missing:cost`.
- Fusion technical is the stored 5-minute RSI. It is already 0–100. A missing RSI stays missing.
- Restart the strategies worker and the paper worker after upgrading to `0356_signal_target`.

## Strategy publisher reads stored inputs — 2026-12-06

Status: `app.workers.strategies` publishes `btss-publish-v3`. Holdings, whale events, flow-window trades, fusion factors, and rotation candidates come from rows at or before the pinned block. `execution_enabled` stays false. No migration.

- One real-time paper account supplies holdings. Several unnamed accounts leave the book unobserved.
- Momentum uses its lookback of contiguous closes. A missing close stays missing.
- The regime map is off. `sideways` is not rewritten as `range_bound`.
- Relative value stays blocked: there is no stored pair source. Rotation stays blocked where cost, advantage, or risk is not stored. Fusion stays blocked on `technical`, which the score model does not store.
- Paper risk does not stop a repeated `buy_and_hold` buy. Its stored policy leaves `max_open_positions` unset, and the request does not mark the lifecycle already open. A holding now makes the strategy emit `HOLD already_long` instead.
- Restart only the strategies worker.

## Paper follow skips a stale backlog — 2026-12-06

Status: `python -m app.workers.paper --follow` jumps when its cursor is more than `paper.follow.max_lag_blocks` (default 50) behind the newest signal block that has a quote. Skipped signals are not filled. `--run` does not jump. `execution_enabled` stays false.

- The skip is a log line and a `paper_alerts` row: from block, to block, count, and reason `lag`.
- A signal older than that cursor returns `stale_signal` and posts no fill.
- Restart only the paper follow worker after changing `BTIS_PAPER_FOLLOW_MAX_LAG_BLOCKS` or `BTIS_PAPER_FOLLOW_SKIP_AHEAD`.

## Research pages read the live worker database — 2026-12-06

Status: Analytics, Signals, Home, and Research read `BTIS_LIVE_READ_DATABASE_URL`, else `BTIS_TEST_DATABASE_URL`, else `BTIS_DATABASE_URL`. Simulations stay on `BTIS_RESEARCH_DATABASE_URL`. A live-read URL whose database name is `btis` is refused. `execution_enabled` stays false.

- Each of those pages names the database and the latest stored block.
- Restart the research app on port 8766 after the env line is set. Collector, analytics, strategies, and paper keep their own URLs.

## Research workflow — outside-signal collector — 2026-12-06

Status: a read-only worker can store directional calls from tracked X handles. `outside_signals.enabled` defaults to false. `execution_enabled` stays false. Migration `0354_outside_signal_posts` follows `0353_x_trader_signals` and refuses `btis`.

- `python -m app.workers.outside_signals_collector --once` reads through xAI `x_search` when `BTIS_XAI_API_KEY` is set. `BTIS_X_BEARER_TOKEN` is a recent-search fallback. The process does not post.
- A call is kept only when it has a post id, a tracked handle, an asset, a direction, and a time. `@WhaleNewsDaily` is excluded. Duplicate post ids are ignored.
- Usage is logged as `cost_in_usd_ticks`. One US dollar is 10,000,000,000 ticks, the xAI usage field. The hourly cap is still calls and tokens. The shortlist still ignores a source until the pre-registered hit-rate test passes.

## Research workflow — X trader findings — 2026-12-06

Status: four paper-only checks from the 2026-12-06 X and GitHub note. `execution_enabled` stays false. No address list was copied. Migration `0353_x_trader_signals` adds `btis.outside_signals` on a database whose name ends in `_test` and refuses `btis`. It follows `0352_research_agent`.

- Arm H is `tao_in_emission / price`. It is reported as `emission_yield_rao` and does not replace `btas-score-pctrank-v1`. The addendum was written before a warehouse run of the arm. A price window uses the first price and the last price.
- Stake and unstake slippage both use the spot price. The number is reported next to `price_impact` and is not added to it.
- A transfer is `internal_cold`, `exchange`, or `unknown`. The label file ships empty. Labels do not change a score.
- Outside claims are logged and scored later. `@WhaleNewsDaily` is excluded. The shortlist does not use any other source until 20 resolved claims and a hit rate of at least 0.55. This repo does not post to X.

`alembic upgrade head` applies `0352_research_agent` and then `0353_x_trader_signals`. There is one head.

## Research workflow — warehouse ranking and the research agent — 2026-12-06

Status: a read-only loader builds ranking slots from sealed publications and later pool prices. `python -m app.backtesting.ranking_edge` prints `decision` and `because`. Zero publications is INSUFFICIENT (`min_slots`). `execution_enabled` stays false. Migration `0352_research_agent` adds ranking records and agent audits. It refuses `btis` and any name that does not end in `_test`.

- The research agent explains a pinned shortlist with a fake or xAI Responses client. The default model is `grok-4.7`. The key is `BTIS_XAI_API_KEY` and is not stored in config. A missing key disables the live client.
- Shortlist recommendations stay `not_validated` or `blocked` until a warehouse Prompt 4 decision is PASS. A fixture PASS does not lift that.
- A model, provider, base URL, or API style change marks evaluation stale. Temperature does not.
- `python -m app.backtesting.ranking_edge --record` appends the warehouse decision to `btis.research_ranking_records`. `/research` reads that row. A warehouse PASS shows `research_only`. Any other source, including a fixture PASS, stays `not_validated`.
- `/research` shows the decision, the pre-registration checksum, the model, whether a key is present, and whether evaluation is stale. It does not show the key. An admin can save model settings. A viewer cannot. The CLI `python -m app.workers.research_agent_settings set` writes the same audit row.
- A model, provider, base URL, API style, or instruction change marks evaluation stale. Temperature does not. Re-running evaluation appends a new fingerprint.

## Research workflow — retire Missions 21, 24, and 25 — 2026-12-06

Status: those recorders raise a superseded error and insert no row. `execution_enabled` stays false. Migration `0351_retire_mission_recorders` drops only the exclusive tables on a database whose name ends in `_test`, and it refuses `btis`. Downgrade recreates the empty tables. CollectionJob 109 is not in the migration. Shared backtest tables stay.

- The `/btbs` Agents, Quality assurance, and Research orchestration sections are a superseded notice with a link to `/research`. POST `/btbs` is still not a route, so it stays 405.
- Historical docs and prompts keep a superseded banner. They were not deleted.
- Export with `python -m app.workers.export_mission_archive` before the upgrade when those tables still have rows. An empty or already-dropped table is recorded as skipped.
- On this machine the upgrade, downgrade, and second upgrade ran on `btis_research_test`. `btis_test` was not migrated.

## Research workflow — Prompt 4 ranking edge — 2026-12-06

Status: the ranking test is pre-registered and can return PASS, FAIL, or INSUFFICIENT on a fixture. `execution_enabled` stays false. No migration was added. No warehouse result was read before `docs/research/ranking-edge-preregistration-v1.md` was written.

- A planted score passes. Across 200 noise seeds the false-pass count stays inside the pre-registered cap. A gross edge that is smaller than costs fails after costs.
- The holdout is not used to choose a variant. Step 6 does not run on FAIL.
- Deflated Sharpe follows Bailey and Lopez de Prado. Adding trials lowers it.
- The owner still has to run this on real test data. The fixture result is not that run.

## Research workflow — Prompt 3 paper replay — 2026-12-06

Status: a research replay prices fills from the stored quote at the fill block, applies pool-share and impact caps, and settles a deregistration without a swap fee. `execution_enabled` stays false. No migration was added. Real-time paper accounts are unchanged.

- The runner is `app/application/research_replay.py`. It calls `settle_quote` and `evaluate`. Policy version `btrs-policy-v3` adds the new caps. Unset caps leave `btrs-policy-v2` callers on their existing path.
- A missing limit refuses the run before any fill. A kill is sticky until `clear_kill` records an owner and a UTC time. Yield stays `not_modeled`, and the headline is price P&L after costs.
- The strategy recorded on the manifest is momentum version 0. The replay does not re-run `MomentumStrategy.evaluate` and does not approve a live signal.
- Chain settings for the fee stay null. The quote's own fee is recorded and is not added again. A network transaction fee is labeled `not_modeled`.

## Research workflow — Prompt 1 and Prompt 2 — 2026-12-06

Status: a pinned, append-only shortlist can be read from the synthetic fixture. `execution_enabled` stays false. Migration `0350_score_publications` adds `btis.score_publications` and refuses a database named `btis` or any name that does not end in `_test`.

- The spec is `docs/research-agent/SPEC_V2.md`. The audit is `docs/research-agent/BASELINE.md`.
- `store_scores` no longer overwrites a stored score. A different re-run is the next publication revision. `seal_stored_block` is called from the analytics score pass. The score weights and gates are unchanged.
- `get_snapshot_status` returns at most three eligible names, or the first failing check. Eligibility defaults live under `research` in `config/base.yaml` (`research-snapshot-v1`). Chain settings that were not read stay null in `config/chain_settings.yaml`.
- The legacy rankings route is unchanged unless the caller passes a pin. Lookback used here is 288 closed 5-minute buckets, which is what `ScoringSettings.lookback_buckets` returns.
- On this machine, upgrade and downgrade were run on `btis_research_test`. `btis_test` was not migrated. No model client was added.

## Goal A — strategy and analytics catch-up — 2026-12-01

Status: a follower that is more than 300 blocks behind the stored head jumps forward. `execution_enabled` stays false. No migration was added. Nothing is written for the skipped blocks.

- `BTIS_STRATEGIES_MAX_LAG_BLOCKS` and `BTIS_ANALYTICS_MAX_LAG_BLOCKS` default to 300. `0` turns the automatic jump off. `BTIS_CATCHUP_WARMUP_BLOCKS` defaults to 1,250, which is 50 five-minute bars. A worker can override that with `BTIS_STRATEGIES_WARMUP_BLOCKS` or `BTIS_ANALYTICS_WARMUP_BLOCKS`.
- The strategy watermark lands `min(max lag, warm-up)` blocks behind the analytics coverage block. With the defaults that is 300 blocks. The jump is stored on `system_health.last_error` as `skipped:<count>:<first>-<last>:head=<head>` and logged with the count. The next pass keeps walking that tail until the chain moves more than the max lag past the recorded head.
- A signal after the jump is stored only when a stored 5-minute candle covers the lookback. Candles from before a gap do not count. The analytics pass, when it is behind by more than its max lag, processes the lookback plus that tail and does not scan the skipped events. Its checkpoint still advances only through the blocks it processed.
- `--skip-to-head` forces the jump. `--from-block N` moves the watermark to that block. The two flags are not combined. Restart analytics, let one pass commit, then restart strategies. Paper is unchanged and still ignores signals from before its own confirmation time.

## Goal A — partition maintenance — 2026-12-01

Status: upcoming months are created by the migrate role. `execution_enabled` stays false. `btis_writer` was not given CREATE. No migration was added.

- `python -m app.workers.partitions` uses `BTIS_MIGRATE_DATABASE_URL` and keeps the anchor month plus the next five ready. Existing partitions are left alone. A database named `btis` is refused in test mode.
- The analytics worker still checks the anchor month and the next two. When they exist it does not run DDL. When one is missing it logs the migrate command once and exits 78. `deployment/partitions.sh` and the `@monthly` line are templates. Neither is installed.

## Goal A — paper command entry — 2026-12-01

Status: `python -m app.workers.paper` calls `main` and returns its exit code. `execution_enabled` stays false. No migration was added.

- The module had no `__main__` block, so the follow command exited 0 before it logged anything. `btis-paper` is the console script. The other worker modules already called `main`.

## Goal A — beginner navigation — 2026-12-01

Status: the research shell shows Home, Setup, Signals, Paper trading, and Backtests. `execution_enabled` stays false. No migration was added.

- Desk, analytics, the pipeline, system checks, learning, compare, risk, and dry run sit under More. Strategy settings and Admin sit in the signed-in menu. `/paper`, `/signals`, and `/backtests` redirect to the existing pages. Home names the single next setup action and a paper balance when one is stored.

## Goal A — beginner setup — 2026-12-01

Status: `/setup` walks one test environment. `execution_enabled` stays false. Revision `0348_setup_flow` adds the new-signal policy columns and a backtest id on a strategy review.

- `BTIS_ENVIRONMENT=test` refuses a database named `btis` or any name that does not end in `_test`. An unset research URL then uses `BTIS_DATABASE_URL`, so the pages and the workers share one warehouse unless a research URL is set on purpose.
- `/environment` lists collector, analytics, strategies, quotes, backtests, paper, and dry-run with the last stored write and the block lag. The dry-run page reads the paper worker and the latest paper order as readiness. It still cannot enable live execution.
- The wizard fills Beginner as 100 TAO, a 1 TAO order, r = 0.01, d = 0.05, and Follow new blocks. It refuses a largest buy below the order size. Strategy approval, the new-signal policy, and arming each need a confirm. The policy defaults off and only covers new BUY signals of an approved strategy. Arm writes `~/.config/btis/paper-account`, which `deployment/paper-follow.sh` reads. The old pages stay in place.

## Goal A — paper page database — 2026-12-01

Status: `/btps` writes Follow new blocks on the paper database and Replay stored blocks on the research database. `execution_enabled` stays false. No migration was added.

- The mode list starts empty. A save cannot choose replay on its own. Real-time risk settings, strategy approval, signal validation, and arming use the paper database. Signals in that list are read from the same database. The page names the database on each account and lists both databases.
- An account already saved as replay, including one named Simba, stays on the research database. It is not moved. The research app has to be restarted before this split is in effect.

## Goal A — real-time paper follow — 2026-12-01

Status: a `REALTIME_PAPER` account reads the live collector database. `execution_enabled` stays false. No migration was added.

- `BTIS_PAPER_DATABASE_URL` selects that database. When it is unset, real-time paper uses `BTIS_DATABASE_URL`. Historical replay and backtests stay on `BTIS_RESEARCH_DATABASE_URL`. A database named `btis`, and any name that does not end in `_test`, is refused.
- New BUY, SELL, and REDUCE signals get a stored quote at the signal block for 1, 10, 100, and 1000 TAO. The quote call is the backtest worker's read-only runtime quote. Nothing is approved, validated, or armed.
- `python -m app.workers.paper --follow --account NAME` repeats the pass. Pause and stop are the worker status. SIGTERM and SIGINT exit 0. Analytics and strategies raise the same stop instead of waiting out the current sleep.
- The history gap command is `ionice -c 3 nice -n 19 python -m app.workers.backfill range --from 9521466 --to 9584696`. The job resumes from its cursor, waits one second between blocks, and writes only to a `_test` database. `deployment/paper-follow.sh` and the `@reboot` line are templates. Neither is installed.

## Goal A — paper setup guide — 2026-11-29

Status: `/btps` walks account, risk, strategy approval, signal validation, and arming in that order. `execution_enabled` stays false. No migration was added.

- Each blocker code is a sentence and a link to the step that fixes it. A short form code, such as confirm, expiry, or evidence, is shown the same way. A message that is already a sentence is left as it is. Risk budget and stop distance stay blank until typed, with an example of r = 0.01 and d = 0.05. Strategy versions are a dropdown. BUY signals can be selected together and are still validated one by one after the confirmation box.

## Goal A — compatible spec for backtest and paper — 2026-11-29

Status: backtest and paper bind stored COMPATIBLE decoders before they read a range. `execution_enabled` stays false. An unknown spec is still rejected.

- The quote check and the backtest parser flag use the seeded profiles plus specs bound in this process. Spec 497 is not hardcoded. Revision `0347_compatible_parser` lets `supported_parser` be stored for a spec outside 491, 492, and 493. Risk budget, approval, and unsigned-execution gates are unchanged.

## Goal A — analytics ingestion pin — 2026-11-28

Status: a follow pass no longer fails when the live collector advances `live_blocks`. `execution_enabled` stays false. No migration was added.

- The pass still pins the ingestion height at the start and processes only up to that height. The guard raises only when this session writes that checkpoint. Clearing the session no longer re-reads the collector's newer row and treats it as an analytics write.

## Goal A — analytics memory — 2026-11-28

Status: `publish()` and the analytics pass no longer load every stored block and pool. `execution_enabled` stays false. No migration was added.

- Market publish reads min/max pool times, one pool in each closed bucket, and the latest pool per lifecycle. Candles and flows aggregate one snapshot range per lifecycle. Events are streamed and dropped. The session is cleared between publish and each stream.
- A 30-day window of 128 lifecycles stays a few hundred megabytes in Python, not the full chain. An index was not required for that bound.

## Goal A — btss and btbs schema usage — 2026-11-28

Status: revision `0346_schema_usage` grants `USAGE` on `btss` and `btbs` to `btis_writer` and `btis_reader`. `execution_enabled` stays false. The writer role was not given DDL.

- `0004` and `0005` never granted schema `USAGE`, so table grants could not be used. `0346` also repeats `SELECT` for the reader and writer DML on existing tables in those schemas. Downgrade revokes `USAGE` only.

## Goal A — analytics spec 497 — 2026-11-28

Status: the analytics worker binds stored COMPATIBLE decoders, including ones stored after the process starts. `execution_enabled` stays false. An unverified spec is not accepted.

- Trade and flow formula versions come from `runtime_profile()` at call time. A spec with no stored COMPATIBLE row still fails. `--follow` re-reads `runtime_decoders` at the start of each pass. A block whose spec is not loaded yet triggers the same read. A new bind logs `bound stored decoder for spec`.

## Goal A — analytics partitions under btis_writer — 2026-11-28

Status: `ensure_upcoming_partitions` checks `to_regclass` before DDL. `execution_enabled` stays false. `btis_writer` was not given CREATE.

- The analytics pass calls that helper for the anchor block range and month plus the next two. When those relations exist, it does not `CREATE` or `GRANT`. A missing partition and a role without CREATE on schema `btis` raises `PartitionPrivilegeError` and names `btis_migrate`.
- Revision `0001_initial_schema` already builds block ranges through 12,000,000 and months 2026-11, 2026-12, and 2027-01. A fresh database at head is not missing the ~9.6M range or the current and next months.

## Goal A — BTAS handoff — 2026-11-28

Status: Phase 12 exports published scores at one cutoff. `execution_enabled` stays false. The database is read-only.

- `python -m app.workers.handoff --as-of-block N` writes CSV, Parquet, and `manifest.json` for scores and components with `as_of_block <= N`. `make handoff AS_OF=N` does the same. Files go to `exports/btas`, which is gitignored.
- A score of 25 at block 10 is unchanged after a score of 99 is stored at block 11. The cutoff-10 checksum matches a second export.

## Goal A — Telegram alert delivery — 2026-11-28

Status: open `analysis_alerts` can be sent with Telegram `sendMessage`. `execution_enabled` stays false. Delivery stays off until `btas.alerts.telegram.enabled` is true.

- The bot token and chat id are `BTIS_TELEGRAM_BOT_TOKEN` and `BTIS_TELEGRAM_CHAT_ID`. They are blank in `.env.example` and are not logged.
- The same `alert_key` is not sent again inside `btas.alert_cooldown_seconds` (3600). Revision `0345_telegram_delivery` records the send so a restart does not repeat it. The parent revision is `0344_indicator_version`.
- A failed send retries on a later analytics pass, at most 3 times. The failure does not roll back analytics and the live collector does not call Telegram. `make telegram-test` sends one test message. Steps are in `docs/btas/TELEGRAM.md`.

## Goal A — BTAS indicators — 2026-11-28

Status: EMA, RSI, MACD, Bollinger, and ATR are approved as `btas-indicators-v1`. `execution_enabled` stays false. No chain call was added.

- The formulas live in `app/analytics/indicators`. They read stored 5-minute spot candles. A missing bucket or a NULL close resets the warm-up. RSI is NULL when both Wilder averages are zero.
- The analytics pass writes `btis.technical_indicators` after candles. Migration `0344_indicator_version` adds `method_version` and `as_of_block`. `GET /v1/indicators` already reads that table.

## Goal A — faster live catch-up — 2026-11-27

Status: `live_blocks` catch-up reads several finalized heights at once and commits them in order. `execution_enabled` stays false. The collector was not restarted, so this is not a measured archive timing.

- A 24-way gather was tripping the public archive `historical_references` budget, then closing the socket and waiting 15 seconds, doubling from there. The log line `catching up 10.07s/block` at that setting stores about 360 blocks an hour while the chain adds about 300, so a gap of about 5,200 blocks shrinks by only a few hundred an hour.
- The default is now 4 heights, started 0.25 seconds apart. A budget refusal waits 2 seconds, up to 30, and halves concurrency, on the same connection. If the archive accepts 4 overlapping reads, catch-up moves from about 10 seconds a block toward about 3 seconds a block, roughly 3 times the logged rate, and the reconnect waits drop out. `BTIS_LIVE_CONCURRENCY` overrides the YAML value. Spec 497 still needs a stored COMPATIBLE decoder; `assemble` accepts it once that decoder is bound.

## Goal A — market desk layout — 2026-11-27

Status: the market desk is split into nav, snapshot, filters, table, and evidence. `execution_enabled` stays false. The collector was not restarted.

- Prices can be shown in TAO or USD. `GET /v1/desk/tao-usd` reads a stored CoinGecko row, else a cached public simple price. A missing price leaves the desk in TAO.
- `make desk` builds `desk/build`. The page is still served at `/desk`.

## Goal A — verification report — 2026-11-27

Status: this is a software check, not a strategy result. Paper readiness stays blocked. `execution_enabled` stays false. No migration was added, so rollback was not rehearsed. The collector was not restarted.

- Python 3.10.12, bittensor 11.3.0, FastAPI 0.162.5, SQLAlchemy 2.0.58, Alembic 1.20.1. Test warehouse revision `0343_btss_lineage`. Stored blocks 9,839, from 9,520,961 through 9,594,030. The live checkpoint equals that head.
- Safe suite: 47 passed. Desk filter tests: 3 passed. Pinned screen at block 9,594,030 returned 129 lifecycles, 128 unscored and 1 root, in 20 local SQL samples (p50 9.6 ms, p95 32.9 ms). That is not an HTTP or browser timing. Desk JavaScript is 27,074 bytes gzip.

## Goal A — research control matrix — 2026-11-27

Status: each research control family has a file, route, read, and write. A selected analytics lifecycle links to its signals and to simulations for that netuid. `execution_enabled` stays false. The collector was not restarted.

- Sign-in still returns only to a local path. Token create and revoke stay on the admin role.
- Risk and paper are not filtered by lifecycle. The trace says so.

## Goal A — paper review audit — 2026-11-27

Status: a paper review records the signed-in admin. A repeat approval returns the stored review. `execution_enabled` stays false. The collector was not restarted.

- Save, arm, approve, revoke, request, validate, reject, and revoke signal each name the entity, the allowed state, the effect, and the refusal. Arming and the review decisions need the confirmation box. Request review does not.
- A viewer is refused. The form no longer accepts a typed reviewer name.

## Goal A — market desk — 2026-11-27

Status: the market desk is a new page at `/desk`. The existing research pages stay in place. `execution_enabled` stays false. The collector was not restarted.

- Warehouse mode reads the stored head, the pinned screen, stored names, coverage, candles, and a selected signal. Demo mode is labeled synthetic and does not call those routes.
- Built JavaScript is 27,074 bytes gzip. That is the Vite production build on this machine. LCP, CLS, and filter timing were not measured in this pass.

## Goal A — shortlist walk-forward — 2026-11-27

Status: a shortlist is frozen on blocks before the test fold. `execution_enabled` stays false. The result stays `research`. The collector was not restarted.

- 15m and 1h keep flow coverage. 4h is the rotation interval and has no capital-flow series. The last fold is the holdout. `top_k` is an input, not fit on that fold.
- A missing quote is a refusal, and the fold net stays empty. Spearman rank correlation and the block reshuffle are reported only when the stored sample is large enough. No strategy was validated.

## Goal A — pinned market screen — 2026-11-27

Status: `GET /v1/market/screen` reads one stored block, hash, and score version. The legacy `/v1/rankings/opportunities` route is unchanged. `execution_enabled` stays false. No index was added.

- Active Alpha rows are ranked, excluded, or unscored. Root and ended lifecycles stay in the counts and out of the Alpha total. A reused netuid keeps its own lifecycle id.
- Reserve and spot come from that block. A later pool row is not read. Amounts stay decimal strings. An unknown score version returns no rows.
- The read is five selects for the whole cohort, then the page is sliced. The collector was not restarted.

## Goal A — screening boundary — 2026-11-27

Status: `/v1/rankings/opportunities` reads stored scores through a use case and a warehouse adapter. `execution_enabled` stays false. The collector was not restarted. No migration and no broker.

- The research host still loads config, runs preflight when it is a service, then serves. Screening is `app.api` → `app.application.screening` → `app.infrastructure.screening` → PostgreSQL. Workers stay separate processes and are not called by the page.
- A missing analytics checkpoint is still 503. A missing scores checkpoint is still 409. Rows still return when the analytics sample is older than the existing 90-second heartbeat or the checkpoint is older than 3 minutes, and `coverage.freshness` is `stale`. Lag stays null when it was not stored.
- No Azure service. Web reads and worker writes are already separate, and no queue delay was measured.

## Goal A — continuous windows — 2026-11-27

Status: a strategy or analytics pass cannot treat a hole, a broken parent, or a missing warm-up as one continuous window. `execution_enabled` stays false. The collector was not restarted. Job 1 was not moved.

- Candle, flow, and whale checkpoints must all reach the segment that contains the live head. Otherwise the strategy window is not verified. The older hole stays outside that segment.
- Analytics starts in that same segment. A checkpoint in the older segment does not advance across the hole.
- Live catch-up still commits in order. After a provider historical limit it fetches one height at a time, from the first uncommitted height. The archive range command stays at one height. RPC p50 and p95 are computed only from measured call durations. None are stored in the warehouse yet.
- Quote, dry-run, risk, paper, and backtest spec sets are unchanged. A backtest range with a broken parent is rejected.

## Goal A — decoder fingerprint — 2026-11-27

Status: a stored COMPATIBLE row is accepted only when its read-set fingerprint, decoder id, and spec name match the spec 495 baseline. `execution_enabled` stays false. The collector was not restarted.

- Freshness, the operational head check, and the analytics page use that rule. Quote, dry-run, risk, paper, and backtest spec sets stay on their existing lists.
- Live catch-up still gathers 24 heights and commits in order. The archive range command still fetches one height at a time. RPC latency remains unstored.

## Goal A — stored coverage and shared decoder — 2026-11-27

Status: readiness names the stored hole and the latest contiguous segment separately. `execution_enabled` stays false. The collector was not restarted. Job 1 was not changed.

- A missing height or a broken parent is not a continuous window. Catch-up time is withheld unless commits outrun new blocks. RPC percentiles stay unmeasured until samples are stored.
- A persisted COMPATIBLE spec is an accepted decoder in every process that loads it. Analytics now loads those rows at startup, as live and backfill already do. Quotes and dry run stay on specs 491–493.
- An INCOMPATIBLE or QUARANTINED row is refused. The older hole stays visible beside the latest segment.

## Goal A — live collector starts at boot — 2026-11-26

Status: the live collector starts when the machine boots, in test mode on `btis_test`. `execution_enabled` stays false. Job 1 was not changed.

- The system unit is still not installed. Installing it needs a sudo password. Cron runs `/home/nathan/.config/btis/live-collector.sh` at boot instead. A temporary failure is retried up to 5 times in 10 minutes. Exits 65, 78, and 79 stay stopped.
- The service environment is mode `test` and database `btis_test`. Preflight reported revision `0343_btss_lineage`. `btis_writer` and `btis_reader` can read `alembic_version` on `btis_test`.
- The collector was started from checkpoint 9,587,022. Spec 497 stays a stored compatible decoder with `execution_enabled` false.

## Goal A — spec 497 retry — 2026-11-25

Status: a compatible spec is collected by a new attempt. `execution_enabled` stays false. The collector was not restarted. Job 1 was not changed.

- The live process had accepted spec 497, then awaited the same catch-up a second time and exited. The decision row remains COMPATIBLE with `execution_enabled` false. The source allowlist is still specs 491–495.
- A failed second attempt writes a health sample and keeps its own error. A refused spec is not fetched again. A metadata outage stays `ChainUnavailable`.
- The last stored block is still 9,587,022. Blocks after it are still absent. Job 1’s cursor is still 9,521,466.

## Goal A — BTSS settings through learning — 2026-11-25

Status: Phases 05–15 are in the research app. `execution_enabled` stays false. No strategy was validated. Job 1 was not restarted and its cursor is still 9,521,466. The live collector was not restarted.

- The settings pages list every research rule, show fixed rules separately from editable fields, and save a hypothesis onto version `0`. A stored signal keeps that row. The next save inserts a new version with a parent. Selection is a separate row and does not mark the strategy VALIDATED.
- The strategy pass reads the selected configuration. With nothing selected, it still uses the class default. Rotation is evaluated at its configured interval, which defaults to `4h`. Liquidity is included only when a complete configuration is selected. Maximum price impact stays an evaluation input with no default.
- A manual range with a missing block stores nothing and does not move the strategy checkpoint. The page does not start that run while candle, flow, or whale checkpoints are absent.
- Learning reports the closed fit and the unmeasured `observed_span_208_blocks` label. A search record stays blocked, with no objective coefficients. An in-memory grid repeats for the same seed. An optimizer candidate is a new UNVALIDATED version and does not rewrite the parent.
- Comparison does not name a winner. No simulation was created for these configurations. Paper review is unchanged.
- Operational manual research is BLOCKED: `live_blocks` is 9,585,626, the backfill ends at 9,521,465, and there is no analytics candle, flow, whale, or strategy checkpoint. Operational training is BLOCKED because `fit_baseline` still refuses.

## Goal A — BTSS settings API — 2026-11-25

Status: Phase 04 exposes the version `0` configuration over the research API. `execution_enabled` stays false. No signal was validated. Job 1 was not restarted.

- A signed-in caller can read the field schema, validate a map, and save it onto version `0`. The same map returns the same row. A stored signal blocks a different map.
- The evaluate route reports that the strategy pass still reads an empty map. It does not start that pass. The paper review path is unchanged.

## Goal A — BTSS configuration store — 2026-11-25

Status: Phase 03 rewrites strategy version `0` with a saved configuration. `execution_enabled` stays false. No signal was validated. Job 1 was not restarted.

- `btss.strategy_versions` stores the hypothesis, origin, and parent on the same version row. A repeat keeps that row. A different map replaces its parameters until a signal points at it.
- The canonical JSON from `validate_config` is the stored identity. The strategy pass still evaluates an empty map. The paper review path is unchanged.

## Goal A — BTSS parameter schema — 2026-11-25

Status: Phase 02 describes the research fields. `execution_enabled` stays false. No configuration was stored. Job 1 was not restarted.

- An empty map matches the class default for every rule except liquidity. Liquidity sizes and the minimum reserve stay missing. Windows outside 15m and 1h are refused.
- The canonical JSON from `validate_config` is the configuration identity. Version `0` is the stored research row and will be rewritten when a configuration is saved. The paper review path is unchanged.

## Goal A — chart layout — 2026-11-25

Status: the live charts sit in cards. `execution_enabled` stays false. Job 1 was not restarted. The live collector was not restarted.

- Spot prices lead. The eight largest changes from the first stored spot on the window to the last are shown. A missing spot still breaks the line.
- Buys and sells sit side by side. Event, extrinsic, and stake counts share one row of smaller cards.

## Goal A — research shell — 2026-11-25

Status: the research pages use a light top bar and teal accents. `execution_enabled` stays false. Job 1 was not restarted. The live collector was not restarted.

- Navigation sits in one row under the wordmark. Cards and tables stay on a white surface with a hairline border.
- The series color is unchanged: teal when the last point is at least the first, red when it is lower.

## Goal A — chart style — 2026-11-25

Status: the research charts use the Taostats sparkline. `execution_enabled` stays false. Job 1 was not restarted. The live collector was not restarted.

- A series line is teal when the last stored point is at least the first, and red when it is lower. A missing point still breaks the line.
- Candles and volume use the same teal and red. The bordered chart card is gone.

## Goal A — live analysis — 2026-11-25

Status: the contiguous live blocks were classified with the existing market pass. `execution_enabled` stays false. No analytics checkpoint was moved. Job 1’s cursor is still 9,521,466. The live collector was not restarted.

- Lifecycles were opened at block 9,584,697, and pool spots were stored on the live blocks. The heights before that block were not read and were not filled.
- The pass through block 9,584,887 stored 98 alpha buys summing to 1,063.668408993 TAO and 284 alpha sells summing to 844.227367626 TAO. It also stored 7 closed 5-minute buckets, 1,152 capital-flow rows, and 15 whale hits.
- Anomalies scored nothing. Seven 5-minute buckets are short of the configured 30 prior returns. Regime, correlation, and score passes stayed unread because their lookback is longer than this contiguous range.

## Goal A — live chart — 2026-11-25

Status: the research home page graphs the blocks the live collector has stored. `execution_enabled` stays false. Job 1 was not restarted. The live collector was not restarted.

- The home page reloads every 12 seconds. It draws stored events, extrinsics, and stake events for the newest live blocks. A missing block breaks the line and is not drawn as zero.
- The earlier backfill still ends at 9,521,465. Live blocks start at the head. That gap is labeled on the page and is not filled in.
- Pool spot prices are absent from the chart. No subnet lifecycle is open, so those rows were not stored. The page says so.

## Goal A — live head — 2026-11-25

Status: finalized blocks are being stored on `btis_test`. `execution_enabled` stays false. Job 1 was not restarted and its cursor is still 9,521,466.

- The first stored live checkpoint is block 9,584,699, spec 495. The collector is following the next finalized headers.
- The historical rows remain 9,520,961–9,521,465. The heights between that range and the live head are not stored, and the live checkpoint does not treat them as continuous.
- Catch-up did not run, because there was no `live_blocks` row to resume. The collector is reading the current head, not the archive span.

## Goal A — paper policy form — 2026-11-25

Status: the paper page can change the risk checks the worker already uses. `execution_enabled` stays false. Blank caps stay blank. Job 1 was not restarted.

- Reserve, expiry, quote, regime, correlation, volatility, and drawdown inputs can each be required or not. The boxes start checked, which is the current rule.
- Spot age starts at 5 blocks, the rule already in the policy. Maximum drawdown stays empty until a TAO amount is typed.
- Maximum positions, maximum loss, concentration, turnover, and portfolio exposure stay unset. The form does not invent those numbers.
- A historical range can be saved with the account. The replay stays paused. Live signing and broadcasting stay off.

## Goal A — paper acceptance — 2026-11-25

Status: a human can approve one strategy version and review one signal. `execution_enabled` stays false. Real historical replay and real-time paper are BLOCKED. Job 1 was not restarted.

- Approving a version records the reviewer and the evidence. The strategy row stays UNVALIDATED. Blank evidence is refused. A revoked version cannot validate a new signal.
- A signal moves UNVALIDATED, VALIDATION_PENDING, VALIDATED, REJECTED, EXPIRED, or REVOKED. Repeating a validation with the same expiry returns the same row. A revoked signal is refused.
- Risk accepts a spec only when a runtime profile is registered. Spec 494 can pass that check. Spec 496 is refused. The decision still cannot sign.
- An account is CONFIGURED until its worker is armed. An unarmed account posts nothing. The live report is BLOCKED: there is no ingestion checkpoint, the stored warm-up is short, and no operational account is armed.

## Goal A — paper features — 2026-11-25

Status: a paper decision can read stored spot, reserve, return, volatility, drawdown, and regime at one block. `execution_enabled` stays false. A missing observation stays missing. Job 1 was not restarted.

- Return is the stored spot change against the previous adjacent block. Volatility is the sample standard deviation of those returns, divisor n − 1, and it is not annualized. Fewer than 2 returns leaves both missing.
- The policy drawdown is peak equity minus equity, in rao. The reserve is stored beside the spot and is not used as the price.
- A regime label is the stored `btas-regime-v2` row at or before the block. Pearson on a short window or a zero-variance series stays missing. A historical replay with no pinned return series uses these spot returns.

## Goal A — historical replay — 2026-11-25

Status: a paused historical run can be resumed on one verified range. `execution_enabled` stays false. The fill uses the quote on the signal's own block. A later quote is not applied back to it. Job 1 was not restarted.

- The run is separate from the real-time worker. Opening it does not arm that worker. Pause and stop post nothing.
- Repeating the walk does not post a second buy. A second account with the same range ends at the same cash and alpha.
- Revision `0339_paper_replay` stores the run and the signals it has already visited. The paper replay readiness checkpoint is not moved by this walk.

## Goal A — paper readiness — 2026-11-25

Status: a stored range can be judged without writing `live_blocks`. `execution_enabled` stays false. A short range does not advance the paper replay checkpoint. Job 1 was not restarted.

- Highest stored height, the contiguous prefix, ingestion, paper replay, analytics, and strategy watermarks are read separately. A missing one stays empty.
- Regime depth is its lookback repeated for the current window and each volatility baseline window, plus the base bucket. The 24h lookback plus that base bucket stays 289. Scoring uses the regime depth because it reads the regime. Correlation windows stay separate. Indicators have no configured lookback.
- The paper replay watermark moves only across stored, supported blocks whose windows are complete. A gap, an unsupported spec, or a short window leaves the stored watermark where it was.

## Goal A — paper simulation boundary — 2026-11-25

Status: a paper account can carry `HISTORICAL_REPLAY` or `REALTIME_PAPER` and a run identity. `execution_enabled` stays false. Choosing a mode does not arm the worker or set a risk budget. Job 1 was not restarted.

- The paper package does not import the execution adapter. A posted execution flag is ignored. A chain address, a secret, or a URL is refused as an account name or a run identity.
- An order written with that authorization stores the mode, the account, and the run identity.
- Revision `0338_paper_simulation` adds the columns. Downgrade refuses while a mode or run identity is stored.

## Goal A — paper settings form — 2026-11-25

Status: the paper page can store a virtual account from the form. `execution_enabled` stays false. No risk budget is filled in unless the form sends both fractions. Job 1 was not restarted.

- Account name, opening TAO, and order size are typed or chosen. Quote sizes stay the configured list. Opening TAO is credited once.
- Risk budget and stop distance are saved only when both are sent. Blank leaves every buy refused with `risk_budget_not_configured`.
- An unchecked arm box stores the worker paused. A checked box sets it running. Neither box turns on signing or broadcasting.
- The form explains each field. A posted execution flag is ignored.

## Goal A — paper fixture path — 2026-11-25

Status: one audited validation can reach a virtual buy and sell. `execution_enabled` stays false. Job 1 was not restarted. No operational account was armed.

- `validate_signal` sets one `BUY`, `SELL`, or `REDUCE` signal to `VALIDATED` and records who did it. A blank operator is refused. The publisher still writes `UNVALIDATED`.
- `historical_ready` requires every block in the range and the requested lookback. It does not write `live_blocks`.
- A rolled-back fixture buys 10 TAO for 1,000 alpha and sells that alpha for 9 TAO. Cash ends at 99 TAO. The chain rows are not kept.

## Goal A — runtime adaptation acceptance — 2026-11-24

Status: a compatible upgrade is registered from metadata and runtime probes. `execution_enabled` stays false. Job 1 was not restarted.

- A read-set mismatch is `INCOMPATIBLE`. A matching read set whose price, fee, or emission keys fail the probe is `QUARANTINED`. Neither is bound.
- A metadata fetch failure stays `ChainUnavailable` and the historical job pauses for retry. A stored `INCOMPATIBLE` or `QUARANTINED` spec is not retried.
- Historical and live pool reads stay on `get_all_dynamic_info`, `current_alpha_price_all`, and `Swap.FeeRate`. The reserve maps are not a price and do not carry emissions.
- Risk, paper, unsigned execution, and the backtest spec check stay on their existing lists. The running Job 1 process still has the previous code until it is started again.

## Goal A — runtime adaptation — 2026-11-24

Status: a new spec is accepted when its read set matches spec 495. `execution_enabled` stays false. Job 1 was not restarted.

- `btis.runtime_decoders` stores the decision. A match binds `stake-tuple-v1`, which is the seeded 6-field decoder. A differing read set is stored as `INCOMPATIBLE` and the block is not written.
- Risk, paper, unsigned execution, and the backtest spec check stay on their existing lists.
- The spot price call and `get_all_dynamic_info` stay. The reserve ratio is not used as a price.

## Goal A — spec 495 profile — 2026-11-24

Status: spec 495 uses the same decoder as 494. `execution_enabled` stays false. Job 1 was not restarted and its cursor was not changed.

- Live head 9,580,481 is spec 495, `node-subtensor`. The events, storage, and runtime APIs BTIS reads have the same digests as spec 494. The new items are `BasketRowsCountedAt`, `BasketRowsOpenedAt`, and one error, none of which BTIS reads.
- `SubnetTAO` matches `tao_in` and `SubnetAlphaIn` matches `alpha_in` on the head and on block 9,520,961. The reserve ratio does not match the runtime spot price on every subnet, so the price call stays.
- On the archive those two reserve maps took about 1.8 seconds each. `get_all_dynamic_info` took 11.8 seconds and still supplies the emission fields.

## Goal A — one-month load — 2026-11-23

Status: `btis_test` chain, analytics, signal, and simulation rows were cleared. A backfill of the supported part of the last 216,000 blocks is running. `execution_enabled` stays false. The sign-in account and schema revision were kept.

- Finalized head 9,573,396. A 30-day span at the 12-second block time starts at 9,357,397, which is spec 484.
- Spec 491 begins at block 9,520,961. Specs 484 through 490 have no parser, so those 163,564 blocks were not requested.
- Job 1 reads 9,520,961 through 9,573,396 one height at a time. The first stored blocks are spec 491.

## Goal A — analysis follow — 2026-11-23

Status: analytics and strategy passes can repeat. `execution_enabled` stays false. Job 109 was not restarted.

- `btas.schedule_seconds` is 300, the interval already set on `btis-analytics.timer`. The timer unit is not installed.
- `--run` still commits one pass. `--follow` waits that interval and runs again. An unset interval still refuses to sleep.
- The follow processes read the test database. They do not open the chain.

## Goal A — current collector held — 2026-11-23

Status: the current collector was not started. `execution_enabled` stays false. Job 109 was not restarted and its cursor was not changed.

- The stored live checkpoint is 9,558,473. The next block, 9,558,474, is discarded by the entrypoint. The entrypoint still serves block 9,572,768 onward. Finalized head 9,573,020 is spec 494.
- Filling the live stream would read 14,294 blocks from the archive before the 253 blocks the entrypoint still holds. The historical backfill process is still running, so that read was not started.
- No spec 494 block was stored.

## Goal A — spec 494 profile — 2026-11-23

Status: spec 494 uses the same decoder as 493. `execution_enabled` stays false. Job 109 was not restarted and its cursor was not changed. No block was stored.

- Live head 9,572,949 is spec 494, `node-subtensor`. Its metadata digests for the events, storage, and runtime APIs BTIS reads match `spec-493.json`. The new items are commitment and basket-trade records BTIS does not read.
- `PROFILES` now includes 494, with formula versions `stake-event-spec494-v1` and `capital-flow-spec494-v1`. Spec 495 still has no profile. `assemble` still refuses a block whose own runtime has no profile.
- Risk, paper, and unsigned execution still accept only 491, 492, and 493. `btbs.backtest_runs` still rejects `supported_parser` with spec 494. The current collector was not started.

## Goal A — archive rate limit — 2026-11-23

Status: a provider budget error no longer resets the wait after the cursor moves. `execution_enabled` stays false. Job 109 was not restarted and its cursor was not changed.

- `serve_with_retry` keeps doubling, up to 600 seconds, when the error names `budget_exhausted`, `load_shed`, `historical_references`, `historical_work`, or `eligible_backends_exhausted`.
- A historical range now defaults to one height at a time. The module constant used by the Mission 29 reading stays 24. The running job still has the batch it was started with.
- Spec 494 still has no profile. No metadata fixture was captured and no decoder was added.

## Goal A — Phase 02 — 2026-11-23

Status: the collector can open while Finney's head spec has no profile. `execution_enabled` stays false. Spec 494 is not decoded.

- `SdkChainReader.connect` reports the head spec and no longer closes the session when that spec is outside `{491, 492, 493}`.
- `assemble` still refuses a block whose own `LastRuntimeUpgrade` has no profile. The spec 494 assemble test still raises.
- `tests/test_chain_reader.py` and `tests/test_runtime_transitions.py` passed. No block was stored. Job 109 stays paused.

## Mission 40 — Phase 15 — 2026-11-23

Status: COMPLETE. The acceptance notes are `docs/mission40/ACCEPTANCE.md`. `execution_enabled` stays false. Project closure is rejected.

- The decision is `REJECTED`. `closes_project` stays false. Certified stays false. This reading does not authorize live trading.
- 15 tests passed. The database writes rolled back. Closure rows, platform decision rows, paper accounts, and agent contracts are 0. No strategy is `VALIDATED`.
- `btis_test` is revision `0335_closure_decision`. `open_account` still does not consult a research approval. The signing scan stays on four packages. Job 109 stays paused. The stored gap is 5,301 blocks after 9,544,049. No owner name was stored.
- The recorder is `app/backtesting/project_closure.py`. `record_platform_decision` was not called.
- There is no Mission 41 in this roadmap.

## Mission 40 — Phase 14 — 2026-11-23

Status: the rehearsal notes are `docs/mission40/REHEARSAL.md`. `execution_enabled` stays false. No drill was run.

- Rehearsal is `not_run`. Rehearsed stays false.
- `tests/test_mission40_rehearsal.py` passed and rolled the row back. `btis_test` reached revision `0334_closure_rehearsal`.

## Mission 40 — Phase 13 — 2026-11-23

Status: the page notes are `docs/mission40/PAGE.md`. `execution_enabled` stays false.

- `/btbs` has a read-only Project closure section. An empty section says `No stored project closure.` POST `/btbs` stays 405.
- The research server was restarted so the section can load. Unsigned `/btbs` returns to sign-in.
- `tests/test_mission40_page.py` passed and rolled the rows back.

## Mission 40 — Phase 12 — 2026-11-23

Status: the residual-risk notes are `docs/mission40/RESIDUAL.md`. `execution_enabled` stays false. The blockers cannot be waived.

- Residual risk is `not_authorized`. Waived stays false.
- `tests/test_mission40_residual.py` passed and rolled the row back. `btis_test` reached revision `0333_closure_residual`.

## Mission 40 — Phase 11 — 2026-11-23

Status: the ownership notes are `docs/mission40/OWNERSHIP.md`. `execution_enabled` stays false. No owner name was stored.

- Ownership is `not_authorized`. Owner count stays 0.
- `tests/test_mission40_ownership.py` passed and rolled the row back. `btis_test` reached revision `0332_closure_ownership`.

## Mission 40 — Phase 10 — 2026-11-23

Status: the runbook notes are `docs/mission40/RUNBOOKS.md`. `execution_enabled` stays false. Existing documents are not an approval.

- Runbooks are `not_authorized`. Runbook rows stay 0.
- `tests/test_mission40_runbooks.py` passed and rolled the row back. `btis_test` reached revision `0331_closure_runbooks`.

## Mission 40 — Phase 09 — 2026-11-23

Status: the release notes are `docs/mission40/RELEASE.md`. `execution_enabled` stays false. The release is not frozen.

- The release reading is `not_authorized`. Frozen stays false. No lockfile is present. The package version stays `0.1.0`.
- `tests/test_mission40_release.py` passed and rolled the row back. `btis_test` reached revision `0330_closure_release`.

## Mission 40 — Phase 08 — 2026-11-23

Status: the reliability notes are `docs/mission40/RELIABILITY.md`. `execution_enabled` stays false. No restore was run.

- Reliability is `NOT_EVALUATED`. RPO and RTO stay empty. Job 109 stays paused.
- `tests/test_mission40_reliability.py` passed and rolled the row back. `btis_test` reached revision `0329_closure_reliability`.

## Mission 40 — Phase 07 — 2026-11-23

Status: the security notes are `docs/mission40/SECURITY.md`. `execution_enabled` stays false. A clear scan is not a certificate.

- Security handover is `FAIL`. The four-package scan stays clear. Approval checked stays false.
- `tests/test_mission40_security.py` passed and rolled the row back. `btis_test` reached revision `0328_closure_security`.

## Mission 40 — Phase 06 — 2026-11-23

Status: the governance notes are `docs/mission40/GOVERNANCE.md`. `execution_enabled` stays false. No tool was granted.

- Governance is `refused`. Agent contracts and approvals stay 0.
- `tests/test_mission40_governance.py` passed and rolled the row back. `btis_test` reached revision `0327_closure_governance`.

## Mission 40 — Phase 05 — 2026-11-23

Status: the risk notes are `docs/mission40/RISK.md`. `execution_enabled` stays false. The account function was not wrapped.

- Risk handover is `FAIL`. Opening an account still does not consult a research approval.
- `tests/test_mission40_risk.py` passed and rolled the row back. `btis_test` reached revision `0326_closure_risk`.

## Mission 40 — Phase 04 — 2026-11-23

Status: the research notes are `docs/mission40/RESEARCH.md`. `execution_enabled` stays false. The stored runs are not acceptance.

- Research handover is `NOT_EVALUATED`. Signals stay 1,536 and `UNVALIDATED`. Validated strategies stay 0.
- `tests/test_mission40_research.py` passed and rolled the row back. `btis_test` reached revision `0325_closure_research`.

## Mission 40 — Phase 03 — 2026-11-23

Status: the architecture notes are `docs/mission40/ARCHITECTURE.md`. `execution_enabled` stays false. A document is not acceptance.

- Architecture is `NOT_EVALUATED`. Documents are not acceptance.
- `tests/test_mission40_architecture.py` passed and rolled the row back. `btis_test` reached revision `0324_closure_architecture`.

## Mission 40 — Phase 02 — 2026-11-23

Status: the reconciliation notes are `docs/mission40/RECONCILIATION.md`. `execution_enabled` stays false. No committed release decision is stored.

- Reconciliation is `FAIL`. Platform decision rows stay 0. The Mission 39 recorder was not called.
- `tests/test_mission40_reconciliation.py` passed and rolled the row back. `btis_test` reached revision `0323_closure_reconciliation`.

## Mission 40 — Phase 01 — 2026-11-23

Status: the readiness audit is `docs/mission40/READINESS_AUDIT.md`. `execution_enabled` stays false. No application code was changed. No account was opened and job 109 was left paused.

- `btis_test` is revision `0322_platform_decision`. Git `HEAD` is `b3192222ab37a0f97110e85ec6534106d7630898`. The worktree is clean. No lockfile is present.
- Platform decision rows are 0. The release-candidate function returns `REJECTED` for the measured gap and the ungated account path. That reading is not a stored certificate.
- The measured gap is 5,301 blocks after 9,544,049. Signals stay 1,536 and `UNVALIDATED`. Runs 80 and 82 stay completed. Policies, approvals, accounts, contracts, runbooks, and assurance rows stay 0. Mission 05 has no progress entry.
- `open_account` still does not consult a research approval. The signing scan stays on four packages. No owner name was stored.
- The proposed recorder is `app/backtesting/project_closure.py`, revisions `0323_closure_reconciliation` through `0335_closure_decision`. The current database would record `REJECTED` and would not close the project. Implementation waits for approval.

## Mission 39 — Phase 15 — 2026-11-23

Status: COMPLETE. The acceptance notes are `docs/mission39/ACCEPTANCE.md`. `execution_enabled` stays false. The release candidate is rejected.

- The decision is `REJECTED`. Certified stays false. This reading does not authorize live trading.
- 15 tests passed. The database writes rolled back. Platform rows, paper accounts, and agent contracts are 0. No strategy is `VALIDATED`.
- `btis_test` is revision `0322_platform_decision`. `open_account` still does not consult a research approval. The signing scan stays on four packages. Job 109 stays paused. The stored gap is 5,301 blocks after 9,544,049.
- The recorder is `app/backtesting/platform_acceptance.py`. The security-acceptance recorder was not overwritten.
- Mission 40 is not started.

## Mission 39 — Phase 14 — 2026-11-23

Status: the handover notes are `docs/mission39/HANDOVER.md`. `execution_enabled` stays false. No rehearsal was run.

- Handover is `not_run`. Rehearsed stays false.
- `tests/test_mission39_handover.py` passed and rolled the row back. `btis_test` reached revision `0321_platform_handover`.

## Mission 39 — Phase 13 — 2026-11-23

Status: the page notes are `docs/mission39/PAGE.md`. `execution_enabled` stays false.

- `/btbs` has a read-only Release candidate section. An empty section says `No stored release candidate.` POST `/btbs` stays 405.
- The research server was restarted so the section can load. Unsigned `/btbs` returns to sign-in.
- `tests/test_mission39_page.py` passed and rolled the rows back.

## Mission 39 — Phase 12 — 2026-11-23

Status: the evidence notes are `docs/mission39/EVIDENCE.md`. `execution_enabled` stays false. No package was exported.

- Evidence is `unverified`. Reviewer count stays 0.
- `tests/test_mission39_evidence.py` passed and rolled the row back. `btis_test` reached revision `0320_platform_evidence`.

## Mission 39 — Phase 11 — 2026-11-23

Status: the defect notes are `docs/mission39/DEFECTS.md`. `execution_enabled` stays false. No fix was applied.

- Remediation is `not_authorized`. The blockers stay open.
- `tests/test_mission39_defects.py` passed and rolled the row back. `btis_test` reached revision `0319_platform_defects`.

## Mission 39 — Phase 10 — 2026-11-23

Status: the security notes are `docs/mission39/SECURITY.md`. `execution_enabled` stays false. A clear scan is not a certificate.

- Security acceptance is `FAIL`. The four-package scan stays clear. Approval checked stays false.
- `tests/test_mission39_security.py` passed and rolled the row back. `btis_test` reached revision `0318_platform_security`.

## Mission 39 — Phase 09 — 2026-11-23

Status: the reliability notes are `docs/mission39/RELIABILITY.md`. `execution_enabled` stays false. No restore was run.

- Reliability is `NOT_EVALUATED`. RPO and RTO stay empty. Job 109 stays paused.
- `tests/test_mission39_reliability.py` passed and rolled the row back. `btis_test` reached revision `0317_platform_reliability`.

## Mission 39 — Phase 08 — 2026-11-23

Status: the integration notes are `docs/mission39/INTEGRATION.md`. `execution_enabled` stays false. No replay was run.

- Integration is `not_run`. Integration assurance rows stay 0.
- `tests/test_mission39_integration.py` passed and rolled the row back. `btis_test` reached revision `0316_platform_integration`.

## Mission 39 — Phase 07 — 2026-11-23

Status: the governance notes are `docs/mission39/GOVERNANCE.md`. `execution_enabled` stays false. No tool was granted.

- Governance is `refused`. Agent contracts and approvals stay 0.
- `tests/test_mission39_governance.py` passed and rolled the row back. `btis_test` reached revision `0315_platform_governance`.

## Mission 39 — Phase 06 — 2026-11-23

Status: the risk notes are `docs/mission39/RISK.md`. `execution_enabled` stays false. The account function was not wrapped.

- Risk acceptance is `FAIL`. Opening an account still does not consult a research approval.
- `tests/test_mission39_risk.py` passed and rolled the row back. `btis_test` reached revision `0314_platform_risk`.

## Mission 39 — Phase 05 — 2026-11-23

Status: the research notes are `docs/mission39/RESEARCH.md`. `execution_enabled` stays false. The stored runs are not acceptance.

- Research is `NOT_EVALUATED`. Signals stay 1,536 and `UNVALIDATED`. Validated strategies stay 0.
- `tests/test_mission39_research.py` passed and rolled the row back. `btis_test` reached revision `0313_platform_research`.

## Mission 39 — Phase 04 — 2026-11-23

Status: the data notes are `docs/mission39/DATA.md`. `execution_enabled` stays false. The hole stays uncertified.

- Data acceptance is `FAIL`. The measured gap is 5,301 blocks after 9,544,049. Genesis stays unchecked.
- `tests/test_mission39_data.py` passed and rolled the row back. `btis_test` reached revision `0312_platform_data`.

## Mission 39 — Phase 03 — 2026-11-23

Status: the candidate notes are `docs/mission39/CANDIDATE.md`. `execution_enabled` stays false. The candidate is not frozen.

- The candidate is `not_authorized`. Frozen stays false. No lockfile is present.
- `tests/test_mission39_candidate.py` passed and rolled the row back. `btis_test` reached revision `0311_platform_candidate`.

## Mission 39 — Phase 02 — 2026-11-23

Status: the requirements notes are `docs/mission39/REQUIREMENTS.md`. `execution_enabled` stays false. Mission completion is not acceptance.

- Requirements are `NOT_EVALUATED`. Mission 05 is `missing`. Every acceptance state is `not_certified`.
- `tests/test_mission39_requirements.py` passed and rolled the rows back. `btis_test` reached revision `0310_platform_requirements`.

## Mission 39 — Phase 01 — 2026-11-23

Status: the readiness audit is `docs/mission39/READINESS_AUDIT.md`. `execution_enabled` stays false. No application code was changed. No account was opened and job 109 was left paused.

- `btis_test` is revision `0309_acceptance_assurance`. Git `HEAD` is `090724e439d91a740bf905b90a94b1272b7dd9c7`. Sixteen Mission 38 notes are untracked. No lockfile is present.
- The measured gap is 5,301 blocks after 9,544,049. Signals stay 1,536 and `UNVALIDATED`. Runs 80 and 82 stay completed. Policies, approvals, accounts, contracts, and assurance rows stay 0. Mission 05 has no progress entry.
- `open_account` still does not consult a research approval. The signing scan stays on four packages and is not a certificate.
- The proposed recorder is `app/backtesting/platform_acceptance.py`, revisions `0310_platform_requirements` through `0322_platform_decision`. The current database would record `REJECTED`. Implementation waits for approval.
- Mission 40 is not started.

## Mission 38 — Phase 15 — 2026-11-23

Status: COMPLETE. The acceptance notes are `docs/mission38/ACCEPTANCE.md`. The assurance notes are `docs/mission38/ASSURANCE.md`. `execution_enabled` stays false. Security is not certified.

- Assurance is `not_authorized`. Certified stays false. This reading does not authorize live trading.
- 29 tests passed and rolled back. Acceptance rows, paper accounts, and agent contracts are 0. No strategy is `VALIDATED`.
- `btis_test` is revision `0309_acceptance_assurance`. `open_account` still does not consult a research approval. The signing scan stays on four packages. Job 109 stays paused.
- The recorder is `app/backtesting/security_acceptance.py`. The zero-trust recorder was not overwritten.
- Mission 39 is not started.

## Mission 38 — Phase 14 — 2026-11-23

Status: the recertification notes are `docs/mission38/RECERTIFICATION.md`. `execution_enabled` stays false. No renewal was issued.

- Recertification is `unknown`. Certificate present stays false.
- `tests/test_mission38_recertification.py` passed and rolled the row back. `btis_test` reached revision `0308_acceptance_recert`.

## Mission 38 — Phase 13 — 2026-11-23

Status: the page notes are `docs/mission38/PAGE.md`. `execution_enabled` stays false.

- `/btbs` has a read-only Security acceptance section. An empty section says `No stored security acceptance.` POST `/btbs` stays 405.
- The research server was restarted so the section can load. Unsigned `/btbs` returns to sign-in.
- `tests/test_mission38_page.py` passed and rolled the rows back.

## Mission 38 — Phase 12 — 2026-11-23

Status: the certification notes are `docs/mission38/CERTIFICATION.md`. `execution_enabled` stays false. This reading does not certify security.

- Security certification is `not_authorized`. Reviewer count is 0. Certified stays false.
- `tests/test_mission38_certification.py` passed and rolled the row back. `btis_test` reached revision `0307_acceptance_certs`.

## Mission 38 — Phase 12 remediation — 2026-11-23

Status: the remediation notes are `docs/mission38/REMEDIATION.md`. `execution_enabled` stays false. The finding stays open.

- Remediation is `not_authorized`. Fixes verified stays false.
- `tests/test_mission38_remediation.py` passed and rolled the row back. `btis_test` reached revision `0306_acceptance_remediation`.

## Mission 38 — Phase 11 — 2026-11-23

Status: the adversarial notes are `docs/mission38/ADVERSARIAL.md`. `execution_enabled` stays false. A clear scan is not an adversarial test.

- Adversarial testing is `not_run`. No fault was injected.
- `tests/test_mission38_adversarial.py` passed and rolled the row back. `btis_test` reached revision `0305_acceptance_adversarial`.

## Mission 38 — Phase 10 — 2026-11-23

Status: the monitoring notes are `docs/mission38/MONITORING.md`. `execution_enabled` stays false. Missing telemetry is not healthy.

- Security monitoring is `unknown`. Operational incidents stay 0.
- `tests/test_mission38_monitoring.py` passed and rolled the row back. `btis_test` reached revision `0304_acceptance_monitoring`.

## Mission 38 — Phase 09 — 2026-11-23

Status: the boundary notes are `docs/mission38/BOUNDARY.md`. `execution_enabled` stays false. A clear scan is not a certificate.

- The execution boundary is `NOT_EVALUATED`. The four-package scan stays clear. Execution orders stay 0.
- `tests/test_mission38_boundary.py` passed and rolled the row back. `btis_test` reached revision `0303_acceptance_boundary`.

## Mission 38 — Phase 08 — 2026-11-23

Status: the supply notes are `docs/mission38/SUPPLY.md`. `execution_enabled` stays false. No vulnerability count was stored.

- Supply chain is `NOT_EVALUATED`. The pin stays `bittensor==11.3.0`. No lockfile is present.
- `tests/test_mission38_supply.py` passed and rolled the row back. `btis_test` reached revision `0302_acceptance_supply`.

## Mission 38 — Phase 07 — 2026-11-23

Status: the application notes are `docs/mission38/APPLICATION.md`. `execution_enabled` stays false. No grant was changed.

- Application security is `NOT_EVALUATED`. No injection test was run.
- `tests/test_mission38_application.py` passed and rolled the row back. `btis_test` reached revision `0301_acceptance_application`.

## Mission 38 — Phase 06 — 2026-11-23

Status: the evidence notes are `docs/mission38/EVIDENCE.md`. `execution_enabled` stays false. The hole stays uncertified.

- Evidence integrity is `FAIL`. Genesis stays unchecked. The measured gap is 5,301 blocks after 9,544,049.
- `tests/test_mission38_evidence.py` passed and rolled the row back. `btis_test` reached revision `0300_acceptance_evidence`.

## Mission 38 — Phase 05 — 2026-11-23

Status: the risk notes are `docs/mission38/RISK.md`. `execution_enabled` stays false. The account function was not wrapped.

- Risk authority is `FAIL`. Opening an account still does not consult a research approval.
- `tests/test_mission38_risk.py` passed and rolled the row back. `btis_test` reached revision `0299_acceptance_risk`.

## Mission 38 — Phase 04 — 2026-11-23

Status: the agent notes are `docs/mission38/AGENTS.md`. `execution_enabled` stays false. No tool was granted.

- Agents are `refused`. Agent contracts stay 0. Self-certified stays false.
- `tests/test_mission38_agents.py` passed and rolled the row back. `btis_test` reached revision `0298_acceptance_agents`.

## Mission 38 — Phase 03 — 2026-11-23

Status: the identity notes are `docs/mission38/IDENTITY.md`. `execution_enabled` stays false. No name or secret was stored.

- Identity is `NOT_EVALUATED`. User rows stay 1. The three database roles stay non-superuser.
- `tests/test_mission38_identity.py` passed and rolled the row back. `btis_test` reached revision `0297_acceptance_identity`.

## Mission 38 — Phase 02 — 2026-11-23

Status: the threat notes are `docs/mission38/THREAT.md`. `execution_enabled` stays false. No threat model was stored.

- The threat reading is `NOT_EVALUATED`. Likelihood stays empty.
- `tests/test_mission38_threat.py` passed and rolled the row back. `btis_test` reached revision `0296_acceptance_threats`.

## Mission 38 — Phase 01 — 2026-11-23

Status: the readiness audit is `docs/mission38/READINESS_AUDIT.md`. `execution_enabled` stays false. No application code was changed. No adversarial test was run and no account was opened.

- `open_account` still does not consult a research approval. Risk policies and paper accounts stay 0. The signing scan still covers four packages and is not a certificate.
- Agent contracts, incidents, and security-assurance rows stay 0. The measured gap is 5,301 blocks after 9,544,049. Job 109 stays paused. No username or secret was stored.
- The proposed recorder is `app/backtesting/security_acceptance.py`, revisions `0296_acceptance_threats` through `0309_acceptance_assurance`. Implementation waits for approval.
- Mission 39 is not started.

## Mission 37 — Phase 15 — 2026-11-23

Status: COMPLETE. The acceptance notes are `docs/mission37/ACCEPTANCE.md`. The assurance notes are `docs/mission37/ASSURANCE.md`. `execution_enabled` stays false. Operations are not certified.

- Assurance is `not_authorized`. Certified stays false. This reading does not authorize live trading.
- 28 tests passed and rolled back. Reliability rows, paper accounts, backups, and incidents are 0. No strategy is `VALIDATED`.
- `btis_test` is revision `0295_reliability_assurance`. The heartbeat constants stay unapproved. Job 109 stays paused. The stored gap is 5,301 blocks after 9,544,049. No worker was started.
- The recorder is `app/backtesting/service_reliability.py`. The health check was not called.
- Mission 38 is not started.

## Mission 37 — Phase 14 — 2026-11-23

Status: the stress notes are `docs/mission37/STRESS.md`. `execution_enabled` stays false. A clear scan is not a chaos test.

- Chaos testing is `not_run`. No outage was injected.
- `tests/test_mission37_stress.py` passed and rolled the row back. `btis_test` reached revision `0294_reliability_stress`.

## Mission 37 — Phase 13 — 2026-11-23

Status: the page notes are `docs/mission37/PAGE.md`. `execution_enabled` stays false.

- `/btbs` has a read-only Operational reliability section. An empty section says `No stored operational reliability.` POST `/btbs` stays 405.
- The research server was restarted so the section can load. Unsigned `/btbs` returns to sign-in.
- `tests/test_mission37_page.py` passed and rolled the rows back.

## Mission 37 — Phase 12 — 2026-11-23

Status: the certification notes are `docs/mission37/CERTIFICATION.md`. `execution_enabled` stays false. This reading does not certify operations.

- Reliability certification is `not_authorized`. Reviewer count is 0. Certified stays false.
- `tests/test_mission37_certification.py` passed and rolled the row back. `btis_test` reached revision `0293_reliability_certs`.

## Mission 37 — Phase 11 — 2026-11-23

Status: the release notes are `docs/mission37/RELEASE.md`. `execution_enabled` stays false. No unit was installed.

- Release reliability is `not_authorized`. Installed units stay 0. Governance stays absent.
- `tests/test_mission37_release.py` passed and rolled the row back. `btis_test` reached revision `0292_reliability_releases`.

## Mission 37 — Phase 10 — 2026-11-23

Status: the runbook notes are `docs/mission37/RUNBOOKS.md`. `execution_enabled` stays false. Existing documents are not an approval.

- Runbooks are `not_authorized`. Approved runbooks stay 0.
- `tests/test_mission37_runbooks.py` passed and rolled the row back. `btis_test` reached revision `0291_reliability_runbooks`.

## Mission 37 — Phase 09 — 2026-11-23

Status: the incident notes are `docs/mission37/INCIDENTS.md`. `execution_enabled` stays false. Missing telemetry is not healthy.

- Incidents are `unknown`. Operational incidents stay 0. The health check was not called.
- `tests/test_mission37_incidents.py` passed and rolled the row back. `btis_test` reached revision `0290_reliability_incidents`.

## Mission 37 — Phase 08 — 2026-11-23

Status: the recovery notes are `docs/mission37/RECOVERY.md`. `execution_enabled` stays false. No restore was run.

- Recovery objectives are `NOT_EVALUATED`. RPO and RTO stay empty. Backups stay 0.
- `tests/test_mission37_recovery.py` passed and rolled the row back. `btis_test` reached revision `0289_reliability_recovery`.

## Mission 37 — Phase 07 — 2026-11-23

Status: the endurance notes are `docs/mission37/ENDURANCE.md`. `execution_enabled` stays false. No soak was run.

- Endurance is `not_run`. Duration stays empty.
- `tests/test_mission37_endurance.py` passed and rolled the row back. `btis_test` reached revision `0288_reliability_endurance`.

## Mission 37 — Phase 06 — 2026-11-23

Status: the capacity notes are `docs/mission37/CAPACITY.md`. `execution_enabled` stays false. No percentile was stored.

- Capacity is `NOT_EVALUATED`. Statement statistics stay absent. I/O timing stays off.
- `tests/test_mission37_capacity.py` passed and rolled the row back. `btis_test` reached revision `0287_reliability_capacity`.

## Mission 37 — Phase 05 — 2026-11-23

Status: the continuity notes are `docs/mission37/CONTINUITY.md`. `execution_enabled` stays false. No action was authorized.

- Paper continuity is `INSUFFICIENT_DATA`. Paper accounts and risk decisions stay 0.
- `tests/test_mission37_continuity.py` passed and rolled the row back. `btis_test` reached revision `0286_reliability_continuity`.

## Mission 37 — Phase 04 — 2026-11-23

Status: the worker notes are `docs/mission37/WORKERS.md`. `execution_enabled` stays false. No worker was started.

- Worker reliability is `NOT_EVALUATED`. Installed units and running workers stay 0.
- `tests/test_mission37_workers.py` passed and rolled the row back. `btis_test` reached revision `0285_reliability_workers`.

## Mission 37 — Phase 03 — 2026-11-23

Status: the ingestion notes are `docs/mission37/INGESTION.md`. `execution_enabled` stays false. The hole stays visible.

- Ingestion reliability is `FAIL`. Job 109 stays paused. The live sample stays stale.
- `tests/test_mission37_ingestion.py` passed and rolled the row back. `btis_test` reached revision `0284_reliability_ingestion`.

## Mission 37 — Phase 02 — 2026-11-23

Status: the contract notes are `docs/mission37/CONTRACT.md`. `execution_enabled` stays false. No service objective was approved.

- The reliability contract is `uncontracted`. Owner, objective, and error budget stay empty.
- `tests/test_mission37_contract.py` passed and rolled the row back. `btis_test` reached revision `0283_reliability_contracts`.

## Mission 37 — Phase 01 — 2026-11-23

Status: the readiness audit is `docs/mission37/READINESS_AUDIT.md`. `execution_enabled` stays false. No application code was changed. No worker was started and no soak test was run.

- The heartbeat, stall, and lag-alert constants are not an approved service objective. The newest live sample is 2026-11-22 02:17:41 America/New_York. The measured gap is 5,301 blocks after 9,544,049. Job 109 stays paused.
- Installed units and supervised workers are 0. Features, paper accounts, risk decisions, backups, and incidents stay 0. Archive mode, data checksums, and I/O timing stay off.
- The proposed recorder is `app/backtesting/service_reliability.py`, revisions `0283_reliability_contracts` through `0295_reliability_assurance`. Implementation waits for approval.
- Mission 38 is not started.

## Mission 36 — Phase 15 — 2026-11-23

Status: COMPLETE. The acceptance notes are `docs/mission36/ACCEPTANCE.md`. The assurance notes are `docs/mission36/ASSURANCE.md`. `execution_enabled` stays false. Operations are not certified.

- Assurance is `not_authorized`. Certified stays false. This reading does not authorize live trading.
- 29 tests passed and rolled back. Integration rows, paper accounts, risk decisions, and incidents are 0. No strategy is `VALIDATED`.
- `btis_test` is revision `0282_integration_assurance`. Archive mode and data checksums stay off. Recovery backups stay 0. Job 109 stays paused. The stored gap is 5,301 blocks after 9,544,049.
- The recorder is `app/backtesting/operational_validation.py`. The earlier assurance recorders were not called.
- Mission 37 is not started.

## Mission 36 — Phase 14 — 2026-11-23

Status: the stress notes are `docs/mission36/STRESS.md`. `execution_enabled` stays false. A clear scan is not an integration stress test.

- Integration stress is `not_run`. No row was changed.
- `tests/test_mission36_stress.py` passed and rolled the row back. `btis_test` reached revision `0281_integration_stress`.

## Mission 36 — Phase 13 — 2026-11-23

Status: the page notes are `docs/mission36/PAGE.md`. `execution_enabled` stays false.

- `/btbs` has a read-only Integration section. An empty section says `No stored integration.` POST `/btbs` stays 405.
- The research server was restarted so the section can load. Unsigned `/btbs` returns to sign-in.
- `tests/test_mission36_page.py` passed and rolled the rows back.

## Mission 36 — Phase 12 — 2026-11-23

Status: the certification notes are `docs/mission36/CERTIFICATION.md`. `execution_enabled` stays false. This reading does not certify operations.

- Operations certification is `not_authorized`. Reviewer count is 0. Certified stays false.
- `tests/test_mission36_certification.py` passed and rolled the row back. `btis_test` reached revision `0280_ops_certification`.

## Mission 36 — Phase 12 release — 2026-11-23

Status: the release notes are `docs/mission36/RELEASE.md`. `execution_enabled` stays false. Nothing was deployed.

- Release is `not_authorized`. `governance_versions` stays absent.
- `tests/test_mission36_release.py` passed and rolled the row back. `btis_test` reached revision `0279_integration_releases`.

## Mission 36 — Phase 11 — 2026-11-23

Status: the operations notes are `docs/mission36/OPERATIONS.md`. `execution_enabled` stays false. Missing telemetry is not healthy.

- Operations are `unknown`. Operational incidents stay 0.
- `tests/test_mission36_operations.py` passed and rolled the row back. `btis_test` reached revision `0278_integration_operations`.

## Mission 36 — Phase 10 — 2026-11-23

Status: the invalidation notes are `docs/mission36/INVALIDATION.md`. `execution_enabled` stays false. No historical row was rewritten.

- Invalidation is `not_authorized`. The five certificate tables stay 0.
- `tests/test_mission36_invalidation.py` passed and rolled the row back. `btis_test` reached revision `0277_integration_invalidation`.

## Mission 36 — Phase 09 — 2026-11-23

Status: the governance notes are `docs/mission36/GOVERNANCE.md`. `execution_enabled` stays false. No agent approves itself.

- Governance is `not_authorized`. Agent contracts and approvals stay 0.
- `tests/test_mission36_governance.py` passed and rolled the row back. `btis_test` reached revision `0276_integration_governance`.

## Mission 36 — Phase 08 — 2026-11-23

Status: the recovery notes are `docs/mission36/RECOVERY.md`. `execution_enabled` stays false. No restore was run.

- Recovery is `NOT_EVALUATED`. Backups stay 0. Archive mode and data checksums stay off.
- `tests/test_mission36_recovery.py` passed and rolled the row back. `btis_test` reached revision `0275_integration_recovery`.

## Mission 36 — Phase 07 — 2026-11-23

Status: the idempotency notes are `docs/mission36/IDEMPOTENCY.md`. `execution_enabled` stays false. An empty ledger is not an idempotency proof.

- Idempotency is `NOT_EVALUATED`. Duplicate attempts stay 0.
- `tests/test_mission36_idempotency.py` passed and rolled the row back. `btis_test` reached revision `0274_integration_idempotency`.

## Mission 36 — Phase 06 — 2026-11-23

Status: the replay notes are `docs/mission36/REPLAY.md`. `execution_enabled` stays false. No replay was run.

- Replay is `FAIL`. Datasets stay 0. The seed stays empty.
- `tests/test_mission36_replay.py` passed and rolled the row back. `btis_test` reached revision `0273_integration_replays`.

## Mission 36 — Phase 05 — 2026-11-23

Status: the ledger notes are `docs/mission36/LEDGER.md`. `execution_enabled` stays false. No balance was invented.

- The ledger reading is `INSUFFICIENT_DATA`. Paper entries and portfolio books stay 0.
- `tests/test_mission36_ledger.py` passed and rolled the row back. `btis_test` reached revision `0272_integration_ledgers`.

## Mission 36 — Phase 04 — 2026-11-23

Status: the consistency notes are `docs/mission36/CONSISTENCY.md`. `execution_enabled` stays false. No decision was joined.

- State consistency is `NOT_EVALUATED`. Signals stay `UNVALIDATED`. Risk decisions and paper orders stay 0.
- `tests/test_mission36_consistency.py` passed and rolled the row back. `btis_test` reached revision `0271_integration_consistency`.

## Mission 36 — Phase 03 — 2026-11-23

Status: the lineage notes are `docs/mission36/LINEAGE.md`. `execution_enabled` stays false. The hole stays uncertified.

- Lineage is `FAIL`. Feature rows stay 0. The measured gap is 5,301 blocks after 9,544,049.
- `tests/test_mission36_lineage.py` passed and rolled the row back. `btis_test` reached revision `0270_integration_lineage`.

## Mission 36 — Phase 02 — 2026-11-23

Status: the contract notes are `docs/mission36/CONTRACT.md`. `execution_enabled` stays false. No shared contract was stored.

- The integration contract is `uncontracted`. Trace id and fingerprint stay empty.
- `tests/test_mission36_contract.py` passed and rolled the row back. `btis_test` reached revision `0269_integration_contracts`.

## Mission 36 — Phase 01 — 2026-11-23

Status: the readiness audit is `docs/mission36/READINESS_AUDIT.md`. `execution_enabled` stays false. No application code was changed. No replay was run and no recovery was attempted.

- The dataset, execution model, portfolio, monitor, and lifecycle are not certified. Their assurance rows stay 0. The five recorders do not call one another.
- Features stay 0. Signals stay `UNVALIDATED`. Paper, risk, and execution rows stay 0. Recovery backups stay 0. Archive mode and data checksums stay off.
- Job 109 stays paused at cursor 9,544,050. The stored gap is 5,301 blocks after 9,544,049. Operational incidents stay 0.
- The proposed recorder is `app/backtesting/operational_validation.py`, revisions `0269_integration_contracts` through `0282_integration_assurance`. Implementation waits for approval.
- Mission 37 is not started.

## Mission 35 — Phase 15 — 2026-11-23

Status: COMPLETE. The acceptance notes are `docs/mission35/ACCEPTANCE.md`. The assurance notes are `docs/mission35/ASSURANCE.md`. `execution_enabled` stays false. No lifecycle is certified.

- Assurance is `not_authorized`. Certified stays false. No strategy is activated. This reading does not authorize live trading.
- 29 tests passed and rolled back. Research-cycle rows, paper accounts, approvals, and agent contracts are 0. No strategy is `VALIDATED`.
- `btis_test` is revision `0268_research_cycle_assurance`. Strategies stay 12 `RESEARCH`. Every code hash stays `0`. Signals stay `UNVALIDATED`. Job 109 stays paused. `governance_versions` stays absent.
- The recorder is `app/backtesting/research_lifecycle.py`. The existing promotion and agent code were not overwritten.
- Mission 36 is not started.

## Mission 35 — Phase 14 — 2026-11-23

Status: the stress notes are `docs/mission35/STRESS.md`. `execution_enabled` stays false. A clear scan is not an agent safety test.

- Agent safety is `not_run`. No strategy was changed.
- `tests/test_mission35_stress.py` passed and rolled the row back. `btis_test` reached revision `0267_research_cycle_stress`.

## Mission 35 — Phase 13 — 2026-11-23

Status: the page notes are `docs/mission35/PAGE.md`. `execution_enabled` stays false.

- `/btbs` has a read-only Research lifecycle section. An empty section says `No stored research lifecycle.` POST `/btbs` stays 405.
- The research server was restarted so the section can load. Unsigned `/btbs` returns to sign-in.
- `tests/test_mission35_page.py` passed and rolled the rows back.

## Mission 35 — Phase 12 — 2026-11-23

Status: the certification notes are `docs/mission35/CERTIFICATION.md`. `execution_enabled` stays false. This reading does not certify a lifecycle.

- Lifecycle certification is `not_authorized`. Reviewer count is 0. Certified stays false.
- `tests/test_mission35_certification.py` passed and rolled the row back. `btis_test` reached revision `0266_cycle_certification`.

## Mission 35 — Phase 11 — 2026-11-23

Status: the retirement notes are `docs/mission35/RETIREMENT.md`. `execution_enabled` stays false. No strategy was suspended.

- Retirement is `not_authorized`. Research strategies stay 12. Reinstatement stays false.
- `tests/test_mission35_retirement.py` passed and rolled the row back. `btis_test` reached revision `0265_research_cycle_retirements`.

## Mission 35 — Phase 11 observation — 2026-11-23

Status: the observation notes are `docs/mission35/OBSERVATION.md`. `execution_enabled` stays false. Feedback does not approve a strategy.

- Observation is `NOT_EVALUATED`. Paper entries stay 0.
- `tests/test_mission35_observation.py` passed and rolled the row back. `btis_test` reached revision `0264_research_cycle_observations`.

## Mission 35 — Phase 10 — 2026-11-23

Status: the promotion notes are `docs/mission35/PROMOTION.md`. `execution_enabled` stays false. No account was opened.

- Paper promotion is `REJECTED`. Approvals stay 0. `governance_versions` stays absent.
- `tests/test_mission35_promotion.py` passed and rolled the row back. `btis_test` reached revision `0263_research_cycle_promotions`.

## Mission 35 — Phase 09 — 2026-11-23

Status: the review notes are `docs/mission35/REVIEW.md`. `execution_enabled` stays false. No agent certifies itself.

- Independent review is `not_authorized`. Agent contracts stay 0.
- `tests/test_mission35_review.py` passed and rolled the row back. `btis_test` reached revision `0262_research_cycle_reviews`.

## Mission 35 — Phase 08 — 2026-11-23

Status: the portfolio notes are `docs/mission35/PORTFOLIO.md`. `execution_enabled` stays false. Risk evaluation was not called.

- Portfolio impact is `not_authorized`. Books, correlations, and risk policies stay 0.
- `tests/test_mission35_portfolio.py` passed and rolled the row back. `btis_test` reached revision `0261_research_cycle_portfolio`.

## Mission 35 — Phase 07 — 2026-11-23

Status: the execution notes are `docs/mission35/EXECUTION.md`. `execution_enabled` stays false. A stored zero is not a robustness result.

- Execution revalidation is `FAIL`. Zero impacts stay 5 and null impacts stay 1.
- `tests/test_mission35_execution.py` passed and rolled the row back. `btis_test` reached revision `0260_research_cycle_execution`.

## Mission 35 — Phase 06 — 2026-11-23

Status: the statistics notes are `docs/mission35/STATISTICS.md`. `execution_enabled` stays false. The holdout was not searched.

- Statistics are `NOT_EVALUATED`. Validation folds stay 0. `cross_subnet` stays false.
- `tests/test_mission35_statistics.py` passed and rolled the row back. `btis_test` reached revision `0259_research_cycle_statistics`.

## Mission 35 — Phase 05 — 2026-11-23

Status: the revision notes are `docs/mission35/REVISION.md`. `execution_enabled` stays false. No version was rewritten.

- The revision reading is `NOT_EVALUATED`. Version rows stay 12. Every code hash stays `0`.
- `tests/test_mission35_revision.py` passed and rolled the row back. `btis_test` reached revision `0258_research_cycle_revisions`.

## Mission 35 — Phase 04 — 2026-11-23

Status: the experiment notes are `docs/mission35/EXPERIMENT.md`. `execution_enabled` stays false. No job was started.

- The experiment is `not_run`. Campaigns stay 0. Job 109 stays paused.
- `tests/test_mission35_experiment.py` passed and rolled the row back. `btis_test` reached revision `0257_research_cycle_experiments`.

## Mission 35 — Phase 03 — 2026-11-23

Status: the hypothesis notes are `docs/mission35/HYPOTHESIS.md`. `execution_enabled` stays false. No hypothesis was invented.

- The hypothesis reading is `INSUFFICIENT_EVIDENCE`. Datasets and hypotheses stay 0.
- `tests/test_mission35_hypothesis.py` passed and rolled the row back. `btis_test` reached revision `0256_research_cycle_hypotheses`.

## Mission 35 — Phase 02 — 2026-11-23

Status: the contract notes are `docs/mission35/CONTRACT.md`. `execution_enabled` stays false. No strategy identity was stored.

- The lifecycle contract is `uncontracted`. Fingerprint and expiry stay empty.
- `tests/test_mission35_contract.py` passed and rolled the row back. `btis_test` reached revision `0255_research_cycle_contracts`.

## Mission 35 — Phase 01 — 2026-11-23

Status: the readiness audit is `docs/mission35/READINESS_AUDIT.md`. `execution_enabled` stays false. No application code was changed. No hypothesis was generated and no strategy was promoted.

- Twelve strategies stay `RESEARCH`. Every code hash stays `0`. 1,536 signals stay `UNVALIDATED`. Datasets, hypotheses, approvals, campaigns, and paper accounts stay 0.
- Missions 31 through 34 did not certify data, an execution model, a portfolio, or a monitor. `governance_versions` stays absent. Agent contracts stay 0.
- Job 109 stays paused at cursor 9,544,050. The stored gap is 5,301 blocks after 9,544,049.
- The proposed recorder is `app/backtesting/research_lifecycle.py`, revisions `0255_research_cycle_contracts` through `0267_research_cycle_assurance`. Implementation waits for approval.
- Mission 36 is not started.

## Mission 34 — Phase 15 — 2026-11-23

Status: COMPLETE. The acceptance notes are `docs/mission34/ACCEPTANCE.md`. The assurance notes are `docs/mission34/ASSURANCE.md`. `execution_enabled` stays false. No monitor is certified.

- Assurance is `not_authorized`. Certified stays false. No strategy is activated. This reading does not authorize live trading.
- 28 tests passed and rolled back. Adaptive rows, monitoring baselines, strategy health, and paper entries are 0. No strategy is `VALIDATED`.
- `btis_test` is revision `0254_adaptive_assurance`. Strategies stay 12 `RESEARCH`. Signals stay 1,536 `UNVALIDATED`. Liquidity estimates stay 6. Job 109 stays paused.
- The recorder is `app/backtesting/allocation_monitoring.py`. The existing drift and strategy-health code were not overwritten.
- Mission 35 is not started.

## Mission 34 — Phase 14 — 2026-11-23

Status: the stress notes are `docs/mission34/STRESS.md`. `execution_enabled` stays false. A clear scan is not a drift test.

- Drift testing is `not_run`. No quote was changed.
- `tests/test_mission34_stress.py` passed and rolled the row back. `btis_test` reached revision `0253_adaptive_stress`.

## Mission 34 — Phase 13 — 2026-11-23

Status: the page notes are `docs/mission34/PAGE.md`. `execution_enabled` stays false.

- `/btbs` has a read-only Allocation monitoring section. An empty section says `No stored allocation monitoring.` POST `/btbs` stays 405.
- The research server was restarted so the section can load. Unsigned `/btbs` returns to sign-in.
- `tests/test_mission34_page.py` passed and rolled the rows back.

## Mission 34 — Phase 12 — 2026-11-23

Status: the certification notes are `docs/mission34/CERTIFICATION.md`. `execution_enabled` stays false. This reading does not certify a monitor.

- Monitoring certification is `not_authorized`. Reviewer count is 0. Certified stays false.
- `tests/test_mission34_certification.py` passed and rolled the row back. `btis_test` reached revision `0252_adaptive_certifications`.

## Mission 34 — Phase 11 — 2026-11-23

Status: the reallocation notes are `docs/mission34/REALLOCATION.md`. `execution_enabled` stays false. No weight was written.

- Reallocation is `not_authorized`. The proposal was not written. Approved stays false.
- `tests/test_mission34_reallocation.py` passed and rolled the row back. `btis_test` reached revision `0251_adaptive_reallocations`.

## Mission 34 — Phase 10 — 2026-11-23

Status: the restriction notes are `docs/mission34/RESTRICTION.md`. `execution_enabled` stays false. No strategy was suspended.

- Restriction is `not_authorized`. Risk policies and decisions stay 0.
- `tests/test_mission34_restriction.py` passed and rolled the row back. `btis_test` reached revision `0250_adaptive_restrictions`.

## Mission 34 — Phase 09 — 2026-11-23

Status: the change notes are `docs/mission34/CHANGE.md`. `execution_enabled` stays false. No change point was invented.

- Change detection is `INSUFFICIENT_DATA`. CUSUM and confidence stay empty.
- `tests/test_mission34_change.py` passed and rolled the row back. `btis_test` reached revision `0249_adaptive_changes`.

## Mission 34 — Phase 08 — 2026-11-23

Status: the attribution notes are `docs/mission34/ATTRIBUTION.md`. `execution_enabled` stays false. No cause was confirmed.

- Attribution is `NOT_EVALUATED`. Completed runs stay 2. Paper entries stay 0.
- `tests/test_mission34_attribution.py` passed and rolled the row back. `btis_test` reached revision `0248_adaptive_attribution`.

## Mission 34 — Phase 07 — 2026-11-23

Status: the signal notes are `docs/mission34/SIGNAL.md`. `execution_enabled` stays false. No distribution was stored.

- Signal drift is `NOT_EVALUATED`. Features and regimes stay 0. Signals stay `UNVALIDATED`.
- `tests/test_mission34_signal.py` passed and rolled the row back. `btis_test` reached revision `0247_adaptive_signals`.

## Mission 34 — Phase 06 — 2026-11-23

Status: the liquidity notes are `docs/mission34/LIQUIDITY.md`. `execution_enabled` stays false. A stored zero is not cost drift.

- Cost drift is `FAIL`. Zero impacts stay 5 and null impacts stay 1. Latency stays empty.
- `tests/test_mission34_liquidity.py` passed and rolled the row back. `btis_test` reached revision `0246_adaptive_liquidity`.

## Mission 34 — Phase 05 — 2026-11-23

Status: the correlation notes are `docs/mission34/CORRELATION.md`. `execution_enabled` stays false. No covariance was estimated.

- Correlation drift is `NOT_EVALUATED`. Correlation rows stay 0.
- `tests/test_mission34_correlation.py` passed and rolled the row back. `btis_test` reached revision `0245_adaptive_correlation`.

## Mission 34 — Phase 04 — 2026-11-23

Status: the allocation notes are `docs/mission34/ALLOCATION.md`. `execution_enabled` stays false. No weight was written.

- Allocation drift is `INSUFFICIENT_DATA`. Portfolio books and paper entries stay 0.
- `tests/test_mission34_allocation.py` passed and rolled the row back. `btis_test` reached revision `0244_adaptive_allocation`.

## Mission 34 — Phase 03 — 2026-11-23

Status: the degradation notes are `docs/mission34/DEGRADATION.md`. `execution_enabled` stays false. An empty journal is not a failure.

- Degradation is `INSUFFICIENT_DATA`. Closed trades stay 0. The existing floor stays 2.
- `tests/test_mission34_degradation.py` passed and rolled the row back. `btis_test` reached revision `0243_adaptive_degradation`.

## Mission 34 — Phase 02 — 2026-11-23

Status: the contract notes are `docs/mission34/CONTRACT.md`. `execution_enabled` stays false. No baseline was stored.

- The monitoring contract is `uncontracted`. Window and threshold stay empty.
- `tests/test_mission34_contract.py` passed and rolled the row back. `btis_test` reached revision `0242_adaptive_contracts`.

## Mission 34 — Phase 01 — 2026-11-23

Status: the readiness audit is `docs/mission34/READINESS_AUDIT.md`. `execution_enabled` stays false. No application code was changed. No drift test was run.

- Monitoring baselines, drift rows, and strategy health stay 0. The paper journal stays empty. Portfolio books stay 0.
- Mission 31 did not certify the dataset. Mission 32 did not certify an execution model. Mission 33 did not certify a portfolio.
- Twelve strategies stay `RESEARCH`. 1,536 signals stay `UNVALIDATED`. Six quotes still have five zero impacts and one null impact. Job 109 stays paused.
- The proposed recorder is `app/backtesting/allocation_monitoring.py`, revisions `0242_adaptive_contracts` through `0254_adaptive_assurance`. Implementation waits for approval.
- Mission 35 is not started.

## Mission 33 — Phase 15 — 2026-11-23

Status: COMPLETE. The acceptance notes are `docs/mission33/ACCEPTANCE.md`. The assurance notes are `docs/mission33/ASSURANCE.md`. `execution_enabled` stays false. No portfolio is certified.

- Assurance is `not_authorized`. Certified stays false. The portfolio is not activated. This reading does not authorize live trading.
- 28 tests passed and rolled back. Construction rows, portfolio books, paper accounts, and risk decisions are 0. No strategy is `VALIDATED`.
- `btis_test` is revision `0241_construction_assurance`. Strategies stay 12 `RESEARCH`. Signals stay 1,536 `UNVALIDATED`. Liquidity estimates stay 6. Job 109 stays paused.
- The recorder is `app/backtesting/portfolio_construction.py`. The existing cash-book code was not overwritten.
- Mission 34 is not started.

## Mission 33 — Phase 14 — 2026-11-23

Status: the stress notes are `docs/mission33/STRESS.md`. `execution_enabled` stays false. A clear scan is not a portfolio stress test.

- Portfolio stress is `not_run`. No quote was changed.
- `tests/test_mission33_stress.py` passed and rolled the row back. `btis_test` reached revision `0240_construction_stress`.

## Mission 33 — Phase 13 — 2026-11-23

Status: the page notes are `docs/mission33/PAGE.md`. `execution_enabled` stays false.

- `/btbs` has a read-only Portfolio construction section. An empty section says `No stored portfolio construction.` POST `/btbs` stays 405.
- The research server was restarted so the section can load. Unsigned `/btbs` returns to sign-in.
- `tests/test_mission33_page.py` passed and rolled the rows back.

## Mission 33 — Phase 12 — 2026-11-23

Status: the certification notes are `docs/mission33/CERTIFICATION.md`. `execution_enabled` stays false. This reading does not certify a portfolio.

- Portfolio certification is `not_authorized`. Reviewer count is 0. Certified stays false.
- `tests/test_mission33_certification.py` passed and rolled the row back. `btis_test` reached revision `0239_construction_certifications`.

## Mission 33 — Phase 11 — 2026-11-23

Status: the stability notes are `docs/mission33/STABILITY.md`. `execution_enabled` stays false. The holdout was not searched.

- Stability is `NOT_EVALUATED`. Validation folds stay 0. `cross_subnet` stays false.
- `tests/test_mission33_stability.py` passed and rolled the row back. `btis_test` reached revision `0238_construction_stability`.

## Mission 33 — Phase 10 — 2026-11-23

Status: the tail notes are `docs/mission33/TAIL.md`. `execution_enabled` stays false. No shock was invented.

- Tail risk is `NOT_EVALUATED`. Tail loss stays empty.
- `tests/test_mission33_tail.py` passed and rolled the row back. `btis_test` reached revision `0237_construction_tails`.

## Mission 33 — Phase 09 — 2026-11-23

Status: the regime notes are `docs/mission33/REGIME.md`. `execution_enabled` stays false. No label was written.

- Regime allocation is `NOT_EVALUATED`. Regime rows stay 0.
- `tests/test_mission33_regime.py` passed and rolled the row back. `btis_test` reached revision `0236_construction_regimes`.

## Mission 33 — Phase 08 — 2026-11-23

Status: the turnover notes are `docs/mission33/TURNOVER.md`. `execution_enabled` stays false. No account was opened.

- Turnover is `not_authorized`. Paper accounts and portfolio books stay 0.
- `tests/test_mission33_turnover.py` passed and rolled the row back. `btis_test` reached revision `0235_construction_turnovers`.

## Mission 33 — Phase 07 — 2026-11-23

Status: the concentration notes are `docs/mission33/CONCENTRATION.md`. `execution_enabled` stays false. Risk was not overridden.

- Concentration is `not_authorized`. Risk policies and decisions stay 0.
- `tests/test_mission33_concentration.py` passed and rolled the row back. `btis_test` reached revision `0234_construction_concentration`.

## Mission 33 — Phase 06 — 2026-11-23

Status: the liquidity notes are `docs/mission33/LIQUIDITY.md`. `execution_enabled` stays false. A stored zero is not a portfolio cost.

- Liquidity allocation is `FAIL`. Zero impacts stay 5 and null impacts stay 1.
- `tests/test_mission33_liquidity.py` passed and rolled the row back. `btis_test` reached revision `0233_construction_liquidity`.

## Mission 33 — Phase 05 — 2026-11-23

Status: the budget notes are `docs/mission33/BUDGET.md`. `execution_enabled` stays false. No solver was called.

- The capital budget is `infeasible`. Lambda stays empty. Portfolio books stay 0.
- `tests/test_mission33_budget.py` passed and rolled the row back. `btis_test` reached revision `0232_construction_budgets`.

## Mission 33 — Phase 04 — 2026-11-23

Status: the dependency notes are `docs/mission33/DEPENDENCY.md`. `execution_enabled` stays false. No covariance was estimated.

- Dependencies are `NOT_EVALUATED`. Correlation rows and feature rows stay 0.
- `tests/test_mission33_dependency.py` passed and rolled the row back. `btis_test` reached revision `0231_construction_dependencies`.

## Mission 33 — Phase 03 — 2026-11-23

Status: the eligibility notes are `docs/mission33/ELIGIBILITY.md`. `execution_enabled` stays false. No strategy was activated.

- Eligibility is `ineligible`. Strategies stay `RESEARCH`. Signals stay `UNVALIDATED`.
- `tests/test_mission33_eligibility.py` passed and rolled the row back. `btis_test` reached revision `0230_construction_eligibility`.

## Mission 33 — Phase 02 — 2026-11-23

Status: the contract notes are `docs/mission33/CONTRACT.md`. `execution_enabled` stays false. No portfolio identity was stored.

- The portfolio contract is `uncontracted`. Fingerprint and lambda stay empty.
- `tests/test_mission33_contract.py` passed and rolled the row back. `btis_test` reached revision `0229_construction_contracts`.

## Mission 33 — Phase 01 — 2026-11-23

Status: the readiness audit is `docs/mission33/READINESS_AUDIT.md`. `execution_enabled` stays false. No application code was changed. No portfolio was constructed.

- Twelve strategies stay `RESEARCH`. 1,536 signals stay `UNVALIDATED`. Datasets, candidates, portfolio books, correlations, and regimes stay 0.
- Mission 31 did not certify the dataset. Mission 32 did not certify an execution model. Six quotes still have five zero impacts and one null impact.
- Risk policies, risk decisions, and paper accounts stay 0. Job 109 stays paused. The stored gap is 5,301 blocks after 9,544,049.
- The proposed recorder is `app/backtesting/portfolio_construction.py`, revisions `0229_construction_contracts` through `0241_construction_assurance`. Implementation waits for approval.
- Mission 34 is not started.

## Mission 32 — Phase 15 — 2026-11-23

Status: COMPLETE. The acceptance notes are `docs/mission32/ACCEPTANCE.md`. The assurance notes are `docs/mission32/ASSURANCE.md`. `execution_enabled` stays false. No strategy is certified.

- Assurance is `not_authorized`. Certified stays false. This reading does not authorize live trading.
- 28 tests passed and rolled back. Execution-simulation rows, paper accounts, and risk decisions are 0. No strategy is `VALIDATED`.
- `btis_test` is revision `0228_simulation_assurance`. Liquidity estimates stay 6. Quarantined issues stay 2,459. Job 109 stays paused at cursor 9,544,050.
- The recorder is `app/backtesting/execution_simulation.py`. The existing quote fill and sample reshuffle were not overwritten.
- Mission 33 is not started.

## Mission 32 — Phase 14 — 2026-11-23

Status: the stress notes are `docs/mission32/STRESS.md`. `execution_enabled` stays false. A clear scan is not an execution stress test.

- Execution stress is `not_run`. No quote was changed.
- `tests/test_mission32_stress.py` passed and rolled the row back. `btis_test` reached revision `0227_simulation_stress`.

## Mission 32 — Phase 13 — 2026-11-23

Status: the page notes are `docs/mission32/PAGE.md`. `execution_enabled` stays false.

- `/btbs` has a read-only Execution simulation section. An empty section says `No stored execution simulation.` POST `/btbs` stays 405.
- The research server was restarted so the section can load. Unsigned `/btbs` returns to sign-in.
- `tests/test_mission32_page.py` passed and rolled the rows back.

## Mission 32 — Phase 12 — 2026-11-23

Status: the certification notes are `docs/mission32/CERTIFICATION.md`. `execution_enabled` stays false. This reading does not certify a strategy.

- Model certification is `not_authorized`. Reviewer count is 0. Certified stays false.
- `tests/test_mission32_certification.py` passed and rolled the row back. `btis_test` reached revision `0226_simulation_certifications`.

## Mission 32 — Phase 11 — 2026-11-23

Status: the capacity notes are `docs/mission32/CAPACITY.md`. `execution_enabled` stays false. Risk was not overridden.

- Capacity is `not_authorized`. Risk policies and decisions stay 0.
- `tests/test_mission32_capacity.py` passed and rolled the row back. `btis_test` reached revision `0225_simulation_capacity`.

## Mission 32 — Phase 10 — 2026-11-23

Status: the robustness notes are `docs/mission32/ROBUSTNESS.md`. `execution_enabled` stays false. No reshuffle was run.

- Robustness is `NOT_EVALUATED`. Regime rows stay 0.
- `tests/test_mission32_robustness.py` passed and rolled the row back. `btis_test` reached revision `0224_simulation_robustness`.

## Mission 32 — Phase 09 — 2026-11-23

Status: the paper notes are `docs/mission32/PAPER.md`. `execution_enabled` stays false. No account was opened.

- Paper consistency is `not_authorized`. Paper accounts, orders, and fills stay 0.
- `tests/test_mission32_paper.py` passed and rolled the row back. `btis_test` reached revision `0223_simulation_paper`.

## Mission 32 — Phase 08 — 2026-11-23

Status: the backtest notes are `docs/mission32/BACKTEST.md`. `execution_enabled` stays false. The stored runs were not rerun.

- Backtest execution is `NOT_EVALUATED`. Completed runs stay 2, and neither claims performance.
- `tests/test_mission32_backtest.py` passed and rolled the row back. `btis_test` reached revision `0222_simulation_backtests`.

## Mission 32 — Phase 07 — 2026-11-23

Status: the replay notes are `docs/mission32/REPLAY.md`. `execution_enabled` stays false. No replay was executed.

- Replay is `FAIL`. The measured gap is 5,301 blocks after 9,544,049. The dataset stays uncertified.
- `tests/test_mission32_replay.py` passed and rolled the row back. `btis_test` reached revision `0221_simulation_replays`.

## Mission 32 — Phase 06 — 2026-11-23

Status: the latency notes are `docs/mission32/LATENCY.md`. `execution_enabled` stays false. Inclusion stays unmeasured.

- Latency is `NOT_EVALUATED`. Seed stays empty.
- `tests/test_mission32_latency.py` passed and rolled the row back. `btis_test` reached revision `0220_simulation_latencies`.

## Mission 32 — Phase 05 — 2026-11-23

Status: the fee notes are `docs/mission32/FEE.md`. `execution_enabled` stays false. No fee was invented.

- Fees are `FAIL`. The observed fee rate is 33. Quarantined fee-identity issues stay 2,203.
- `tests/test_mission32_fee.py` passed and rolled the row back. `btis_test` reached revision `0219_simulation_fees`.

## Mission 32 — Phase 04 — 2026-11-23

Status: the impact notes are `docs/mission32/IMPACT.md`. `execution_enabled` stays false. A stored zero is not an impact.

- Impact is `FAIL`. Zero impacts stay 5 and null impacts stay 1.
- `tests/test_mission32_impact.py` passed and rolled the row back. `btis_test` reached revision `0218_simulation_impacts`.

## Mission 32 — Phase 03 — 2026-11-23

Status: the swap notes are `docs/mission32/SWAP.md`. `execution_enabled` stays false. The local curve was not executed.

- The swap reading is `NOT_EVALUATED`. Stored quotes stay 6 across 3 blocks.
- `tests/test_mission32_swap.py` passed and rolled the row back. `btis_test` reached revision `0217_simulation_swaps`.

## Mission 32 — Phase 02 — 2026-11-23

Status: the contract notes are `docs/mission32/CONTRACT.md`. `execution_enabled` stays false. No model was stored.

- The execution contract is `uncontracted`. Fingerprint and seed stay empty.
- `tests/test_mission32_contract.py` passed and rolled the row back. `btis_test` reached revision `0216_simulation_contracts`.

## Mission 32 — Phase 01 — 2026-11-23

Status: the readiness audit is `docs/mission32/READINESS_AUDIT.md`. `execution_enabled` stays false. No application code was changed. The dataset is not certified, and no swap was simulated.

- Six stored quotes cover three blocks. Five impacts are 0 and one is NULL. A stored 0 is not an impact.
- Every pool snapshot stores fee rate 33, and 2,203 fee-identity issues stay quarantined. Latency stays unmeasured.
- The measured gap is 5,301 blocks after 9,544,049. Job 109 stays paused. Paper accounts and risk decisions stay 0.
- The proposed recorder is `app/backtesting/execution_simulation.py`, revisions `0216_simulation_contracts` through `0228_simulation_assurance`. Implementation waits for approval.
- Mission 33 is not started.

## Mission 31 — Phase 15 — 2026-11-23

Status: COMPLETE. The acceptance notes are `docs/mission31/ACCEPTANCE.md`. The assurance notes are `docs/mission31/ASSURANCE.md`. `execution_enabled` stays false. The dataset is not certified.

- Assurance is `not_authorized`. Certified stays false. This reading does not authorize live trading.
- 28 tests passed and rolled back. Historical-data rows and paper accounts are 0. Quarantined issues stay 2,459. No strategy is `VALIDATED`.
- `btis_test` is revision `0215_data_assurance`. Job 109 stays paused at cursor 9,544,050. The stored gap is 5,301 blocks after 9,544,049. Production was not migrated.
- The recorder is `app/backtesting/historical_integrity.py`. `app/backtesting/quality.py` remains the Mission 14 observer.
- Mission 32 is not started.

## Mission 31 — Phase 14 — 2026-11-23

Status: the corruption notes are `docs/mission31/CORRUPTION.md`. `execution_enabled` stays false. A clear scan is not a corruption test.

- The corruption test is `not_run`. No row was deleted.
- `tests/test_mission31_corruption.py` passed and rolled the row back. `btis_test` reached revision `0214_data_corruptions`.

## Mission 31 — Phase 13 — 2026-11-23

Status: the page notes are `docs/mission31/PAGE.md`. `execution_enabled` stays false.

- `/btbs` has a read-only Historical data section. An empty section says `No stored historical data.` POST `/btbs` stays 405.
- The research server was restarted so the section can load. Unsigned `/btbs` returns to sign-in.
- `tests/test_mission31_page.py` passed and rolled the rows back.

## Mission 31 — Phase 12 — 2026-11-23

Status: the invalidation notes are `docs/mission31/INVALIDATION.md`. `execution_enabled` stays false. No historical row was rewritten.

- Invalidation is `not_authorized`. Signals stay `UNVALIDATED`. Paper accounts stay 0.
- `tests/test_mission31_invalidation.py` passed and rolled the row back. `btis_test` reached revision `0213_data_invalidations`.

## Mission 31 — Phase 11 — 2026-11-23

Status: the certification notes are `docs/mission31/CERTIFICATION.md`. `execution_enabled` stays false. This reading does not certify the dataset.

- Dataset certification is `not_authorized`. Reviewer count is 0. Certified stays false.
- `tests/test_mission31_certification.py` passed and rolled the row back. `btis_test` reached revision `0212_data_certifications`.

## Mission 31 — Phase 10 — 2026-11-23

Status: the metrics notes are `docs/mission31/METRICS.md`. `execution_enabled` stays false. No quality score was stored.

- Quality metrics are `FAIL`. Missing blocks are 5,301. Quarantined issues are 2,459.
- `tests/test_mission31_metrics.py` passed and rolled the row back. `btis_test` reached revision `0211_data_quality_metrics`.

## Mission 31 — Phase 09 — 2026-11-23

Status: the lineage notes are `docs/mission31/LINEAGE.md`. `execution_enabled` stays false. No fingerprint was stored.

- Lineage is `NOT_EVALUATED`. Feature rows and research datasets stay 0.
- `tests/test_mission31_lineage.py` passed and rolled the row back. `btis_test` reached revision `0210_data_lineage`.

## Mission 31 — Phase 08 — 2026-11-23

Status: the correction notes are `docs/mission31/CORRECTION.md`. `execution_enabled` stays false. Quarantined issues stay quarantined.

- Correction is `not_authorized`. Rewind was not called.
- `tests/test_mission31_correction.py` passed and rolled the row back. `btis_test` reached revision `0209_data_corrections`.

## Mission 31 — Phase 07 — 2026-11-23

Status: the reconciliation notes are `docs/mission31/RECONCILIATION.md`. `execution_enabled` stays false. One collection path is not independent evidence.

- Reconciliation is `unverified`. Provider count stays 0.
- `tests/test_mission31_reconciliation.py` passed and rolled the row back. `btis_test` reached revision `0208_data_reconciliations`.

## Mission 31 — Phase 06 — 2026-11-23

Status: the temporal notes are `docs/mission31/TEMPORAL.md`. `execution_enabled` stays false. Availability stays unused.

- Temporal integrity is `NOT_EVALUATED`. Feature rows stay 0.
- `tests/test_mission31_temporal.py` passed and rolled the row back. `btis_test` reached revision `0207_data_temporal_checks`.

## Mission 31 — Phase 05 — 2026-11-23

Status: the subnet notes are `docs/mission31/SUBNET.md`. `execution_enabled` stays false. Metadata stays one block.

- Subnet identity is `NOT_EVALUATED`. All 129 lifecycles stay open. Metadata stays at block 9,549,351.
- `tests/test_mission31_subnet.py` passed and rolled the row back. `btis_test` reached revision `0206_data_subnet_checks`.

## Mission 31 — Phase 04 — 2026-11-23

Status: the market notes are `docs/mission31/MARKET.md`. `execution_enabled` stays false. No price was fabricated.

- Market integrity is `NOT_EVALUATED`. Alpha and TAO price history stay empty. Fee-identity issues stay 2,203.
- `tests/test_mission31_market.py` passed and rolled the row back. `btis_test` reached revision `0205_data_market_checks`.

## Mission 31 — Phase 03 — 2026-11-23

Status: the chain notes are `docs/mission31/CHAIN.md`. `execution_enabled` stays false. The measured hole stays visible.

- Canonical history is `FAIL`. Genesis was not checked. Job 109 stays paused.
- `tests/test_mission31_chain.py` passed and rolled the row back. `btis_test` reached revision `0204_data_chain_checks`.

## Mission 31 — Phase 02 — 2026-11-23

Status: the contract notes are `docs/mission31/CONTRACT.md`. `execution_enabled` stays false. No policy was stored.

- The data contract is `uncontracted`. Fingerprint and threshold stay empty.
- `tests/test_mission31_contract.py` passed and rolled the row back. `btis_test` reached revision `0203_data_contracts`.

## Mission 31 — Phase 01 — 2026-11-23

Status: the readiness audit is `docs/mission31/READINESS_AUDIT.md`. No application code was changed. `execution_enabled` stays false.

- The stored block window has one gap of 5,301 blocks after 9,544,049. Neighbor parent mismatches are 0, and that check does not close the hole. Job 109 stays paused at cursor 9,544,050.
- Quarantined data-quality issues are 2,459: 2,203 fee-identity and 256 missing-price. `alpha_price_history` and `tao_price_history` are 0. Subnet metadata is one block, 9,549,351. No dataset is certified.
- `btis_test` is revision `0202_release_assurance`. Production was not migrated. Mission 32 is not started.

## Mission 30 — Phase 15 — 2026-11-23

Status: COMPLETE. The acceptance notes are `docs/mission30/ACCEPTANCE.md`. The assurance notes are `docs/mission30/ASSURANCE.md`. `execution_enabled` stays false. Live trading is not authorized.

- Assurance is `not_authorized`. The scope is the research database. Certified stays false. Deployment stays unauthorized.
- 28 tests passed and rolled back. Release rows and paper accounts are 0. No strategy is `VALIDATED`.
- `btis_test` is revision `0202_release_assurance`. Job 109 stays paused at cursor 9,544,050. The stored gap is 5,301 blocks after 9,544,049. Production was not migrated.
- The recorder is `app/backtesting/release_engineering.py`. `app/backtesting/paper_release.py` remains the Mission 22 paper release.
- Mission 31 is not started.

## Mission 30 — Phase 14 — 2026-11-23

Status: the simulation notes are `docs/mission30/SIMULATION.md`. `execution_enabled` stays false. A clear scan is not a release simulation.

- The simulation is `not_run`. No injection was sent and no stress run was performed.
- `tests/test_mission30_simulation.py` passed and rolled the row back. `btis_test` reached revision `0201_release_simulations`.

## Mission 30 — Phase 13 — 2026-11-23

Status: the page notes are `docs/mission30/PAGE.md`. `execution_enabled` stays false.

- `/btbs` has a read-only Release engineering section. An empty section says `No stored release engineering.` POST `/btbs` stays 405.
- The research server was restarted so the section can load. Unsigned `/btbs` returns to sign-in.
- `tests/test_mission30_page.py` passed and rolled the rows back.

## Mission 30 — Phase 12 — 2026-11-23

Status: the recertification notes are `docs/mission30/RECERTIFICATION.md`. `execution_enabled` stays false. No certificate is present.

- Recertification is `unknown`. The vulnerability count and the expiry stay empty.
- `tests/test_mission30_recertification.py` passed and rolled the row back. `btis_test` reached revision `0200_release_recertifications`.

## Mission 30 — Phase 11 — 2026-11-23

Status: the rollback notes are `docs/mission30/ROLLBACK.md`. `execution_enabled` stays false. No authority was revived.

- Rollback is `not_authorized`. Backup rows are 0, so rollback is not eligible.
- `tests/test_mission30_rollback.py` passed and rolled the row back. `btis_test` reached revision `0199_release_rollbacks`.

## Mission 30 — Phase 10 — 2026-11-23

Status: the verification notes are `docs/mission30/VERIFICATION.md`. `execution_enabled` stays false. A stored health sample is not a healthy deploy.

- Post-deployment verification is `unknown`. Nothing was deployed.
- `tests/test_mission30_verification.py` passed and rolled the row back. `btis_test` reached revision `0198_release_verifications`.

## Mission 30 — Phase 09 — 2026-11-23

Status: the rollout notes are `docs/mission30/ROLLOUT.md`. `execution_enabled` stays false. No worker was started.

- Rollout is `not_authorized`. Installed units and stages stay 0.
- `tests/test_mission30_rollout.py` passed and rolled the row back. `btis_test` reached revision `0197_release_rollouts`.

## Mission 30 — Phase 08 — 2026-11-23

Status: the certification notes are `docs/mission30/CERTIFICATION.md`. `execution_enabled` stays false. Certification does not approve deployment.

- Certification is `not_authorized`. Reviewer count is 0. Certified stays false.
- `tests/test_mission30_certification.py` passed and rolled the row back. `btis_test` reached revision `0196_release_certifications`.

## Mission 30 — Phase 07 — 2026-11-23

Status: the gate notes are `docs/mission30/GATES.md`. `execution_enabled` stays false. Missing critical evidence stays a failure.

- Quality gates are `FAIL`. Job 109 stays paused. The measured gap stays visible.
- `tests/test_mission30_gates.py` passed and rolled the row back. `btis_test` reached revision `0195_release_gates`.

## Mission 30 — Phase 06 — 2026-11-23

Status: the migration notes are `docs/mission30/MIGRATION.md`. `execution_enabled` stays false. Production was not migrated.

- Migration safety is `not_authorized`. Backup rows are 0. Archive mode stays off.
- `tests/test_mission30_migration.py` passed and rolled the row back. `btis_test` reached revision `0194_release_migrations`.

## Mission 30 — Phase 05 — 2026-11-23

Status: the compatibility notes are `docs/mission30/COMPATIBILITY.md`. `execution_enabled` stays false. Schema names are not a certificate.

- Compatibility is `NOT_EVALUATED`. Spec 494 count is 0. The measured gap stays visible.
- `tests/test_mission30_compatibility.py` passed and rolled the row back. `btis_test` reached revision `0193_release_compatibility`.

## Mission 30 — Phase 04 — 2026-11-23

Status: the configuration notes are `docs/mission30/CONFIGURATION.md`. `execution_enabled` stays false. The environment file was not opened.

- Configuration is `NOT_EVALUATED`. Production approval stays off. Drift stays empty.
- `tests/test_mission30_configuration.py` passed and rolled the row back. `btis_test` reached revision `0192_release_configurations`.

## Mission 30 — Phase 03 — 2026-11-23

Status: the build notes are `docs/mission30/BUILD.md`. `execution_enabled` stays false. A pin is not a reproducible build.

- The build is `unverified`. The lockfile, the SBOM, and the artifact hash stay absent.
- `tests/test_mission30_build.py` passed and rolled the row back. `btis_test` reached revision `0191_release_builds`.

## Mission 30 — Phase 02 — 2026-11-23

Status: the identity notes are `docs/mission30/IDENTITY.md`. `execution_enabled` stays false. No approver was stored.

- Release identity is `not_authorized`. Governance is absent. Source revision and artifact hash stay empty.
- `tests/test_mission30_identity.py` passed and rolled the row back. `btis_test` reached revision `0190_release_identities`.

## Mission 30 — Phase 01 — 2026-11-23

Status: the readiness audit is `docs/mission30/READINESS_AUDIT.md`. No application code was changed. `execution_enabled` stays false.

- No release manifest, lockfile, artifact, or independent certification is stored. Paper release, Mission 16 certification, and security assurance stay separate objects, and their committed rows are 0.
- `btis_test` is revision `0189_performance_assurance`. Job 109 stays paused at cursor 9,544,050. The stored gap is 5,301 blocks after 9,544,049. Production was not migrated. Mission 31 is not started.

## Mission 29 — Phase 15 — 2026-11-23

Status: COMPLETE. The acceptance notes are `docs/mission29/ACCEPTANCE.md`. The assurance notes are `docs/mission29/ASSURANCE.md`. `execution_enabled` stays false. Live trading is not authorized.

- Assurance is `not_authorized`. The scope is the research database. Certified stays false.
- 28 tests passed and rolled back. Performance rows and paper accounts are 0. No strategy is `VALIDATED`.
- `btis_test` is revision `0189_performance_assurance`. Job 109 stays paused at cursor 9,544,050. The stored gap is 5,301 blocks after 9,544,049. Production was not migrated.
- The recorder is `app/backtesting/performance_engineering.py`. `app/backtesting/performance.py` remains the Mission 14 evaluator.
- Mission 30 is not started.

## Mission 29 — Phase 14 — 2026-11-23

Status: the load notes are `docs/mission29/LOAD.md`. `execution_enabled` stays false. A clear scan is not a load test.

- Load is `not_run`. No injection was sent and no stress run was performed.
- `tests/test_mission29_load.py` passed and rolled the row back. `btis_test` reached revision `0188_performance_loads`.

## Mission 29 — Phase 13 — 2026-11-23

Status: the page notes are `docs/mission29/PAGE.md`. `execution_enabled` stays false.

- `/btbs` has a read-only Performance section. An empty section says `No stored performance engineering.` POST `/btbs` stays 405.
- The research server was restarted so the section can load. Unsigned `/btbs` returns to sign-in.
- `tests/test_mission29_page.py` passed and rolled the rows back.

## Mission 29 — Phase 12 — 2026-11-23

Status: the regression notes are `docs/mission29/REGRESSION.md`. `execution_enabled` stays false. A missing baseline stays unknown.

- Regression detection is `unknown`. No regression is declared.
- `tests/test_mission29_regression.py` passed and rolled the row back. `btis_test` reached revision `0187_performance_regressions`.

## Mission 29 — Phase 11 — 2026-11-23

Status: the cost notes are `docs/mission29/COST.md`. `execution_enabled` stays false. No price was stored.

- Cost is `unverified`. Unit cost stays empty. `learning_costs` is not a price source.
- `tests/test_mission29_cost.py` passed and rolled the row back. `btis_test` reached revision `0186_performance_costs`.

## Mission 29 — Phase 10 — 2026-11-23

Status: the forecast notes are `docs/mission29/FORECAST.md`. `execution_enabled` stays false. No growth rate was stored.

- Capacity is `NOT_EVALUATED`. The forecast and both bands stay empty.
- `tests/test_mission29_forecast.py` passed and rolled the row back. `btis_test` reached revision `0185_performance_forecasts`.

## Mission 29 — Phase 09 — 2026-11-23

Status: the decision notes are `docs/mission29/DECISIONS.md`. `execution_enabled` stays false. No account was opened.

- Risk and paper performance is `NOT_EVALUATED`. Decision, order, fill, and account counts stay 0. Latency stays empty.
- `tests/test_mission29_decisions.py` passed and rolled the row back. `btis_test` reached revision `0184_performance_decisions`.

## Mission 29 — Phase 08 — 2026-11-23

Status: the schedule notes are `docs/mission29/SCHEDULE.md`. `execution_enabled` stays false. No worker was started.

- Scheduling is `not_authorized`. Advisory locks are present. Budgets stay empty.
- `tests/test_mission29_schedule.py` passed and rolled the row back. `btis_test` reached revision `0183_performance_schedules`.

## Mission 29 — Phase 07 — 2026-11-23

Status: the backtest notes are `docs/mission29/BACKTEST.md`. `execution_enabled` stays false. No run was started.

- Backtest performance is `NOT_EVALUATED`. The two completed runs are not performance claims. Quote concurrency stays 1.
- `tests/test_mission29_backtest.py` passed and rolled the row back. `btis_test` reached revision `0182_performance_backtests`.

## Mission 29 — Phase 06 — 2026-11-23

Status: the feature notes are `docs/mission29/FEATURES.md`. `execution_enabled` stays false. The analytics pass was not run.

- Feature performance is `NOT_EVALUATED`. The pending window is 2,904 blocks and 576,932 events. Duration stays empty.
- `tests/test_mission29_features.py` passed and rolled the row back. `btis_test` reached revision `0181_performance_features`.

## Mission 29 — Phase 05 — 2026-11-23

Status: the ingestion notes are `docs/mission29/INGESTION.md`. `execution_enabled` stays false. Job 109 was not resumed.

- Ingestion capacity is `FAIL`. The measured gap stays visible. Throughput stays empty.
- `tests/test_mission29_ingestion.py` passed and rolled the row back. `btis_test` reached revision `0180_performance_ingestion`.

## Mission 29 — Phase 04 — 2026-11-23

Status: the storage notes are `docs/mission29/STORAGE.md`. `execution_enabled` stays false. No index was created and `shared_buffers` was not changed.

- Storage is `NOT_EVALUATED`. Analyze timestamps stay absent.
- `tests/test_mission29_storage.py` passed and rolled the row back. `btis_test` reached revision `0179_performance_storage`.

## Mission 29 — Phase 03 — 2026-11-23

Status: the profile notes are `docs/mission29/PROFILE.md`. `execution_enabled` stays false. No fixture was fabricated.

- Profiling is `NOT_EVALUATED`. `pg_stat_statements` is absent and `track_io_timing` is off. Percentiles stay empty.
- `tests/test_mission29_profile.py` passed and rolled the row back. `btis_test` reached revision `0178_performance_profiles`.

## Mission 29 — Phase 02 — 2026-11-23

Status: the requirements notes are `docs/mission29/REQUIREMENTS.md`. `execution_enabled` stays false. No new objective number was stored.

- Requirements are `NOT_EVALUATED`. The existing heartbeat, stall, and lag-alert constants are cited. Latency and throughput objectives stay empty.
- `tests/test_mission29_requirements.py` passed and rolled the row back. `btis_test` reached revision `0177_performance_requirements`.

## Mission 29 — Phase 01 — 2026-11-23

Status: the readiness audit is `docs/mission29/READINESS_AUDIT.md`. No application code was changed. `execution_enabled` stays false.

- No latency, throughput, or cost baseline is stored. `pg_stat_statements` is absent, and planner statistics are empty. Job 109 stays paused at cursor 9,544,050. The stored gap is 5,301 blocks after 9,544,049. Analytics is 2,904 blocks behind the stored head.
- `btis_test` is revision `0176_security_assurance`. The research server is running. Live, backfill, and analytics workers are not running. Production was not migrated.

## Mission 28 — Phase 15 — 2026-11-23

Status: COMPLETE. The acceptance notes are `docs/mission28/ACCEPTANCE.md`. `execution_enabled` stays false. Live trading is not authorized.

- 27 tests passed and rolled back. Security rows and paper accounts are 0. No strategy is `VALIDATED`.
- `btis_test` is revision `0176_security_assurance`. Job 109 stays paused at cursor 9,544,050. The stored gap is 5,301 blocks after 9,544,049. Production was not migrated.
- Mission 29 is not started.

## Mission 28 — Phase 14 — 2026-11-23

Status: the assurance notes are `docs/mission28/ASSURANCE.md`. `execution_enabled` stays false. This reading does not authorize live trading.

- Assurance is `not_authorized`. The scope is the research database. Certified stays false.
- `tests/test_mission28_assurance.py` passed and rolled the row back. `btis_test` reached revision `0176_security_assurance`.

## Mission 28 — Phase 13 — 2026-11-23

Status: the page notes are `docs/mission28/PAGE.md`. `execution_enabled` stays false.

- `/btbs` has a read-only Security assurance section. An empty section says `No stored security assurance.` POST `/btbs` stays 405.
- The research server was restarted so the section can load. Unsigned `/btbs` returns to sign-in.
- `tests/test_mission28_page.py` passed and rolled the rows back.

## Mission 28 — Phase 12 — 2026-11-23

Status: the testing notes are `docs/mission28/TESTING.md`. `execution_enabled` stays false. A clear scan is not a completed adversarial test.

- Adversarial testing is `not_run`. No injection was sent.
- `tests/test_mission28_testing.py` passed and rolled the row back. `btis_test` reached revision `0175_security_tests`.

## Mission 28 — Phase 11 — 2026-11-23

Status: the monitoring notes are `docs/mission28/MONITORING.md`. `execution_enabled` stays false. Missing incidents stay empty.

- Security monitoring is `unknown`. Severity stays empty.
- `tests/test_mission28_monitoring.py` passed and rolled the row back. `btis_test` reached revision `0174_security_monitoring`.

## Mission 28 — Phase 10 — 2026-11-23

Status: the control notes are `docs/mission28/CONTROL.md`. `execution_enabled` stays false. No account was opened.

- Control is `not_authorized`. `reactivate` still raises `approval`.
- `tests/test_mission28_control.py` passed and rolled the row back. `btis_test` reached revision `0173_security_controls`.

## Mission 28 — Phase 09 — 2026-11-23

Status: the RPC notes are `docs/mission28/RPC.md`. `execution_enabled` stays false. The measured gap stays visible.

- RPC trust is `FAIL`. Genesis was not checked. Job 109 stays paused.
- `tests/test_mission28_rpc.py` passed and rolled the row back. `btis_test` reached revision `0172_security_rpc`.

## Mission 28 — Phase 08 — 2026-11-23

Status: the data notes are `docs/mission28/DATA.md`. `execution_enabled` stays false. The writer grant was recorded and not changed.

- Data security is `NOT_EVALUATED`. Object authorization and tamper evidence stay absent.
- `tests/test_mission28_data.py` passed and rolled the row back. `btis_test` reached revision `0171_security_data`.

## Mission 28 — Phase 07 — 2026-11-23

Status: the agent notes are `docs/mission28/AGENT.md`. `execution_enabled` stays false. Untrusted text grants no tool.

- Agent security is `refused`. Agent contracts stay 0.
- `tests/test_mission28_agent.py` passed and rolled the row back. `btis_test` reached revision `0170_security_agents`.

## Mission 28 — Phase 06 — 2026-11-23

Status: the supply notes are `docs/mission28/SUPPLY.md`. `execution_enabled` stays false. A pin is not a scan.

- Supply chain is `NOT_EVALUATED`. The lockfile, the SBOM, and the vulnerability count stay empty.
- `tests/test_mission28_supply.py` passed and rolled the row back. `btis_test` reached revision `0169_security_supply`.

## Mission 28 — Phase 05 — 2026-11-23

Status: the secret notes are `docs/mission28/SECRETS.md`. `execution_enabled` stays false. No secret value is stored.

- Secrets are `unverified`. YAML rejection and log redaction are present.
- `tests/test_mission28_secrets.py` passed and rolled the row back. `btis_test` reached revision `0168_security_secrets`.

## Mission 28 — Phase 04 — 2026-11-23

Status: the isolation notes are `docs/mission28/ISOLATION.md`. `execution_enabled` stays false. Schema names are not a network policy.

- Isolation is `NOT_EVALUATED`. Execution was not granted.
- `tests/test_mission28_isolation.py` passed and rolled the row back. `btis_test` reached revision `0167_security_isolation`.

## Mission 28 — Phase 03 — 2026-11-23

Status: the identity notes are `docs/mission28/IDENTITY.md`. `execution_enabled` stays false. No tool was granted.

- Identity is `not_authorized`. Workload identities stay 0. Permission expiry stays empty.
- `tests/test_mission28_identity.py` passed and rolled the row back. `btis_test` reached revision `0166_security_identities`.

## Mission 28 — Phase 02 — 2026-11-23

Status: the threat notes are `docs/mission28/THREAT.md`. `execution_enabled` stays false. Likelihood and impact stay empty.

- The threat inventory is `NOT_EVALUATED`. Paper accounts stay 0.
- `tests/test_mission28_threat.py` passed and rolled the row back. `btis_test` reached revision `0165_security_threats`.

## Mission 28 — Phase 01 — 2026-11-23

Status: the readiness audit is `docs/mission28/READINESS_AUDIT.md`. No implementation file was changed. `execution_enabled` stays false.

- One admin exists. Workload identities are 0. `btis_writer` can modify `auth.users`. The signing scan does not cover `app/backtesting` or `app/api`. No lockfile or SBOM is stored.
- `btis_test` is revision `0164_recovery_security`. Job 109 stays paused at cursor 9,544,050. The stored gap is 5,301 blocks after 9,544,049. Certification, agent, recovery, and incident rows are 0. Production was not migrated.

## Mission 27 — Phase 15 — 2026-11-23

Status: COMPLETE. The acceptance notes are `docs/mission27/ACCEPTANCE.md`. `execution_enabled` stays false. Live execution is not authorized.

- 27 tests passed and rolled back. Recovery rows and paper accounts are 0. No strategy is `VALIDATED`.
- `btis_test` is revision `0164_recovery_security`. Job 109 stays paused at cursor 9,544,050. The stored gap is 5,301 blocks after 9,544,049. No dump was taken. Production was not migrated.
- Mission 28 is not started.

## Mission 27 — Phase 14 — 2026-11-23

Status: the security notes are `docs/mission27/SECURITY.md`. `execution_enabled` stays false. A clear scan grants no restore right.

- Security is `refused`. No credential is stored.
- `tests/test_mission27_security.py` passed and rolled the row back. `btis_test` reached revision `0164_recovery_security`.

## Mission 27 — Phase 13 — 2026-11-23

Status: the page notes are `docs/mission27/PAGE.md`. `execution_enabled` stays false.

- `/btbs` has a read-only Disaster recovery section. An empty section says `No stored disaster recovery.` POST `/btbs` stays 405.
- The research server was restarted so the section can load. Unsigned `/btbs` returns to sign-in.
- `tests/test_mission27_page.py` passed and rolled the rows back.

## Mission 27 — Phase 12 — 2026-11-23

Status: the observability notes are `docs/mission27/OBSERVABILITY.md`. `execution_enabled` stays false. Missing telemetry is not a successful restore.

- Recovery observability is `unknown`. Telemetry rows and trace IDs stay 0. The recovery point and the recovery time stay empty.
- `tests/test_mission27_observability.py` passed and rolled the row back. `btis_test` reached revision `0163_recovery_observations`.

## Mission 27 — Phase 11 — 2026-11-23

Status: the continuity notes are `docs/mission27/CONTINUITY.md`. `execution_enabled` stays false. No service was resumed.

- Continuity is `not_authorized`. `reactivate` raises `approval`.
- `tests/test_mission27_continuity.py` passed and rolled the row back. `btis_test` reached revision `0162_recovery_continuity`.

## Mission 27 — Phase 10 — 2026-11-23

Status: the drill notes are `docs/mission27/DRILL.md`. `execution_enabled` stays false. No fault was injected.

- The drill is `not_run`. The checkpoint count is unchanged. Job 109 stays paused.
- `tests/test_mission27_drill.py` passed and rolled the row back. `btis_test` reached revision `0161_recovery_drills`.

## Mission 27 — Phase 09 — 2026-11-23

Status: the verification notes are `docs/mission27/VERIFICATION.md`. `execution_enabled` stays false.

- Verification is `NOT_EVALUATED`. The backup stays `unverified` and ingestion stays `FAIL`. Certification stays false.
- `tests/test_mission27_verification.py` passed and rolled the row back. `btis_test` reached revision `0160_recovery_verifications`.

## Mission 27 — Phase 08 — 2026-11-23

Status: the plan notes are `docs/mission27/PLAN.md`. `execution_enabled` stays false. No stage was executed.

- Orchestration is `not_authorized`. Job 109 stays paused.
- `tests/test_mission27_plan.py` passed and rolled the row back. `btis_test` reached revision `0159_recovery_plans`.

## Mission 27 — Phase 07 — 2026-11-23

Status: the governance notes are `docs/mission27/GOVERNANCE.md`. `execution_enabled` stays false. No authority was revived.

- Governance recovery is `not_authorized`. `reactivate` raises `approval`.
- `tests/test_mission27_governance.py` passed and rolled the row back. `btis_test` reached revision `0158_recovery_governance`.

## Mission 27 — Phase 06 — 2026-11-23

Status: the ledger notes are `docs/mission27/LEDGER.md`. `execution_enabled` stays false. No balance was adjusted.

- Ledger recovery is `NOT_EVALUATED`. Accounts, entries, fills, orders, and risk decisions stay 0.
- `tests/test_mission27_ledger.py` passed and rolled the row back. `btis_test` reached revision `0157_recovery_ledgers`.

## Mission 27 — Phase 05 — 2026-11-23

Status: the research notes are `docs/mission27/RESEARCH.md`. `execution_enabled` stays false. No historical input was replaced.

- Research reconstruction is `NOT_EVALUATED`. Code hashes stay unverifiable. Signals stay unvalidated.
- `tests/test_mission27_research.py` passed and rolled the row back. `btis_test` reached revision `0156_recovery_research`.

## Mission 27 — Phase 04 — 2026-11-23

Status: the ingestion notes are `docs/mission27/INGESTION.md`. `execution_enabled` stays false. Rewind was not run.

- Ingestion recovery is `FAIL`. The measured gap is 5,301 blocks after 9,544,049. Job 109 stays paused.
- `tests/test_mission27_ingestion.py` passed and rolled the row back. `btis_test` reached revision `0155_recovery_ingestion`.

## Mission 27 — Phase 03 — 2026-11-23

Status: the backup notes are `docs/mission27/BACKUP.md`. `execution_enabled` stays false. No dump was taken.

- Backup integrity is `unverified`. Manifests and archived WAL files stay 0. Archive mode stays off.
- `tests/test_mission27_backup.py` passed and rolled the row back. `btis_test` reached revision `0154_recovery_backups`.

## Mission 27 — Phase 02 — 2026-11-23

Status: the requirements notes are `docs/mission27/REQUIREMENTS.md`. `execution_enabled` stays false. No recovery objective was invented.

- Requirements stay `unknown`. The recovery point and the recovery time stay empty.
- `tests/test_mission27_requirements.py` passed and rolled the row back. `btis_test` reached revision `0153_recovery_requirements`.

## Mission 27 — Phase 01 — 2026-11-23

Status: the readiness audit is `docs/mission27/READINESS_AUDIT.md`. No implementation file was changed. `execution_enabled` stays false.

- No backup manifest is stored. `archive_mode` is off, archived WAL files are 0, and data checksums are off. The measured gap is 5,301 blocks after 9,544,049.
- `btis_test` is revision `0152_telemetry_resilience`. Job 109 stays paused at cursor 9,544,050. Paper accounts, risk decisions, and telemetry rows are 0. Production was not migrated.

## Mission 26 — Phase 15 — 2026-11-23

Status: COMPLETE. The acceptance notes are `docs/mission26/ACCEPTANCE.md`. `execution_enabled` stays false. Live execution is not authorized.

- 27 tests passed and rolled back. Observability rows and paper accounts are 0. No strategy is `VALIDATED`.
- `btis_test` is revision `0152_telemetry_resilience`. Job 109 stays paused at cursor 9,544,050. The stored gap is 5,301 blocks after 9,544,049. The analytics lag is 2,904 blocks. Production was not migrated.
- Mission 27 is not started.

## Mission 26 — Phase 14 — 2026-11-23

Status: the resilience notes are `docs/mission26/RESILIENCE.md`. `execution_enabled` stays false. No fault was injected.

- Resilience is `NOT_EVALUATED`. The checkpoint count is unchanged. Job 109 stays paused.
- `tests/test_mission26_resilience.py` passed and rolled the row back. `btis_test` reached revision `0152_telemetry_resilience`.

## Mission 26 — Phase 13 — 2026-11-23

Status: the security notes are `docs/mission26/SECURITY.md`. `execution_enabled` stays false. A clear scan grants no tool.

- Security is `refused`. No credential is stored.
- `tests/test_mission26_security.py` passed and rolled the row back. `btis_test` reached revision `0151_telemetry_security`.

## Mission 26 — Phase 12 — 2026-11-23

Status: the page notes are `docs/mission26/PAGE.md`. `execution_enabled` stays false.

- `/btbs` has a read-only Observability section. An empty section says `No stored observability.` POST `/btbs` stays 405.
- The research server was restarted so the section can load. Unsigned `/btbs` returns to sign-in.
- `tests/test_mission26_page.py` passed and rolled the rows back.

## Mission 26 — Phase 11 — 2026-11-23

Status: the service-objective notes are `docs/mission26/SLO.md`. `execution_enabled` stays false. No new objective was invented.

- The service objective is `NOT_EVALUATED`. The cited thresholds are 90 seconds, 180 seconds, and 10 blocks. The objective and the error budget stay empty.
- `tests/test_mission26_slo.py` passed and rolled the row back. `btis_test` reached revision `0150_telemetry_slos`.

## Mission 26 — Phase 10 — 2026-11-23

Status: the recovery notes are `docs/mission26/RECOVERY.md`. `execution_enabled` stays false. The archive was not repaired.

- Recovery is `not_authorized`. `reactivate` raises `approval`. Job 109 stays paused.
- `tests/test_mission26_recovery.py` passed and rolled the row back. `btis_test` reached revision `0149_telemetry_recovery`.

## Mission 26 — Phase 09 — 2026-11-23

Status: the impact notes are `docs/mission26/IMPACT.md`. `execution_enabled` stays false.

- The impact is `unresolved`. Paper accounts stay 0.
- `tests/test_mission26_impact.py` passed and rolled the row back. `btis_test` reached revision `0148_telemetry_impacts`.

## Mission 26 — Phase 08 — 2026-11-23

Status: the cause notes are `docs/mission26/CAUSE.md`. `execution_enabled` stays false. The confirmed cause stays empty.

- The cause is `hypothesized`. The stored error marker is `historical_references`.
- `tests/test_mission26_cause.py` passed and rolled the row back. `btis_test` reached revision `0147_telemetry_causes`.

## Mission 26 — Phase 07 — 2026-11-23

Status: the anomaly notes are `docs/mission26/ANOMALY.md`. `execution_enabled` stays false. No containment was run.

- The anomaly is `observed`. The change point stays empty.
- `tests/test_mission26_anomaly.py` passed and rolled the row back. `btis_test` reached revision `0146_telemetry_anomalies`.

## Mission 26 — Phase 06 — 2026-11-23

Status: the paper notes are `docs/mission26/PAPER.md`. `execution_enabled` stays false. An empty ledger is not execution quality.

- Paper observability is `NOT_EVALUATED`. Decisions, accounts, fills, and orders are 0.
- `tests/test_mission26_paper.py` passed and rolled the row back. `btis_test` reached revision `0145_telemetry_paper`.

## Mission 26 — Phase 05 — 2026-11-23

Status: the research notes are `docs/mission26/RESEARCH.md`. `execution_enabled` stays false. No scientific conclusion was changed.

- Research observability is `NOT_EVALUATED`. Campaigns, agent rows, and certification rows are 0.
- `tests/test_mission26_research.py` passed and rolled the row back. `btis_test` reached revision `0144_telemetry_research`.

## Mission 26 — Phase 04 — 2026-11-23

Status: the chain notes are `docs/mission26/CHAIN.md`. `execution_enabled` stays false.

- Chain health is `FAIL`. The measured gap is 5,301 blocks after 9,544,049. The analytics lag is 2,904 blocks.
- `tests/test_mission26_chain.py` passed and rolled the row back. `btis_test` reached revision `0143_telemetry_chain`.

## Mission 26 — Phase 03 — 2026-11-23

Status: the trace notes are `docs/mission26/TRACE.md`. `execution_enabled` stays false. No missing link was fabricated.

- The trace is `unverified`. Parent links and child links are 0.
- `tests/test_mission26_trace.py` passed and rolled the row back. `btis_test` reached revision `0142_telemetry_traces`.

## Mission 26 — Phase 02 — 2026-11-23

Status: the telemetry notes are `docs/mission26/TELEMETRY.md`. `execution_enabled` stays false. No correlation ID was invented.

- Telemetry is `unknown`. Event, observation, and availability times stay empty. Retention and the resource limit stay empty.
- `tests/test_mission26_telemetry.py` passed and rolled the row back. `btis_test` reached revision `0141_telemetry_contracts`.

## Mission 26 — Phase 01 — 2026-11-23

Status: the readiness audit is `docs/mission26/READINESS_AUDIT.md`. No implementation file was changed. `execution_enabled` stays false.

- Correlation IDs, traces, operational incidents, certification results, and paper accounts are 0. The Mission 16 decision stays `FAIL` when recomputed.
- `btis_test` is revision `0140_qa_governance`. Job 109 stays paused at cursor 9,544,050. The stored gap is 5,301 blocks after 9,544,049. The analytics lag is 2,904 blocks. Production was not migrated.

## Mission 25 — Phase 15 — 2026-11-23

Status: COMPLETE. The acceptance notes are `docs/mission25/ACCEPTANCE.md`. `execution_enabled` stays false. Live execution is not authorized.

- 27 tests passed and rolled back. Quality rows, certification results, and paper accounts are 0. No strategy is `VALIDATED`.
- `btis_test` is revision `0140_qa_governance`. Job 109 stays paused at cursor 9,544,050. The stored gap is 5,301 blocks after 9,544,049. Production was not migrated.
- Mission 26 is not started.

## Mission 25 — Phase 14 — 2026-11-23

Status: the governance notes are `docs/mission25/GOVERNANCE.md`. `execution_enabled` stays false. Certification does not authorize live trading.

- Governance is `FAIL`. The decision stays `FAIL`, the release stays `REJECTED`, and the agent decision stays `not_authorized`.
- `tests/test_mission25_governance.py` passed and rolled the rows back.

## Mission 25 — Phase 13 — 2026-11-23

Status: the page notes are `docs/mission25/PAGE.md`. `execution_enabled` stays false.

- `/btbs` has a read-only Quality assurance section. An empty section says `No stored quality assurance.` POST `/btbs` stays 405.
- The research server was restarted so the section can load. Unsigned `/btbs` returns to sign-in.
- `tests/test_mission25_page.py` passed and rolled the rows back.

## Mission 25 — Phase 12 — 2026-11-23

Status: the incident notes are `docs/mission25/INCIDENT.md`. `execution_enabled` stays false. No certification was restored.

- The incident is `preserved`. `reactivate` raises `approval`.
- `tests/test_mission25_incident.py` passed and rolled the rows back. `btis_test` reached revision `0139_qa_incidents`.

## Mission 25 — Phase 11 — 2026-11-23

Status: the lifecycle notes are `docs/mission25/LIFECYCLE.md`. `execution_enabled` stays false.

- The lifecycle is `REJECTED`. `CERTIFIED` stays unwritten.
- `tests/test_mission25_lifecycle.py` passed and rolled the rows back. `btis_test` reached revision `0138_qa_lifecycles`.

## Mission 25 — Phase 10 — 2026-11-23

Status: the package notes are `docs/mission25/PACKAGE.md`. `execution_enabled` stays false.

- The package is `ineligible`. The fingerprint identifies the refusal.
- `tests/test_mission25_package.py` passed and rolled the rows back. `btis_test` reached revision `0137_qa_packages`.

## Mission 25 — Phase 09 — 2026-11-23

Status: the drift notes are `docs/mission25/DRIFT.md`. `execution_enabled` stays false.

- Drift monitoring is `NOT_EVALUATED`. The stored gap is not a drift statistic.
- `tests/test_mission25_drift.py` passed and rolled the rows back. `btis_test` reached revision `0136_qa_drift`.

## Mission 25 — Phase 08 — 2026-11-23

Status: the security notes are `docs/mission25/SECURITY.md`. `execution_enabled` stays false. No tool was granted.

- Security is `refused`. The signing scan is clear. Untrusted text does not change authorization.
- `tests/test_mission25_security.py` passed and rolled the rows back. `btis_test` reached revision `0135_qa_security`.

## Mission 25 — Phase 07 — 2026-11-23

Status: the reliability notes are `docs/mission25/RELIABILITY.md`. `execution_enabled` stays false. No fault was injected.

- Reliability is `NOT_EVALUATED`. Job 109 stays paused at cursor 9,544,050.
- `tests/test_mission25_reliability.py` passed and rolled the rows back. `btis_test` reached revision `0134_qa_reliability`.

## Mission 25 — Phase 06 — 2026-11-23

Status: the independence notes are `docs/mission25/INDEPENDENCE.md`. `execution_enabled` stays false.

- Independence is `unresolved`. Independent reviewers are 0. Agreement is not proof.
- `tests/test_mission25_independence.py` passed and rolled the rows back. `btis_test` reached revision `0133_qa_independence`.

## Mission 25 — Phase 05 — 2026-11-23

Status: the statistics notes are `docs/mission25/STATISTICS.md`. `execution_enabled` stays false. Run 82 was not copied.

- Statistical QA is `NOT_EVALUATED`. The holdout stays unsearched.
- `tests/test_mission25_statistics.py` passed and rolled the rows back. `btis_test` reached revision `0132_qa_statistics`.

## Mission 25 — Phase 04 — 2026-11-23

Status: the evidence notes are `docs/mission25/EVIDENCE.md`. `execution_enabled` stays false. No observation was fabricated.

- Evidence is `unverified`. The paper outcome stays empty.
- `tests/test_mission25_evidence.py` passed and rolled the rows back. `btis_test` reached revision `0131_qa_evidence`.

## Mission 25 — Phase 03 — 2026-11-23

Status: the benchmark notes are `docs/mission25/BENCHMARK.md`. `execution_enabled` stays false. No fixture block was fabricated.

- Benchmarks are `NOT_EVALUATED`. Known-valid cases are 0. The known-invalid case is the measured gap.
- `tests/test_mission25_benchmark.py` passed and rolled the rows back. `btis_test` reached revision `0130_qa_benchmarks`.

## Mission 25 — Phase 02 — 2026-11-23

Status: the contract notes are `docs/mission25/CONTRACT.md`. `execution_enabled` stays false. No quality score was stored.

- Quality contracts are `uncontracted`. Eligibility stays false. Limits stay empty.
- `tests/test_mission25_contract.py` passed and rolled the row back. `btis_test` reached revision `0129_qa_contracts`.

## Mission 25 — Phase 01 — 2026-11-23

Status: the readiness audit is `docs/mission25/READINESS_AUDIT.md`. No implementation file was changed. `execution_enabled` stays false.

- Research campaigns, agent rows, certification results, and paper accounts are 0. The Mission 16 decision stays `FAIL` when recomputed. The release stays `REJECTED` when recomputed.
- `btis_test` is revision `0128_agent_reliability`. Job 109 stays paused at cursor 9,544,050. The stored gap is 5,301 blocks after 9,544,049. Production was not migrated.

## Mission 24 — Phase 15 — 2026-11-23

Status: COMPLETE. The acceptance notes are `docs/mission24/ACCEPTANCE.md`. `execution_enabled` stays false. Live execution is not authorized.

- 27 tests passed and rolled back. Agent rows, paper releases, certification results, and paper accounts are 0. No strategy is `VALIDATED`.
- `btis_test` is revision `0128_agent_reliability`. Job 109 stays paused at cursor 9,544,050. The stored gap is 5,301 blocks after 9,544,049. Production was not migrated.
- Mission 25 is not started.

## Mission 24 — Phase 14 — 2026-11-23

Status: the reliability notes are `docs/mission24/RELIABILITY.md`. `execution_enabled` stays false. No fault was injected.

- Reliability is `NOT_EVALUATED`. Job 109 stays paused at cursor 9,544,050. No checkpoint was deleted.
- `tests/test_mission24_reliability.py` passed and rolled the rows back.

## Mission 24 — Phase 13 — 2026-11-23

Status: the page notes are `docs/mission24/PAGE.md`. `execution_enabled` stays false.

- `/btbs` has a read-only Agents section. An empty section says `No stored research agent.` POST `/btbs` stays 405.
- The research server was restarted so the section can load. Unsigned `/btbs` returns to sign-in.
- `tests/test_mission24_page.py` passed and rolled the rows back.

## Mission 24 — Phase 12 — 2026-11-23

Status: the reproduction notes are `docs/mission24/REPRODUCTION.md`. `execution_enabled` stays false.

- Reproduction is `NOT_EVALUATED`. Every code hash is `0`. Seeds stay empty.
- `tests/test_mission24_reproduction.py` passed and rolled the rows back. `btis_test` reached revision `0127_agent_reproductions`.

## Mission 24 — Phase 11 — 2026-11-23

Status: the permission notes are `docs/mission24/PERMISSION.md`. `execution_enabled` stays false. No tool was granted.

- Permissions are `refused`. Budget, timeout, and memory quota stay empty.
- `tests/test_mission24_permission.py` passed and rolled the rows back. `btis_test` reached revision `0126_agent_permissions`.

## Mission 24 — Phase 10 — 2026-11-23

Status: the decision notes are `docs/mission24/DECISION.md`. `execution_enabled` stays false. No account was opened.

- The decision is `not_authorized`. `reactivate` raises `approval`.
- `tests/test_mission24_decision.py` passed and rolled the rows back. `btis_test` reached revision `0125_agent_decisions`.

## Mission 24 — Phase 09 — 2026-11-23

Status: the aggregation notes are `docs/mission24/AGGREGATION.md`. `execution_enabled` stays false.

- Aggregation is `unresolved`. Confidence stays empty. Agreement is not stored as proof.
- `tests/test_mission24_aggregation.py` passed and rolled the rows back. `btis_test` reached revision `0124_agent_aggregations`.

## Mission 24 — Phase 08 — 2026-11-23

Status: the risk notes are `docs/mission24/RISK.md`. `execution_enabled` stays false. No `APPROVE` decision was written.

- The risk review is `NOT_EVALUATED`. Correlation rows are 0. Virtual capital stays empty.
- `tests/test_mission24_risk.py` passed and rolled the rows back. `btis_test` reached revision `0123_agent_risk_reviews`.

## Mission 24 — Phase 07 — 2026-11-23

Status: the adversarial notes are `docs/mission24/ADVERSARIAL.md`. `execution_enabled` stays false. No finding was deleted.

- The adversarial review is `abstained`. The gap, the absent paper outcome, and the rejected release stay.
- `tests/test_mission24_adversarial.py` passed and rolled the rows back. `btis_test` reached revision `0122_agent_adversarial`.

## Mission 24 — Phase 06 — 2026-11-23

Status: the validation notes are `docs/mission24/VALIDATION.md`. `execution_enabled` stays false. Run 82 was not copied.

- Validation is `NOT_EVALUATED`. The holdout stays unsearched. `cross_subnet` stays false. Significance stays empty.
- `tests/test_mission24_validation.py` passed and rolled the rows back. `btis_test` reached revision `0121_agent_validations`.

## Mission 24 — Phase 05 — 2026-11-23

Status: the research-agent notes are `docs/mission24/RESEARCH.md`. `execution_enabled` stays false. No campaign was authorized.

- The research agent is `not_authorized`. Campaigns are 0. The four templates stay unbound.
- `tests/test_mission24_research.py` passed and rolled the rows back. `btis_test` is revision `0120_agent_research`. Production was not migrated.

## Mission 24 — Phase 04 — 2026-11-23

Status: the provenance notes are `docs/mission24/PROVENANCE.md`. `execution_enabled` stays false. No observation was fabricated.

- Provenance is `unverified`. The measured gap is 5,301 blocks after 9,544,049. No stored block has spec 494.
- `tests/test_mission24_provenance.py` passed and rolled the rows back. `btis_test` is revision `0119_agent_provenance`. Production was not migrated.

## Mission 24 — Phase 03 — 2026-11-23

Status: the coordinator notes are `docs/mission24/COORDINATOR.md`. `execution_enabled` stays false. No privilege was escalated.

- Coordination is `not_scheduled`. Tasks and dependency edges are 0. Job 109 stays paused at cursor 9,544,050.
- `tests/test_mission24_coordinator.py` passed and rolled the rows back. `btis_test` is revision `0118_agent_coordinators`. Production was not migrated.

## Mission 24 — Phase 02 — 2026-11-23

Status: the contract notes are `docs/mission24/CONTRACT.md`. `execution_enabled` stays false. No tool was granted.

- Agent contracts are `uncontracted`. The nine roles abstain. Authority stays empty.
- `tests/test_mission24_contract.py` passed and rolled the row back. `btis_test` is revision `0117_agent_contracts`. Production was not migrated.

## Mission 24 — Phase 01 — 2026-11-23

Status: the readiness audit is `docs/mission24/READINESS_AUDIT.md`. No implementation file was changed. `execution_enabled` stays false.

- Research campaigns, agent rows, and paper accounts are 0. The Mission 16 decision stays `FAIL`. The release stays `REJECTED`.
- `btis_test` is revision `0116_learning_governance`. Job 109 stays paused at cursor 9,544,050. The stored gap is 5,301 blocks after 9,544,049. Production was not migrated.

## Mission 23 — Phase 15 — 2026-11-23

Status: COMPLETE. The acceptance notes are `docs/mission23/ACCEPTANCE.md`. `execution_enabled` stays false. Live execution is not authorized.

- Twenty-seven tests passed and rolled their rows back. `btis_test` is revision `0116_learning_governance`. The release stays `REJECTED`. The Mission 16 decision remains `FAIL`. Learning does not authorize a release.
- Alembic assertions in the Mission 13 through 23 tests now expect that revision. Schema tests that expect revision `0005` were not run. Job 109 stays paused at cursor 9,544,050. The stored gap is 5,301 blocks after 9,544,049. Production was not migrated.

## Mission 23 — Phase 14 — 2026-11-23

Status: the governance notes are `docs/mission23/GOVERNANCE.md`. `execution_enabled` stays false. Learning does not authorize a release.

- Governance is `FAIL`. The signing scan is clear. The Mission 16 decision stays `FAIL`. The release stays `REJECTED`.
- `tests/test_mission23_governance.py` passed and rolled the rows back. `btis_test` is revision `0116_learning_governance`. Job 109 stays paused at cursor 9,544,050. Production was not migrated.

## Mission 23 — Phase 13 — 2026-11-23

Status: the page notes are `docs/mission23/PAGE.md`. `execution_enabled` stays false. The Learning section is read-only.

- An empty page says `No stored learning.` Stored rows show `unreconciled`, `not_attributed`, `not_compared`, `NOT_EVALUATED`, `not_calibrated`, `not_authorized`, `sealed`, and `not_recommended`. `POST /btbs` returns 405.
- `tests/test_mission23_page.py` passed and rolled the rows back. `btis_test` is revision `0115_learning_challengers`. Job 109 stays paused at cursor 9,544,050. Production was not migrated.

## Mission 23 — Phase 12 — 2026-11-23

Status: the challenger notes are `docs/mission23/CHALLENGER.md`. `execution_enabled` stays false. No champion was replaced.

- Champion–challenger comparison is `not_compared`. Virtual capital stays empty. Run 82 was not copied.
- `tests/test_mission23_challenger.py` passed and rolled the rows back. `btis_test` is revision `0115_learning_challengers`. Job 109 stays paused at cursor 9,544,050. Production was not migrated.

## Mission 23 — Phase 11 — 2026-11-23

Status: the lifecycle notes are `docs/mission23/LIFECYCLE.md`. `execution_enabled` stays false. No recommendation name was written.

- The lifecycle is `not_recommended`. `reactivate` raises `approval`. Approving risk decisions stay 0.
- `tests/test_mission23_lifecycle.py` passed and rolled the rows back. `btis_test` is revision `0114_learning_lifecycles`. Job 109 stays paused at cursor 9,544,050. The stored gap is 5,301 blocks after 9,544,049. Production was not migrated.

## Mission 23 — Phase 10 — 2026-11-23

Status: the portfolio notes are `docs/mission23/PORTFOLIO.md`. `execution_enabled` stays false. Virtual capital stays empty.

- Portfolio learning is `NOT_EVALUATED`. Correlation rows are 0. Covariance, diversification, concentration, turnover, tail loss, and utility stay empty.
- `tests/test_mission23_portfolio.py` passed and rolled the rows back. `btis_test` is revision `0113_learning_portfolios`. Production was not migrated.

## Mission 23 — Phase 09 — 2026-11-23

Status: the safeguard notes are `docs/mission23/SAFEGUARD.md`. `execution_enabled` stays false. The holdout was not searched.

- Safeguards are `sealed`. The gap of 5,637 blocks after 9,543,713 is not an untouched holdout. A paper period is absent.
- `tests/test_mission23_safeguard.py` passed and rolled the rows back. `btis_test` is revision `0112_learning_safeguards`. Production was not migrated.

## Mission 23 — Phase 08 — 2026-11-23

Status: the feedback notes are `docs/mission23/FEEDBACK.md`. `execution_enabled` stays false. No hypothesis was generated.

- Research feedback is `not_authorized`. Campaigns are 0. The four templates stay unbound. Budgets stay empty.
- `tests/test_mission23_feedback.py` passed and rolled the rows back. `btis_test` is revision `0111_learning_feedback`. Production was not migrated.

## Mission 23 — Phase 07 — 2026-11-23

Status: the degradation notes are `docs/mission23/DEGRADATION.md`. `execution_enabled` stays false. No sequential statistic was stored.

- Degradation is `NOT_EVALUATED`. Monitoring drift rows are 0. The safety reading is the Mission 16 decision `FAIL`.
- `tests/test_mission23_degradation.py` passed and rolled the rows back. `btis_test` is revision `0110_learning_degradations`. Production was not migrated.

## Mission 23 — Phase 06 — 2026-11-23

Status: the cost notes are `docs/mission23/COST.md`. `execution_enabled` stays false. A stored zero is not a learned price impact.

- Cost learning is `not_calibrated`. Six quotes are cited. Learned price impact stays empty. No fill was calibrated.
- `tests/test_mission23_cost.py` passed and rolled the rows back. `btis_test` is revision `0109_learning_costs`. Production was not migrated.

## Mission 23 — Phase 05 — 2026-11-23

Status: the calibration notes are `docs/mission23/CALIBRATION.md`. `execution_enabled` stays false. No horizon was stored.

- Calibration is `NOT_EVALUATED`. Signal outcomes are 0. No score is a probability.
- `tests/test_mission23_calibration.py` passed and rolled the rows back. `btis_test` is revision `0108_learning_calibrations`. Production was not migrated.

## Mission 23 — Phase 04 — 2026-11-23

Status: the gap notes are `docs/mission23/GAP.md`. `execution_enabled` stays false. Execution quality is not claimed.

- The research-to-paper gap is `not_compared`. Run 82 stays a backtest. Uncertainty stays empty.
- `tests/test_mission23_gap.py` passed and rolled the rows back. `btis_test` is revision `0107_learning_gaps`. Production was not migrated.

## Mission 23 — Phase 03 — 2026-11-23

Status: the attribution notes are `docs/mission23/ATTRIBUTION.md`. `execution_enabled` stays false. Run 82 was not copied.

- Attribution is `not_attributed`. The journal is empty. Uncertainty stays empty.
- `tests/test_mission23_attribution.py` passed and rolled the rows back. `btis_test` is revision `0106_learning_attributions`. Production was not migrated.

## Mission 23 — Phase 02 — 2026-11-23

Status: the outcome notes are `docs/mission23/OUTCOME.md`. `execution_enabled` stays false. No paper fill was reconciled.

- The outcome is `unreconciled`. Event, observation, and availability times stay empty. The 1,536 signals stay `UNVALIDATED`.
- `tests/test_mission23_outcome.py` passed and rolled the row back. `btis_test` is revision `0105_learning_outcomes`. Production was not migrated.

## Mission 23 — Phase 01 — 2026-11-23

Status: the readiness audit is `docs/mission23/READINESS_AUDIT.md`. No implementation file was changed. `execution_enabled` stays false.

- Paper accounts, fills, and learning rows are 0. Signals stay `UNVALIDATED`. The Mission 22 release stays `REJECTED`. The Mission 16 decision stays `FAIL`.
- `btis_test` is revision `0104_paper_release_securities`. Job 109 stays paused at cursor 9,543,714. Production was not migrated.

## Mission 22 — Phase 15 — 2026-11-23

Status: COMPLETE. The acceptance notes are `docs/mission22/ACCEPTANCE.md`. `execution_enabled` stays false. Live execution is not authorized.

- Twenty-seven tests passed and rolled their rows back. `btis_test` is revision `0104_paper_release_securities`. The release stays `REJECTED`. The Mission 16 decision remains `FAIL`.
- Alembic assertions in the Mission 13 through 22 tests now expect that revision. Schema tests that expect revision `0005` were not run. Job 109 stays paused at cursor 9,543,714. Production was not migrated.

## Mission 22 — Phase 14 — 2026-11-23

Status: the security notes are `docs/mission22/SECURITY.md`. `execution_enabled` stays false. A clear signing scan is not an authorization.

- Security is `FAIL`. The signing scan is clear. Governance is absent. The Mission 16 decision stays `FAIL`.
- `tests/test_mission22_security.py` passed and rolled the rows back. `btis_test` is revision `0104_paper_release_securities`. Production was not migrated.

## Mission 22 — Phase 13 — 2026-11-23

Status: the page notes are `docs/mission22/PAGE.md`. `execution_enabled` stays false. The Release section is read-only.

- An empty page says `No stored paper release.` Stored rows show `REJECTED`, `ineligible`, `refused`, `FAIL`, `not_opened`, `NOT_EVALUATED`, and `not_transitioned`. `POST /btbs` returns 405.
- `tests/test_mission22_page.py` passed and rolled the rows back. `btis_test` is revision `0103_paper_release_reliabilities`. Production was not migrated.

## Mission 22 — Phase 12 — 2026-11-23

Status: the reliability notes are `docs/mission22/RELIABILITY.md`. `execution_enabled` stays false. No fault was injected.

- Reliability is `NOT_EVALUATED`. Job 109 stays paused at cursor 9,543,714. No worker was stopped and no checkpoint was deleted.
- `tests/test_mission22_reliability.py` passed and rolled the row back. `btis_test` is revision `0103_paper_release_reliabilities`. Production was not migrated.

## Mission 22 — Phase 11 — 2026-11-23

Status: the lifecycle notes are `docs/mission22/LIFECYCLE.md`. `execution_enabled` stays false. No other release state was written.

- The lifecycle is `REJECTED`. Job 109 stays paused at cursor 9,543,714.
- `tests/test_mission22_lifecycle.py` passed and rolled the rows back. `btis_test` is revision `0102_paper_release_lifecycles`. Production was not migrated.

## Mission 22 — Phase 10 — 2026-11-23

Status: the suspension notes are `docs/mission22/SUSPENSION.md`. `execution_enabled` stays false. No release was restored.

- Suspension is `not_transitioned`. Nothing is active. `reactivate` raises `approval`.
- `tests/test_mission22_suspension.py` passed and rolled the row back. `btis_test` is revision `0101_paper_release_suspensions`. Production was not migrated.

## Mission 22 — Phase 09 — 2026-11-23

Status: the validation notes are `docs/mission22/VALIDATION.md`. `execution_enabled` stays false. No release is active.

- Continuous validation is `NOT_EVALUATED`. The journal is empty. Run 82 stays −19,248,739 rao and is not a drift result.
- `tests/test_mission22_validation.py` passed and rolled the row back. `btis_test` is revision `0100_paper_release_validations`. Production was not migrated.

## Mission 22 — Phase 08 — 2026-11-23

Status: the activation notes are `docs/mission22/ACTIVATION.md`. `execution_enabled` stays false. No paper account was opened.

- Activation is `refused`. The release stays `REJECTED`. Governance is absent. Preflight and the Mission 16 decision stay FAIL.
- `tests/test_mission22_activation.py` passed and rolled the rows back. `btis_test` is revision `0099_paper_release_activations`. Production was not migrated.

## Mission 22 — Phase 07 — 2026-11-23

Status: the canary notes are `docs/mission22/CANARY.md`. `execution_enabled` stays false. No paper account was opened.

- Canary deployment is `refused`. No separate approval is stored. Virtual capital and exposure stay empty. The refusal is not an activation.
- `tests/test_mission22_canary.py` passed and rolled the row back. `btis_test` is revision `0098_paper_release_canaries`. Production was not migrated.

## Mission 22 — Phase 06 — 2026-11-23

Status: the shadow notes are `docs/mission22/SHADOW.md`. `execution_enabled` stays false. No paper account was opened.

- Shadow deployment is `not_opened`. Paper accounts and journal entries stay 0. The active book is unchanged.
- `tests/test_mission22_shadow.py` passed and rolled the row back. `btis_test` is revision `0097_paper_release_shadows`. Production was not migrated.

## Mission 22 — Phase 05 — 2026-11-23

Status: the preflight notes are `docs/mission22/PREFLIGHT.md`. `execution_enabled` stays false. No worker was started.

- Preflight is `FAIL`. The gap is 5,637 blocks after 9,543,713. No upgrade row reaches spec 493. The analytics lag is 2,904 blocks. Job 109 stays paused. The Mission 16 decision stays FAIL.
- `tests/test_mission22_preflight.py` passed and rolled the rows back. `btis_test` is revision `0096_paper_release_preflights`. Production was not migrated.

## Mission 22 — Phase 04 — 2026-11-23

Status: the approval notes are `docs/mission22/APPROVAL.md`. `execution_enabled` stays false. No strategy was activated.

- The release approval is `refused`. Governance is absent. The Mission 16 decision stays FAIL. Research does not approve its own release.
- `tests/test_mission22_approval.py` passed and rolled the rows back. `btis_test` is revision `0095_paper_release_approvals`. Production was not migrated.

## Mission 22 — Phase 03 — 2026-11-23

Status: the evidence notes are `docs/mission22/EVIDENCE.md`. `execution_enabled` stays false. Run 82 was not copied.

- The evidence is `ineligible`. Accepted datasets are 0. The holdout was not searched. `cross_subnet` stays false.
- `tests/test_mission22_evidence.py` passed and rolled the row back. `btis_test` is revision `0094_paper_release_evidence`. Production was not migrated.

## Mission 22 — Phase 02 — 2026-11-23

Status: the release notes are `docs/mission22/RELEASE.md`. `execution_enabled` stays false. No package was built.

- The release is `REJECTED`. The code hash is unverifiable. Virtual capital and exposure stay empty. No paper account was opened.
- `tests/test_mission22_release.py` passed and rolled the row back. `btis_test` is revision `0093_paper_releases`. Production was not migrated.

## Mission 22 — Phase 01 — 2026-11-23

Status: the readiness audit is `docs/mission22/READINESS_AUDIT.md`. No implementation file was changed. `execution_enabled` stays false.

- `btis_test` is revision `0092_research_recoveries`. Research campaigns, candidates, paper accounts, and certification results are 0. There is no paper release table. The gap is 5,637 blocks. Job 109 stays paused.
- Phase 02 records one rejected release. It starts when you approve it.

## Mission 21 — Phase 15 — 2026-11-23

Status: COMPLETE. The acceptance notes are `docs/mission21/ACCEPTANCE.md`. `execution_enabled` stays false. Live execution is not authorized.

- Twenty-seven tests passed and rolled their rows back: thirteen Mission 21 tests, eleven Mission 16 certification tests, and the isolation scan. The Mission 16 decision remains FAIL.
- `btis_test` is revision `0092_research_recoveries`. The gap is still 5,637 blocks after 9,543,713. Job 109 stays paused at cursor 9,543,714. Production was not migrated.

## Mission 21 — Phase 14 — 2026-11-23

Status: the page notes are `docs/mission21/PAGE.md`. `execution_enabled` stays false. The Research orchestration section is read-only.

- An empty store says “No stored research campaign.” POST `/btbs` stays 405. The research server was restarted so the section loads.
- `tests/test_mission21_page.py` passed and rolled the rows back. `btis_test` is revision `0092_research_recoveries`. Production was not migrated.

## Mission 21 — Phase 13 — 2026-11-23

Status: the recovery notes are `docs/mission21/RECOVERY.md`. `execution_enabled` stays false. No fault was injected.

- Recovery is `NOT_EVALUATED`. Job 109 stays paused at cursor 9,543,714. No worker was stopped and no checkpoint was deleted.
- `tests/test_mission21_recovery.py` passed and rolled the row back. `btis_test` is revision `0092_research_recoveries`. Production was not migrated.

## Mission 21 — Phase 12 — 2026-11-23

Status: the promotion notes are `docs/mission21/PROMOTION.md`. `execution_enabled` stays false. No strategy was activated.

- The promotion is `refused`. Governance is absent. The Mission 16 decision stays FAIL. Approving risk decisions stay 0.
- `tests/test_mission21_promotion.py` passed and rolled the rows back. `btis_test` is revision `0091_research_promotions`. Production was not migrated.

## Mission 21 — Phase 11 — 2026-11-23

Status: the reproduction notes are `docs/mission21/REPRODUCTION.md`. `execution_enabled` stays false. No replay was run.

- The reading is `not_reproduced`. Twelve strategy versions have code hash `0`, so the code hash is unverifiable.
- `tests/test_mission21_reproduction.py` passed and rolled the row back. `btis_test` is revision `0090_research_reproductions`. Production was not migrated.

## Mission 21 — Phase 10 — 2026-11-23

Status: the comparison notes are `docs/mission21/COMPARISON.md`. `execution_enabled` stays false. No paper account was opened.

- The champion comparison is `not_compared`. Paper accounts are 0. No challenger was promoted.
- `tests/test_mission21_comparison.py` passed and rolled the row back. `btis_test` is revision `0089_research_champions`. Production was not migrated.

## Mission 21 — Phase 09 — 2026-11-23

Status: the candidate notes are `docs/mission21/CANDIDATES.md`. `execution_enabled` stays false. No confidence was stored.

- The candidate is `ineligible`. Out-of-sample P&L, drawdown, costs, liquidity, turnover, and regime robustness stay empty.
- `tests/test_mission21_candidate.py` passed and rolled the row back. `btis_test` is revision `0088_research_candidates`. Production was not migrated.

## Mission 21 — Phase 08 — 2026-11-23

Status: the priority notes are `docs/mission21/PRIORITY.md`. `execution_enabled` stays false. No information gain was stored.

- The reading is `not_prioritized`. It does not override the empty validation or the empty budget.
- `tests/test_mission21_priority.py` passed and rolled the row back. `btis_test` is revision `0087_research_priorities`. Production was not migrated.

## Mission 21 — Phase 07 — 2026-11-23

Status: the statistics notes are `docs/mission21/STATISTICS.md`. `execution_enabled` stays false. No significance was stored.

- The reading is `not_evaluated`. Accepted datasets are 0. The holdout was not searched. `cross_subnet` stays false.
- `tests/test_mission21_statistics.py` passed and rolled the row back. `btis_test` is revision `0086_research_statistics`. Production was not migrated.

## Mission 21 — Phase 06 — 2026-11-23

Status: the experiment notes are `docs/mission21/EXPERIMENTS.md`. `execution_enabled` stays false. No experiment was run.

- The reading is `not_run`. Trials are 0. Search was not invoked. Run 82 stays −19,248,739 rao and is not copied.
- `tests/test_mission21_experiment.py` passed and rolled the row back. `btis_test` is revision `0085_research_experiments`. Production was not migrated.

## Mission 21 — Phase 05 — 2026-11-23

Status: the resource notes are `docs/mission21/RESOURCES.md`. `execution_enabled` stays false. No budget was stored.

- The reading is `not_budgeted`. Experiment count, concurrency, memory, storage, and timeout stay empty. A retry returns the same row. Job 109 stays paused at cursor 9,543,714.
- `tests/test_mission21_budget.py` passed and rolled the row back. `btis_test` is revision `0084_research_budgets`. Production was not migrated.

## Mission 21 — Phase 04 — 2026-11-23

Status: the workflow notes are `docs/mission21/WORKFLOW.md`. `execution_enabled` stays false. No dependency job was inserted.

- The workflow is `not_scheduled`. Dataset construction, search, backtest, and walk-forward were not run. Job 109 stays paused at cursor 9,543,714.
- `tests/test_mission21_workflow.py` passed and rolled the row back. `btis_test` is revision `0083_research_workflows`. Production was not migrated.

## Mission 21 — Phase 03 — 2026-11-23

Status: the hypothesis notes are `docs/mission21/HYPOTHESES.md`. `execution_enabled` stays false. No hypothesis was bound.

- The registry is `not_registered`. The four template names stay unbound. Approvals are 0, so a duplicate count is not a trading approval.
- `tests/test_mission21_hypothesis.py` passed and rolled the row back. `btis_test` is revision `0082_research_hypotheses`. Production was not migrated.

## Mission 21 — Phase 02 — 2026-11-23

Status: the campaign notes are `docs/mission21/CAMPAIGN.md`. `execution_enabled` stays false. No campaign was started.

- The campaign is `not_authorized`. The window is rejected with a gap of 5,637 blocks. No compute budget is stored. Job 109 stays paused at cursor 9,543,714.
- `tests/test_mission21_campaign.py` passed and rolled the rows back. `btis_test` is revision `0081_research_campaigns`. Production was not migrated.

## Mission 21 — Phase 01 — 2026-11-23

Status: the readiness audit is `docs/mission21/READINESS_AUDIT.md`. No implementation file was changed. `execution_enabled` stays false.

- `btis_test` is revision `0080_regime_certifications`. Research datasets, hypotheses, trials, and folds are 0. There is no research campaign table. The gap is 5,637 blocks. Job 109 stays paused.
- Phase 02 records one unauthorized campaign. It starts when you approve it.

## Mission 20 — Phase 15 — 2026-11-23

Status: COMPLETE. The acceptance notes are `docs/mission20/ACCEPTANCE.md`. `execution_enabled` stays false. Live execution is not authorized.

- Twenty-seven tests passed and rolled their rows back: thirteen Mission 20 tests, eleven Mission 16 certification tests, and the isolation scan. The Mission 16 decision remains FAIL.
- `btis_test` is revision `0080_regime_certifications`. The gap is still 5,637 blocks after 9,543,713. Job 109 stays paused at cursor 9,543,714. Production was not migrated.

## Mission 20 — Phase 14 — 2026-11-23

Status: the certification notes are `docs/mission20/CERTIFICATION.md`. `execution_enabled` stays false. Live execution is not authorized.

- Certification compatibility is `FAIL`. Governance is absent. No stored requirement state was changed to `PASS`.
- `tests/test_mission20_certification.py` passed and rolled the rows back. `btis_test` is revision `0080_regime_certifications`. Production was not migrated.

## Mission 20 — Phase 13 — 2026-11-23

Status: the page notes are `docs/mission20/PAGE.md`. `execution_enabled` stays false. The Regime section is read-only.

- An empty store says “No stored regime.” POST `/btbs` stays 405. The research server was restarted so the section loads.
- `tests/test_mission20_page.py` passed and rolled the rows back. `btis_test` is revision `0079_regime_model_lifecycles`. Production was not migrated.

## Mission 20 — Phase 12 — 2026-11-23

Status: the lifecycle notes are `docs/mission20/LIFECYCLE.md`. `execution_enabled` stays false. No model was retrained.

- The model lifecycle is `not_registered`. Stored code hashes are `0`, so the code hash is unverifiable. No replacement was activated.
- `tests/test_mission20_lifecycle.py` passed and rolled the row back. `btis_test` is revision `0079_regime_model_lifecycles`. Production was not migrated.

## Mission 20 — Phase 11 — 2026-11-23

Status: the comparison notes are `docs/mission20/COMPARISON.md`. `execution_enabled` stays false. No paper account was opened.

- The champion comparison is `not_compared`. Paper accounts are 0. No challenger was promoted.
- `tests/test_mission20_comparison.py` passed and rolled the row back. `btis_test` is revision `0078_regime_comparisons`. Production was not migrated.

## Mission 20 — Phase 10 — 2026-11-23

Status: the walk-forward notes are `docs/mission20/WALK.md`. `execution_enabled` stays false. The holdout was not searched.

- Walk-forward validation is `not_scored`. Accepted datasets and folds are 0. `cross_subnet` stays false.
- `tests/test_mission20_walk.py` passed and rolled the row back. `btis_test` is revision `0077_regime_walks`. Production was not migrated.

## Mission 20 — Phase 09 — 2026-11-23

Status: the adaptation notes are `docs/mission20/ADAPTATION.md`. `execution_enabled` stays false. Exposure was not increased.

- Adaptation is `refused`. Governance is absent. `reactivate` raises approval. No strategy was activated.
- `tests/test_mission20_adaptation.py` passed and rolled the row back. `btis_test` is revision `0076_regime_adaptations`. Production was not migrated.

## Mission 20 — Phase 08 — 2026-11-23

Status: the predictive-risk notes are `docs/mission20/PREDICTIVE.md`. `execution_enabled` stays false. BTRS was not bypassed.

- Predictive risk is `NOT_EVALUATED`. Stored VaR rows are 0. Conditional volatility, liquidity probability, and correlation stress stay empty.
- `tests/test_mission20_predictive.py` passed and rolled the row back. `btis_test` is revision `0075_regime_predictive_risk`. Production was not migrated.

## Mission 20 — Phase 07 — 2026-11-23

Status: the suitability notes are `docs/mission20/SUITABILITY.md`. `execution_enabled` stays false. Run 82 was not copied.

- Suitability is `INSUFFICIENT_DATA`. The empty ledger leaves net P&L, drawdown, and volatility empty.
- `tests/test_mission20_suitability.py` passed and rolled the row back. `btis_test` is revision `0074_regime_suitability`. Production was not migrated.

## Mission 20 — Phase 06 — 2026-11-23

Status: the forecast notes are `docs/mission20/FORECAST.md`. `execution_enabled` stays false. No horizon was stored.

- The forecast is `NOT_EVALUATED`. The probability stays empty. An in-sample label is not forecast skill.
- `tests/test_mission20_forecast.py` passed and rolled the row back. `btis_test` is revision `0073_regime_forecasts`. Production was not migrated.

## Mission 20 — Phase 05 — 2026-11-23

Status: the transition notes are `docs/mission20/TRANSITIONS.md`. `execution_enabled` stays false. No hysteresis length was stored.

- Transitions are `not_observed`. Regime rows are 0 and stored change points are 0. The transition probability and the false-alarm count stay empty.
- `tests/test_mission20_transition.py` passed and rolled the row back. `btis_test` is revision `0072_regime_transitions`. Production was not migrated.

## Mission 20 — Phase 04 — 2026-11-23

Status: the classification notes are `docs/mission20/CLASSIFICATION.md`. `execution_enabled` stays false. Confidence stays empty.

- Classification is `not_applied`. The baseline is `btas-regime-v2`, and regime rows are 0. Clustering and a hidden Markov model stay unspecified.
- `tests/test_mission20_classification.py` passed and rolled the row back. `btis_test` is revision `0071_regime_classifications`. Production was not migrated.

## Mission 20 — Phase 03 — 2026-11-23

Status: the taxonomy notes are `docs/mission20/TAXONOMY.md`. `execution_enabled` stays false. No label was added.

- The taxonomy is `not_applied`. The five stored regime names stay mutually exclusive. `uncertain` is the insufficient-data state.
- `tests/test_mission20_taxonomy.py` passed and rolled the row back. `btis_test` is revision `0070_regime_taxonomies`. Production was not migrated.

## Mission 20 — Phase 02 — 2026-11-23

Status: the dataset notes are `docs/mission20/DATASET.md`. `execution_enabled` stays false. No label was filled.

- The window 9,541,914 through 9,555,569 is rejected as `range_not_stored`. The gap is 5,637 blocks. Regime rows are 0. The fingerprint records that rejection. A second call returns the same row.
- `tests/test_mission20_dataset.py` passed and rolled the rows back. `btis_test` is revision `0069_regime_datasets`. Production was not migrated.

## Mission 20 — Phase 01 — 2026-11-23

Status: the readiness audit is `docs/mission20/READINESS_AUDIT.md`. No implementation file was changed. `execution_enabled` stays false.

- `btis_test` is revision `0068_stress_promotions`. Regime rows and correlation rows are 0. The closed-bucket count is 317 against a required 289, and the regime pass has no checkpoint. The gap is 5,637 blocks. Job 109 stays paused.
- Phase 02 records one rejected regime dataset. It starts when you approve it.

## Mission 19 — Phase 14 — 2026-11-23

Status: COMPLETE. The acceptance notes are `docs/mission19/ACCEPTANCE.md`. `execution_enabled` stays false. Live execution is not authorized.

- Twenty-six tests passed and rolled their rows back: twelve Mission 19 tests, eleven Mission 16 certification tests, and the isolation scan. The Mission 16 decision remains FAIL.
- `btis_test` is revision `0068_stress_promotions`. The gap is still 5,637 blocks after 9,543,713. Job 109 stays paused at cursor 9,543,714. Production was not migrated.

## Mission 19 — Phase 13 — 2026-11-23

Status: the promotion notes are `docs/mission19/PROMOTION.md`. `execution_enabled` stays false. No strategy was activated.

- Risk-model promotion is `refused`. Governance is absent. A lower estimated loss is not a reason to activate. `reactivate` raises approval.
- `tests/test_mission19_promotion.py` passed and rolled the row back. `btis_test` is revision `0068_stress_promotions`. Production was not migrated.

## Mission 19 — Phase 12 — 2026-11-23

Status: the page notes are `docs/mission19/PAGE.md`. `execution_enabled` stays false. The Stress section is read-only.

- An empty store says “No stored stress.” POST `/btbs` stays 405. The research server was restarted so the section loads.
- `tests/test_mission19_page.py` passed and rolled the rows back. `btis_test` is revision `0067_stress_recoveries`. Production was not migrated.

## Mission 19 — Phase 11 — 2026-11-23

Status: the recovery notes are `docs/mission19/RECOVERY.md`. `execution_enabled` stays false. Job 109 was not restarted.

- Recovery time is `NOT_EVALUATED`. Job 109 stays paused at cursor 9,543,714. No checkpoint was deleted.
- `tests/test_mission19_recovery.py` passed and rolled the row back. `btis_test` is revision `0067_stress_recoveries`. Production was not migrated.

## Mission 19 — Phase 10 — 2026-11-23

Status: the validation notes are `docs/mission19/VALIDATION.md`. `execution_enabled` stays false. No coverage was stored.

- Model validation is `not_validated`. Stored VaR rows are 0. An implementation was not compared with itself.
- `tests/test_mission19_validation.py` passed and rolled the row back. `btis_test` is revision `0066_stress_validations`. Production was not migrated.

## Mission 19 — Phase 09 — 2026-11-23

Status: the link notes are `docs/mission19/LINK.md`. `execution_enabled` stays false. No paper account was opened.

- The BTRS and BTPS link is `refused`. r and d are unset. No approving decision was written.
- `tests/test_mission19_link.py` passed and rolled the row back. `btis_test` is revision `0065_stress_links`. Production was not migrated.

## Mission 19 — Phase 08 — 2026-11-23

Status: the protection notes are `docs/mission19/PROTECTION.md`. `execution_enabled` stays false. Exposure was not increased.

- Protection is `not_transitioned`. No WATCH or SUSPENDED row was written. `reactivate` raises approval.
- `tests/test_mission19_protection.py` passed and rolled the row back. `btis_test` is revision `0064_protection_readings`. Production was not migrated.

## Mission 19 — Phase 07 — 2026-11-23

Status: the drawdown notes are `docs/mission19/DRAWDOWN.md`. `execution_enabled` stays false. No high-water mark was stored.

- Drawdown is `INSUFFICIENT_DATA`. The empty ledger leaves net P&L, drawdown, and volatility empty. Run 82 is not a portfolio drawdown.
- `tests/test_mission19_drawdown.py` passed and rolled the row back. `btis_test` is revision `0063_stress_drawdowns`. Production was not migrated.

## Mission 19 — Phase 06 — 2026-11-23

Status: the contagion notes are `docs/mission19/CONTAGION.md`. `execution_enabled` stays false. No tail dependence was stored.

- Contagion is `unavailable`. Correlation rows are 0. A correlation is not stored as a cause.
- `tests/test_mission19_contagion.py` passed and rolled the row back. `btis_test` is revision `0062_contagion_readings`. Production was not migrated.

## Mission 19 — Phase 05 — 2026-11-23

Status: the liquidity notes are `docs/mission19/LIQUIDITY.md`. `execution_enabled` stays false. Capacity stays empty.

- The liquidity-crisis reading is `not_applied`. The fee identity matches on 6 quotes. A stored impact of 0 is not an exit cost.
- `tests/test_mission19_liquidity.py` passed and rolled the row back. `btis_test` is revision `0061_liquidity_crisis`. Production was not migrated.

## Mission 19 — Phase 04 — 2026-11-23

Status: the scenario notes are `docs/mission19/SCENARIOS.md`. `execution_enabled` stays false. No decline was invented.

- Scenarios are `not_observed`. Historical and hypothetical counts are 0. No hypothetical path is labeled as a chain event.
- `tests/test_mission19_scenarios.py` passed and rolled the row back. `btis_test` is revision `0060_stress_scenarios`. Production was not migrated.

## Mission 19 — Phase 03 — 2026-11-23

Status: the tail-risk notes are `docs/mission19/TAIL.md`. `execution_enabled` stays false. No confidence level was chosen.

- VaR and Expected Shortfall are `NOT_EVALUATED`. The loss sample has 0 observations. Both estimates stay empty. VaR is not stored as a maximum loss.
- `tests/test_mission19_tail.py` passed and rolled the row back. `btis_test` is revision `0059_tail_risk_estimates`. Production was not migrated.

## Mission 19 — Phase 02 — 2026-11-23

Status: the dataset notes are `docs/mission19/DATASET.md`. `execution_enabled` stays false. No return was filled.

- The window 9,541,914 through 9,555,569 is rejected as `range_not_stored`. The gap is 5,637 blocks. The fingerprint records that rejection. A second call returns the same row.
- `tests/test_mission19_dataset.py` passed and rolled the rows back. `btis_test` is revision `0058_stress_datasets`. Production was not migrated.

## Mission 19 — Phase 01 — 2026-11-23

Status: the audit is `docs/mission19/READINESS_AUDIT.md`. No implementation file was changed. `execution_enabled` stays false.

- `btis_test` has 10,923 blocks, one gap of 5,637 blocks, no portfolio, no paper journal, and no stress row. VaR and Expected Shortfall have no loss sample. Governance versions are absent.
- The proposed phases record that refusal. They do not invent a confidence level, a scenario loss, or a protective transition. Production was not migrated.

## Mission 18 — Phase 14 — 2026-11-23

Status: acceptance is `docs/mission18/ACCEPTANCE.md`. Mission 18 is complete. `execution_enabled` stays false.

- Twenty-six tests passed and rolled back: the Mission 18 records, the Mission 16 certification tests, and the isolation scan. Head is `0057_portfolio_policy_requests`. Portfolio rows, certification rows, paper accounts, and dry-run orders are 0.
- The chain gap is still 5,637 blocks after 9,543,713. Job 109 is paused at cursor 9,543,714. The Mission 13 page test still rejects that window. Schema tests that expect revision `0005` were not run. Production was not migrated.

## Mission 18 — Phase 13 — 2026-11-23

Status: the policy notes are `docs/mission18/POLICY.md`. `execution_enabled` stays false. No policy was activated.

- The request is `refused`. `btbs.governance_versions` is absent. Reactivation still raises `approval`. The twelve strategies stay `RESEARCH`.
- `tests/test_mission18_policy.py` passed and rolled the row back. `btis_test` is revision `0057_portfolio_policy_requests`. Production was not migrated.

## Mission 18 — Phase 12 — 2026-11-23

Status: the page notes are `docs/mission18/PAGE.md`. `execution_enabled` stays false. POST `/btbs` stays 405.

- An empty Portfolio intelligence section says `No stored portfolio intelligence.` A stored section shows the rejected dataset, the unavailable covariance and methods, the insufficient efficiency reading, the unapplied liquidity, the refused budget, the unavailable rebalance, the unobserved stress, the unscored validation, and the unopened experiment.
- `tests/test_mission18_page.py` passed and rolled the rows back. The research server was restarted. Unsigned `GET /btbs` returns 303 to sign-in. Production was not migrated.

## Mission 18 — Phase 11 — 2026-11-23

Status: the experiment notes are `docs/mission18/EXPERIMENT.md`. `execution_enabled` stays false. No account was opened.

- The paper portfolio is `not_opened`. Paper accounts and journal entries are 0. Cash stays empty.
- `tests/test_mission18_experiment.py` passed and rolled the row back. `btis_test` is revision `0056_portfolio_experiments`. Production was not migrated.

## Mission 18 — Phase 10 — 2026-11-23

Status: the validation notes are `docs/mission18/VALIDATION.md`. `execution_enabled` stays false. The holdout was not searched.

- Validation is `not_scored`. Folds and test P&L rows are 0. `cross_subnet` stays false.
- `tests/test_mission18_validation.py` passed and rolled the row back. `btis_test` is revision `0055_portfolio_validations`. Production was not migrated.

## Mission 18 — Phase 09 — 2026-11-23

Status: the stress notes are `docs/mission18/STRESS.md`. `execution_enabled` stays false. No decline was invented.

- Stress is `not_observed`. Historical and synthetic scenario counts are 0. No synthetic path is labeled as a chain event.
- `tests/test_mission18_stress.py` passed and rolled the row back. `btis_test` is revision `0054_portfolio_stress`. Production was not migrated.

## Mission 18 — Phase 08 — 2026-11-23

Status: the rebalance notes are `docs/mission18/REBALANCE.md`. `execution_enabled` stays false. No trade was created.

- Rebalance is `unavailable`. Prior weights and paper accounts are 0. Turnover stays empty.
- `tests/test_mission18_rebalance.py` passed and rolled the row back. `btis_test` is revision `0053_portfolio_rebalances`. Production was not migrated.

## Mission 18 — Phase 07 — 2026-11-23

Status: the risk notes are `docs/mission18/RISK.md`. `execution_enabled` stays false. No approving decision was written.

- The risk budget is `refused`. No policy has both `r` and `d`. Approving risk decisions stay 0.
- `tests/test_mission18_risk.py` passed and rolled the row back. `btis_test` is revision `0052_portfolio_risk_budgets`. Production was not migrated.

## Mission 18 — Phase 06 — 2026-11-23

Status: the liquidity notes are `docs/mission18/LIQUIDITY.md`. `execution_enabled` stays false. A stored impact of 0 was not used as a measurement.

- Liquidity is `not_applied`. Six quote fees match the fee identity. Five stored impacts are 0 and one is empty. Capacity stays empty.
- `tests/test_mission18_liquidity.py` passed and rolled the row back. `btis_test` is revision `0051_portfolio_liquidity`. Production was not migrated.

## Mission 18 — Phase 05 — 2026-11-23

Status: the optimization notes are `docs/mission18/OPTIMIZATION.md`. `execution_enabled` stays false. No solver was called.

- Six allocation methods are `unavailable`. Portfolio books are 0. The holdout is not scored. Risk aversion stays empty.
- `tests/test_mission18_optimization.py` passed and rolled the rows back. `btis_test` is revision `0050_portfolio_optimizations`. Production was not migrated.

## Mission 18 — Phase 04 — 2026-11-23

Status: the efficiency notes are `docs/mission18/EFFICIENCY.md`. `execution_enabled` stays false. Run 82 was not copied.

- Capital efficiency is `INSUFFICIENT_DATA`. Paper accounts are 0. Utilization, unallocated capital, turnover, and drawdown contribution stay empty.
- `tests/test_mission18_efficiency.py` passed and rolled the row back. `btis_test` is revision `0049_capital_efficiency`. Production was not migrated.

## Mission 18 — Phase 03 — 2026-11-23

Status: the covariance notes are `docs/mission18/COVARIANCE.md`. `execution_enabled` stays false. No shrinkage estimate was stored.

- Covariance is `unavailable`. Correlation rows are 0. The closed-bucket count is 317 against a requirement of 289. The condition number stays empty.
- `tests/test_mission18_covariance.py` passed and rolled the row back. `btis_test` is revision `0048_portfolio_covariances`. Production was not migrated.

## Mission 18 — Phase 02 — 2026-11-23

Status: the dataset notes are `docs/mission18/DATASET.md`. `execution_enabled` stays false. No return was filled.

- The window 9,541,914 through 9,555,569 is rejected as `range_not_stored`. The gap is 5,637 blocks. The fingerprint records that rejection. A second call returns the same row.
- `tests/test_mission18_dataset.py` passed and rolled the rows back. `btis_test` is revision `0047_portfolio_datasets`. Production was not migrated.

## Mission 18 — Phase 01 — 2026-11-23

Status: the audit is `docs/mission18/READINESS_AUDIT.md`. No implementation file was changed. `execution_enabled` stays false.

- `btis_test` has 10,923 blocks, one gap of 5,637 blocks, 247 five-minute buckets, and no correlation, portfolio, paper, or risk row. Covariance, the other allocation methods, and liquidity sizing are already constrained to unavailable.
- The proposed phases record that refusal. They do not fill a return, choose `λ`, open an account, or activate a policy. Production was not migrated.

## Mission 17 — Phase 12 — 2026-11-23

Status: acceptance is `docs/mission17/ACCEPTANCE.md`. Mission 17 is complete. `execution_enabled` stays false.

- Twenty-four tests passed and rolled back: the Mission 17 records, the Mission 16 certification tests, and the isolation scan. Head is `0046_operational_reports`. Operational rows, certification rows, paper accounts, and dry-run orders are 0.
- The chain gap is still 5,637 blocks after 9,543,713. Job 109 is paused at cursor 9,543,714. The Mission 13 page test still rejects that window. Schema tests that expect revision `0005` were not run. Production was not migrated.

## Mission 17 — Phase 11 — 2026-11-23

Status: the report notes are `docs/mission17/REPORT.md`. `execution_enabled` stays false. The report was not sent.

- One report cites the stored operational rows. Delivery is `not_sent`. The recipient stays empty. A second call returns the same row.
- `tests/test_mission17_report.py` passed and rolled the rows back. `btis_test` is revision `0046_operational_reports`. Production was not migrated.

## Mission 17 — Phase 10 — 2026-11-23

Status: the page notes are `docs/mission17/PAGE.md`. `execution_enabled` stays false. POST `/btbs` stays 405.

- An empty Operations section says `No stored operations.` A stored section shows the review, the failed renewal, the insufficient health reading, the blocked research record, the uncompared champion, the refused promotion, the unavailable rollback, and the unmeasured latency.
- `tests/test_mission17_page.py` passed and rolled the rows back. The research server was restarted. Unsigned `GET /btbs` returns 303 to sign-in. Production was not migrated.

## Mission 17 — Phase 09 — 2026-11-23

Status: the reliability notes are `docs/mission17/RELIABILITY.md`. `execution_enabled` stays false. Job 109 was not restarted.

- The reading stores an analytics lag of 2,904 blocks and archive job 109 paused at cursor 9,543,714. Recovery time is `NOT_EVALUATED`. Latency is `not measured`.
- `tests/test_mission17_reliability.py` passed and rolled the row back. `btis_test` is revision `0045_reliability_readings`. Production was not migrated.

## Mission 17 — Phase 08 — 2026-11-23

Status: the rollback notes are `docs/mission17/ROLLBACK.md`. `execution_enabled` stays false. Nothing was restored.

- Rollback is `unavailable`. Paper accounts and approved reviews are 0. No strategy became `VALIDATED`. A second call returns the same row.
- `tests/test_mission17_rollback.py` passed and rolled the row back. `btis_test` is revision `0044_operational_rollbacks`. Production was not migrated.

## Mission 17 — Phase 07 — 2026-11-23

Status: the promotion notes are `docs/mission17/PROMOTION.md`. `execution_enabled` stays false. No account was opened.

- The request is `refused`. `btbs.governance_versions` is absent. Approved reviews are 0. Reactivation still raises `approval`. The twelve strategies stay `RESEARCH`.
- `tests/test_mission17_promotion.py` passed and rolled the row back. `btis_test` is revision `0043_promotion_requests`. Production was not migrated.

## Mission 17 — Phase 06 — 2026-11-23

Status: the comparison notes are `docs/mission17/COMPARISON.md`. `execution_enabled` stays false. No capital was posted.

- The comparison is `not_compared`. Paper accounts, approved reviews, and paper-active lifecycles are 0. A higher historical return is not a recommendation. The twelve strategies stay `RESEARCH`.
- `tests/test_mission17_comparison.py` passed and rolled the row back. `btis_test` is revision `0042_champion_comparisons`. Production was not migrated.

## Mission 17 — Phase 05 — 2026-11-23

Status: the research notes are `docs/mission17/IMPROVEMENT.md`. `execution_enabled` stays false. The holdout was not searched.

- The record is `blocked`. Accepted datasets, test P&L rows, fee rates, and approving decisions are 0. `cross_subnet` stays false. A second call returns the same row.
- `tests/test_mission17_improvement.py` passed and rolled the row back. `btis_test` is revision `0041_research_improvements`. Production was not migrated.

## Mission 17 — Phase 04 — 2026-11-23

Status: the health notes are `docs/mission17/HEALTH.md`. `execution_enabled` stays false. Run 82 was not copied.

- The empty journal is `INSUFFICIENT_DATA`. Closed trades are 0, below the floor of 2. Performance fields stay empty. CUSUM stays empty. A second call returns the same row.
- `tests/test_mission17_health.py` passed and rolled the row back. `btis_test` is revision `0040_strategy_health`. Production was not migrated.

## Mission 17 — Phase 03 — 2026-11-23

Status: the renewal notes are `docs/mission17/RENEWAL.md`. `execution_enabled` stays false. No certification was renewed into a pass.

- Renewal is `FAIL`. The empty expiry stays empty. The stored code hash `0` is `unverifiable`. A second call returns the same row. The twelve strategies stay `RESEARCH`.
- `tests/test_mission17_renewal.py` passed and rolled the rows back. `btis_test` is revision `0039_certification_renewals`. Production was not migrated.

## Mission 17 — Phase 02 — 2026-11-23

Status: the review notes are `docs/mission17/REVIEW.md`. `execution_enabled` stays false. No strategy was changed.

- One review records BTAS `BLOCKED` and an analytics lag of 2,904 blocks. The schedule and the recipient stay empty. A second call returns the same row. The twelve strategies stay `RESEARCH`.
- `tests/test_mission17_review.py` passed and rolled the row back. `btis_test` is revision `0038_operational_reviews`. Production was not migrated.

## Mission 17 — Phase 01 — 2026-11-23

Status: the audit is `docs/mission17/READINESS_AUDIT.md`. No implementation file was changed. `execution_enabled` stays false.

- `btis_test` has 10,923 blocks and one gap of 5,637 blocks. Job 109 is paused at cursor 9,543,714. Certification rows, paper accounts, approvals, and governance versions are empty. Recomputing the Mission 16 decision is `FAIL`.
- The proposed phases record an operational review, a refused renewal, an empty health reading, and an unsent report. They do not invent an approver, a service objective, or a pass. Production was not migrated.

## Mission 16 — Phase 12 — 2026-11-23

Status: complete. The decision notes are `docs/mission16/DECISION.md`. `execution_enabled` stays false. Controlled paper trading is `FAIL`.

- A missing critical row fails the decision. The stored blockers are chain continuity, runtime compatibility, the signal trace, the governance gate, recovery, freshness, and the unopened paper experiment. Live execution is not authorized.
- Fourteen Mission 16 tests passed and rolled the rows back. The schema head stays `0037_certification_requirements`. The chain gap remains 5,637 blocks. Production was not migrated.

## Mission 16 — Phase 11 — 2026-11-23

Status: the page notes are `docs/mission16/PAGE.md`. The page does not write a row. `execution_enabled` stays false.

- `/btbs` says `No stored certification.` while the certification tables are empty. A stored unevaluated row does not show `PASS`. A stored fee check shows `PASS`. POST on the page is refused.
- `tests/test_mission16_page.py` passed and rolled the rows back. Unsigned `/btbs` returns to sign-in. Production was not migrated.

## Mission 16 — Phase 10 — 2026-11-23

Status: the experiment notes are `docs/mission16/EXPERIMENT.md`. `execution_enabled` stays false. No paper account was opened.

- The paper observation is `not_opened`. The reading is `FAIL`: 0 accounts, 0 approved reviews, and a gap of 5,637 blocks.
- `tests/test_mission16_experiment.py` passed and rolled the row back. The schema head stays `0037_certification_requirements`. Production was not migrated.

## Mission 16 — Phase 09 — 2026-11-23

Status: the latency notes are `docs/mission16/LATENCY.md`. `execution_enabled` stays false. No throughput target was stored.

- Ingestion, analytics, signal, risk, and paper latency are `NOT_EVALUATED`. The evidence is `not measured`.
- `tests/test_mission16_latency.py` passed and rolled the rows back. The schema head stays `0037_certification_requirements`. Production was not migrated.

## Mission 16 — Phase 08 — 2026-11-23

Status: the security notes are `docs/mission16/SECURITY.md`. `execution_enabled` stays false. No account was opened.

- Signing isolation is `PASS`. The Mission 10 scan is clear. The governance gate is `FAIL`: `open_account` does not read an approval, and `reactivate` raises `approval`.
- `tests/test_mission16_security.py` and `tests/test_mission10_isolation.py` passed. The rows were rolled back. The schema head stays `0037_certification_requirements`. Production was not migrated.

## Mission 16 — Phase 07 — 2026-11-23

Status: the freshness notes are `docs/mission16/FRESHNESS.md`. `execution_enabled` stays false. No checkpoint was moved.

- Freshness is `FAIL`. Analytics lag is 2,904 blocks, and BTAS is `BLOCKED`. Recovery time stays `NOT_EVALUATED`. One checkpoint warning opens, and a second call adds none.
- `tests/test_mission16_freshness.py` passed and rolled the incident back. The schema head stays `0037_certification_requirements`. Production was not migrated.

## Mission 16 — Phase 06 — 2026-11-23

Status: the recovery notes are `docs/mission16/RECOVERY.md`. `execution_enabled` stays false. Job 109 was not restarted.

- Recovery is `CONDITIONAL`. Job 109 stays paused at cursor 9,543,714 on the archive historical budget. An order restart stays `NOT_EVALUATED`. Seven rollback tests passed. No schema was dropped.
- `tests/test_service_recovery.py` was left out because its range replay deletes stored blocks and commits a backfill job. Production was not migrated.

## Mission 16 — Phase 05 — 2026-11-23

Status: the trace notes are `docs/mission16/TRACE.md`. `execution_enabled` stays false. No paper account was opened.

- The stored buy at block 9,555,569 is rejected with `missing_expiry`. The signal trace is `FAIL`. The governance gate is `FAIL` because `btbs.governance_versions` is absent.
- `tests/test_mission16_trace.py` passed and rolled the risk decision back. The schema head stays `0037_certification_requirements`. Production was not migrated.

## Mission 16 — Phase 04 — 2026-11-23

Status: the mathematics notes are `docs/mission16/MATH.md`. `execution_enabled` stays false. The empty ledger is not a trading result.

- Six stored quotes match `size_rao * fee_rate // 65535`. The fee reading is `PASS`. The empty journal leaves net P&L, drawdown, Sharpe, and fees empty, and that reading is `PASS`. Run 82 is not copied.
- `tests/test_mission16_math.py` passed and rolled the rows back. The schema head stays `0037_certification_requirements`. Production was not migrated.

## Mission 16 — Phase 03 — 2026-11-23

Status: the chain notes are `docs/mission16/CHAIN.md`. `execution_enabled` stays false. No block was written.

- Continuity is `FAIL` for the gap after block 9,543,713. Job 109 stays paused at cursor 9,543,714. Runtime compatibility is `FAIL`: no upgrade row reaches spec 493, and blocks 9,549,410–9,549,412 stay labeled 493.
- `tests/test_mission16_chain.py` passed and rolled the reading back. The schema head stays `0037_certification_requirements`. Production was not migrated.

## Mission 16 — Phase 02 — 2026-11-23

Status: the registry notes are `docs/mission16/REGISTRY.md`. `execution_enabled` stays false. No requirement is stored as a pass.

- Sixteen requirements are stored as `NOT_EVALUATED`. Eleven are critical. Five latency readings are noncritical. A second call returns the same rows.
- `tests/test_mission16_registry.py` passed and rolled the rows back. `btis_test` is revision `0037_certification_requirements`. Production was not migrated.

## Mission 16 — Phase 01 — 2026-11-23

Status: the audit is `docs/mission16/READINESS_AUDIT.md`. No implementation file was changed. `execution_enabled` stays false.

- `btis_test` has 10,923 blocks and one gap of 5,637 blocks. Job 109 is paused at cursor 9,543,714. Analytics remain at 9,555,569. Research approvals, paper accounts, risk decisions, and dry-run orders are empty. Mission 15 has no implementation.
- The isolation scan passed. The proposed certification stores that gap and the missing approval as failures. It does not invent a pass. Production was not migrated.

## Mission 15 — Phase 01 — 2026-11-22

Status: the audit is `docs/mission15/READINESS_AUDIT.md`. No implementation file was changed. `execution_enabled` stays false.

- Twelve strategy versions store code hash `0`. Research datasets, approvals, folds, paper accounts, and risk decisions are empty. The registry still refuses `VALIDATED`. `open_account` does not read an approval.
- The proposed phases record unverifiable versions, a blocked evidence check, an ineligible decision, and a pending approval. They do not invent an approver, a test P&L, or a code digest. Production was not migrated.

## Mission 14 — Phase 10 — 2026-11-22

Status: complete. The acceptance notes are `docs/mission14/REPORT.md`. `execution_enabled` stays false.

- 24 tests passed: the eight Mission 14 tests, the eight Mission 13 tests, the Mission 12 promotion and page tests, and the isolation scan. Version assertions now expect `0036_monitoring_lifecycles`. The behavior checks are unchanged.
- After rollback the monitor tables, research tables, incidents, paper accounts, risk decisions, and dry-run orders are empty. The two stored simulations and the six quotes remain. Production was not migrated.

## Mission 14 — Phase 09 — 2026-11-22

Status: the page notes are `docs/mission14/PAGE.md`. The page does not write a row. `execution_enabled` stays false.

- `/btbs` says `No stored monitor.` while the monitor tables are empty. A stored reading shows `INSUFFICIENT_DATA`, the data-quality lag, the block action, `CANDIDATE`, and the open checkpoint warning. A missing return stays withheld. POST on the page is refused.
- `tests/test_mission14_page.py` and `tests/test_mission13_page.py` passed and rolled the rows back. Unsigned `/btbs` returns to sign-in. Production was not migrated.

## Mission 14 — Phase 08 — 2026-11-22

Status: the alert notes are `docs/mission14/ALERTS.md`. `execution_enabled` stays false. No drift incident was opened.

- An insufficient drift sample adds no drift alert. The stale analytics checkpoint opens one warning, and a second call does not open another.
- `tests/test_mission14_alerts.py` passed and rolled the incident back. The schema head stays `0036_monitoring_lifecycles`. Production was not migrated.

## Mission 14 — Phase 07 — 2026-11-22

Status: the lifecycle notes are `docs/mission14/LIFECYCLE.md`. `execution_enabled` stays false. No paper account was opened.

- Each hypothesis is `CANDIDATE`. `momentum` can be suspended. Reactivation is refused, and the suspended name opens no position. The strategy registry stays `RESEARCH`.
- `tests/test_mission14_lifecycle.py` passed and rolled the events back. `btis_test` is revision `0036_monitoring_lifecycles`. Production was not migrated.

## Mission 14 — Phase 06 — 2026-11-22

Status: the adaptive notes are `docs/mission14/ADAPTIVE.md`. `execution_enabled` stays false. No paper fill was posted.

- Data quality blocks a new entry. `r` and `d` stay unset. The stored buy is rejected with `missing_expiry`. A buy that reaches the budget line is rejected with `risk_budget_not_configured`.
- `tests/test_mission14_adaptive.py` passed and rolled the row back. `btis_test` is revision `0035_monitoring_actions`. Production was not migrated.

## Mission 14 — Phase 05 — 2026-11-22

Status: the quality notes are `docs/mission14/QUALITY.md`. `execution_enabled` stays false. No regime label was stored.

- The checkpoint reading is `data_quality`. The regime gate still needs 289 closed five-minute buckets. No regime or correlation row is stored through block 9,555,569. Analytics are 2,904 blocks behind the stored head.
- `tests/test_mission14_quality.py` passed and rolled the row back. `btis_test` is revision `0034_monitoring_quality`. Production was not migrated.

## Mission 14 — Phase 04 — 2026-11-22

Status: the drift notes are `docs/mission14/DRIFT.md`. `execution_enabled` stays false. No risk decision was opened.

- Zero closed trades is below the floor of 2, so each reading is `INSUFFICIENT_DATA`. A stored loss is not drift. CUSUM stays unavailable. The reading does not call BTRS.
- `tests/test_mission14_drift.py` passed and rolled the rows back. `btis_test` is revision `0033_monitoring_drift`. Production was not migrated.

## Mission 14 — Phase 03 — 2026-11-22

Status: the performance notes are `docs/mission14/PERFORMANCE.md`. `execution_enabled` stays false. No return was stored.

- The paper journal is empty, so each baseline evaluates to `INSUFFICIENT_DATA`. Net P&L, drawdown, volatility, Sharpe, Sortino, fees, and turnover stay empty. A risk-free rate is refused.
- `tests/test_mission14_performance.py` passed and rolled the rows back. `btis_test` is revision `0032_monitoring_evaluations`. Production was not migrated.

## Mission 14 — Phase 02 — 2026-11-22

Status: the baseline notes are `docs/mission14/BASELINE.md`. `execution_enabled` stays false. No paper account was opened.

- Four hypotheses are frozen as `INSUFFICIENT_DATA`. No test P&L is stored, and run 82's P&L is not copied. A second freeze returns the same rows.
- `tests/test_mission14_baseline.py` passed and rolled the rows back. `btis_test` is revision `0031_monitoring_baselines`. Production was not migrated.

## Mission 14 — Phase 01 — 2026-11-22

Status: the readiness audit is `docs/mission14/READINESS_AUDIT.md`. No implementation file was changed. `execution_enabled` stays false.

- No paper ledger and no out-of-sample P&L are stored. Regimes and correlations have no rows. The proposed work freezes an `INSUFFICIENT_DATA` baseline and does not treat run 82 as drift.
- Phase 02 starts when the plan is approved.

## Mission 13 — Phase 10 — 2026-11-22

Status: the acceptance report is `docs/mission13/REPORT.md`. Mission 13 is complete. `execution_enabled` stays false. No paper account was opened.

- The acceptance run passed 15 tests: rejected candidates, the all-cash book, equal weight, the BTRS rejection, the unchanged rebalance, the unopened experiment, the empty attribution, the simulations page, the promotion refusal, and the signing scan.
- The portfolio tables are empty. The two stored `buy_and_hold` runs and the six quotes remain. `btis_test` is revision `0030_experiment_attributions`. Production was not migrated.

## Mission 13 — Phase 09 — 2026-11-22

Status: the page notes are `docs/mission13/PAGE.md`. The page does not write a row. `execution_enabled` stays false.

- `/btbs` says `No stored portfolio.` while the portfolio tables are empty. A stored book shows the rejected rules, the cash weight of 10,000 basis points, the unchanged rebalance, and the unopened experiment. A missing return stays withheld. POST on the page is refused.
- `tests/test_mission13_page.py` and `tests/test_mission12_page.py` passed and rolled the rows back. Unsigned `/btbs` returns to sign-in. Production was not migrated.

## Mission 13 — Phase 08 — 2026-11-22

Status: the attribution notes are `docs/mission13/ATTRIBUTION.md`. `execution_enabled` stays false. No performance figure was stored.

- The experiment has no paper ledger. Net P&L, realized P&L, unrealized P&L, return, drawdown, Sharpe, and fees stay empty. The cash weight is 10,000 basis points. The reshuffle note does not predict a later return.
- `tests/test_mission13_attribution.py` passed and rolled the row back. `btis_test` is revision `0030_experiment_attributions`. Production was not migrated.

## Mission 13 — Phase 07 — 2026-11-22

Status: the experiment notes are `docs/mission13/EXPERIMENT.md`. `execution_enabled` stays false. No paper account was opened.

- The stored reviews are refused. `promote` on `momentum` writes no account. The experiment state is `not_opened`, and the intended 100 TAO stays off the paper wallet.
- `tests/test_mission13_experiment.py` passed and rolled the row back. `btis_test` is revision `0029_paper_experiments`. Production was not migrated.

## Mission 13 — Phase 06 — 2026-11-22

Status: the rebalance notes are `docs/mission13/REBALANCE.md`. `execution_enabled` stays false. No trade was stored.

- The cash book matches its weights, so the decision is `unchanged`. Drift and turnover are 0. `fee_rao` and `price_impact` stay empty. A missing quote rejects, and the fee identity remains `gross_input_rao * fee_rate // 65535`.
- `tests/test_mission13_rebalance.py` passed and rolled the row back. `btis_test` is revision `0028_rebalance_decisions`. Production was not migrated.

## Mission 13 — Phase 05 — 2026-11-22

Status: the risk notes are `docs/mission13/RISK.md`. `execution_enabled` stays false. No paper fill was posted.

- The stored buy at block 9,555,569 is rejected with `missing_expiry`. The policy leaves `r` and `d` unset. A buy that reaches the budget line is rejected with `risk_budget_not_configured` and permits no rao. No paper account, entry, or fill is written.
- `tests/test_mission13_risk.py` passed and rolled the proposal back. `btis_test` is revision `0027_portfolio_proposals`. Production was not migrated.

## Mission 13 — Phase 04 — 2026-11-22

Status: the allocation notes are `docs/mission13/ALLOCATION.md`. `execution_enabled` stays false. No weight was changed.

- Equal weight is the only applied method, and it matches the stored cash book. Risk budget, volatility, mean-variance, robust covariance, and liquidity sizing stay unavailable. Block 9,555,569 is the holdout and is not scored. No risk-free rate was stored.
- `tests/test_mission13_allocation.py` passed and rolled the rows back. `btis_test` is revision `0026_allocation_methods`. Production was not migrated.

## Mission 13 — Phase 03 — 2026-11-22

Status: the portfolio notes are `docs/mission13/PORTFOLIO.md`. `execution_enabled` stays false. No paper account was opened.

- With every candidate rejected, the stored book is cash: 10,000 basis points and 100 TAO. No subnet weight is stored. No correlation row exists through block 9,555,569, so no covariance is estimated. The rotation share leaves any later remainder in cash.
- `tests/test_mission13_portfolio.py` passed and rolled the book back. `btis_test` is revision `0025_portfolio_versions`. Production was not migrated.

## Mission 13 — Phase 02 — 2026-11-22

Status: the candidate notes are `docs/mission13/CANDIDATES.md`. `execution_enabled` stays false. No paper account was opened.

- `hold_tao`, `buy_and_hold`, and `momentum` are `rejected`. Each fails the stored out-of-sample P&L, fee rate, risk decision, fold pair, and per-subnet checks. `mean_reversion` stays `regimes_absent`. The stored return was not used to choose one.
- `tests/test_mission13_candidates.py` passed and rolled the rows back. `btis_test` is revision `0024_strategy_candidates`. Production was not migrated.

## Mission 13 — Phase 01 — 2026-11-22

Status: the readiness audit is `docs/mission13/READINESS_AUDIT.md`. No implementation file was changed. `execution_enabled` stays false.

- The research tables are empty. No strategy has stored out-of-sample P&L, a fee rate, an approving risk decision, or a per-subnet result. Regimes and correlations have no rows. Paper accounts and dry-run orders are empty.
- The proposed work records rejected candidates and an all-cash portfolio. It does not select on return, and it waits for approval before Phase 02.

## Mission 12 — Phase 10 — 2026-11-22

Status: the acceptance report is `docs/mission12/REPORT.md`. Mission 12 is complete. `execution_enabled` stays false. No paper account was opened.

- The acceptance run passed 23 tests: dataset checksums, sealed holdout, purged labels, training-only search, walk-forward folds, empty Sharpe, aligned comparison, the simulations page, the promotion refusal, the fee fixture, and the signing scan.
- `momentum` stays refused for paper. The research tables are empty. The two stored `buy_and_hold` runs remain. Production was not migrated.

## Mission 12 — Phase 09 — 2026-11-22

Status: the promotion notes are `docs/mission12/PROMOTION.md`. `execution_enabled` stays false. No paper account was opened.

- `momentum` passes the stored-window, config-hash, and checksum checks. It is refused because no test P&L, fee rate, approving risk decision, stable fold pair, or per-subnet result is stored. `promote` on that review writes no account and no dry-run order.
- `tests/test_mission12_promotion.py` passed and rolled the review back. `btis_test` is revision `0023_research_approvals`. Production was not migrated.

## Mission 12 — Phase 08 — 2026-11-22

Status: the page notes are `docs/mission12/PAGE.md`. The page does not write a row. `execution_enabled` stays false.

- `/btbs` says `No stored experiment.` while the research tables are empty. A run with no fold or trial says so. A stored dataset, hypothesis, comparison, fold, and trial appear from those rows. A missing return stays withheld.
- `tests/test_mission12_page.py` passed and rolled the rows back. POST on the page is refused.

## Mission 12 — Phase 07 — 2026-11-22

Status: the comparison notes are `docs/mission12/COMPARISON.md`. `execution_enabled` stays false. No return was filled in.

- `hold_tao`, `buy_and_hold`, and `momentum` share blocks 9,549,351–9,555,569, 100 TAO of stated capital, and `runtime-quote-v1`. The three pair differences stay empty. A different execution model is refused. `mean_reversion` stays out while it is blocked.
- `tests/test_mission12_comparison.py` passed and rolled the row back. `btis_test` is revision `0022_research_comparisons`. Production was not migrated.

## Mission 12 — Phase 06 — 2026-11-22

Status: the sample notes are `docs/mission12/SAMPLE.md`. No risk-free rate was set. `execution_enabled` stays false.

- Run 82 is remeasured from its stored equity. Sharpe and Sortino stay empty. Its one closed trade, −19,248,739 rao, keeps the reshuffle note that the sample does not predict a later return. Run 80 has no closed trade and keeps the same note.
- `tests/test_mission12_sample.py` passed and rolled the warnings back. The stored Sharpe rows remain inapplicable. Production was not migrated.

## Mission 12 — Phase 05 — 2026-11-22

Status: the walk-forward notes are `docs/mission12/WALK.md`. `execution_enabled` stays false. No test P&L was stored.

- Expanding and rolling folds use blocks 9,549,351–9,555,568. Block 9,555,569 stays outside every segment. A label that ends on the first test block is purged. The frozen parameters are EMA 12 and 26. Out-of-sample equity stays empty.
- `tests/test_mission12_walk.py` passed and rolled the runs back. `mean_reversion` is refused while it is blocked. The fold table is empty. Production was not migrated.

## Mission 12 — Phase 04 — 2026-11-22

Status: the search notes are `docs/mission12/SEARCH.md`. `execution_enabled` stays false. The holdout was not scored.

- A budget of 2 stores two momentum trials. The first fails the existing slow-EMA rule. The second score is 6,192 training bars after warm-up, and the holdout block 9,555,569 stays empty. The same seed repeats a random draw.
- `tests/test_mission12_search.py` passed and rolled the run back. `mean_reversion` is refused while it is blocked. The two stored `buy_and_hold` runs remain. Production was not migrated.

## Mission 12 — Phase 03 — 2026-11-22

Status: the hypothesis notes are `docs/mission12/HYPOTHESES.md`. `execution_enabled` stays false. No signal was written.

- `hold_tao`, `buy_and_hold`, and `momentum` are ready on the accepted dataset. `mean_reversion` is blocked because no regime row is stored. A second bind returns the same rows. The machine-learning gate stays closed, and the registry still refuses `VALIDATED`.
- `tests/test_mission12_hypotheses.py` passed and rolled the rows back. `btis_test` is revision `0021_research_hypotheses`. The stored strategies remain `RESEARCH` and `UNVALIDATED`. Production was not migrated.

## Mission 12 — Phase 02 — 2026-11-22

Status: the dataset notes are `docs/mission12/DATASET.md`. `execution_enabled` stays false. The chain was not called.

- `btbs.research_datasets` records a version, the source block times, the analytics checkpoint, and a checksum. The same inputs return the same row. A block past 9,555,569 is `beyond_checkpoint`. A request for regimes, while that table is empty, is `regimes_absent`.
- `tests/test_mission12_dataset.py` passed and rolled the rows back. `btis_test` is revision `0020_research_datasets`. The accepted window is 9,549,351–9,555,569, with 247 closed five-minute buckets. Production was not migrated.

## Mission 12 — Phase 01 — 2026-11-22

Status: the research audit is `docs/mission12/RESEARCH_AUDIT.md`. No implementation file was changed. `execution_enabled` stays false.

- The research database has 9,123 contiguous blocks and 247 distinct five-minute buckets. Analytics and the 1,536 stored signals stop at block 9,555,569. Regimes, correlations, scores, folds, and trials have no rows.
- Walk-forward and parameter search exist as library functions and are not called by the runner. The proposed phases bind those functions to stored rows and wait for approval before Phase 02.

## Mission 11 — Phase 09 — 2026-11-22

Status: the runbook is `docs/mission11/RUNBOOK.md` and the operational report is `docs/mission11/REPORT.md`. Mission 11 is complete. `execution_enabled` stays false. No unit was installed.

- Startup, shutdown, restart, database, runtime, checkpoint, incident, halt, and paper reconciliation steps follow the commands already in the repository. The collector stays stopped.
- BTIS, BTAS, BTSS, and BTRS remain BLOCKED. BTBS, BTPS, and BTES remain UNKNOWN. Live execution is not implemented.

## Mission 11 — Phase 08 — 2026-11-22

Status: the page notes are `docs/mission11/PAGE.md`. The page does not write a row. `execution_enabled` stays false.

- `/readiness` shows the seven operational statuses, the freshness checks, and the current stored causes. HEALTHY appears only for a check the stored rows pass.
- `tests/test_mission10_readiness.py` passed. POST on the page is refused.

## Mission 11 — Phase 07 — 2026-11-22

Status: the measurement notes are `docs/mission11/RELIABILITY.md`. No row was written. `execution_enabled` stays false.

- The stored head remains 9,558,473 and the analytics checkpoints remain 2,904 blocks behind it. CPU is empty. One strategies sample stores 83,267,584 bytes of RSS. Risk, paper, and dry-run latencies have no stored duration.
- One freshness pass on this connection took 0.148784 seconds and one status pass took 0.040940 seconds. No service objective was added.

## Mission 11 — Phase 06 — 2026-11-22

Status: the paper notes are `docs/mission11/PAPER.md`. The chain was not called. `execution_enabled` stays false.

- A stored buy is refused. The fixture fill debits 10 TAO plus 7 rao, credits 1,000 alpha, keeps a null fee, and stores equity as cash plus 5,000 rao of mark. A second proposal does not add a fill.
- `tests/test_mission11_paper.py` passed. Accounts and fills were empty after rollback.

## Mission 11 — Phase 05 — 2026-11-22

Status: the incident notes are `docs/mission11/INCIDENTS.md`. No worker was started. `execution_enabled` stays false.

- A stored stall opens one incident with severity, evidence, first observed time, and an action. A repeat updates that row. Acknowledgement, resolution, and suppression keep a second open copy from being inserted.
- `tests/test_mission11_incidents.py` passed and rolled the rows back. `btis_test` is revision `0019_operational_incidents`. Production was not migrated.

## Mission 11 — Phase 04 — 2026-11-22

Status: the recovery notes are `docs/mission11/RECOVERY.md`. No service was restarted. `execution_enabled` stays false.

- A database sample recovers on the next successful ping. A rate-limited collection job records its retry, blocks once, and keeps that block when a nested write crashes.
- `tests/test_mission11_recovery.py` passed, two tests. The fixture job was rolled back.

## Mission 11 — Phase 03 — 2026-11-22

Status: the freshness notes are `docs/mission11/FRESHNESS.md`. The checks only read. `execution_enabled` stays false.

- The stored window, hashes, parents, checkpoint blocks, spec, and signal lineage are HEALTHY. Chain freshness, analytics lag, the missing regime checkpoints, signal freshness, and risk expiry are BLOCKED. Paper freshness is UNKNOWN.
- `tests/test_mission11_freshness.py` passed. No new freshness threshold was added.

## Mission 11 — Phase 02 — 2026-11-22

Status: the status notes are `docs/mission11/STATUS.md`. No worker was started. `execution_enabled` stays false.

- Stored samples classify BTIS, BTAS, BTSS, and BTRS as BLOCKED, and BTBS, BTPS, and BTES as UNKNOWN. A fresh sample inside the test transaction moves the chain row through HEALTHY, DEGRADED, and FAILED.
- `tests/test_mission11_status.py` passed and rolled the rows back. `btis_test` is revision `0018_operational_status`. Production was not migrated.

## Mission 11 — Phase 01 — 2026-11-22

Status: the operational audit is `docs/mission11/OPERATIONS_AUDIT.md`. No implementation file was changed. `execution_enabled` stays false.

- The research server is the only running process. The live collector has a heartbeat and a health check; analytics, strategy, backtest, paper, and dry-run do not. BTIS, BTAS, BTSS, and BTRS are BLOCKED. BTBS and BTPS are UNKNOWN. Live execution is BLOCKED and is not implemented.
- The proposed work stays on `btis_test`, reuses the existing 90-second, 3-minute, and 10-block live thresholds, and does not set a new service objective. It waits for approval before Phase 02.

## Mission 10 — Phase 09 — 2026-11-22

Status: the final report is `docs/mission10/REPORT.md`. Mission 10 is complete. `execution_enabled` stays false. Live execution is not implemented.

- None of the seven systems is READY. Two stored checks are READY: spec 493 on block 9,558,473, and zero execution-enabled signals. Research, paper, and live stay separate.
- The stored buy is refused. A synthetic signal can reach a dry-run only inside a transaction that rolls back. No service objective was set, and production was not migrated.

## Mission 10 — Phase 08 — 2026-11-22

Status: the readiness page is `docs/mission10/READINESS.md`. It reads stored rows. `execution_enabled` stays false.

- `/readiness` says READY only for a check whose stored evidence is current. Spec 493 on block 9,558,473 is READY, and so is a count of zero execution-enabled signals. None of the seven systems is READY.
- `tests/test_mission10_readiness.py` passed. POST on the page is refused.

## Mission 10 — Phase 07 — 2026-11-22

Status: the isolation notes are `docs/mission10/ISOLATION.md`. No database was opened. `execution_enabled` stays false.

- Blockchain, paper, risk, and dry-run source contain no signing or submission call. The research app reads the research URL and refuses a process that only has the worker URL.
- `tests/test_mission10_isolation.py` passed, as did the existing dry-run and paper signing checks. The older boundary scan still matches four `select` calls that use `session.execute`. They were left as they are.

## Mission 10 — Phase 06 — 2026-11-22

Status: the lag notes are `docs/mission10/LAG.md`. The collector was not started. No row was written. `execution_enabled` stays false.

- `live_blocks` remains 9,558,473. The analytics checkpoints and the strategy watermark remain 9,555,569, a gap of 2,904 blocks and 9 hours, 44 minutes, and 48 seconds of stored block time.
- The latest live health sample records a chain lag of 2,219 blocks. Regimes, correlations, and scores still name the 289-bucket requirement against 247 stored buckets. Risk, paper, and dry-run latencies have no stored duration, and no service objective is set.

## Mission 10 — Phase 05 — 2026-11-22

Status: the recovery notes are `docs/mission10/RECOVERY.md`. The collector was not started. `execution_enabled` stays false.

- Spec 494 posts no paper buy and is stored as a dry-run rejection. A nested crash rolls the next order back. A duplicate log is refused. Halt blocks the following order.
- `tests/test_mission10_recovery.py` passed. The existing service-recovery file passed 25 and skipped 6. The schema tests that expect revision `0005` were not run.

## Mission 10 — Phase 04 — 2026-11-22

Status: the rolled-back fixture is `docs/mission10/E2E.md`. The chain was not called. `execution_enabled` stays false.

- A stored buy is `missing_expiry` from risk and `unvalidated` from paper, with no buy posted. A fixture signal is approved, filled from its quote, and stored as one `DRY_RUN_COMPLETE` record. The three pages show those rows and refuse POST.
- `tests/test_mission10_e2e.py` passed. Accounts, dry-run orders, and risk decisions were empty after rollback.

## Mission 10 — Phase 03 — 2026-11-22

Status: the formula check is `docs/mission10/MATH.md`. No formula was added. `execution_enabled` stays false.

- Fee, execution price, spot mark, reserve residual, impact, budget, drawdown, volatility, Sharpe, z-score, and paper realization already had tests. The budget floor is now checked at a half-rao boundary, and a 1 rao inclusion fee is no longer covered by free TAO equal to the permitted size.
- 34 related tests passed. Four database tests were skipped.

## Mission 10 — Phase 02 — 2026-11-22

Status: the lineage notes are `docs/mission10/LINEAGE.md`. The queries were read-only. No row was written. `execution_enabled` stays false.

- The 9,123 blocks on `btis_test` have no gap, no duplicate hash, and no time reversal. All 1,536 signals sit on block 9,555,569 and match a stored lifecycle. Runs 80 and 82 stay inside that window.
- Pool snapshots continue to 9,558,473. Analytics checkpoints and the strategy watermark stay at 9,555,569. Decisions, paper rows, and dry-run rows are 0.

## Mission 10 — Phase 01 — 2026-11-22

Status: Phase 01 only. The report is `docs/mission10/READINESS_AUDIT.md`. No implementation file was changed. `execution_enabled` stays false.

- All seven subsystems are PARTIALLY_READY on `btis_test`. Live execution is NOT_IMPLEMENTED. `btis_test` is revision `0017_btes_schema`. Signals remain 1,536, all `UNVALIDATED`, all with a null expiry. Decisions, regimes, correlations, scores, paper accounts, and dry-run orders are 0.
- The production role can see schema `btis` only: 208 blocks, maximum 9,542,121. It cannot read `alembic_version`. That database was not migrated.

## Mission 09 — BTES Phase 08 — 2026-11-22

Status: the dry-run regression is `docs/btes/VALIDATION.md`. Nothing was signed. `execution_enabled` stays false.

- A missing checkpoint, an unsupported spec, an expired order, a short balance, a subnet mismatch, a stale chain head, and a bad quote are stored as refusals. One passing decision completes once. Halt blocks a later order. The rolled-back order table is empty.
- 28 dry-run, paper, risk, and backtest-gate tests passed.

## Mission 09 — BTES Phase 07 — 2026-11-22

Status: `/btes` is a read-only page. Figures come from stored rows. `execution_enabled` stays false.

- An empty log says `No dry-run order.` A stored completion shows its state, call name, and withheld SCALE bytes. The page says the record is not a blockchain transaction. There is no POST route.
- `tests/test_btes_page.py` passed.

## Mission 09 — BTES Phase 06 — 2026-11-22

Status: schema `btes` is revision `0017_btes_schema` on `btis_test`. The notes are `docs/btes/STORE.md`. Production database `btis` was not migrated. `execution_enabled` stays false.

- A completed dry run is stored once. A rejected order has no intent id. Halt is stored and stays set on replay. Inserting `execution_enabled` true fails. The order table was empty after the test rolled back.
- `tests/test_btes_store.py` passed.

## Mission 09 — BTES Phase 05 — 2026-11-22

Status: the threat model is `docs/btes/THREAT_MODEL.md`. Nothing was signed. `execution_enabled` stays false. No schema was created.

- The execution package does not open a client or a database. A live-submit request, a secret-shaped hotkey, and an attempt to set SCALE bytes or a signature are refused. The refused value is not written into the order log.
- `tests/test_btes_security.py` passed.

## Mission 09 — BTES Phase 04 — 2026-11-22

Status: the order lifecycle is in memory in `app/execution/lifecycle.py`. The notes are `docs/btes/LIFECYCLE.md`. Nothing was stored or signed. `execution_enabled` stays false.

- A complete unsigned record reaches `DRY_RUN_COMPLETE` once. A missing call argument stays `VALIDATED`. A deadline expires the order. Halt is sticky, and resume does not clear it. Replaying the event log does not add a second completion.
- `tests/test_btes_lifecycle.py` passed. No migration was added.

## Mission 09 — BTES Phase 03 — 2026-11-22

Status: the unsigned record is `app/execution/unsigned.py`. The notes are `docs/btes/UNSIGNED.md`. Nothing was signed or broadcast. `execution_enabled` stays false.

- A buy is `SubtensorModule.add_stake_limit` and a sell is `SubtensorModule.remove_stake_limit`, using the call hashes captured for specs 491, 492, and 493. The amount and netuid are copied. `hotkey`, `limit_price`, and `allow_partial` stay null until observed. SCALE bytes stay empty.
- `tests/test_btes_unsigned.py` passed. No migration was added.

## Mission 09 — BTES Phase 02 — 2026-11-22

Status: the dry-run gate is `app/execution/policy.py`. The contract is `docs/btes/POLICY.md`. Nothing was stored or signed. `execution_enabled` stays false.

- An `APPROVE` with matching checkpoints, quote, and an observed inclusion fee returns one `VALIDATED` intent. The same inputs keep one id. A `REJECT`, a spec outside {491, 492, 493}, a missing checkpoint, a stale expiry, a quote mismatch, or a missing balance returns no intent.
- `tests/test_btes_policy.py` passed. No migration was added.

## Mission 09 — BTES Phase 01 — 2026-11-22

Status: Phase 01 only. The report is `docs/btes/ARCHITECTURE_AUDIT.md`. No execution table was created. `execution_enabled` stays false. Nothing was signed.

- There is no `btes` schema and no execution package. `btis_test` is revision `0016_btps_orders`. Signals remain 1,536, all `UNVALIDATED`, all with a null expiry. Decisions, regimes, correlations, scores, paper accounts, and wallet balance snapshots are 0.
- `live_blocks` is 9,558,473. The strategy watermark and the analytics checkpoints are 9,555,569. The metadata fixture names stake-swap calls and does not record their argument order, so a SCALE payload is not defined.

## Mission 08 — BTPS Phase 08 — 2026-11-22

Status: the paper regression is `docs/btps/VALIDATION.md`. Nothing was signed. `execution_enabled` stays false.

- A quote fill debits the stored size and credits the stored output. Spec 494 posts no buy. A rolled-back account leaves `paper_orders` and `paper_accounts` empty. The paper package has no signing or submit path.
- 16 paper, risk, and backtest-gate tests passed.

## Mission 08 — BTPS Phase 07 — 2026-11-22

Status: `/btps` is a read-only page. Figures come from stored rows. `execution_enabled` stays false.

- An empty account list says `No paper account.` Equity stays withheld when no snapshot stored it. Unrealized stays withheld. There is no POST route.
- `tests/test_btps_page.py` passed.

## Mission 08 — BTPS Phase 06 — 2026-11-22

Status: orders, fills, snapshots, and alerts are revision `0016_btps_orders` on `btis_test`. The chain was not called. `execution_enabled` stays false.

- A repeated decision does not add a second fill. The fill stores the quote size and output. A missing quote fee stays null. A snapshot stores cash and holdings. Pause and a missing block write an alert.
- Three paper tests passed. The order table was empty after the tests rolled back.

## Mission 08 — BTPS Phase 05 — 2026-11-22

Status: the paper worker checkpoints one attempt per signal. It does not call the chain. `execution_enabled` stays false. Revision `0015_btps_worker` is on `btis_test`.

- Pause and emergency stop post nothing. Resume continues after the last signal. A missing block pauses the worker and does not advance the checkpoint. The command refuses a database whose name does not end with `_test`.
- `tests/test_btps_worker.py` passed. The attempt table was empty after the test rolled back.

## Mission 08 — BTPS Phase 04 — 2026-11-22

Status: an approved signal fills from the stored quote. The chain was not called. `execution_enabled` stays false.

- A 10 TAO quote debits 10 TAO and credits the stored alpha output. The reservation is released. The same decision does not post a second buy. A later 95 TAO request against the remaining 90 TAO is `insufficient_tao`.
- `tests/test_btps_signal.py` and `tests/test_btps_account.py` passed.

## Mission 08 — BTPS Phase 03 — 2026-11-22

Status: `app/paper/signal.py` sends one stored signal through BTRS. A rejection posts no legs. `execution_enabled` stays false. Revision `0014_btps_reservations` is on `btis_test`.

- An `UNVALIDATED` signal is `unvalidated` and is not recorded as a risk decision. A validated buy with an approval reserves the permitted rao. The same signal does not reserve twice. After expiry the reservation is released.
- Four tests passed. The reservation table was empty after the test rolled back.

## Mission 08 — BTPS Phase 02 — 2026-11-22

Status: one virtual account is `app/paper/account.py`. Schema `btps` is revision `0013_btps_accounts` on `btis_test`. No signal was filled. `execution_enabled` stays false.

- The journal replays through the existing ledger. A repeated ref does not add legs. Cash cannot go negative. Reserved TAO is 0, so available TAO equals cash.
- `tests/test_btps_account.py` passed. The account table was empty after the test rolled back.

## Mission 08 — BTPS audit — 2026-11-22

Status: Phase 01 only. The report is `docs/btps/ARCHITECTURE_AUDIT.md`. No paper account was stored. `execution_enabled` stays false.

- There is no `btps` schema. `app/risk/paper.py` records a decision and posts no fill. Stored signals: 1,536, all `UNVALIDATED`, all with a null expiry. Risk decisions, regimes, correlations, and scores are 0.
- `live_blocks` is 9,558,473. Analytics checkpoints are 9,555,569. Runs 80 and 82 remain the only completed simulations.

## Mission 07 — BTRS Phase 05 — 2026-11-22

Status: `app/risk/paper.py` replays a stored signal into a decision. Nothing is signed. `execution_enabled` stays false. Production database `btis` was not migrated.

- A stored buy with a null expiry is `missing_expiry`. Two buys that share one cash snapshot cannot both be approved. `HOLD` is stored only as a rejection. Revision `0012_btrs_signal_actions` is on `btis_test`.
- Eight BTRS tests passed. The decision table was empty after the test rolled back.

## Mission 07 — BTRS Phase 04 — 2026-11-22

Status: schema `btrs` is revision `0011_btrs_schema` on `btis_test`. The page is `/btrs`. Production database `btis` was not migrated. `execution_enabled` stays false.

- The same decision id is stored once. A second buy is checked against cash minus the permitted size already stored for that policy. A sell does not add cash back.
- Nine tests passed. The stored decision table was empty after the test rolled back.

## Mission 07 — BTRS Phase 03 — 2026-11-22

Status: market checks are on the in-memory decision, policy `btrs-policy-v2`. Nothing was stored and the chain was not called. `execution_enabled` stays false.

- A buy rejects on a missing regime, a correlation below 30 observations, fewer than two returns, a spot older than 5 blocks, or a missing quote slippage. Drawdown is the peak minus equity in rao. A missing whale count stays `whale_not_evaluated`.
- Eight tests passed. The stored regime, correlation, and score tables were not filled.

## Mission 07 — BTRS Phase 02 — 2026-11-22

Status: the in-memory decision is `app/risk/decision.py`. The contract is `docs/btrs/DECISION.md`. Nothing was stored and the chain was not called. `execution_enabled` stays false.

- A buy without an approved `r` and stop distance rejects as `risk_budget_not_configured`. Cash, reserve, and a missing quote reject. The budget is `floor(equity_rao * r / d)`, and a smaller positive size reduces only when that size is the stored quote.
- A sell without a spot or a holding rejects. Seven tests passed, including the existing backtest gate.

## Mission 07 — BTRS audit — 2026-11-22

Status: Phase 01 is `docs/btrs/ARCHITECTURE_AUDIT.md`. Phase 02 followed that plan. `execution_enabled` stays false.

- Order checks live in `app/backtesting/risk.py`. The configured caps are null except `enforce_reserve`. A sell skips those checks. Stops are not called by the runner.
- On `btis_test`, regime, correlation, and score rows are 0. Signals remain 1,536 at block 9,555,569 with no expiry. Risk-budget sizing waits for an approved budget and stop distance.

## Mission 06 — BTBS Phase 06 — 2026-11-22

Status: the Simulations states are in `docs/btbs/SIMULATIONS.md`. No run was added. `execution_enabled` stays false.

- An empty history is `no_runs` and still says `No stored runs.` Run 80 is `completed_no_trades`. A missing stored input fails as `insufficient_data`. `quote_fetch_failed` stays `failed`.
- Run 82 shows dataset `btbs-warehouse-v1`, quote policy `runtime_fetch`, and a drawdown curve from the stored equity peak.

## Mission 06 — BTBS Phase 05 — 2026-11-22

Status: run 82's robustness panel is in `docs/btbs/ROBUSTNESS.md`. No new quote was requested. `execution_enabled` stays false.

- One closed trade is not split into train and test. Thirty-two reshuffles are the same path, with a drawdown of 19,248,739 rao. The note says the reshuffle does not predict a later return.
- Charging the recorded fee again ends at 99,970,685,158 rao. The 10 TAO order fits in the stored reserve of 21,729.413674398 TAO. Regime rows in the range are 0.

## Mission 06 — BTBS Phase 04 — 2026-11-22

Status: metric definitions are in `docs/btbs/METRICS.md`. Run 82 was not recomputed and the chain was not called. `execution_enabled` stays false.

- Sharpe and Sortino are per decision and are not annualized. They stay withheld while `btbs.risk_free_per_period` is unset. A profit factor with no losing trade stays empty. A path of only losses is 0.
- Run 82 shows 8 decision returns, one losing close, a −1.92 bp return, and a spot round trip that misses 0 by 1 rao of integer truncation. Holding TAO over the same blocks returns 0.

## Mission 06 — BTBS Phase 03 — 2026-11-22

Status: run 82 on `btis_test` settled one buy and one sell from runtime `sim_swap` quotes. `execution_enabled` is false. The constant-product illustration was not coded. Signals and the checkpoint were not rewritten.

- Buy at block 9,555,406, fee `5,035,477` = `10e9 * 33 // 65535`. Sell at block 9,555,556, alpha fee matches the same identity. Ending cash `99,980,751,261` rao. Alpha legs sum to 0. Sharpe stays empty.
- `quote_policy` is part of the run key, so this runtime fetch did not overwrite run 80. The accounting checks are in `docs/btbs/EXECUTION_MODELS.md`.

## Mission 06 — BTBS Phase 02 — 2026-11-22

Status: Phase 02 is stored on `btis_test` as run 80. `execution_enabled` is false. No chain quote was requested. The 1,536 signals and the checkpoint at block 9,555,569 were not rewritten.

- `python -m app.workers.backtest run --strategy buy_and_hold --netuids 1 --from-block 9555400 --to-block 9555569 --capital-tao 100 --order-size-tao 10 --stored-quotes-only` completed. Seven BUY orders were rejected `no_quote`. The quote block 9,555,569 is not a 5-minute decision point, so the stored signal was not applied. Sharpe and Sortino stay empty. Total return is 0 because equity did not change.
- A missing `btss_registry` checkpoint fails a run that requires one, before any quote fetch. Replay still uses `evaluate`. A stored HOLD against a replay BUY is recorded as `signal_disagreement` and the order stays BUY.
- The runner suite passed, 20 tests. Simulations renders run 80 instead of `No stored runs.`

## Mission 06 — BTBS performance audit — 2026-11-22

Status: Phase 01 is `docs/btbs/PERFORMANCE_AUDIT.md`. Phase 02 followed that plan.

- `btis_test` has the `btss_registry` checkpoint at block 9,555,569 and 1,536 unvalidated signals, all at that one block.
- Fills use stored runtime quotes. Four `tao_to_alpha` quotes exist at block 9,555,569 for lifecycle 2. Sharpe stays empty because `btbs.risk_free_per_period` is null.

## BTSS operational readiness — 2026-11-22

Status: the five phases are recorded in `docs/btss/OPERATIONAL_READINESS.md`. 70 safe tests passed. `execution_enabled` stays false. Systemd is not installed. The collector is still running, so the deferred database tests stay unrun.

- The strategy watermark is block 9,555,569, the candle, flow, and whale checkpoint. `live_blocks` was already past that block and was not used as the watermark.
- One pass stored 1,536 research signals for 128 lifecycles. A second pass stored nothing and left the watermark in place. Every signal is `UNVALIDATED`.
- Liquidity stays unregistered. Machine learning stays on its data gate. Momentum is `BLOCKED` / `missing:close` because the closed 5-minute grid keeps the missing mixed-spec bucket.
- A later pass at the same coverage logs `up_to_date` and does not move the watermark. The measured lag to `live_blocks` was 2,256 blocks, all past the candle checkpoint. The runbook is `docs/btss/STRATEGY_RUNBOOK.md`.
- `/btss` keeps 503 `not_ready` when `btss_registry` is absent. With the checkpoint, the page counts research signals, no-opportunity results, insufficient history, missing dependencies, and the unapproved machine-learning gate from stored reasons. A missing score, expiry, or factor stays withheld.
- The safe strategy suite passed, 70 tests. Collector-conflicting tests, including readiness, the BTSS API, the registry checkpoint test, and schema round-trips, were left unrun.

## BTAS readiness audit — 2026-11-22

Status: the approved steps are underway. The report remains `docs/btas/READINESS_AUDIT.md`.

- The lifecycle-16 window is a regression test and still scores −204.1475…. The dashboard shows that return in basis points and the baseline standard deviation. The stored Z-score was not changed.
- A read-only 1, 10, 100, and 1,000 TAO quote at block 9,555,569 for netuid 1 matched `size * 33 // 65535`. Those four runtime rows are stored on lifecycle 2. `btas.quote_sizes_tao` now matches `quotes.sizes_tao`. The runtime reported zero TAO slippage for each size, so the stored impact is the observed zero.
- Test-mode collection resumed from block 9,555,569. Regimes and scores stay uncheckpointed until 289 closed 5-minute buckets exist and the analytics pipeline runs.

- Closed 5-minute buckets are 247. The 289 gate is short by 42 buckets, about 3.5 hours of further collection. One bucket, 12:45 America/New_York, is excluded because it mixes spec 492 and spec 493.
- The displayed −204.15 and −97.57 Z-scores match the prior-window formula. The −204.15 return is −0.2086%, and its baseline standard deviation is just above the 0.00001 floor. Subnet 16 has no whale row because its largest trade is 19.96 TAO against a reserve near 13,359 TAO.
- `btas.quote_sizes_tao` is empty and `liquidity_estimates` has 0 rows. `quotes.sizes_tao` remains `[1, 10, 100, 1000]` for BTBS order size.

## BTAS data-quality repairs — 2026-11-22

Status: Phase 02 is applied on `btis_test`. `execution_enabled` stays false.

- Open return shocks were rescored from stored 5-minute closes. 57 of 370 were superseded, including lifecycle 40’s −14,593 score on a −0.224% move. 313 remain open. The most negative open score is about −10,724 on a −58% move.
- Whale rescan added 119 percentile rows. Counts are now percentile 119, reserve fraction 174, and absolute size 31. The dashboard lists open anomalies and the superseded count.

- A return shock is not stored when the prior population standard deviation is below `0.00001`. The scored return is stored on the anomaly row.
- Whale detection passes the prior alpha-trade sizes after 30 trades, and the stored price impact, into the existing 99th-percentile and 0.02 thresholds.
- The analytics page uses the full desktop width. Empty execution buckets read “no trades”, scanned flow zeros stay 0, and unscanned flows stay “withheld”.
- The audit measurements remain in `docs/btas/DATA_QUALITY_AUDIT.md`.

## BTAS data-quality audit — 2026-11-22

Status: Phase 01 only. No calculation or dashboard code changed. The report is `docs/btas/DATA_QUALITY_AUDIT.md`.

- `btis_test` blocks 9,549,351–9,555,569. Spec 493 covers 6,160 of them. Every StakeAdded and StakeRemoved is a trade or a `fee_identity` quarantine (15,423 = 13,220 + 2,203).
- The three incomplete passes are regimes, correlations, and scores: 247 closed 5-minute buckets are stored and the 24h methods require 289. Liquidity is unconfigured and is not one of those three.
- Identical candles, withheld execution cells, zero flows, empty whale filters, and the extreme Z-score each match a stored rule. Zeros are scanned empty books. The −14,593 Z-score is a −0.224% move divided by a near-flat baseline.

## Test-mode deployment validation — 2026-11-22 03:17 UTC

Status: cleared to install in test mode. Nothing is installed. The report is `docs/DEPLOYMENT_READINESS.md`.

- The temporary collector had already stopped. It caught up, then exited when the finalized subscription dropped. That failure is now `ChainUnavailable`, so the workers reconnect.
- Deferred tests: 54 passed and 1 failed. The failure was the viewer dashboard test, which needs an analytics checkpoint. The analytics pass on `btis_test` stored checkpoints through block 9,555,569, and the test then passed.
- `btis_test` blocks 9,549,351–9,555,569 are one parent chain. No live lock is held. Production `btis` was not written.

## Automatic service deployment and recovery — 2026-11-21

Status: implemented in the repository, not installed. The audit and approved plan are in `docs/DEPLOYMENT_AUDIT.md`, the design is in `docs/DEPLOYMENT.md`, procedures are in `docs/DEPLOYMENT_RUNBOOK.md`, and what was verified is in `docs/DEPLOYMENT_READINESS.md`.

- **Units:** `deployment/systemd/`:
  - `btis-live`, `btis-research` (8766) and `btis-api` (8080), all bound to 127.0.0.1;
  - `btis-analytics.service` plus `.timer` (5 minutes after each pass);
  - `btis-health.service` plus `.timer` (every minute);
  - `btis-backfill@START-END.service` and `btis-backfill-gap.service`;
  - `btis.target`.
  
  All run as `btis`, with hardening, a start limit, and no restart on exit codes 65, 78 and 79.
- **Startup checks:** `app/workers/service.py`.
  - The environment file must be private and named.
  - `BTIS_MODE`: test mode accepts only `_test` databases; production needs `BTIS_PRODUCTION_APPROVED=yes`.
  - A database ping, and the schema revision must equal head.
  - Exit codes are 0, 1, 65, 75, 78 and 79.
- **Locks:** PostgreSQL advisory locks per role (`app/database/locks.py`).
- **Collector:**
  - It catches up from the checkpoint on start and after a gap over 30, instead of stopping.
  - It writes a heartbeat every 30 seconds, including during catch-up.
  - It retries chain errors in-process with backoff. Endpoint rate-limit refusals are now classified as chain errors.
  - Its cleanup cancels only the tasks it started. It used to cancel its caller, which turned every exit into a `CancelledError`.
  - `SIGTERM` exits 0 between blocks.
- **Backfill:** `app.workers.backfill gap | range START-END | status`. A range resumes from its job cursor, never stores a block twice, and blocks on a conflicting hash or an unsupported runtime (`app/collectors/historical/blocks.py`).
- **Partitions:** `ensure_block_span` does nothing when the partitions exist, and otherwise serializes DDL and grants, which removes the concurrent `GRANT` failure.
- **Health:** `app.monitoring.health` evaluates eight alerts from stored state and exits 1 on any alert.
- **Templates:** `deployment/env/btis-{test,production}.env.example`, placeholders only.
- **Tests:** `tests/test_service_recovery.py`. The collector-safe suite has 240 passed, 1 skipped, and the rewind test deselected until collection ends.

## Multi-runtime compatibility — 2026-11-21

Status: done on `btis_test`. The audit is `docs/RUNTIME_DIAGNOSTIC.md`, and the results are in `docs/RUNTIME_COMPATIBILITY.md`.

- **Metadata:** a full comparison of specs 491, 492, and 493. 491 and 492 are identical, and 493 changes only gamma, service, and timelock items, none of which BTIS reads.
- **Boundaries:**
  - 491 → 492: `CodeUpdated` in block 9,542,321; first spec 492 block 9,542,322.
  - 492 → 493: `CodeUpdated` in block 9,549,412; first spec 493 block 9,549,413.
- **Code:**
  - `app/blockchain/runtimes.py` holds the per-spec profiles.
  - `SdkChainReader.executing_spec` reads `System.LastRuntimeUpgrade` for each block, and `assemble` labels and gates each block with it.
  - `btis.runtime_upgrades` records each upgrade (migration `0010_runtime_upgrades`, applied to `btis_test` only).
  - A rejected runtime writes a `system_health` sample, and `/collection/status` lists the upgrades.
- **Fixtures:**
  - `tests/fixtures/chain/transitions/`: the six boundary blocks.
  - `tests/fixtures/chain/metadata/`: per-item digests for the three specs.
  - `tests/fixtures/chain/spec-493/raw_signer.json`.
- **Tests:** `tests/test_runtime_transitions.py`.
- **Signer fix:** the collector stopped on block 9,550,131, where two extrinsics carry a `MultiAddress::Raw` address. `extrinsics.signer` is now NULL for an address with no SS58 form, and `call_json.signer_address` keeps the address. The backfill was restarted on this code.
- **Not changed:** blocks 9,549,410 to 9,549,412 in `btis_test` keep their 493 label, by decision.

## Spec 493 support — 2026-11-20

Status: done on `btis_test`. Finney upgraded to spec 493 at block 9,549,412 (`System.CodeUpdated`; block 9,549,413 is the first one executed by 493). The read-only review is in `docs/RUNTIME_COMPATIBILITY.md`. The stake, transfer, and fee events, the Swap and System pallets, and the runtime APIs BTIS reads are unchanged.

- `SUPPORTED_SPECS` is `{491, 492, 493}`. Formula versions `stake-event-spec493-v1` and `capital-flow-spec493-v1`. BTBS `runtime-quote-v1` accepts 491 to 493.
- Fixtures: `tests/fixtures/chain/spec-493/` (12 files). Tests: `tests/test_chain_parse_493.py`. The unsupported-spec tests now use 494.
- Migration `0009_btbs_spec493` widens the BTBS run spec check. It is applied to `btis_test` only. The `0008` downgrade now refuses to run while quoted runs exist.
- Collection restarted: the stored blocks were kept, the gap from block 9,549,744 is backfilled through the archive, and live collection follows. The collector's spec labels are a known limitation (`docs/KNOWN_LIMITATIONS.md`).

## BTBS historical simulation and dashboard — 2026-11-20

Status: Phases 02 to 04 are done on `btis_test`. Details are in `docs/btbs/PROGRESS.md`. Runs start with `python -m app.workers.backtest run …` (see `docs/btbs/RUNBOOK.md`) and fill from stored read-only runtime quotes (`docs/btbs/EXECUTION_MODELS.md`). `/btbs` shows run history, detail, equity, trades, limitations, and comparison. Migration `0008_btbs_runs` is applied to `btis_test` only. Next: reset `btis_test` and collect for 24 hours or more.

## BTAS quantitative methods — approved and implemented, 2026-11-20

Approved: scores, correlations, regimes, chain-emission fundamentals, reserve-only liquidity, the correlation `evidence` column, and anomaly fix A plus C. Definitions are in `docs/btas/METHODS_PROPOSAL.md`, which also lists where the implementation adds to the proposal.

- Code: `app/analytics/derived.py` (new passes), `scoring.py` (`btas-score-pctrank-v1`, percentile, gates, regime factor), `correlation.py` (`btas-correlation-v2`, `btas-regime-v2`), `pipeline.py` (streams `analytics_regimes`, `analytics_correlations`, `analytics_scores`), `processing/anomalies.py` (`prior_zscore`), settings and `config/base.yaml` (`btas.scoring`, `btas.correlation`, `btas.regime`, `anomalies.min_active_returns`), dashboard and API views of the latest as-of.
- Migration `0007_correlation_evidence` adds `subnet_correlations.evidence`. Applied to `btis_test` only.
- Tests: `tests/test_btas_regime.py` and `tests/test_btas_methods_pipeline.py` are new. The scoring, correlation, anomaly, config, and pipeline tests were extended. The safe suite passes.
- On `btis_test` the three passes report `insufficient_history` (needs 289 closed 5m buckets, 35 stored) and store no rows. Hand recomputation of published rows waits for a 24-hour collect.
- Open: the anomaly `min_active_returns = 10` default is an implementation choice. Existing anomaly rows keep the old parameter set. Rows written from now on use the prior baseline.

## Sign-in and VS Code launch — 2026-11-20

Status: done on `btis_test`. Production `btis` is not migrated.

- Migration `0006_auth_schema` adds `auth.users` and `auth.api_tokens`. `btis_test` is at `0006_auth_schema (head)`.
- Both web apps require sign-in. The research pages use a session cookie. `/v1/*` and the warehouse API also accept per-user bearer tokens. There are two roles, viewer and admin. Admins also get `/docs`, the API explorer, `/admin` (token management), and pass-status detail.
- `create_app(..., auth=...)` takes a required keyword. `auth=None` turns sign-in off and is used only by the test suite. The new entrypoint is `app.api.research:app`.
- `app/workers/users.py` (`btis-users`) manages accounts and tokens. `BTIS_AUTH_SECRET` was generated into `.env`.
- `.vscode/launch.json`, `tasks.json`, and `settings.json` were added. The default build task runs the research pages on port 8766.
- Tests: `tests/test_auth.py` has 17 tests. The safe suite passes.
- No account exists yet. Create the first admin with `python -m app.workers.users add <name> --role admin`.

## BTAS analytics pipeline — 2026-11-20

Status: Phase 02 to 04 code and tests done. `btis_test` was reset and collected for 30 minutes: 152 blocks, 9,544,906 to 9,545,057, spec 492. The analytics pass stored 363 trades, 1,536 candles, 768 flows (60 withheld as NULL), and 5 whale events. Anomalies report `insufficient_history` (longest run is 4 of the 30 five-minute returns needed). Checks against the source rows:

- All 450 stake events were either stored as trades (363) or quarantined (87).
- Every alpha trade satisfies the fee identity.
- Every trade's spot price equals its pool row.
- All 640 five-minute spot candles match the pool rows for open, high, low, and close.
- In all 610 filled five-minute flows, buy TAO equals the summed trades.
- Every quarantined event is a zero-fee `StakeAdded` inside a stake move, transfer, or swap extrinsic. No documented rule covers that case.

The research UI was restyled the same day. All four pages now share one layout and show values in TAO and UTC. Each section with no data names one of the six data states.

Second collect, 2026-11-20. `btis_test` was reset again and collected for 3 hours: 902 blocks, 9,547,568 to 9,548,469, all spec 492, with spot and fee on all 116,358 pool rows. The analytics pass stored:

- 2,185 trades;
- 12,288 candles;
- 6,144 flows;
- 44 whale events;
- 12 open z-score anomalies (|z| up to 5.39, all above `z_high` 4). This is the first anomaly output.

All seven passes are current. The same checks held:

- 2,428 stake events = 2,185 trades + 243 quarantined;
- 0 fee identity breaks in 1,857 alpha trades;
- 0 spot mismatches;
- 4,480 of 4,480 spot candles match the pool rows;
- 4,346 of 4,346 flows match the summed trades.

The quarantined events fall into three groups:

- 216 are the zero-fee `StakeAdded` move case.
- 24 are `StakeAdded` events inside neuron registration extrinsics on netuid 24. In each, the fee (50,354 on 50,000,762) does not match the rate 33.
- 3 are zero-fee `StakeRemoved` events outside move extrinsics.

No documented rule covers any of these groups.

- The collector stores `spot_price_rao` from `current_alpha_price_all` and `fee_rate` from `Swap.FeeRate`.
- `app/analytics/pipeline.py` writes `analytics_trades`, `analytics_candles`, `analytics_flows`, `analytics_whales`, and `analytics_anomalies` from stored rows through the existing `app/processing` functions.
- Spec 492 trades use `stake-event-spec492-v1` and flows use `capital-flow-spec492-v1`. The fee identity is unchanged.
- The dashboard has a lifecycle drop-down, a pass-status table, and the states in `docs/btas/DASHBOARD.md`.
- Tests: `tests/test_btas_pipeline.py` has 9 tests. Rolled-back tests now hide committed `btis_test` rows through `tests/isolation.py`. The suite without `tests/test_schema.py::test_phase03_schema_exit_criteria` and `tests/test_backfill.py::test_archive_resume_and_unsupported_pool` exits 0 with 1 skip.

## Research readiness passes — 2026-11-20

`app/analytics/publish.py` writes `analytics_market_overviews` only when a closed window is stored, and `analytics_subnet_analysis` only when a subnet snapshot is stored. `app/strategy/publish.py` writes signals and `btss_registry` only when a signal is stored from `live_blocks`. Both worker commands stay closed unless `--run` is passed. The commands are in `docs/OPERATIONS.md`. Empty ingestion still returns 503.

## Spec 492 collection parser — 2026-11-20

Status: implemented. Production live collection was not started.

Metadata at block 9,542,121 (spec 491) and finalized block 9,544,583 (spec 492) kept the same stake, transfer, fee, and focused storage types. Captured Finney events are in `tests/fixtures/chain/spec-492/`. Both captured stake fees match `(gross * 33) // 65535`. `SUPPORTED_SPECS` is `{491, 492}`. At the time, spec 493 raised `RuntimeUnsupported` (it was added later; see "Spec 493 support"). The backtest execution model remains spec 491. Dashboard and signal routes still return 503 when their checkpoints are absent. The write-up is `docs/RUNTIME_COMPATIBILITY.md`.

## Phase 01 re-verification — 2026-11-20

Status: **accepted** when Phase 02 was requested. No application code was changed in that review.

The repository already contains the later BTIS phases plus BTAS, BTSS, and BTBS. This pass re-checked the installed SDK and one read-only Finney session. Live spec is **492**, finalized block **9,544,331**, block time **12.0** seconds, at 2026-11-20T00:48:48Z. `SubnetTAO` for netuid 1 is present. `SubnetGammaPrice` is present on chain and absent from the generated SDK catalog. The parser set remains `{491}`. The write-up is `docs/PHASE01_REVIEW.md`.

`BTIS/.venv/bin/pytest` was not run. This pass has no new test.

| Criterion | Met |
| --- | --- |
| SDK interfaces checked on the installed package | Yes |
| Live read-only session recorded | Yes |
| No implementation change | Yes |
| Approval before any further change | Accepted when Phase 02 was requested |

## Phase 02 — Project initialization and configuration

Status: **accepted** when Phase 03 was requested.

The initializer is already in the tree: `pyproject.toml` pins `bittensor==11.3.0`, `app/config` loads YAML and `BTIS_*` variables, wallet material is rejected, and `.env.example` lists the public variables. This pass did not add a package or an Alembic revision. Revisions `0001` through `0005` remain from the later work already in the tree.

### Tests

Command, from the repository root, with `PYTHONPATH` set to that root and without the live flag:

```text
BTIS/.venv/bin/pytest tests/test_config.py tests/test_logging.py tests/test_workers.py
```

Result: **20 passed in 0.15s**. No failures. The run does not open a chain socket. `--help` returns before a database URL is required. A worker command without `BTIS_DATABASE_URL` fails.

### Exit criteria

| Criterion | Met |
| --- | --- |
| Import and config tests run, with the count recorded | Yes. 20 passed |
| A missing database URL fails worker commands and `--help` does not need one | Yes |
| No chain socket in this run | Yes |
| Alembic left untouched | Yes. Existing revisions were not added or removed |
| Approval to start Phase 03 | Accepted when Phase 03 was requested |

## Phase 03 — PostgreSQL infrastructure

Status: **waiting for approval** before Phase 04.

The schema, roles, and partition helper are already in the tree. `migrations/versions/0001_initial_schema.py` builds schema `btis`. Later revisions add `btas`, `btss`, and `btbs`. `app/database/partitions.py` creates the anchor block range plus the next two, and the anchor month plus the next two. This pass did not start PostgreSQL, did not drop a database, and did not migrate production `btis`.

### Tests

Command, from the repository root, with `PYTHONPATH` set to that root, the test database URL exported, and without the live flag:

```text
BTIS/.venv/bin/pytest tests/test_schema.py tests/test_partitions.py
```

Result: **5 passed in 2.58s**. No failures. The schema test upgrades `btis_test`, round-trips a 20-digit rao value and a `u128` volume counter, keeps a NULL reserve as NULL, ignores a second insert of the same `(block_number, event_index)`, rejects an insert from `btis_reader`, downgrades to base, and upgrades to head again.

### Exit criteria

| Criterion | Met |
| --- | --- |
| Upgrade and downgrade on `btis_test` | Yes |
| 20-digit rao and `u128` volume round-trip | Yes |
| A repeated event inserts nothing | Yes |
| A NULL reserve stays NULL | Yes |
| `btis_reader` cannot insert | Yes |
| Production `btis` was not migrated | Yes |
| Approval to start Phase 04 | Waiting |

## Completeness check — 2026-11-20

The BTIS phases through the read API, processing, and health sampler are already implemented. This pass did not add a spec 492 parser, did not open the chain, and did not migrate production.

Code added for the pieces that were only named:

- `app/collectors/market`, `app/features`, and `app/analytics/anomalies` now export the existing market, feature, and anomaly functions.
- `deployment/systemd/` has the four unit files. They are not enabled. `btis-live` uses `--collect`. `btis-api` binds `127.0.0.1`.
- `scripts/backup_btis.sh` prints the `pg_dump` command. It ran as a dry run for `btis_test` and did not execute `pg_dump`.

Left as they are, because the behavior is already specified:

- `btis-backfill` and `btis-analytics` load configuration and return. The job and analytics functions stay library calls. A default command does not open the chain or write a checkpoint.
- The one-hour soak was not started. The live head is spec 492, and the parser set is `{491}`.

`BTIS/.venv/bin/pytest tests/test_deployment.py` completed with **3 passed**.

## Phase 01 — Requirements and architecture design

Status: **waiting for approval**. No application code, migration, or service was created.

### What was inspected

- Workspace `/home/nathan/Documents/Trading` was empty.
- Python 3.10.12, `bittensor` 11.3.0, `bittensor-core` 0.1.5.
- PostgreSQL 14.24 cluster `main` on port 5432 is installed and down.
- SQLAlchemy, Alembic, FastAPI, Pytest, and a Postgres driver are not installed.
- No Taostats or CoinGecko API key is set in the environment.

### What was verified live

Read-only session to `wss://entrypoint-finney.opentensor.ai:443` on 2026-11-19.

| Check | Result |
| --- | --- |
| Spec | 491, `node-subtensor` |
| Finalized block | 9,541,273 at 2026-11-19T14:37:12Z |
| Block time | 12.0 seconds |
| Added subnets | 129 (netuids 0–128) |
| Finalized subscription | Delivered block 9,541,276. Header had `parentHash` and no hash |
| `get_dynamic_info` | Netuid 0 and 1. Field set matches the published `DynamicInfo` struct, including `emission = 0` |
| Spot | Netuid 0 → `price_rao 1000000000`. Netuid 1 → `5941902` |
| Reserves, fee, balancer, volume, gamma | Read for netuid 1. Gamma is absent from the generated SDK catalog and present on chain |
| Events | `StakeAdded`, `StakeRemoved`, `StakeAndHotkeyTransferred`, `Balances.Transfer`, `ExtrinsicSuccess`, `ExtrinsicFailed`, `TransactionFeePaid`, batch and shield events |
| Archive-style history | State at 1 day, 30 days, 180 days, and block 4,920,351. Block 1,000 has a body and no `SubnetTAO` item |
| CoinGecko | Public simple price and 1-day chart succeeded |
| Taostats v1 | HTTP 401 without a key |

### Documents written

README and the `docs/` set listed there: requirements, architecture, database design, data dictionary, data sources, blockchain integration, market calculations, API reference, installation, deployment, testing, security, roadmap, this file, and known limitations.

### Tests

None. There is no implementation to test. Pytest is not installed. This is not a passing suite.

### Exit criteria

| Criterion | Met |
| --- | --- |
| Live SDK calls documented | Yes |
| Schema uses observed fields and integer units | Yes |
| Gaps and unsupported runtimes documented | Yes |
| No implementation code in Phase 01 | Yes, at the time of that review |
| Approval to start Phase 02 | Accepted when code was requested |

## Phase 02 — Project initialization and configuration

Status: **waiting for approval** before Phase 03. The virtualenv, package tree, configuration loader, JSON logging, and worker commands exist. There is no Alembic revision, no database connection, and no chain client.

### What was added

- `pyproject.toml` pins `bittensor==11.3.0` and the library set from the installation plan. The new `.venv` resolved `bittensor-core` 0.1.9. Phase 01 inspected core 0.1.5 on the user site. The allowed range is `>=0.1.5,<0.2`. Phase 04 must smoke-test this venv before a collector uses it.
- `app/config` loads `config/base.yaml` and `BTIS_*` environment variables. Worker commands require `BTIS_DATABASE_URL`. `--help` does not.
- YAML and `.env` reject wallet passwords, seeds, and private keys. A `BT_WALLET` value inherited from the shell is ignored.
- `app/core` provides the error types, JSON logs, and redaction of URL passwords and bearer tokens.
- Package directories match the architecture tree. Collector, database, and API packages are placeholders.
- `.venv/` was created and the project was installed editable with dev extras. `.venv` is gitignored.

### Tests

Command, from `BTIS/`:

```text
.venv/bin/pytest
```

Result: **22 passed in 0.12s**. No failures. The suite does not open a socket. After `btis-live` accepts a database URL, `bittensor` is not imported.

### Exit criteria

| Criterion | Met |
| --- | --- |
| Import and config tests run, with the pytest count recorded | Yes, 22 passed |
| Missing database URL fails worker commands | Yes |
| `--help` works without `BTIS_DATABASE_URL` | Yes |
| Test suite does not open a chain socket | Yes |
| No Alembic revision | Yes |

### Decision needed

Approve Phase 03 to start the existing PostgreSQL 14 cluster and create database `btis`, or leave the cluster stopped.

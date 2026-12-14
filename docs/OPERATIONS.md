# Operating the research processes

The default commands load configuration and return. They do not open the chain or the database.

```text
python -m app.workers.analytics
python -m app.workers.strategies
python -m app.workers.live
python -m app.workers.backfill
```

`--run` on the analytics and strategy commands opens `BTIS_DATABASE_URL` and commits one pass. `--follow` repeats that pass after `btas.schedule_seconds`, which is 60 seconds. The unused `btis-analytics.timer` unit is still 300 seconds and is not installed. The timer unit is not installed. A stop between passes leaves the last committed checkpoint in place.

## Telegram alerts

After the analytics commit, open `analysis_alerts` can be sent with Telegram `sendMessage` when `btas.alerts.telegram.enabled` is true. That flag is false in `config/base.yaml`. The message is plain text with the alert type, subnet, value, block, and UTC time. A missing subnet or value is left blank. `BTIS_TELEGRAM_BOT_TOKEN` and `BTIS_TELEGRAM_CHAT_ID` are read from the environment and are not logged. The same `alert_key` waits `btas.alert_cooldown_seconds` (3600) and a stored `sent` row is not sent again after a restart. A failed send retries on a later pass, at most 3 times, and does not roll back the pass. The live collector does not call Telegram.

1. In Telegram, open `@BotFather` and send `/newbot`.
2. Choose a display name and a username that ends in `bot`.
3. Put the token BotFather returns in `BTIS_TELEGRAM_BOT_TOKEN`. Do not commit it.
4. Open the bot and send `/start`. For a group, add the bot and send a message there.
5. Request `https://api.telegram.org/bot<token>/getUpdates` once and copy `message.chat.id` into `BTIS_TELEGRAM_CHAT_ID`.
6. Run `make telegram-test`. One test message is sent. The command does not open the database and does not print the token.
7. Set `btas.alerts.telegram.enabled` to `true` and restart the analytics worker.

- `python -m app.workers.analytics --run` reads `live_blocks` and stored chain rows. It writes `analytics_market_overviews` only when a closed window fits in the stored span, and `analytics_subnet_analysis` only when a subnet snapshot is stored. It then runs `app/analytics/pipeline.py` in this order: trades, then candles, flows, and whales, then anomalies. `live_blocks` is not moved. When a stream is more than `BTIS_ANALYTICS_MAX_LAG_BLOCKS` (default 300) behind its limit, the pass processes the last `BTIS_CATCHUP_WARMUP_BLOCKS` (default 1,250) plus a retained tail of 300 blocks. Candles and trades are not written for the gap. The checkpoint advances only through the blocks that were processed.
- `python -m app.workers.strategies --run` evaluates the research rules against stored pools. It writes signals and the `btss_registry` checkpoint only when at least one signal is stored. Every stored signal has `execution_enabled` false and `validation_status` UNVALIDATED. A missing history or feature becomes `BLOCKED` or `NO_SIGNAL`. No signal is written when `live_blocks` is absent. When the analytics coverage block is more than `BTIS_STRATEGIES_MAX_LAG_BLOCKS` (default 300) ahead of an existing watermark, the watermark moves to the coverage block minus the retained tail (300 blocks with the defaults). The skipped blocks get no signals. A later signal is stored only when the stored 5-minute candles cover the warm-up. The line `skipped:<count>:<first>-<last>:head=<head>` is written to `system_health` for the `strategies` process. `--skip-to-head` forces that jump. `--from-block N` sets the watermark to `N` when `N` is still ahead of it and behind coverage. Restart analytics, let one pass commit, then restart strategies. Paper validation, approval, and arming are unchanged.

`python -m app.workers.partitions` creates the current block range and month plus the following months. It reads `BTIS_MIGRATE_DATABASE_URL` and refuses the writer URL and a database named `btis` in test mode. It does not grant CREATE to `btis_writer`. When the partitions already exist it does not run DDL. The analytics worker, which cannot CREATE, returns without error in that case. If a month is missing it logs the migrate command once and exits 78, so a launcher that restarts on failure should not treat 78 as a crash to repeat. `deployment/partitions.sh` is a template. It is not installed. A monthly line, also not installed, is:

```text
@monthly BTIS_MIGRATE_DATABASE_URL=postgresql://btis_migrate@127.0.0.1:5432/btis_test $HOME/.config/btis/partitions.sh
```

`BTIS_ENVIRONMENT=test` makes an unset research URL use `BTIS_DATABASE_URL` and refuses a database named `btis`. Open `/setup` for the beginner path and `/environment` for the pipeline. After pulling this change, run `alembic upgrade head` as `btis_migrate` (revision `0348_setup_flow`) and restart the research app. The old pages stay available.

The research page `/btps` creates a Follow new blocks account on `BTIS_PAPER_DATABASE_URL`, or on `BTIS_DATABASE_URL` when that is unset. Replay stored blocks stays on `BTIS_RESEARCH_DATABASE_URL`. The mode list starts empty. Approval, validation, and arming for an open account use that account's database, and the signal table is read from the same one. Restart the research app after deploying this. An account already stored as replay is left where it is.

`python -m app.workers.paper --follow --account NAME` reads a `REALTIME_PAPER` account from `BTIS_PAPER_DATABASE_URL`, or from `BTIS_DATABASE_URL` when that is unset. Historical replay stays on `BTIS_RESEARCH_DATABASE_URL`. The database name must end in `_test`. The production name `btis` is refused. Each pass stores a read-only quote for new BUY, SELL, and REDUCE signals at the signal block and at 1, 10, 100, and 1000 TAO, then processes the account only while its worker status is `running`. `--pause` and `--stop` are separate commands. The follower notices them on the next pass and does not arm, approve, or validate anything. SIGTERM and SIGINT exit 0. The loop waits 12 seconds between passes.

`deployment/paper-follow.sh` is a template for `~/.config/btis/paper.sh`. It is not installed. It logs to `~/.local/state/btis/paper.log`. The README shows the `@reboot` crontab line. That line is not installed either.

`ionice -c 3 nice -n 19 python -m app.workers.backfill range --from 9521466 --to 9584696` fills the history gap and resumes from the job cursor if it is run again. `--batch` defaults to 1 and `--interval` defaults to 1 second. The command writes only to a database whose name ends in `_test`. `ionice -c 3` keeps the writes in the idle I/O class so they do not saturate a SATA SSD. Analytics and strategy `--follow` raise `KeyboardInterrupt` on SIGTERM instead of waiting out the current sleep.

`python -m app.workers.live --collect` opens the chain and writes finalized blocks. `SdkChainReader.connect` reports the head spec and stays open. `assemble` accepts specs 491 through 495, and a later spec such as 497 when a stored COMPATIBLE decoder was bound at startup. Any other spec is refused before the block is written. Point `BTIS_DATABASE_URL` at a database whose name ends in `_test` for a local run. Do not point it at production `btis`.

Catch-up reads `collection.live_concurrency` finalized heights at once (default 4), starting each read `collection.live_request_interval_seconds` apart (default 0.25). Blocks are committed in height order, one transaction per block. An archive traffic-policy refusal (`historical_references`) waits `collection.live_limit_backoff_seconds` (default 2, doubling to `live_limit_backoff_cap_seconds`, default 30) and halves the concurrency. The socket stays open. A dropped connection still reconnects from 15 seconds. The same knobs can be set without editing YAML:

```text
BTIS_LIVE_CONCURRENCY=4
BTIS_LIVE_REQUEST_INTERVAL=0.25
BTIS_LIVE_LIMIT_BACKOFF=2
BTIS_LIVE_LIMIT_BACKOFF_CAP=30
```

`btis-backfill gap` uses `collection.backfill_concurrency` instead of the live value. A value above 16 is refused. Raising concurrency on the public archive can bring the historical budget error back.

Subnet discovery is `read_subnet_observations` plus `apply_discovery` at a block that is already stored. The live collector runs it at start, after a stored `NetworkAdded` or `NetworkRemoved` event, and at most once every 50 blocks when a fetched pool has no open lifecycle. Pool rows for that block are attached afterward with `attach_pools`. A dropped pool logs `pool dropped; netuid N has no open lifecycle at block B` at most once per netuid every 50 blocks. Analytics and strategies read open lifecycles from the database on every pass, so a new lifecycle is included without restarting them. Restart the live collector so the startup discovery runs.

Netuids 129–135 registered after discovery last ran at block 9,584,697, so their pool rows were never stored. After the lifecycles exist, re-read that history. The live checkpoint must be at least the end. For a checkpoint of 9,676,606:

```text
python -m app.workers.backfill range --from 9584698 --to 9676606
```

That is 91,909 blocks. The default wait is 1 second between blocks, about 25.5 hours of waiting, plus the archive read, so plan on a bit more than a day. Measured on the desktop, a full block read is about 3 seconds per block even with `--batch 8 --interval 0`, because each height still makes the serial archive calls and then finds the block already stored. The job resumes from its cursor. A block that is already stored is left in place and only missing pool rows are attached. The command uses `BTIS_DATABASE_URL`. The name must end in `_test`. Do not point it at the database named `btis`.

Pool history for netuids 129–135 is a pool-only pass. It does not read the runtime spec, the block, or events. Each stored height reads dynamic info, alpha prices, and the `Swap.FeeRate` map together. The fee map is reused for later heights of the same spec. The default is 16 reads in flight, and 32 is the cap. A desktop probe was about 0.36 seconds per block at 16 and about 0.21 seconds per block at 32. For the same 91,909 blocks that is about 9 hours at the default, or about 5.5 hours at 32. The job kind is `pools`, the stream is `pools_<job>`, and the lock is `backfill_pools`, so it does not resume the block job or take the `backfill_range` lock. It skips a height whose block row is missing and continues from its own cursor.

```text
python -m app.workers.backfill range --from 9584698 --to 9676606 --pools-only --netuids 129-135 --concurrency 16
```

Use the stored `live_blocks` checkpoint as `--to` when it is not 9,676,606. The database name must end in `_test`. Do not point it at the database named `btis`.

Those pool rows do not feed analytics or the strategy publisher. Analytics only opens a lifecycle on a bar at or after `first_seen_block`, and it moves forward from its watermark. The lifecycles for netuids 129–135 were opened at block 9,676,671. Strategies read the analytics candles and the pool on the decision bar, and their watermark is already past that block, so they do not walk back over the filled history.

## Web apps and sign-in

Both web apps require a signed-in user. Neither starts without `BTIS_AUTH_SECRET` (32+ characters) in `.env`. Changing the secret signs everyone out.

| App | Command | Database |
| --- | --- | --- |
| Research pages (Home, Analytics, Signals, Simulations) | `uvicorn app.api.research:app --port 8766` | `BTIS_RESEARCH_DATABASE_URL`, else `BTIS_TEST_DATABASE_URL` |
| Warehouse JSON API | `uvicorn app.api.main:app --port 8080` | `BTIS_DATABASE_URL_READER` |

In VS Code, **Terminal → Run Build Task** (Ctrl+Shift+B) starts the research pages with reload. The Run and Debug panel has the same app under a debugger, plus the warehouse API and the safe test subset. The tasks in `.vscode/tasks.json` add users, create tokens, migrate `btis_test`, and run the tests.

Roles:

- `viewer` opens every page and every read route.
- `admin` can also open `/docs`, `/redoc`, `/openapi.json`, `/admin` (create and revoke API tokens), and the pass-status table on Analytics.

Pages use a session cookie (HttpOnly, SameSite=strict, 12 hours by default). `/v1/*` and the warehouse routes also accept `Authorization: Bearer btis_...`. A request with no credentials gets a redirect to `/login` on pages and a 401 on JSON routes. `/health` on the warehouse API stays public. After `auth.login_attempts` failed sign-ins, the username and the client address are each locked for `auth.lockout_minutes`. The counter lives in the process and resets on restart. The policy is the `auth:` block in `config/base.yaml`. Set `secure_cookie: true` when the app is served over HTTPS.

Accounts live in the `auth` schema (migration `0006_auth_schema`). Manage them with `python -m app.workers.users` (`btis-users` after `pip install -e .`). It targets the research database by default, and `--database main` targets `BTIS_DATABASE_URL`.

```text
python -m app.workers.users add denise --role admin     # prompts for the password twice
python -m app.workers.users passwd denise               # new password, signs out sessions
python -m app.workers.users role denise viewer
python -m app.workers.users disable denise              # blocks sign-in and tokens
python -m app.workers.users enable denise
python -m app.workers.users signout denise              # ends every session
python -m app.workers.users remove denise
python -m app.workers.users list
python -m app.workers.users token create denise --name notebook [--days 30]
python -m app.workers.users token list
python -m app.workers.users token revoke 3
```

Passwords need at least 12 characters and are stored as scrypt hashes. Only the SHA-256 hash of a token is stored, so a token is shown once when it is created.

The warehouse API reads accounts through `BTIS_DATABASE_URL_READER`. That database needs migration 0006 and at least one user before signed-in requests succeed. Until then they return 503 `not_ready`.

## Analytics pass

| Stream | Source | Written when |
| --- | --- | --- |
| `analytics_trades` | `StakeAdded` and `StakeRemoved` rows in `blockchain_events`, with the pool `fee_rate` at that block | Every block up to `live_blocks` was read. An event without an observed fee, a lifecycle, or a passing fee identity becomes a `data_quality_issues` row and no trade |
| `analytics_candles` | Pool `spot_price_rao` and stored trades | At least one bucket closed and every height in it, plus one block on each side, is stored |
| `analytics_flows` | Stored trades and pool reserves and emissions | Same bucket rule. A lifecycle with a quarantined stake event in the bucket gets a row with NULL amounts |
| `analytics_whales` | Stored trades, `Balances.Transfer`, `StakeAndHotkeyTransferred`, the `whales` thresholds | Every block up to the trades checkpoint was read |
| `analytics_anomalies` | 5-minute spot closes | `anomalies.min_points` consecutive 5-minute returns exist |

A module never runs past its upstream checkpoint. It stops before the first block whose spec is outside `SUPPORTED_SPECS`. Each module runs in a savepoint. A failure rolls back that module only and keeps its earlier checkpoint. Each run writes one `system_health` row per module, with `process` set to `btas:<stream>` and `last_error` holding `insufficient_history`, `unsupported_runtime`, or `processing_failed` plus the detail. A second run over the same blocks stores nothing new.

Scores, regimes, correlations, and liquidity have no pass. The dashboard shows `method_not_configured` for them until a method is approved.

Spot price is the integer `price` from `SwapRuntimeApi.current_alpha_price_all` at the block. Fee rate is `Swap.FeeRate`. The collector reads the storage map once per block. Netuids absent from the map take the storage default, read once per spec with a per-netuid query. Reading all 129 netuids one at a time took 52 seconds.

A dashboard response of 200 means an `analytics_%` checkpoint exists. Sections whose own stream was not written stay `coverage_gap`. That is not an analytical result. Spot and fee stay NULL when the stored pool did not observe them. One stored block does not close a 5-minute overview window, so `analytics_market_overviews` stays absent.

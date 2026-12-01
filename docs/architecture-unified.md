# One trading environment

This note records how the modules move data today, and where they do not. It is an audit, not a trading instruction. `execution_enabled` stays false.

The code names the simulation store `btbs` (BTBS). There is no separate BTBA schema.

## Shared rule

Nothing here signs, submits, or broadcasts a chain call. Chain reads used for quotes are the existing read-only swap quotes. A database named `btis` is the production warehouse and is refused when `BTIS_ENVIRONMENT=test`.

`BTIS_ENVIRONMENT=test` is the single profile. When the research URL is unset, the research pages use `BTIS_DATABASE_URL`. Paper already uses `BTIS_PAPER_DATABASE_URL`, then `BTIS_DATABASE_URL`. Set those to the same `_test` database and the pipeline below is one database. An explicit research URL still wins, which is why an older split (`btis_research_test` versus `btis_test`) keeps the modules apart until the URLs match.

Roles stay as they are: `BTIS_DATABASE_URL` is the writer URL the workers use, and `BTIS_DATABASE_URL_READER` is the warehouse JSON reader. The test profile does not invent a new role. It only refuses a name that does not end in `_test`.

## Modules

| Module | Process | Database | Schema | Reads | Writes | Launch |
| --- | --- | --- | --- | --- | --- | --- |
| BTIS collector | `app.workers.live`, `app.workers.backfill` | `BTIS_DATABASE_URL` | `btis` | Chain, read-only. Checkpoints. | `blocks`, pool rows, `collection_checkpoints` (`live_blocks`) | `python -m app.workers.live --collect`. Backfill: `python -m app.workers.backfill range --from A --to B` |
| BTAS analytics | `app.workers.analytics` | `BTIS_DATABASE_URL` | `btis` | Blocks, pools, the collector checkpoint | Feature tables (`analytics_*`), `collection_checkpoints` | `python -m app.workers.analytics --run` or `--follow` |
| BTSS strategies | `app.workers.strategies` | `BTIS_DATABASE_URL` | `btss` plus `btis` inputs | Stored features, pools, blocks | `strategy_signals` (`UNVALIDATED`, `execution_enabled` false), `strategy_checkpoints` | `python -m app.workers.strategies --run` or `--follow` |
| Quotes | Paper follow, and the backtest worker when a run asks | The database that worker opens | `btis.liquidity_estimates` | Chain quote at a block, direction, and size | One row per size in `quotes.sizes_tao` (1, 10, 100, 1000) | Not its own process. Paper `--follow` stores a missing quote for a new signal |
| BTBS backtests | `app.workers.backtest` | `BTIS_RESEARCH_DATABASE_URL` (or the test URL) | `btbs` | Stored blocks, signals, quotes | `backtest_runs` and child rows. `execution_enabled` false | `python -m app.workers.backtest run ...` |
| BTPS paper | `app.workers.paper` and `/btps` | Real-time: paper URL. Replay: research URL | `btps`, and `btss` for reviews | Signals, quotes, blocks, an approved strategy | Accounts, workers, orders, fills. Optional new-signal policy | `python -m app.workers.paper --follow --account NAME` |
| BTES dry run | Pages under `/btes`. No submit worker | The research app's database | `btes` | Checkpoints, risk decisions, and now paper worker/order rows on that same database | Dry-run orders only. A true `execution_enabled` is refused in code | The research app. There is no armed live executor |

## What does not flow

These gaps are why setup felt like six products.

- The collector, analytics, and strategy workers share `BTIS_DATABASE_URL`. The research app and backtests use `BTIS_RESEARCH_DATABASE_URL` when that is set to a different name. A signal written by the strategy worker is then invisible on the research pages, and a paper account saved on the research database is invisible to `--follow`.
- Analytics does not hand a feature row to strategies through a queue. The strategy worker reads tables and its own checkpoint. If it is pointed at another database, it never sees the features.
- Strategy signals are stored `UNVALIDATED`. Nothing in the strategy worker validates them or stores the four quote sizes. Quotes appear only when paper follow (or a backtest run) asks for them. Old signals therefore have no quote, and a paper buy is refused.
- A backtest run stores the strategy name as text. Until a person approves a version, that run is not permission to trade. The review row can now store `backtest_run_id`. The wizard writes that link. A backtest does not approve itself.
- Paper orders are not turned into BTES orders. BTES reads paper worker and latest paper order as readiness text on the dry-run page and on `/environment`. It still cannot be switched to live execution. The wizard has no control that sets `execution_enabled`.
- There is no message bus. Each worker polls, commits, and exits or sleeps. `/environment` shows the last stored write and the block lag so the gap is visible.
- The launcher is a shell template, not an installed service. It reads `~/.config/btis/paper-account` when `BTIS_PAPER_ACCOUNT` is unset. Setup writes that file on Arm. The `@reboot` line is still not installed for you.

## Pages

`/setup` is the beginner path: check the environment, save a Follow new blocks account from a preset, approve one strategy with an edited note, choose whether new BUY signals may be validated (default off), review, then arm with a confirm.

`/btps`, `/btss`, `/btbs`, `/btes`, and `/readiness` stay as they are. `/environment` is the pipeline view.

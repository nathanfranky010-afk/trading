# Bittensor Trading Intelligence System (BTIS)

BTIS reads public Bittensor (Finney) chain data and subnet Alpha pool state, stores it in PostgreSQL, and builds research on that warehouse: analytics, strategy signals, backtests, paper trading, and a dry-run execution gate.

Chain access is read-only. BTIS does not sign transactions, hold coldkeys or hotkeys, or submit extrinsics. `execution_enabled` stays false. Stored signals are `UNVALIDATED`. Paper readiness stays blocked. The progress log is `docs/PROGRESS.md`.

The code is at the repository root.

## Status

| Item | State |
| --- | --- |
| Warehouse | Schema, Alembic migrations, and SQLAlchemy models under `app/database` and `migrations/` |
| Chain client | Read-only SDK adapter in `app/blockchain` (`bittensor` 11.3.0). Quotes use `SwapRuntimeApi` sim-swap reads |
| Services | Collectors, analytics, strategy, backtest, and paper workers. The paper worker writes a database ledger |
| HTTP | Research app on port 8766 and warehouse JSON API on port 8080. See `docs/API_REFERENCE.md` |
| Market desk | Svelte app in `desk/`. FastAPI serves the Vite build at `/desk` |
| Execution | Dry-run gate only. `app/execution/unsigned.py` refuses scale bytes, a signature, and `execution_enabled=True` |

## Run

```bash
python3 -m venv .venv
.venv/bin/pip install -e ".[dev]"
.venv/bin/pytest
.venv/bin/ruff check
```

Tests that need PostgreSQL skip when `BTIS_TEST_DATABASE_URL` is unset. The database name must end in `_test`. The one live chain test skips unless `BTIS_LIVE_TESTS=1`.

Copy `.env.example` to `.env` for local runs. Wallet and secret variables are rejected. The web apps refuse to start without `BTIS_AUTH_SECRET` (at least 32 characters).

| Process | Command | Database |
| --- | --- | --- |
| Live collector | `python -m app.workers.live` | `BTIS_DATABASE_URL`. Catch-up uses `BTIS_LIVE_CONCURRENCY` (default 4) |
| Score handoff | `make handoff AS_OF=<block>` | Reads `BTIS_DATABASE_URL`. Writes `exports/btas` |
| Backfill | `python -m app.workers.backfill` | `BTIS_DATABASE_URL` |
| Analytics | `python -m app.workers.analytics` | `BTIS_DATABASE_URL` |
| Telegram test | `make telegram-test` | No database. Needs `BTIS_TELEGRAM_BOT_TOKEN` and `BTIS_TELEGRAM_CHAT_ID` |
| Strategies | `python -m app.workers.strategies` | `BTIS_DATABASE_URL` |
| Backtests | `python -m app.workers.backtest` | `BTIS_DATABASE_URL` |
| Paper ledger | `python -m app.workers.paper` | research URL, and the name must end in `_test` |
| Users | `python -m app.workers.users` | research URL, or `--database main` |
| Research pages | `python -m uvicorn app.api.research:app --host 127.0.0.1 --port 8766` | `BTIS_RESEARCH_DATABASE_URL`, else `BTIS_TEST_DATABASE_URL` |
| Warehouse JSON | `python -m uvicorn app.api.main:app --host 127.0.0.1 --port 8080` | `BTIS_DATABASE_URL_READER` |

The worker commands above check configuration and return. `--collect` on the live worker opens the chain. `--run` on analytics, strategies, backtests, and paper opens the database. Details are in `docs/OPERATIONS.md`.

## Telegram alerts

Delivery of open `analysis_alerts` is off until `btas.alerts.telegram.enabled` is `true`. The token and chat id stay in the environment, blank in `.env.example`:

```text
BTIS_TELEGRAM_BOT_TOKEN=
BTIS_TELEGRAM_CHAT_ID=
```

The same `alert_key` is not sent again inside `btas.alert_cooldown_seconds` (3600). A sent row in `btis.alert_deliveries` is not sent again after a restart. A failed send does not roll back analytics, and the live collector does not call Telegram. Each alert is plain text: type, subnet, value, block, and UTC time.

1. In Telegram, open `@BotFather` and send `/newbot`.
2. Choose a display name and a username that ends in `bot`.
3. Put the token BotFather returns in `BTIS_TELEGRAM_BOT_TOKEN`. Do not commit it.
4. Open the bot and send `/start`. For a group, add the bot and send a message there.
5. Request `https://api.telegram.org/bot<token>/getUpdates` once and copy `message.chat.id` into `BTIS_TELEGRAM_CHAT_ID`.
6. Run `make telegram-test`. The bot should show one test line. It does not print the token.
7. Set `btas.alerts.telegram.enabled` to `true` and restart the analytics worker.

The same steps are in `docs/OPERATIONS.md` and `docs/btas/TELEGRAM.md`.

## Market desk

`desk/build` is gitignored. The research app serves that directory at `/desk` and returns 404 until it exists. `make desk` installs the desk packages and writes the build. `make desk-check` also runs the filter tests, `tsc`, and `svelte-check`. The same checks run in `.github/workflows/desk.yml`.

```bash
make desk
```

`GET /v1/desk/tao-usd` is the read-only TAO/USD quote used by the price toggle. A stored CoinGecko row is used when one exists. Otherwise the research app reads the public CoinGecko simple price and caches it for 60 seconds. If that read fails, the desk stays in TAO.

## Design documents

| Document | Contents |
| --- | --- |
| [docs/REQUIREMENTS.md](docs/REQUIREMENTS.md) | Modules, constraints, and acceptance criteria |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | Processes, boundaries, and module interfaces |
| [docs/DATABASE_DESIGN.md](docs/DATABASE_DESIGN.md) | Tables, keys, partitioning, and the ER diagram |
| [docs/DATA_DICTIONARY.md](docs/DATA_DICTIONARY.md) | Columns, units, and null semantics |
| [docs/DATA_SOURCES.md](docs/DATA_SOURCES.md) | What each source can and cannot provide |
| [docs/BLOCKCHAIN_INTEGRATION.md](docs/BLOCKCHAIN_INTEGRATION.md) | SDK calls, storage, events, and recovery |
| [docs/MARKET_CALCULATIONS.md](docs/MARKET_CALCULATIONS.md) | Formulas, units, and reconciliation |
| [docs/API_REFERENCE.md](docs/API_REFERENCE.md) | Warehouse JSON API and research routes |
| [docs/INSTALLATION.md](docs/INSTALLATION.md) | Machine setup |
| [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) | systemd, backups, and resource separation |
| [docs/OPERATIONS.md](docs/OPERATIONS.md) | Day-to-day commands |
| [docs/TESTING.md](docs/TESTING.md) | Test layers and fixtures |
| [docs/SECURITY.md](docs/SECURITY.md) | Read-only chain access and database roles |
| [docs/DEVELOPMENT_ROADMAP.md](docs/DEVELOPMENT_ROADMAP.md) | Phase plan and exit criteria |
| [docs/PROGRESS.md](docs/PROGRESS.md) | What has been run and what remains blocked |
| [docs/KNOWN_LIMITATIONS.md](docs/KNOWN_LIMITATIONS.md) | Gaps the implementation does not paper over |

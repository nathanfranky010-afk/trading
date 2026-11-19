# Bittensor Trading Intelligence System (BTIS)

Mission 03, BTSS Phase 01, is an audit only. The notes are in `BTIS/docs/btss/PROGRESS.md`. No strategy is implemented, and no order path exists. The warehouse measurement and the blockers are in that file. Phase 02 waits for approval.

BTIS collects, stores, and analyzes public Bittensor chain data and subnet Alpha markets so later research can study TAO ↔ Alpha behavior. Phase 02 has the package, configuration, and logging. There is still no schema, chain client, or service.

The current scope is data collection, processing, storage, monitoring, and market intelligence. BTIS does not sign transactions, hold coldkeys or hotkeys, or submit extrinsics.

## Status

| Item | State |
| --- | --- |
| Phase | 02 — Project initialization, waiting for approval to start Phase 03 |
| Implementation | Configuration, logging, and the package tree. No database and no chain client yet |
| Verified SDK | `bittensor` 11.3.0 on Python 3.10.12 |
| Verified network | Finney, runtime spec 491, finalized block 9,541,273 at 2026-11-19T14:37:12Z |
| Workspace before this phase | Empty. There was no existing application to preserve |

Read `docs/PROGRESS.md` before starting a later phase. Phase 03 stays blocked until this initialization is approved.

## Run the Phase 02 checks

```bash
cd BTIS
python3 -m venv .venv
.venv/bin/pip install -e ".[dev]"
.venv/bin/pytest
```

`btis-live --help` does not need `BTIS_DATABASE_URL`. Starting `btis-live` without that variable exits with `ConfigError`. With a PostgreSQL URL set, the command checks configuration and exits. It does not open a chain socket or a database connection.

## Design documents

| Document | Contents |
| --- | --- |
| [docs/REQUIREMENTS.md](docs/REQUIREMENTS.md) | Modules, constraints, and measurable acceptance criteria |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | Processes, boundaries, and module interfaces |
| [docs/DATABASE_DESIGN.md](docs/DATABASE_DESIGN.md) | Tables, keys, partitioning, and the ER diagram |
| [docs/DATA_DICTIONARY.md](docs/DATA_DICTIONARY.md) | Columns, units, and null semantics |
| [docs/DATA_SOURCES.md](docs/DATA_SOURCES.md) | What was queried, and what each source can and cannot provide |
| [docs/BLOCKCHAIN_INTEGRATION.md](docs/BLOCKCHAIN_INTEGRATION.md) | SDK 11 calls, storage, events, and recovery |
| [docs/MARKET_CALCULATIONS.md](docs/MARKET_CALCULATIONS.md) | Formulas, units, and reconciliation |
| [docs/API_REFERENCE.md](docs/API_REFERENCE.md) | Read-only HTTP API, specified and not implemented |
| [docs/INSTALLATION.md](docs/INSTALLATION.md) | Machine facts and the Phase 02 setup plan |
| [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) | systemd, backups, and resource separation |
| [docs/TESTING.md](docs/TESTING.md) | Test layers and the fixtures they must use |
| [docs/SECURITY.md](docs/SECURITY.md) | Read-only chain access and database roles |
| [docs/DEVELOPMENT_ROADMAP.md](docs/DEVELOPMENT_ROADMAP.md) | Phases 02–15 and their exit criteria |
| [docs/PROGRESS.md](docs/PROGRESS.md) | Evidence for this phase |
| [docs/KNOWN_LIMITATIONS.md](docs/KNOWN_LIMITATIONS.md) | Gaps that implementation must not paper over |

## Proposed tree

Application packages below are the Phase 02 layout. They are not created yet.

```text
BTIS/
├── app/
│   ├── core/                 # types, units, errors, pure calculations
│   ├── config/
│   ├── blockchain/           # Bittensor SDK adapter
│   ├── providers/            # CoinGecko, Taostats, local files
│   ├── collectors/
│   │   ├── subnets/
│   │   ├── blocks/
│   │   ├── historical/
│   │   ├── market/
│   │   └── wallets/
│   ├── database/
│   │   ├── models/
│   │   └── repositories/
│   ├── processing/
│   ├── analytics/
│   │   ├── indicators/
│   │   ├── capital_flows/
│   │   ├── whale_tracking/
│   │   └── anomalies/
│   ├── features/
│   ├── api/
│   ├── workers/
│   └── monitoring/
├── migrations/
├── config/
├── scripts/
├── tests/
├── datasets/
├── logs/
├── deployment/systemd/
├── docs/
├── .cursor/rules/
├── .env.example
├── .gitignore
├── alembic.ini
├── pyproject.toml
└── README.md
```

## Defaults waiting for confirmation

These are the recommended defaults. Approval of Phase 01 accepts them unless you change one.

1. Create a new database named `btis` on the existing PostgreSQL 14 cluster. That cluster is installed and stopped. Phase 03 will ask again before starting it or creating the database.
2. Collect pool state on every finalized block through `SubnetInfoRuntimeApi.get_dynamic_info` (batch form once Phase 04 confirms `get_all_dynamic_info`).
3. Use the public CoinGecko demo API for TAO/USD until a key is configured. Record provenance on every row.
4. Leave Taostats disabled until an API key exists. The unauthenticated call returned HTTP 401.
5. Keep root (netuid 0) in the warehouse and out of tradable Alpha rankings. Root stake is 1:1 TAO, verified live.
# trading

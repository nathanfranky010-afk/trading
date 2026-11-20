# Progress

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

Status: **waiting for approval** before Phase 03.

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
| Approval to start Phase 03 | Waiting |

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

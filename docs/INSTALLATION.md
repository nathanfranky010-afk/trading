# Installation

The virtualenv is `.venv` at the repository root. PostgreSQL was not started by this install. The system Python was not modified.

## Observed machine

| Component | Observation |
| --- | --- |
| OS | Ubuntu 22.04, kernel 6.8.0-149-generic, x86_64 |
| Python | 3.10.12 at `/usr/bin/python3.10`. Compatible with SDK 11 (3.10–3.14) |
| Bittensor | 11.3.0, user site `/home/nathan/.local/lib/python3.10/site-packages` |
| bittensor-core | 0.1.5 |
| Pydantic | 2.14.1 |
| Pandas | 2.3.3 |
| NumPy | 2.2.6 |
| PyYAML | 5.4.1 on the system interpreter. The project venv will pin a current release rather than importing this distro copy |
| PostgreSQL | Client 14.24. Cluster 14/main on port 5432, data directory `/var/lib/postgresql/14/main`, status `down` |
| Missing from the interpreter | SQLAlchemy, Alembic, FastAPI, Uvicorn, Pytest, httpx, asyncpg, psycopg |

## Phase 02 setup

Completed. The virtualenv is `.venv` at the repository root. It has Pydantic 2.14.4, PyYAML 6.0.3, SQLAlchemy 2.0.58, Alembic 1.20.1, FastAPI 0.162.5, Pytest 9.2.0, and `bittensor` 11.3.0 with `bittensor-core` 0.1.9. Pins live in `pyproject.toml`. `.env.example`, `.gitignore`, and `.cursor/rules/btis.mdc` are in place.

Recreate the environment with:

```bash
python3 -m venv .venv
.venv/bin/pip install -e ".[dev]"
.venv/bin/pytest
```

Phase 02 does not connect to Finney and does not migrate a database. The test suite imports `app` and fails if application code references transaction submission.

## Phase 03 database setup

Requires explicit approval because the cluster is stopped.

1. Start the existing 14/main cluster. Do not run `apt install`, do not run `initdb` again, and do not drop existing databases.
2. Create role `btis_migrate`, `btis_writer`, `btis_reader`, and database `btis` with owner `btis_migrate`.
3. Enable no extra extensions in the first migration. `pgcrypto` is unnecessary while ids are bigserial.
4. Run Alembic upgrade.
5. Point `BTIS_DATABASE_URL` at `btis_writer` for workers and a second URL at `btis_reader` for the API.

pgAdmin 4 is part of the requested stack and is optional for operators. The application does not require it. Phase 03 will not install pgAdmin unless you ask.

## Configuration files

`config/base.yaml` holds the non-secret defaults: network `finney`, the verified endpoint lists, snapshot interval `1` block, quote sizes, whale thresholds, API bind `127.0.0.1:8080`, and log level. Environment variables override YAML. SDK variables such as `BT_NETWORK` are not read. Later chain code will pass the configured endpoints into the client constructor.

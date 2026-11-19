# Security

## Chain access

BTIS is read-only. The service account has no Bittensor wallet directory, no seed phrase, and no hotkey. A `.env` file or YAML document that contains `BT_WALLET`, `BT_WALLET_PASSWORD`, `BT_WALLET_PASSWORD_FILE`, a seed, or a private key is rejected with `ConfigError`. Variables already exported in the shell are not copied into BTIS settings, and this process does not read them.

The blockchain adapter does not reference submit or execute methods. A test enforces that boundary.

Shielded ciphertext is not decrypted and is not written in full to logs. Stored fields are extrinsic hash, byte length, block, and the public event name.

## Secrets

`.env` is gitignored. `.env.example` contains keys with empty values. API keys for CoinGecko and Taostats are optional and read from the environment. Logs and quality-issue details pass through a redactor for URL userinfo, `Authorization` headers, and connection strings.

## Database

Three roles, described in [DATABASE_DESIGN.md](DATABASE_DESIGN.md). The API role cannot insert. The writer role cannot alter tables. The migration role is used only by Alembic. Connections use parameterized statements through SQLAlchemy. No dynamic table names from request parameters. API path parameters are validated enums or integers before they reach a query.

The database listens on localhost. The API listens on `127.0.0.1`. Neither is exposed by this design.

## HTTP

Request bodies on the read API are unused except for future exports, which are GET-triggered jobs with a local token if they are added. Phase 13 is GET-only. Response errors do not include tracebacks. CORS is disabled because the client is local.

## Host

The systemd account cannot install packages. Backups are mode `0600`. Disk alerts fire before the volume fills, because a full disk stalls checkpoints and looks like a chain stall.

## Data handling

All chain addresses collected are public. The system still avoids building implied ownership graphs. Wallet endpoints return activity for one SS58 that the caller already knows.

Anomaly and feature endpoints are research output. The OpenAPI description states they are not trading instructions.

## Destructive operations

Dropping the database, detaching partitions, and starting PostgreSQL require an explicit operator decision. Phase 01 performed none of them. Phase 03 will ask before starting the stopped cluster.

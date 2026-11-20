# Development roadmap

Each phase ends with documentation, tests that the phase itself introduced, and a `PROGRESS.md` entry. The next phase waits for approval. Dates are not scheduled here.

## Phase 01 — Requirements and architecture design

Status: accepted when implementation was requested. Re-verified on 2026-11-20 in `docs/PHASE01_REVIEW.md` and accepted when Phase 02 was requested.

Exit criteria:

- SDK 11.3.0 interfaces and a live Finney session are documented with the calls that were actually made.
- Storage and event fields used by the schema were observed or tied to a published runtime definition that matches the observed shape.
- Unsupported history and provider gaps are written down.
- Schema, formula versions, and process split are specified.
- No application code is added.

## Phase 02 — Project initialization and configuration

Status: re-checked on 2026-11-20. Config, logging, and worker tests: 20 passed. Existing Alembic revisions were left in place. Waiting for approval before Phase 03.

Work: virtualenv, `pyproject.toml` pins, package tree, YAML loader, `.env.example`, `.gitignore`, Cursor rules, logging setup, `ConfigError` on wallet secrets.

Exit criteria:

- `pytest` runs the import and config tests and the results are pasted into `PROGRESS.md`.
- A missing database URL fails config for worker commands and is allowed for `--help`.
- No chain socket is opened by the test suite.
- No Alembic revision yet.

## Phase 03 — PostgreSQL infrastructure

Depends on approval to start the local PostgreSQL 14 cluster.

Work: roles, database `btis`, SQLAlchemy models, Alembic revision for every table in the database design, partition creation helper for the next three block ranges and the next three months.

Exit criteria:

- Upgrade and downgrade on `btis_test`.
- Round-trip of a 20-digit rao value and a `u128`-sized `volume_counter`.
- Second insert of the same `(block_number, event_index)` inserts nothing.
- NULL reserve stays NULL.
- `btis_reader` cannot insert.

## Phase 04 — Bittensor blockchain connectivity

Work: `ChainReader` adapter, endpoint failover configuration, spec gate, golden fixtures from spec 491, live smoke test behind a flag.

Exit criteria:

- Against the fixture, header parent, timestamp, one stake tuple, and gamma bits parse to the documented values.
- A fake disconnect raises `ChainUnavailable` and does not advance a checkpoint.
- Static test fails if the adapter module names a submit method.
- Optional live smoke, if enabled, prints the real spec and finalized height into `PROGRESS.md`.

## Phase 05 — Automatic subnet discovery

Work: lifecycle upsert from `NetworksAdded`, identity, symbol, mechanism, owners, hyperparameters, root classification.

Exit criteria:

- Fixture of 129 boolean rows opens 129 lifecycles.
- Removing a netuid closes it. Reinserting the same netuid with a new `registered_at` opens a second lifecycle and keeps the first.
- Netuid 0 is `root`.
- Hyperparameter JSON stores `spec_version`.

## Phase 06 — Real-time blockchain collection

Work: finalized subscription, poll fallback, gap fill, parent check, raw block transaction, pool snapshots, graceful cancel.

Exit criteria:

- Tests for duplicate delivery, gap, parent mismatch, failed extrinsic, nested batch, rollback, and cancel.
- Checkpoint moves only when the block transaction commits.
- A shielded extrinsic fixture stores ciphertext metadata and does not invent an inner stake.

## Phase 07 — Historical data backfill

Work: resumable jobs, archive walker, CoinGecko TAO/USD, local files, Taostats adapter left disabled without a key, coverage report.

Exit criteria:

- Killed job resumes at the cursor.
- Block-1000 style fixture is `runtime_unsupported` for pools and still records the header.
- CoinGecko rows store provider timestamps and raw JSON.
- With no Taostats key, the job status is `blocked` with a clear error, and no synthetic pool row is written.
- Live and backfill concurrency settings are independent.

## Phase 08 — Market data processing

Work: spec 491 stake parser, fee identity quarantine, spot and execution candles, emission copy.

Exit criteria:

- The captured buy and sell fixtures match `stake-event-spec491-v1` integers exactly.
- A fee mismatch is quarantined.
- A reserve change without a trade creates no execution volume.
- Spot and execution candles for the same bucket differ when the fixture says they should.
- VWAP is NULL without executions.

## Phase 09 — Wallet and whale monitoring

Work: transfers, watched balances, threshold engine, whale rows.

Exit criteria:

- Large buy and large transfer get different `event_type` values.
- A same-subnet `StakeAndHotkeyTransferred` is not a trade and can still be a whale transfer when the TAO-equivalent crosses the threshold.
- No common-owner row is created from co-occurrence.

## Phase 10 — Capital flow tracking

Work: eight intervals, residual, relative strength, rotation counts.

Exit criteria:

- Injection-only fixture: user flow 0, residual equal to reserve delta.
- Missing subnet in the universe forces `relative_strength` NULL.
- Formula version is stamped on every row.

## Phase 11 — Market anomaly detection

Work: the method list in the requirements, dedupe, cooldown, data-quality detector.

Exit criteria:

- Overlapping windows do not open two rows for the same detector and bucket.
- A NULL price does not emit a price z-score.
- Each row stores method, parameters, observed value, and threshold.

## Phase 12 — Technical indicators and AI-ready features

Work: SMA, EMA, RSI, MACD, Bollinger, ATR, VWAP-when-traded, feature table, CSV and Parquet export with manifest.

Exit criteria:

- A feature at block N is identical after block N+1 is inserted.
- Short windows stay NULL.
- Ended lifecycles remain in the export.
- Manifest max `as_of` rejects a newer row.

## Phase 13 — REST API

Work: the routes in the API reference, OpenAPI, reader role, localhost bind.

Exit criteria:

- Pagination, unknown sort, and 404 tests pass.
- Execution candle route does not return spot OHLC.
- Service bind test expects `127.0.0.1`.

## Phase 14 — Monitoring and deployment

Work: health sampler, systemd units, backup script, recovery note, log redaction.

Exit criteria:

- A stopped database flips `database_ok` false within two samples.
- `pg_dump` dry run is documented with the command that was run.
- Log fixture containing a URL userinfo is redacted.

## Phase 15 — Integration testing and optimization

Work: soak against Finney read-only, measure snapshot row rate, tune quotas, fix defects found in the soak.

Exit criteria:

- A continuous run of at least one hour shows no checkpoint regression and a lag bound recorded from the actual samples.
- Duplicate-block replay of that hour inserts zero extra events.
- `PROGRESS.md` contains the real lag, row counts, and any limit that was hit.

## Later platform

BTIS feeds later analysis, strategy, backtesting, risk, and execution projects. Those projects are not phases of this repository.

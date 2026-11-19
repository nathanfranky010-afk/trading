# Testing

Tests start in the phase that introduces the code. Phase 01 has no test suite and does not claim one was run.

## Layers

| Layer | Where | Depends on |
| --- | --- | --- |
| Unit | Pure functions in `app/core` | None |
| Parser | Golden JSON in `tests/fixtures/chain/spec-491/` | Files captured from the verification, not a live node |
| Database | Repository tests | PostgreSQL started only when the suite is explicitly pointed at a disposable database |
| Client | `ChainReader` fake and one optional live smoke test | Live smoke marked `integration` and skipped by default |
| Backfill | Job cursor, backoff, unsupported runtime | Fake provider |
| Financial | Fee identity, residual, candle separation, quote integer path | Fixtures with known rao |
| Quality | NULL versus zero, quarantine, provider conflict | Fixtures |
| API | HTTP routes against a migrated test database | Test client |
| Recovery | Kill mid-transaction, duplicate block, parent mismatch, subscription drop | Fakes |
| Runtime | New spec directory fails closed | Fixture plus a registry entry |

## Rules

- No test calls `execute`, `submit_call`, `submit_shielded`, or `submit_signature`.
- No test uses a real coldkey or hotkey file.
- Live tests are opt-in via `BTIS_LIVE_TESTS=1` and read at most a few RPC calls.
- Database tests use `BTIS_TEST_DATABASE_URL`. They refuse to run if the URL's database name does not end in `_test`.
- Time is injected through the `Clock` port.
- Financial assertions compare integers or `Decimal`, never binary floats.
- A reloaded fixture block produces the same primary keys and zero new rows on the second load.
- A rolled-back chunk leaves the checkpoint unmoved. The test inspects the checkpoint inside the same database.
- Missing `SubnetTAO` on the block-1000 style fixture yields `runtime_unsupported` and a stored block header when the block job is under test, and it yields no zero reserve.

## Fixtures to capture in Phase 04

From spec 491, already observed, saved as JSON with the raw attribute payloads:

- Finalized block header keys, including `parentHash` and excluding a subscription hash
- Dynamic info for netuid 0 and 1
- `StakeAdded` tuple `["5DM2…", "5GKH…", 3989600000, 64975546444, 64, 2008953]` and the matching fee identity
- `StakeRemoved` tuple that satisfies `fee / (alpha + fee) = 33/65535`
- `Balances.Transfer` named object
- `StakeAndHotkeyTransferred` named object
- `TransactionFeePaid` keys `who`, `actual_fee`, `tip`
- `SubnetGammaPrice` bits
- A `StorageFunctionNotFound` error string for a missing item

Full SS58 values belong in the fixture files, which are public chain data. Docs keep them abbreviated.

## Results reporting

Each phase's `docs/PROGRESS.md` entry includes the command and the counts pytest prints. A phase that cannot run a layer says so. It does not invent a pass.

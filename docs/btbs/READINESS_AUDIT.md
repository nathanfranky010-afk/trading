# BTBS Phase 01 — existing system readiness audit

Status: **waiting for approval** before Phase 02. No BTBS schema, runner, execution model, or API was added.

Audit time: 2026-11-19 evening, America/New_York. Git `HEAD` was `98f06f3`. The chain probe below is a separate read and is later than the stored warehouse.

This audit does not claim that a strategy would have made or lost money. The stored history is too short, and several inputs a fill needs are absent.

## What was inspected

- Mission specification `/home/nathan/Downloads/BTBS_Cursor_Prompt.md`.
- Repository `/home/nathan/Documents/Trading` at `98f06f3`: `app/`, `tests/`, `migrations/`, `config/base.yaml`, `pyproject.toml`, `docs/`, and `BTIS/docs/btas/` plus `BTIS/docs/btss/`.
- Read-only SQL against production database `btis` (reader role for table counts, migrate role only for `public.alembic_version`) and test database `btis_test`.
- One read-only Finney session through the same `Subtensor` opener as `app/blockchain/sdk.py`. The session did not call `require_supported`, because the live spec is no longer in the supported set. No extrinsic was signed or submitted.
- `docs/BLOCKCHAIN_INTEGRATION.md` and `docs/MARKET_CALCULATIONS.md` for calls and formulas that already have a recorded observation.

Pytest was not run in this phase.

## Environment

| Item | Observed |
| --- | --- |
| OS | Ubuntu 22.04 |
| Python | 3.10.12 |
| PostgreSQL | 14.24, cluster `14/main`, port 5432 |
| `bittensor` | 11.3.0, pinned in `pyproject.toml` |
| `bittensor-core` | allowed `>=0.1.5,<0.2` |
| SQLAlchemy, Alembic, FastAPI, Pydantic 2, pandas, NumPy, pyarrow, psycopg 3 | declared in `pyproject.toml` |
| Virtualenv | `BTIS/.venv` only. The repository root has no `.venv` |
| Application import root | `app/` at the repository root. `PYTHONPATH` is that root |
| Production revision | `0001_initial_schema`, schema `btis` only |
| Test revision | `0004_btss_schema`, schemas `btis` and `btss`, all counted tables empty |

`docs/PROGRESS.md` still describes an empty workspace and a stopped database. It is not the current machine state. Current BTAS and BTSS notes are under `BTIS/docs/btas/` and `BTIS/docs/btss/`.

## What is implemented, and what is only specified

| Area | In this checkout | Operational on production `btis` |
| --- | --- | --- |
| BTIS schema through revision `0001` | Yes | Yes. 208 finalized blocks are stored |
| Revisions `0002`–`0004` (nullable headers, BTAS, BTSS) | Yes, on `btis_test` | No. Production was not migrated |
| Chain adapter `app/blockchain/` | Yes. Read-only. Spec gate is `{491}` | The live head is spec **492**, so `SdkChainReader.connect` raises `RuntimeUnsupported` before any read |
| Live collector | `btis-live --collect` calls `app.collectors.blocks.service.serve` | Not running. It cannot pass the spec gate on the current head |
| Historical job library | `app/collectors/historical/` | The `btis-backfill` command loads config and returns. It does not walk the archive |
| Trade, candle, flow, feature processors | `app/processing/` | Not applied. Those tables are empty |
| BTAS analytics | `app/analytics/` and revision `0003` models | Tables are absent on production. Functions were fixture-tested, not run on the 208 blocks |
| BTSS strategies | `app/strategy/`, revision `0004` models | Tables are absent on production. No strategy has been published from stored blocks |
| BTSS replay | `point_in_time` and `replay` call the same `evaluate` | Not run on the warehouse. Spot closes are absent |
| BTBS | Not present | Not present |

The boundary test forbids `submit_shielded`, `submit_call`, `submit_signature`, `submit_signed`, `prepare_call`, `.execute(`, and `bittensor.intents` anywhere under `app/`. `import bittensor` is allowed only under `app/blockchain/`.

## Dependency graph

```text
config/base.yaml + BTIS_* URLs
        │
        ▼
app/blockchain (read-only SDK, spec gate {491})
        │
        ▼
app/collectors (finalized blocks, discovery, archive jobs)
        │
        ▼
btis.* raw tables  ──► app/processing ──► trades, candles, flows, features
        │                                      │
        │                                      ▼
        │                               app/analytics (BTAS)
        │                                      │
        └──────────────────────────────────────┼──► app/strategy (BTSS)
                                               │         │
                                               │         ▼
                                               │    point_in_time / replay
                                               │
                                               └── not connected to a ledger

BTBS (not built): adapters would read those outputs and must not write them.
```

Roles already exist: `btis_migrate`, `btis_writer`, `btis_reader`. The writer role cannot read `alembic_version`. BTBS should get its own schema and not receive write grants on `btis` or `btss`.

## Strategy interface that exists

BTSS does not use `on_event`. The protocol in `app/strategy/protocol.py` is:

- `validate_config(config) -> config hash`
- `required_features() -> names`
- `evaluate(context) -> StrategyDecision`
- `explain(decision) -> reasons`

`StrategyDecision.action` is `BUY`, `HOLD`, `REDUCE`, `SELL`, `NO_SIGNAL`, or `BLOCKED`. `signal_from` always sets `validation_status` to `UNVALIDATED` and `execution_enabled` to false. The signal id is a sha256 of strategy, version, lifecycle id, `as_of_block`, config hash, and input version.

`StrategyContext` carries `as_of` and `as_of_block`. `SubnetIdentity` has `event_time`, `available_at`, and `observed_at`. `point_in_time` drops features, quotes, regime rows, and candles whose block is after `as_of_block`. A candle with `block_number is None` stays visible. That exception is a look-ahead hole if BTBS treats an unstamped candle as historical.

There is no order-intent type, no requested size on the decision, and no simulated fill. `PortfolioSnapshot` is an input, not a ledger. `SELL` means reduce an observed long. Without a long it is an exit intention, not a short.

`app/strategy/handoff.py` writes a manifest whose statement is: "Not a profitability claim. Not a production approval. Portfolio accounting stays in BTBS."

## Historical chain probe

Client: configured Finney endpoint plus the archive endpoints in `config/base.yaml`. `retry_forever` is false. No genesis-hash call is documented in `docs/BLOCKCHAIN_INTEGRATION.md`, and this probe did not invent one. Genesis hash is **unverified**.

| Read | Result |
| --- | --- |
| `spec_version()` | **492** |
| `finalized_block()` | 9,544,087 |
| `block_time()` | 12.0 seconds |
| Block 1,000 | Returned. Hash `0xa5e7e4c7728ac6907f892dc0d530f52e7c6192b4f09f76d9dcfb5f53b39042a7`. Time `2023-03-20T22:09:00.004000+00:00`. 8 extrinsics. `SubtensorModule.SubnetTAO` for netuid 1 is `StorageFunctionNotFound` |
| Block 4,920,351 | Returned. Hash `0x31a7917b1773378fa5706dc24e244efe4212be186441497c8a3f031f374a9efd`. Time `2025-02-13T21:41:24+00:00`. `SubnetTAO` for netuid 1 is present |
| Block 9,541,914 | Returned. Hash `0xa99d7a2c05eae6b3ae4cf0c8729752d7c21ea6b75b524277be33e394415cf64a`. Time `2026-11-19T16:45:24+00:00`. This is the first stored warehouse block |
| Block 9,544,087 | Returned. Hash `0x03e3d040a411f454483862ee6ea95a90ab04216687c4f04d76e30e644dd1a646`. Time `2026-11-20T00:00:00+00:00`. `SubnetTAO` for netuid 1 is present |

Archive-style reads of a pre-dTAO block, the dTAO block, the warehouse start, and the current head succeeded in this session. Which endpoint answered each read was not recorded. A pruned primary with an empty archive list is documented to fail historical state reads. That failure mode was not re-tested.

Spec 492 has no parser suite. Pool, fee, and swap behavior at 492 were not read. The constant-product illustration in the BTBS prompt was not checked against either runtime and is not an approved formula.

## Coverage matrix

Detail is in `HISTORICAL_COVERAGE.md`. Summary for production `btis`:

| Dataset | Rows | Span | Fidelity for a backtest |
| --- | --- | --- | --- |
| Blocks | 208 contiguous, spec 491, 0 null parents | 9,541,914–9,542,121; 2026-11-19 16:45:24Z through 17:26:48Z | Finalized headers for about 41 minutes. Not a strategy sample |
| Extrinsics | 3,630 | Same blocks | Raw only |
| Events | 42,364 | Same blocks | Raw only. Stake events are not classified |
| Lifecycles | 128 `alpha_amm`, 1 `root`, none ended | Registered identities observed in this window | Not a history of listings before the window |
| Pool snapshots | 25,671; 199 blocks; 129 lifecycles | 9,541,923–9,542,121 | Reserves, emissions, volume counter, and moving-price bits are filled. `spot_price_rao` and `fee_rate` are NULL on every row |
| Subnet snapshots | 387 | Blocks 9,541,922, 9,541,931, and 9,541,948 only (129 rows each) | Three samples |
| Market transactions, candles, flows, whales, indicators, prices, features, anomalies, emissions, wallet transactions | 0 | None | Absent |
| BTAS and BTSS tables | Not in this database | None | Absent |
| Checkpoint | `live_blocks` = 9,542,121 | Stops 1,966 blocks before the probed head | Collection is not caught up, and the spec gate now rejects the head |

`btis_test` has the BTAS and BTSS tables and no rows. It cannot supply a historical simulation.

## Blockers

1. **Spec 492 is unsupported.** The collector and `SdkChainReader.connect` stop before reading. Extending the parser is not part of Phase 01, and it needs its own fixtures before any 492 row is stored.
2. **The warehouse is 208 blocks.** That is not a train, validation, or test window.
3. **Spot, fee, classified trades, candles, flows, and TAO/USD are empty.** A fill price cannot be taken from stored columns. Missing values stay NULL. They are not zeros.
4. **BTAS and BTSS rows do not exist on production.** Features and signals cannot be joined to the 208 blocks until those revisions are migrated and the jobs are run. Migration was not approved.
5. **No BTBS ledger, order, or execution model exists.** The only verified fee identity is the spec 491 stake-event rule in `docs/MARKET_CALCULATIONS.md`. It is not a general swap simulator.
6. **`point_in_time` keeps unstamped candles.** A backtest that uses that helper unchanged can see a row with no block.
7. **Genesis hash is unverified.** A run manifest cannot yet pin the chain id from a measured call.

## Restricted model, if a later phase is asked to run anything before those blockers clear

Label: `restricted-fixture-replay`.

Allowed inputs: constructed fixtures already used by the BTSS tests, plus the raw 208-block warehouse for coverage checks only. Outputs must say the run is not a historical performance result. No spot, fee, or USD series may be filled in. No spec 492 block may be parsed with the spec 491 decoder.

This label is a fallback description. It was not implemented.

## Reuse plan

| Piece | Decision | Why |
| --- | --- | --- |
| `app/blockchain` reads and `MarketStateReader` | Reuse for a future import step only | The calls are already named. A frozen simulation must not open the chain |
| `app/collectors` and `app/processing` | Reuse to fill BTIS. Do not copy into BTBS | BTBS consumes stored rows |
| `app/analytics` | Reuse after it has been run at a cutoff and each row has `available_at` | Today the production feature tables are empty |
| `app/strategy` `evaluate`, `point_in_time`, baselines, handoff manifest | Adapt, do not copy | The handoff file already names these as the BTBS imports |
| New `on_event -> OrderIntent` protocol | Add beside the existing protocol | BTSS returns a research action, not an order |
| New schema | `btbs`, separate metadata, same pattern as `BtssBase` | `tests/test_schema.py` requires `Base.metadata` to stay the `btis` tables |
| Production migration | Do not apply until approved | Production is still revision `0001` |
| Prompt constant-product equation | Do not implement | It is labeled educational and was not verified for spec 491 or 492 |

## Phase 02 acceptance criteria

Phase 02 is architecture and a migration plan. It is not a backtest.

- Documents name the adapter from `Strategy.evaluate` to a future order intent, and they keep `execution_enabled` false.
- The plan puts BTBS tables in schema `btbs`, with integer rao, `NUMERIC` where a ratio is required, no cascade from `btis.blocks`, and no write path into `btis` or `btss`.
- The plan does not apply SQL to production `btis`.
- The plan states that spec 492 is out of scope until a parser suite exists.
- The plan states that the 208-block warehouse cannot support a performance claim.
- No swap formula is coded. The spec 491 fee identity stays in `docs/MARKET_CALCULATIONS.md`.
- No signing, broadcasting, or wallet material is introduced.
- Phase 02 stops for approval before validation or replay code.

## Still unverified

- Genesis hash and chain id.
- Which endpoint served each historical read.
- Spec 492 storage layout, fee rate, and swap runtime.
- Whether the primary endpoint, without the archive list, still returns block 4,920,351.
- Any `sim_swap_*` result inside this audit. Earlier documentation records a 1 TAO quote on spec 491. This session did not repeat it.
- Behavior of the processors on the 208 stored blocks. They were not executed.

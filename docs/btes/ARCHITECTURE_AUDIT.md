# BTES Phase 01 audit

Phase 02 is in memory as `docs/btes/POLICY.md`. Phase 03 builds the unsigned record in `docs/btes/UNSIGNED.md`. Phase 04 is the in-memory lifecycle in `docs/btes/LIFECYCLE.md`. Phase 05 is `docs/btes/THREAT_MODEL.md`. Phase 06 is schema `btes` in `docs/btes/STORE.md`, revision `0017_btes_schema` on `btis_test`. Phase 07 is the read-only page `/btes`. SCALE bytes are not stored.

Read on 2026-11-22 from `btis_test` at revision `0016_btps_orders`. No table was created, no signal was relabeled, and production database `btis` was not opened. `execution_enabled` stays false. No key was read and no transaction was signed or broadcast. The collector was not running. The research server on `127.0.0.1:8766` was already up.

## 1. Current BTES functionality

There is no `app/execution` package, no `btes` schema, no worker, and no page. Schema names present are `btis`, `btss`, `btbs`, `btrs`, and `btps`. There is no schema named `btas`. Analytics rows live in `btis`.

The nearest execution-shaped code is not an execution system:

- `app/backtesting/domain/intents.py` builds an `OrderIntent` and raises if `execution_enabled` is true. `ExecutionResult` can leave quantity and price empty.
- `app/backtesting/interfaces/execution.py` `UnconfiguredExecutionModel` returns `no_model_configured` with no quantity and no price.
- `app/blockchain/sdk.py` opens a reader and does not submit. `import bittensor` appears only in that module.
- `app/config/loader.py` refuses wallet, mnemonic, seed, and private-key settings.
- `app/paper` posts a journal from a stored quote. It does not build an extrinsic. Its source has no `bittensor`, `submit_`, `sign_`, `sim_swap`, or `extrinsic`.
- `docs/KNOWN_LIMITATIONS.md` names `SubtensorModule.add_stake_limit` as an extrinsic that was decoded from a stored block. The metadata fixture `tests/fixtures/chain/metadata/spec-493.json` records call-name hashes for `add_stake_limit`, `remove_stake_limit`, `swap_stake`, and `swap_stake_limit`. It does not record argument order. No module encodes those calls.

## 2. Upstream readiness on `btis_test`

| Piece | Measured | Blocker for a dry-run |
| --- | --- | --- |
| BTIS blocks | 9,123 rows, 9,549,351 through 9,558,473. Spec 492 × 59, spec 493 × 9,064. | `runtime_upgrades` has 0 rows. Spec on the block row is the compatibility source. |
| BTIS stream | `live_blocks` 9,558,473 at spec 493. | The collector is stopped, so this head is not moving. |
| BTAS | Candles, flows, whales, liquidity, trades, anomalies, market overviews, and subnet analysis are checkpointed at 9,555,569. | No regime, correlation, or score checkpoint. `market_regimes` 0, `subnet_correlations` 0, `opportunity_scores` 0. |
| Quotes | `liquidity_estimates` 6 rows, 3 blocks, 2 directions. | A permitted size with no row at that block stays unpriced. |
| Balances | `wallet_balance_snapshots` 0. | A free-TAO requirement cannot be checked from storage. |
| BTSS | Checkpoint `btss_registry` 9,555,569. Signals 1,536, one `as_of_block`. | `VALIDATED` is 0. `expires_at` is null on all 1,536. Actions: BLOCKED 921, NO_SIGNAL 359, BUY 128, HOLD 128. `execution_enabled` true is 0. |
| BTBS | Runs 80 and 82, both `buy_and_hold`, `completed`, `execution_enabled` false. | Historical evidence only. Run 82 is not recomputed here. |
| BTRS | Policies 0, decisions 0, violations 0. Policy version in code is `btrs-policy-v2`. Specs `{491, 492, 493}`. | A real stored buy is `missing_expiry` and `unvalidated` before any approval exists. |
| BTPS | Accounts, orders, fills, and workers are 0. | A paper fill is not an execution intent. The page says the account is simulated. |

The strategy watermark is 2,904 blocks behind `live_blocks`. A dry-run at the live head is stale until that gap is closed by the existing collectors. This audit does not start them.

## 3. Root causes

- No execution package exists, so there is no intent, unsigned payload, state machine, or halt.
- No stored signal is `VALIDATED`, and none has an expiry. BTRS therefore has nothing it can approve from the current signal table. Inventing a validation label or an expiry would bypass BTSS.
- Risk inputs the buy policy requires are empty: regime, correlation, and a returns series. Scores are empty too. A missing value stays missing.
- The captured metadata names swap calls and stores a hash. It does not store the argument layout, so a SCALE payload cannot be built from this repository without inventing field order.
- Free TAO is a documented read (`client.balances.get`), and the snapshot table is empty. A live balance is not the balance at the signal block.
- Inclusion-fee constants are not in `docs/MARKET_CALCULATIONS.md`. The swap fee identity is. Treating a missing inclusion fee as zero would understate the TAO required.
- `app/paper/worker.py` does not take the advisory lock the strategy worker uses. A later execution worker that also skips the lock can race. Paper attempts are unique, which limits the damage there. An execution worker needs the lock from the start.
- `execution_enabled` is a check constraint on backtest runs, risk decisions, and paper accounts, orders, and fills. Nothing in configuration turns it on. A new table without the same constraint would be the first place a true value could be stored.

## 4. Proposed architecture

BTES is a consumer. One intent references one BTRS decision id, one signal id, one lifecycle, one block, and one permitted rao amount. The decision must already be `APPROVE` or `REDUCE`, with `execution_enabled` false, a spec in `{491, 492, 493}`, a signal block equal to the intent block, and `evaluated_at` before the signal `expires_at`. `REJECT` stores no intent. The same canonical inputs produce the same intent id.

The unsigned artifact is a structured record: pallet, call name, the metadata call hash when that name is in the captured spec-493 map, netuid, direction, gross input rao, and the stored quote output. SCALE bytes stay null until a decoder for that call exists in this repository. The builder does not import `bittensor` and does not call `sign`, `submit`, or `sim_swap`.

States are `CREATED`, `VALIDATING`, `VALIDATED`, `REJECTED`, `EXPIRED`, `DRY_RUN_COMPLETE`, `CANCELLED`, and `FAILED`. A halt is sticky. Resume does not clear it. A second insert of the same intent id does not add a second transition into `DRY_RUN_COMPLETE`.

`execution_enabled` is false on the intent and on every stored row. A request that asks for a live submit is `REJECTED` with `execution_disabled` and still stores false.

## 5. Affected files

Phase 02, after approval, adds `app/execution/` and `docs/btes/POLICY.md`. Later phases add the unsigned record, the state machine, `docs/btes/THREAT_MODEL.md`, migration `0017_btes_schema` on `btis_test` only, a read-only `/btes` page, and `tests/test_btes_*.py`. Grants follow `0011_btrs_schema`. Production `btis` stays at its current revision. `config/base.yaml` does not gain a slippage cap, an opening balance, or `execution_enabled: true`. `app/blockchain/sdk.py` stays a reader. `app/paper` and `app/risk` stay free of signing imports.

## 6. Mathematical checks

Amounts are integer rao. 1 TAO is 1,000,000,000 rao. NULL stays NULL.

The swap fee is the identity in `docs/MARKET_CALCULATIONS.md`: `fee_paid = (gross_input_rao * fee_rate) // 65535`, and only when both inputs are stored. The paper fill already copies `fee_rao` from the quote. BTES uses that stored fee when it is present and does not subtract it a second time. A missing fee stays null.

Slippage is the quote's integer field. The intent carries a limit only when the caller stored one. A missing limit, a negative limit, or `slippage_rao` above the limit is a rejection. Impact is `quote.slippage_rao / size_rao` only when both are present. No constant-product curve is coded.

The quote size must equal the permitted rao. The credited amount must equal the stored quote output. A missing quote is `no_quote`. A zero output is a rejection.

Balance: required TAO is gross input plus an inclusion fee. The inclusion fee is withheld when it was not observed, and the dry-run then fails closed as `missing_inclusion_fee`. Free TAO comes from a stored snapshot at the signal block. With zero snapshot rows, that check is `missing_balance`. A live `balances.get` is not a substitute for the historical snapshot.

## 7. Threat model

| Boundary | What crosses it | Control |
| --- | --- | --- |
| Chain | Read-only headers, storage, and quotes already used by BTIS. | The execution package does not open a client and does not submit. |
| Keys | None. | Loader refusal stays. The execution package must not read mnemonic, seed, or private-key environment names. No key column. |
| BTRS | A stored decision id. | Missing, rejected, expired, or execution-requesting decisions do not reach `DRY_RUN_COMPLETE`. |
| BTPS | Evidence of a simulated fill. | A paper order is not an intent and is not shown as a chain transaction. |
| Database | Intents and events on `btis_test`. | `execution_enabled = false`. Unique intent id. Advisory lock on the worker. Grants match the earlier schemas. |
| Logs | Status and reason codes. | Secrets stay out of log lines. A payload field named like a seed is rejected before it is stored. |
| Operator | A future request to turn execution on. | That request is a different mission. This one has no flag that enables signing. |

The main residual risk is a later change that imports a signing client into `app/execution` or that fills SCALE bytes from an assumed argument order. The negative test belongs in Phase 08 and should scan the package the way `tests/test_btps_regression.py` scans `app/paper`.

## 8. Acceptance criteria

1. The readiness table above is the recorded upstream evidence. Empty regime, correlation, score, decision, and balance tables stay empty unless a later approved collector writes them.
2. An intent without a stored `APPROVE` or `REDUCE` does not reach `DRY_RUN_COMPLETE`.
3. Specs outside `{491, 492, 493}`, a missing block, and a strategy watermark behind the intent block reject with a stable reason.
4. The unsigned record has no signature and no SCALE bytes. The builder's source does not import `bittensor` or call submit.
5. The same intent id inserts one row and one completion transition.
6. Every state change is an event row. A retry after a crash continues from the last event.
7. Emergency halt rejects new work and is not cleared by resume.
8. `/btes` says the activity is dry-run only.
9. A source scan shows signing and broadcasting are unreachable from the execution package.
10. `execution_enabled` is false in the check constraint and in the tests. Inserting true fails.
11. The existing paper, risk, and backtest-gate tests still pass. Those 16 tests passed at the end of Mission 08.

## 9. Roadmap

- Phase 02. In-memory policy and intent id. No migration and no chain call. Document the reasons.
- Phase 03. Unsigned record from the stored quote and the metadata call hash. SCALE bytes remain null. No key and no broadcast.
- Phase 04. State machine, halt, and idempotent transitions in memory, with restart rules written down.
- Phase 05. Threat-model document and fail-closed tests, still with `execution_enabled` false.
- Phase 06. Schema `btes` on `btis_test` only. Intents, events, validation rows, alerts, and a worker checkpoint.
- Phase 07. Read-only `/btes`. Empty copy is explicit. No POST route.
- Phase 08. The negative and regression tests in the acceptance list.

Mission 10 stays out of scope. It does not authorize live trading.

## 10. Testing and rollback

Tests use `BTIS_TEST_DATABASE_URL` and roll back. They do not open a chain socket. A database whose name does not end with `_test` is refused. Destructive collector tests stay unrun while a collector is up. None is up at this audit.

Rollback of a future `0017` migration drops the new tables only when they are empty, on `btis_test`. Production is not migrated, so it has nothing to roll back. No systemd unit is installed and the collector is not started.

# Mission 10 Phase 01 audit

Read on 2026-11-22. No implementation file was changed, no row was written, and production was not migrated. `execution_enabled` stays false. Nothing was signed or broadcast. The collector was not running. The research server on `127.0.0.1:8766` was already up.

`btis_test` is revision `0017_btes_schema`. Schemas present there are `btis`, `btss`, `btbs`, `btrs`, `btps`, and `btes`. There is no schema named `btas`. Analytics tables live in `btis`.

The configured production database is not named like a test database. Its role can read `btis.blocks` and cannot read `alembic_version`. Visible schemas are `btis` only. Visible blocks are 208, maximum block 9,542,121. That maximum is before the first block stored on `btis_test` (9,549,351). This audit does not treat that production view as the research dataset, and it does not migrate it.

## Readiness matrix

| System | Class | Evidence | Live execution |
| --- | --- | --- | --- |
| BTIS | PARTIALLY_READY | Reader, parser, and spec gate for 491, 492, and 493 are in `app/blockchain`. `btis_test` has 9,123 blocks, 9,549,351 through 9,558,473: spec 492 × 59, spec 493 × 9,064. `live_blocks` is 9,558,473. `runtime_upgrades` has 0 rows. The collector is stopped. | NOT_IMPLEMENTED. `app/blockchain/sdk.py` reads and does not submit. |
| BTAS | PARTIALLY_READY | Candle, flow, whale, liquidity, trade, anomaly, overview, and subnet-analysis checkpoints are 9,555,569, which is 2,904 blocks behind `live_blocks`. Regimes 0, correlations 0, opportunity scores 0. Quotes 6. No regime, correlation, or score checkpoint. | NOT_IMPLEMENTED. |
| BTSS | PARTIALLY_READY | Checkpoint `btss_registry` is 9,555,569. Signals 1,536, all `UNVALIDATED`, all with a null expiry, none with execution enabled. Actions: BLOCKED 921, NO_SIGNAL 359, BUY 128, HOLD 128. `app/strategy/registry.py` refuses to assign `VALIDATED`. | NOT_IMPLEMENTED. |
| BTBS | PARTIALLY_READY | Runs 80 and 82, both `buy_and_hold`, `completed`, `execution_enabled` false. The ledger and the runtime-quote fill path exist. There is no standing simulation worker. | NOT_IMPLEMENTED. The run constraint forces execution false. |
| BTRS | PARTIALLY_READY | Policy `btrs-policy-v2` and schema `btrs` are implemented. Policies 0, decisions 0. A current stored buy fails closed on validation and expiry before an approval exists. | NOT_IMPLEMENTED. Decision rows are constrained false. |
| BTPS | PARTIALLY_READY | Journal, reservations, worker, orders, and `/btps` exist. Accounts, orders, fills, and workers are 0. The worker command refuses a database whose name does not end with `_test`. It does not take the advisory lock the strategy worker uses. | NOT_IMPLEMENTED. |
| BTES | PARTIALLY_READY | In-memory policy, unsigned record, lifecycle, schema `btes`, and `/btes` exist. Orders 0. SCALE bytes are not stored. There is no execution worker. A hotkey that looks like key material is refused. | NOT_IMPLEMENTED. Resume does not clear a halt. |

No subsystem is READY. None is UNKNOWN. Live execution for every subsystem is NOT_IMPLEMENTED. Research and paper paths are PARTIALLY_READY because the code and the test schema exist and the stored upstream data cannot complete an approval.

## Root causes

- The strategy registry cannot write `VALIDATED`, and publish writes a null expiry. BTRS, BTPS, and BTES then fail closed. That is intentional. Relabeling the 1,536 signals would bypass BTSS.
- Regime, correlation, and score tables are empty, and there is no checkpoint for those jobs. A buy policy that requires them has no stored input. The candle and flow jobs are also 2,904 blocks behind the chain head because the collector is stopped.
- `runtime_upgrades` on `btis_test` is empty. Spec compatibility currently comes from `blocks.spec_version`. The boundary rows described in `docs/KNOWN_LIMITATIONS.md` were not backfilled.
- Wallet balance snapshots are 0, so a dry-run balance check has nothing historical to read. A live `balances.get` is not the balance at the signal block.
- The captured metadata names `add_stake_limit` and `remove_stake_limit` and stores their hashes. It does not store a SCALE layout. The unsigned record leaves those bytes empty. `hotkey`, `limit_price`, and `allow_partial` stay null until observed.
- The production role used by `BTIS_DATABASE_URL` sees a different, smaller `btis` schema and none of the research schemas. Mission 04 through Mission 09 migrations were applied to `btis_test` only.
- `tests/test_btss_schema.py` and `tests/test_btbs_schema.py` still expect revision `0005_btbs_schema`. They were not run. A run that downgrades toward that revision would fight the current head.
- There is no page that classifies all seven systems from current checkpoints. Each research page shows its own rows. Empty BTRS, BTPS, and BTES tables are empty because nothing has been approved, not because the pages are missing.
- The paper worker has no advisory lock. BTES has no long-running worker at all. systemd unit files exist under `deployment/systemd/` and are not installed. None of them runs paper or dry-run.

## Proposed plan

Stay on `btis_test` for every later phase in this mission. Do not migrate production. Do not start the collector, install systemd, or set `execution_enabled` true. Do not invent a `VALIDATED` label, an expiry, a regime, a correlation, a balance, or a SCALE layout.

- Phase 02. Read-only lineage queries on `btis_test`: block continuity, checkpoint order, signal lineage, and the empty decision, paper, and dry-run tables. Record gaps. Write nothing.
- Phase 03. Check the formulas already in `docs/MARKET_CALCULATIONS.md` and the backtest, risk, and paper tests. Add a reference test only where a documented formula has no test. Do not add a new formula.
- Phase 04. One rolled-back fixture that walks a synthetic signal through risk, paper, and dry-run, plus the real stored signal path that must refuse. No chain call.
- Phase 05. Restart, duplicate, halt, and unsupported-spec cases that are not already in `tests/test_btes_regression.py` and `tests/test_service_recovery.py`. Do not run `test_schema`, `test_btss_schema`, or `test_btbs_schema` while they still assert revision `0005`.
- Phase 06. Measure the lags already visible from checkpoints. Do not publish an objective that was not measured.
- Phase 07. Extend the existing source scan across `app/blockchain`, `app/paper`, `app/risk`, and `app/execution`. Confirm production credentials are not required for the research pages.
- Phase 08. A read-only readiness page. It may say READY only for a check whose stored evidence is current. The classifications in this audit are not themselves a READY banner.
- Phase 09. The final report, with research, paper, and live kept separate.

Fixing the stale revision assertions is a test-safety change. It belongs ahead of any phase that runs the full suite. It does not change runtime behavior.

## Affected files

Later phases would read `app/blockchain`, `app/analytics`, `app/strategy`, `app/backtesting`, `app/risk`, `app/paper`, and `app/execution`. A readiness page would add a route beside `/btes` and a nav entry in `app/api/layout.py`. The stale assertions are in `tests/test_btss_schema.py` and `tests/test_btbs_schema.py`. No new migration is required for the audit. Production `btis` stays where it is.

## Mathematical methods

These are the methods already documented. Phase 03 checks them. It does not replace them.

| Method | Rule | Units |
| --- | --- | --- |
| Swap fee | `fee = gross_input_rao * fee_rate // 65535` when both inputs are stored | integer rao |
| Spot mark | `alpha_rao * spot_price_rao // 1_000_000_000` | integer rao |
| Risk budget | `floor(equity_rao * r / d)` when r and d are set | integer rao |
| Drawdown | `peak_equity_rao - equity_rao` when both are stored and equity is not above the peak | integer rao |
| Volatility | sample standard deviation, divisor n − 1, not annualized, at least two returns | ratio |
| Z-score | `(x - mean) / std` of the previous 30 returns, excluding x. NULL when the window is short, any input is NULL, or the scale is 0 | ratio |
| Impact | quote slippage divided by quote size, only when both are stored | ratio |
| Paper realization | credited TAO minus the integer cost removed from the position | integer rao |
| Dry-run balance | permitted rao plus an observed inclusion fee. A missing inclusion fee is not zero | integer rao |

A missing input stays NULL. Scores are not probabilities. Constant-product reserves are not a price.

## Acceptance criteria

1. Each of the seven systems keeps an evidence-based class. READY requires a current stored checkpoint, not this document alone.
2. Lineage queries show where a downstream row has no upstream parent. Empty decision, paper, and dry-run tables stay empty unless a later approved test inserts a fixture and rolls it back.
3. Every formula above either matches an existing test or gains one reference case. A missing input does not become zero.
4. A synthetic approved signal can be refused or completed inside a rolled-back transaction. A real stored buy remains `UNVALIDATED` and is refused.
5. Duplicate completion, halt, and an unsupported spec keep the results already recorded in `docs/btes/VALIDATION.md`.
6. The measured gap of 2,904 blocks between `live_blocks` and the analytics checkpoints is the baseline until a later measurement replaces it.
7. A source scan shows signing and broadcasting are unreachable from the research, paper, risk, and dry-run packages.
8. The readiness page, if built, labels dry-run and paper activity as not a blockchain transaction.
9. Production revision and production schemas are unchanged at the end of the mission.
10. `execution_enabled` remains false in the check constraints and the tests.

## Dependency order

BTIS blocks and spec labels come first. BTAS checkpoints depend on those blocks. BTSS signals depend on the analytics watermark. BTRS depends on a validated signal, an expiry, and the market inputs. BTPS depends on a BTRS approval and a stored quote. BTES depends on that approval, the checkpoints, and observed call arguments. The readiness page depends on the checks, not the other way around. Live execution is outside this chain.

## Risks

- Running the old schema tests can try to downgrade `btis_test`.
- Opening production with the migrate role and applying `0017` would put research tables on the production database. This mission does not do that.
- Restarting the collector would move `live_blocks` and widen the analytics gap until the analytics worker runs. That is an operations change and is not part of the audit.
- Treating run 82 or a fixture dry-run as a live result would misstate execution. Both stay labeled as simulation or dry-run.
- Encoding SCALE bytes from the argument names without a type layout would create a payload this repository cannot justify.

## Remediation order

1. Leave production unmigrated and leave execution disabled.
2. Retire or rewrite the revision assertions that still expect `0005_btbs_schema` before a full test run.
3. Do the read-only lineage pass on `btis_test`.
4. Check the documented formulas against the tests that already exist.
5. Add the rolled-back end-to-end fixture only after the lineage gaps are written down.
6. Measure lag from the checkpoints. Do not start the collector in order to improve the number.
7. Add the readiness page only after those measurements exist.
8. Write the final report with research, paper, and live stated separately.

Mission 11 is out of scope. It is not approval to trade.

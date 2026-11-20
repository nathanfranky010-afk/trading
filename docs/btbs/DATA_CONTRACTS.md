# Data contracts observed in Phase 01

These are the contracts implemented by BTIS, BTAS, BTSS, and the Phase 02 BTBS boundary.

## BTIS

Stored chain amounts are integers in rao. NULL means the value was not observed. Blocks are finalized. The supported parser set is `{491}`.

A pool snapshot may contain reserves while `spot_price_rao` and `fee_rate` are NULL. `moving_price_bits` is not spot. Root (`market_kind=root`, mechanism 0) is not an Alpha AMM trade.

The spec 491 stake fee identity is documented in `docs/MARKET_CALCULATIONS.md`:

`fee_paid = (gross_input_rao * fee_rate) // 65535`

with the observed rate 33 and denominator 65535. Buy fee asset is TAO. Sell fee asset is ALPHA. That identity is not a swap-output formula.

Reads go through `app/blockchain`. The documented methods include `spec_version`, `finalized_block`, `block_info`, `query`, and the runtime names `get_dynamic_info`, `current_alpha_price`, and `sim_swap_tao_for_alpha` / `sim_swap_alpha_for_tao`. A missing storage item raises `StorageFunctionNotFound` and is not replaced with zero.

## BTAS

Analytics code lives in `app/analytics/`. It is not running against production. When a row is missing an input, the score or indicator stays NULL. Weights are not rescaled to hide a missing factor. Root is excluded from Alpha rankings. Scores are research priorities, not orders.

Quote sizes in `config/base.yaml` under `btas.quote_sizes_tao` are an empty list. No runtime quote has been stored. The BTIS quote-size list and the BTAS list are not the same, and Phase 01 does not pick one.

Feature rows, where the types define them, have `event_time` and `available_at`. Production has no `trading_features` rows, so availability cannot be checked on stored data.

## BTSS

`evaluate(context)` returns a `StrategyDecision`. `signal_from` sets `UNVALIDATED` and `execution_enabled` false. The clock field is `as_of_block`. `replay` calls `point_in_time` and then `evaluate`.

A strategy must not be marked `VALIDATED` by the registry or by a unit test. The machine-learning strategy stays blocked on the data gate. No model was trained.

The handoff manifest says portfolio accounting stays in BTBS and that the manifest is not a profitability claim.

## BTBS

`app/backtesting/adapters/btss.py` calls `point_in_time` and `evaluate`, then builds one `OrderIntent`. `requested_size_rao` is None. `execution_enabled` is false, and setting it true raises `ConfigError`.

`UnconfiguredExecutionModel.simulate` returns `rejected` / `no_model_configured` with null quantity, price, and fee. No fee denominator and no `sim_swap` call live in this package.

Schema `btbs` records a run only when `result_is_performance` is false. Fidelity labels are `restricted-fixture-replay` and `unverified-warehouse`. Spec 492 may be stored only with `supported_parser` false. An unobserved fill cannot carry a quantity.

## What a simulation is not allowed to assume

- A NULL spot, fee, or return is not zero.
- An unstamped candle is not visible history.
- Spec 491 decoders do not apply to spec 492.
- A BTSS `BUY` or `SELL` is not an order and does not size a position.
- Shared TAO cannot be spent twice. No Alpha-to-Alpha pool is assumed.
- USD exists only where a stored TAO/USD observation exists. There are none in the warehouse.

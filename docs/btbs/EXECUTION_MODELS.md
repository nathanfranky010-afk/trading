# Execution models

## runtime-quote-v1 (warehouse runs)

`app/backtesting/execution/runtime_quote.py` settles a simulated order from a stored runtime quote. It covers specs 491, 492, and 493 on `alpha_amm` lifecycles. Runs on stored blocks use this model.

- A BUY spends exactly the order size, which is one of `quotes.sizes_tao`. A SELL sells the whole alpha position.
- The quote is `sim_swap_tao_for_alpha` or `sim_swap_alpha_for_tao` at the decision block, for exactly that size. It is fetched read-only by `app/workers/backtest.py` through `MarketStateReader.quote_*` and stored in `btis.liquidity_estimates` with model `btas-liquidity-v1`. A sell row's `size_rao` is in alpha rao, and its `price_impact` is NULL.
- The fill uses the quote's integers. On a buy, alpha out is the quote output and the fee is in TAO. On a sell, TAO out is the quote output and the fee is in alpha. The runtime slippage already contains the fee, so the fee is never added a second time.
- The fee identity `size * fee_rate // 65535` is a cross-check. A difference stores a `fee_identity_mismatch` warning and keeps the runtime fee. The input size is TAO on a buy and alpha on a sell.
- Execution price is `execution_price_rao`. On a buy, it is computed on the input net of the fee. Cost against spot is `size - alpha_out * spot // 1e9` on a buy and `alpha * spot // 1e9 - tao_out` on a sell.
- `fees_tao_rao` adds the buy's TAO fee to the sell's alpha fee marked at the decision spot, `(alpha_fee * spot) // 1e9`. That mark is not a second deduction from cash. Cash already uses the runtime TAO output.
- The rejection reasons are `unsupported_spec`, `root_not_amm`, `unsupported_market`, `unsupported_operation`, `zero_input`, `no_quote`, `quote_mismatch`, `incomplete_quote`, and `insufficient_liquidity`. A rejection stores no amounts.
- Timing: the quote reads the state after the decision block. The fill therefore stands for an order placed first in the next block. Other trades in that block are not modeled.

Run 10 on `btis_test` (netuid 1, 10 TAO) bought 1,706,627,097,776 alpha rao. The fee was 5,035,477, which matches the identity. The price was 5,856,560 against spot 5,853,871.

Run 82 uses the same model on stored blocks 9,555,400–9,555,569, netuid 1, 100 TAO, order size 10 TAO. The buy at block 9,555,406 paid a TAO fee of 5,035,477, matching `10e9 * 33 // 65535`. Its execution price was 5,838,256 rao against spot 5,835,571. The closing sell at block 9,555,556 paid an alpha fee that matched `alpha * 33 // 65535`. Its execution price was 5,829,953 rao against spot 5,835,571. Ending cash was 99,980,751,261 rao, so net P&L is −19,248,739 rao. The TAO and alpha legs match those balances, and the alpha position is 0. `execution_enabled` is false. No local curve was used.

## stake-event-spec491-v1 (fixture path)

The registered model is `stake-event-spec491-v1` for Finney, spec 491, operations `alpha_buy` and `alpha_sell`, from block 0 with no end block. Spec 492 has no model. `resolve` returns None for it.

The fee is the identity in `docs/MARKET_CALCULATIONS.md`, computed with the existing denominator:

`fee_paid = (gross_input_rao * fee_rate) // denominator`

Buy fee asset is TAO. The captured buy `3,989,600,000` rao at rate 33 has fee `2,008,953`. Sell fee asset is ALPHA. The captured sell gross is `1,214,498,135 + 611,865`, and the fee is `611,865`. A 1 rao input at rate 33 has fee 0 because the division truncates.

The alpha paid out on a buy, and the TAO paid out on a sell, are not computed from reserves. The constant-product illustration in the mission prompt is not implemented. The balancer exponent in `docs/MARKET_CALCULATIONS.md` is not implemented. A missing fee rate is not replaced with 33. A null reserve is not an empty pool. An observed reserve of 0 rejects the request as `insufficient_liquidity` and does not produce a fill.

If the caller supplies an observed output, the execution price uses `execution_price_rao` from `app/processing/trades.py`. That output is the caller's observation. A test value of 1,000 alpha rao is constructed. It is not a captured chain amount.

A sequence settles each request in order and does not rewrite the reserves on those requests. Replay does not call this model. `UnconfiguredExecutionModel.simulate` still returns `no_model_configured`.

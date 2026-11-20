# Execution models

The registered model is `stake-event-spec491-v1` for Finney, spec 491, operations `alpha_buy` and `alpha_sell`, from block 0 with no end block. Spec 492 has no model. `resolve` returns None for it.

The fee is the identity in `docs/MARKET_CALCULATIONS.md`, computed with the existing denominator:

`fee_paid = (gross_input_rao * fee_rate) // denominator`

Buy fee asset is TAO. The captured buy `3,989,600,000` rao at rate 33 has fee `2,008,953`. Sell fee asset is ALPHA. The captured sell gross is `1,214,498,135 + 611,865`, and the fee is `611,865`. A 1 rao input at rate 33 has fee 0 because the division truncates.

The alpha paid out on a buy, and the TAO paid out on a sell, are not computed from reserves. The constant-product illustration in the mission prompt is not implemented. The balancer exponent in `docs/MARKET_CALCULATIONS.md` is not implemented. A missing fee rate is not replaced with 33. A null reserve is not an empty pool. An observed reserve of 0 rejects the request as `insufficient_liquidity` and does not produce a fill.

If the caller supplies an observed output, the execution price uses `execution_price_rao` from `app/processing/trades.py`. That output is the caller's observation. A test value of 1,000 alpha rao is constructed. It is not a captured chain amount.

A sequence settles each request in order and does not rewrite the reserves on those requests. Replay does not call this model. `UnconfiguredExecutionModel.simulate` still returns `no_model_configured`.

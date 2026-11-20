# Risk

`check_order` in `app/backtesting/risk.py` reads the ledger and returns a reason. It does not post a leg.

A buy is rejected for `order_size`, `missing_fee`, `fee_cap`, `missing_liquidity`, `insufficient_liquidity`, `position_cap`, `max_positions`, `missing_mark`, `concentration`, `drawdown_halt`, or `loss_limit`. The fee uses the spec 491 identity and the supplied rate. A missing rate is not replaced with 33. A missing reserve is not treated as an empty pool. A missing spot leaves concentration unmeasured.

A drawdown halt blocks a new buy. A sell of an existing long is still allowed. Selling more than the long is `insufficient_alpha`.

`exit_trigger` uses the executable price. A candle high or low does not fire a stop or a take. When the executable price is absent, the rule does not fire.

No local slippage formula is applied. Impact still requires a runtime quote, and this phase does not call one.

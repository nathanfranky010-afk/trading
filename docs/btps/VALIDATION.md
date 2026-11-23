# Paper validation

`tests/test_btps_regression.py` checks the paper package and the paper page. The source contains no `bittensor`, `submit_`, `sign_`, `sim_swap`, or `extrinsic`. There is no POST route for `/btps`. The worker command rejects a database whose name does not end with `_test`.

A stored quote with size `10 TAO + 7` rao, output `1000`, fee `123`, and slippage `50` debits the full size and credits `1000`. The fee is stored and is not deducted again. Slippage is not applied as a second reduction. The same decision posts one buy. A signal evaluated at expiry is `stale`. Spec `494` is `unsupported_spec` and posts no buy. Emergency stop processes nothing. After the test rolls back, `paper_orders` and `paper_accounts` are empty.

The paper, risk, and backtest-gate tests passed together: 16.

# Multi-subnet

`settle` in `app/backtesting/multisubnet.py` applies buys in block order, then by strategy name. The spends share one TAO balance. A buy that asks for more TAO than remains is rejected and posts nothing. A missing reserve is `missing_liquidity`. A reserve below the spend is `insufficient_liquidity`.

A lifecycle is tradable from its open block through its close block. The same netuid can open again under a new lifecycle id after the previous close. Two open windows for one netuid on the same block are `netuid_overlap`.

`rotate` sells the source lifecycle for an observed TAO amount, then buys the destination with that TAO when the destination alpha was also observed. A missing TAO output leaves both alpha balances unchanged. There is no direct alpha-to-alpha transfer.

`paired_correlation` is the Pearson correlation of two aligned return samples. A sample shorter than two points, or a constant sample, stays empty. `concentration_bps` stays empty when any notional is missing.

This module does not call the chain.

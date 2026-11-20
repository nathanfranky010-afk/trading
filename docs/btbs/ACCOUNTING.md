# Accounting

`Ledger` in `app/backtesting/accounting/ledger.py` keeps TAO cash and alpha longs in integer rao. Each leg has a debit or a credit, not both. `reconcile` rebuilds the balances from the legs.

A buy debits gross TAO, which already includes the fee, and credits the observed alpha. The fee is not posted a second time. A sell debits gross alpha and credits the observed TAO proceeds. Selling more alpha than the long raises `insufficient_alpha` and posts nothing. A rejected order posts nothing. A partial fill posts the filled amounts only.

An emission credits alpha only when `ownership_observed` is true. It does not add TAO cost. A missing observation does not credit a zero.

Mark-to-market uses a supplied spot. `(alpha_rao * spot_rao) // 1_000_000_000` is the TAO value. If any open alpha position has no spot, equity is None. USD is that TAO equity times a supplied TAO/USD rate. A missing rate leaves USD None.

`liquidate` closes a long at a supplied spot and rounds the proceeds down. A lifecycle with no spot is left open. That close is an assumption, not an observed trade.

The ledger is in memory. It does not write `btbs.backtest_ledger_entries`.

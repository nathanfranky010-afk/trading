# Mission 13 risk gate

`propose` in `app/backtesting/risk_gate.py` sends one stored buy through BTRS after the allocation rows exist. The policy is the default `Policy()`. `r` and `d` stay unset. `execution_enabled` stays false. The rule version is `m13-risk-v1`.

The buy is the first stored `BUY` signal at block 9,555,569, for the portfolio's cash. That signal has no expiry, so BTRS rejects it with `missing_expiry` before a size is chosen. `permitted_rao` stays empty. A repeat returns the stored proposal.

An in-memory buy that reaches the budget line, with the same 100 TAO of equity and cash and with `r` and `d` unset, is rejected with `risk_budget_not_configured`. That probe is not stored. No quote, regime, or correlation is written for it.

`propose` does not call a paper fill. No paper account, entry, or fill is written, and no dry-run order is written. The test rolled the proposal and the risk row back. `btis_test` is revision `0027_portfolio_proposals`.

# Mission 13 attribution

`attribute` in `app/backtesting/attribution.py` reads an experiment that was not opened. The rule version is `m13-attribution-v1`. A repeat returns the stored row. `execution_enabled` stays false.

There is no paper account, so `measure` is called with an empty equity path and `describe` is called with no closed trades. Net P&L, realized P&L, unrealized P&L, total return, maximum drawdown, Sharpe, and fees stay empty. Empty is not stored as zero. No risk-free rate is passed. The cash weight is the stored 10,000 basis points. No strategy P&L is stored.

The note is the existing reshuffle note. It describes this empty sample and does not predict a later return. `result_is_performance` stays false. The test rolled the row back. `btis_test` is revision `0030_experiment_attributions`.

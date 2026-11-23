# Mission 12 sample metrics

`record_sample` in `app/backtesting/sample_store.py` reads a completed run's stored equity and calls `measure` with no risk-free rate. Sharpe and Sortino stay empty. An applicable Sharpe on that run is refused. The rate in `config/base.yaml` stays null.

The closed-trade P&L already stored on the run is passed to `describe`. For run 82 that is one trade, −19,248,739 rao, against 100 TAO of starting capital. Run 80 has no closed trade. Both keep the existing reshuffle note: the reshuffle describes this sample, reordering drops the dependence that comes from sharing one pool, and it does not predict a later return. The note is stored as warning `resample`. A second call does not write another copy.

No fee haircut and no reserve stress are supplied, so those endings stay empty. The test rolled the warnings back. The stored Sharpe rows remain inapplicable.

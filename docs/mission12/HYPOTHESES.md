# Mission 12 hypotheses

`bind` in `app/backtesting/hypotheses.py` stores four existing rules on one accepted dataset. It does not write a signal, a strategy version, or a status change. Each row keeps `execution_enabled` false and `result_is_performance` false.

| Rule | State on this dataset | Parameters |
| --- | --- | --- |
| `hold_tao` | ready | none |
| `buy_and_hold` | ready | none |
| `momentum` | ready | EMA 12 and 26, 24-bar return, volume ratio 1.5 |
| `mean_reversion` | blocked, `regimes_absent` | lookback 30, entry −2, exit −0.25, invalidate −3 |

The config hash is the hash `validate_config({})` already returns. A second bind returns the same rows. A rejected dataset raises `rejected dataset`.

`machine_learning` stays out. Enabling it still raises because the data gate is closed. The registry still refuses `VALIDATED`. The stored strategy rows remain `RESEARCH` and `UNVALIDATED`.

Eligibility for all four is an open alpha AMM that is finalized, fresh, and has positive reserves. The execution assumption is `runtime-quote-v1`: a missing stored quote rejects, and nothing is signed. Risk stays the current BTRS refusal: no expiry, and `r` and `d` unset.

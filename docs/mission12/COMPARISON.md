# Mission 12 comparison

`persist_comparison` in `app/backtesting/comparison.py` calls the existing `compare` on the ready rules for one accepted dataset. The names stay in the order supplied: `hold_tao`, `buy_and_hold`, then `momentum`. `mean_reversion` is refused while it is blocked. `execution_enabled` stays false, and `result_is_performance` stays false.

Every rule uses the dataset window 9,549,351–9,555,569, the dataset checksum as the vintage, 100 TAO of stated capital, an empty fee rate, and execution model `runtime-quote-v1`. No net return is stored for these rules, so each pair's return difference and standard error stay empty. The comparison does not rank them. A run with a different execution model raises `runs are not aligned`.

The stored `buy_and_hold` simulations are a different window and are not copied into this comparison. A second call with the same inputs returns the stored row. The test rolled that row back.

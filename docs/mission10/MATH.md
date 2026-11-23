# Mission 10 Phase 03 formulas

Checked on 2026-11-22 against the formulas already in `docs/MARKET_CALCULATIONS.md`, the ledger, the risk policy, and the dry-run policy. No formula was added. The constant-product curve is not executed. FDV is not computed. A missing input stays missing.

Integer identities are exact. Decimal ratios use `Decimal` and are compared exactly in the tests below. 34 related tests passed and 4 were skipped. The skips are database tests that this pass did not open.

| Method | Formula | Unit | Required inputs | Edge | Test |
| --- | --- | --- | --- | --- | --- |
| Swap fee | `gross_input_rao * fee_rate // 65535` | integer rao | both factors stored | a missing fee stays null and is not deducted again | `tests/test_market.py`, `tests/test_btes_policy.py` |
| Execution price | `tao_rao * 1e9 // alpha_rao` | rao of TAO per alpha | alpha not zero | alpha 0 returns null | `tests/test_market.py` |
| Spot mark | `alpha_rao * spot_price_rao // 1e9` | integer rao | a spot for every held lifecycle | one missing spot makes equity null | `tests/test_btps_account.py` |
| Reserve residual | `reserve_delta_tao_rao - user_net_tao_rao` | integer rao | both boundary snapshots | a missing boundary leaves the residual null | `tests/test_flows.py` |
| Price impact | `quote.slippage_rao / size_rao` | ratio | both stored, size not zero | a thin reserve does not become zero impact | `tests/test_btas_liquidity.py` |
| Risk budget | `floor(equity_rao * r / d)` | integer rao | r and d set and positive | 3 rao with r = 1 and d = 2 floors to 1, not 2. A budget of 0 rejects | `tests/test_btrs_decision.py` |
| Exposure | requested rao against cash and the TAO reserve | integer rao | cash and reserve observed | above cash is `insufficient_tao`. Above reserve is `insufficient_liquidity` | `tests/test_btrs_decision.py` |
| Drawdown | `peak_equity_rao - equity_rao` | integer rao | peak and equity, equity not above the peak | a halt applies only when `max_drawdown_rao` is set | `tests/test_btrs_decision.py`, `tests/test_btbs_metrics.py` |
| Period return | `(equity - previous) / previous` | ratio | previous equity positive | a missing or non-positive previous stops the return path | `tests/test_btbs_metrics.py` |
| Volatility | sample standard deviation, divisor n − 1 | ratio | at least two returns | fewer than two is null. Not annualized | `tests/test_btbs_metrics.py` |
| Sharpe and Sortino | `(mean - risk_free) / scale` | ratio | a supplied risk-free rate | a null risk-free rate leaves the ratio null | `tests/test_btbs_metrics.py` |
| Z-score | `(x - mean) / std` of the previous 30 returns, excluding x | ratio | 30 prior points, no null, std not zero | a short window, a null, or a zero scale is null | `tests/test_anomalies.py` |
| Realized paper PnL | credited TAO minus the integer cost removed | integer rao | the stored quote output | a loss stays negative | `tests/test_btbs_ledger.py`, `tests/test_btps_account.py` |
| Dry-run TAO required | permitted rao plus the observed inclusion fee on a buy | integer rao | inclusion fee observed | a missing inclusion fee is `missing_inclusion_fee`, not zero. Free TAO equal to the permitted size does not cover a 1 rao inclusion fee | `tests/test_btes_policy.py` |

The published balancer price `(w1 / w2) * (y / x)` is a quality comparison in the market notes. It is not the stored quote and it is not coded as a fill.

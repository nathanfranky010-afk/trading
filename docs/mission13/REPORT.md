# Mission 13 acceptance

Recorded on 2026-11-22 from `btis_test`, revision `0030_experiment_attributions`. The acceptance run was 15 tests, all passed. No production migration. The collector was not started. `execution_enabled` stays false. No paper account and no dry-run order were left stored.

## Criteria

| Criterion | Result |
| --- | --- |
| A candidate names its hypothesis, dataset checksum, and Mission 12 checks. A failed check is `rejected` | Met. `hold_tao`, `buy_and_hold`, and `momentum` are rejected. `mean_reversion` stays `regimes_absent`. |
| No candidate is selected from a stored return | Met. Run 82 remains −19,248,739 rao, and `ranked_by_return` stays false. |
| Basis points sum to 10,000, and cash is the whole book while nothing is selected | Met. The stored book is 10,000 basis points and 100 TAO in cash. |
| A buy with `r` and `d` unset is rejected and posts no paper fill | Met. The stored buy is `missing_expiry`. A buy that reaches the budget line is `risk_budget_not_configured`. |
| A missing quote rejects, and the fee identity stays the integer division | Met. `gross_input_rao * fee_rate // 65535`. The unchanged book stores no fee. |
| An unchanged cash book stores no trade | Met. Drift and turnover are 0. `price_impact` stays empty. |
| `promote` without an approved review writes no account | Met. The experiment state is `not_opened`. |
| The simulations page shows the stored rejection and the cash weight | Met. An empty portfolio says `No stored portfolio.` A missing return stays withheld. POST is refused. |
| `execution_enabled` stays false, and the scanned packages do not sign or submit | Met. |

## What remains refused

No strategy is selected. No covariance is estimated. No paper account is open. The research and portfolio tables were rolled back and are empty. The two stored `buy_and_hold` simulations and the six quotes remain. Live execution is not implemented.

Mission 14 is paper performance, drift, and adaptive risk. It is not started.

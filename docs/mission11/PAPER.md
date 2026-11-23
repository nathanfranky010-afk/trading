# Mission 11 Phase 06 paper validation

`tests/test_mission11_paper.py` runs on `btis_test` and rolls back. The chain is not called. `execution_enabled` stays false.

A stored buy is `UNVALIDATED` and has no expiry. Risk records `missing_expiry`. Paper stops at `unvalidated` and posts no buy.

The fixture signal used by the Mission 10 end-to-end test is approved. The journal debits 10 TAO plus 7 rao and credits the quote output of 1,000 alpha. The stored quote fee is null, so the fill fee stays null. Quote slippage is 0, and `price_impact(0, size)` is 0. Realized TAO is 0 because the position is not sold. Marking the 1,000 alpha at the signal reference price of 5,000,000 rao adds 5,000 rao. Equity is the cash balance plus that 5,000 rao. Unrealized TAO is that mark minus the gross cost, so it is negative by almost the whole debit. The stored snapshot keeps the same equity and the same realized zero. Replaying the journal returns the same cash and equity. A second proposal does not add a second buy or a second fill. The order records the signal id and the policy version. The paper page says it is not a blockchain transaction.

After rollback, paper accounts and paper fills are 0. The stored buy remains `UNVALIDATED`.

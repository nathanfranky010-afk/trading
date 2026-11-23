# Mission 10 Phase 04 fixture

`tests/test_mission10_e2e.py` runs inside one transaction on `btis_test` and rolls it back. The chain is not called. `execution_enabled` stays false.

A stored buy is `UNVALIDATED` and has no expiry. `paper` records `missing_expiry`. `propose` stops at `unvalidated` and posts no buy.

A fixture signal at a stored pool block, with an expiry, a quote of size 10 TAO plus 7 rao, a regime, and a correlation, is approved. The paper journal debits that size and credits the quote output of 1,000 alpha. The same decision then becomes one `DRY_RUN_COMPLETE` record. Its SCALE bytes stay empty, and the hotkey is not shown.

`/btrs` shows the refusal and the approval. `/btps` shows the paper account and says it is not a blockchain transaction. `/btes` shows `DRY_RUN_COMPLETE` and says the same. POST on those three routes is refused.

After rollback, `paper_accounts`, `execution_orders`, and `risk_decisions` are empty. The stored buy remains `UNVALIDATED`.

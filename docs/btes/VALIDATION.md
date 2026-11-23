# Dry-run validation

`tests/test_btes_regression.py` stores one log on `btis_test` and rolls it back. Nothing is signed. `execution_enabled` stays false.

A missing strategy checkpoint, spec 494, an expiry at the processing time, free TAO below the permitted size, a netuid that does not match the signal, a chain head behind the block, and a quote in the wrong direction are stored as refusals. None of them has an intent id or a `DRY_RUN_COMPLETE` event. The passing decision completes once. Cancelling that finished order raises `illegal_transition` and adds no event. A second save adds nothing. Replaying the log and advancing again does not add a second completion.

A hotkey value made of words is `rejected_secret`. The words are absent from the event reasons and from the page. Halt blocks a later order, so that order is not stored. Inserting `execution_enabled` true fails. After rollback, `execution_orders` is empty.

The page is a GET. POST `/btes` is refused. The execution package and the page do not import `bittensor` and do not call `submit_`, `sign_`, or `sim_swap`.

The dry-run, paper, risk, and backtest-gate tests passed together: 28.

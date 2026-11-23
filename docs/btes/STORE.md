# Dry-run store

Schema `btes` is revision `0017_btes_schema` on `btis_test`. Production database `btis` was not migrated. `execution_enabled` is constrained false on orders, calls, alerts, and the checkpoint. Downgrade refuses while an order row exists.

`app/execution/store.py` `save` writes the in-memory event log. A sequence that is already stored is not inserted again. One order can have one `DRY_RUN_COMPLETE` event, and the log can have one `HALTED` event. A rejected order has no intent id. The call row copies the pallet, call name, hash, amounts, fee, and limit price. The fee stays null when the quote did not have one. The hotkey is not a column. SCALE bytes are not a column.

`load` replays the events, including the halt. The checkpoint row records whether the log is halted and the last sequence. An alert row is written for a rejection, an expiry, a failure, or a halt. Its message is the state name.

`tests/test_btes_store.py` passed and rolled the rows back. The order table was empty afterward.

`/btes` is a GET page. An empty log says `No dry-run order.` The page says the rows are a dry-run record and not a blockchain transaction. A missing fee and the absent SCALE payload stay withheld. The hotkey is not shown. There is no POST route. `tests/test_btes_page.py` passed.

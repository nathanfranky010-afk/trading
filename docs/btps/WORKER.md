# Paper worker

`app/paper/worker.py` processes stored signals in block and signal-id order. `evaluated_at` is the signal's stored time. The pass calls `propose` and does not call the chain.

One row in `btps.paper_workers` holds the account, the requested size, the risk budget, the stop distance, and the last signal. `btps.paper_attempts` stores one reason per account and signal. A second pass starts after that signal and does not call `propose` again for an attempt that already exists.

By default, BUY requests keep their fixed TAO size. For accounts that opt into [percentage-based capital management](CAPITAL.md), the worker uses current marked equity, the protected opening-capital reserve and independently approved risk limits to determine the exact BUY size.

`pause` posts nothing. `resume` continues from the checkpoint. `emergency_stop` posts nothing, and `resume` does not clear it. A missing strategy checkpoint or a signal whose block row is absent pauses the worker and leaves the checkpoint where it is.

`python -m app.workers.paper` does not open a database. `--run`, `--pause`, `--resume`, and `--stop` open the research database only when its name ends with `_test`.

Revision `0016_btps_orders` is on `btis_test`. An order is unique per account and decision. A fill stores the quote size and output, and a missing quote fee stays null. A snapshot stores cash, reserved TAO, holdings, and equity. Equity stays null when a held subnet has no spot. Pause, emergency stop, and a missing block write an alert. `tests/test_btps_signal.py`, `tests/test_btps_worker.py`, and `tests/test_btps_account.py` passed and rolled the rows back.

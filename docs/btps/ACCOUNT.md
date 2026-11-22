# Paper account

`app/paper/account.py` opens one virtual account and appends a journal. Balances are the replay of that journal through `app/backtesting/accounting/ledger.py`. `execution_enabled` is false. The module does not read a signal, call the chain, or submit a transaction.

The opening TAO amount is the argument to `open_account`. The same name and amount returns the stored account. A different amount is `duplicate_ref`. A repeated ref with the same amounts does not add legs. A repeated ref with different amounts is `duplicate_ref`.

A withdrawal or buy larger than cash raises `insufficient_tao` and leaves the journal unchanged. A sell larger than the held alpha raises `insufficient_alpha`. Gross TAO on a buy includes the fee. A sell credits only the supplied TAO output. `propose` fills an `APPROVE` or `REDUCE` from the stored quote at the permitted size. The quote size is the gross input and the quote output is the amount credited. The reservation is released when the leg posts. A second call with the same decision id does not post again. A rejection or an expired unfilled approval posts nothing. Equity uses `cash + alpha * spot // 1_000_000_000`. A missing spot while alpha is held withholds the equity.

Schema `btps` is revision `0013_btps_accounts` on `btis_test`. Tables are `paper_accounts`, `paper_entries`, and `paper_legs`. `tests/test_btps_account.py` passed and rolled the account back.

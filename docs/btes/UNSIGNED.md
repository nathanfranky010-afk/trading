# Unsigned call

`app/execution/unsigned.py` `prepare` runs the dry-run policy and, when that policy returns an intent, builds one in-memory call record. The record's `scale_bytes` and `signature` are empty. `execution_enabled` is false. The function does not read the database, call the chain, import `bittensor`, or submit.

A buy is recorded as `SubtensorModule.add_stake_limit`. A sell or reduce is recorded as `SubtensorModule.remove_stake_limit`. Those names are the stored calls on `btis_test` whose arguments are one netuid and one amount: 1,462 `add_stake_limit` rows and 1,868 `remove_stake_limit` rows. The decoded argument order is `hotkey`, `netuid`, `amount_staked` or `amount_unstaked`, `limit_price`, `allow_partial`. `swap_stake` is not used. Its stored arguments are an origin netuid and a destination netuid, and the market notes treat that move as separate from a same-subnet swap.

The call hash is the digest in the captured metadata for specs 491, 492, and 493. The three files carry the same digest: `add_stake_limit` is `59295ee2d5729b64` and `remove_stake_limit` is `ce74fe42d5433156`. Spec 494 produces no call.

The amount is the permitted rao. The netuid is the intent netuid. The expected output, slippage, quote fee, and inclusion fee are copied from the request. A missing quote fee stays null. Slippage is not written into `limit_price`.

`hotkey`, `limit_price`, and `allow_partial` stay null unless the caller passes values that were already observed. A missing one of those three leaves the record incomplete, with reason `missing_call_argument`. A negative limit price is `invalid_limit` and produces no call. A hotkey value that contains whitespace, the words mnemonic, private, or seed, or a hex string of 64 or more characters is `rejected_secret` and is not copied onto the record. When all three are present, the reason is `unsigned` and the bytes are still empty, because the metadata fixture has no type layout to encode.

A policy refusal, including a rejected decision, a stale quote, or an unsupported spec, produces no call. The same intent keeps the same intent id on the record.

`tests/test_btes_unsigned.py` passed. No table was created.

# BTES threat model

The dry-run package is `app/execution`. It does not sign, broadcast, open a chain client, or open a database connection. `execution_enabled` stays false. Turning that on is a later mission. This mission has no setting that enables it.

## Boundaries

| Boundary | What may cross | What is refused |
| --- | --- | --- |
| Chain | Nothing from this package. BTIS already reads headers, storage, and quotes. | No client, no `sim_swap`, no submit. SCALE bytes stay empty. |
| Keys | A hotkey string only when the caller already observed it and it does not look like key material. | Whitespace, the words mnemonic, private, or seed, and a hex string of 64 or more characters are `rejected_secret`. The value is not copied onto the call or into the order log. No seed column and no environment read. |
| BTRS | A decision id and a verdict. | `REJECT`, a missing decision, or a decision with execution enabled does not reach `DRY_RUN_COMPLETE`. |
| BTPS | Not an input to this package. | A paper fill is not an order and is not a chain transaction. |
| Configuration | The existing loader. | YAML keys such as `private_key` and `mnemonic`, and environment names such as `BT_WALLET_MNEMONIC`, are refused by `app/config/loader.py`. |
| Log | Reason codes in the in-memory event tuple. | The package does not call a logger. A refused secret is absent from the event text. URL passwords and bearer tokens remain the job of `app/core/redaction.py` for the rest of the process. |
| Operator | Halt, cancel, and resume. | Resume does not clear a halt. There is no live-submit control. |

## Fail closed

A missing checkpoint, an unsupported spec, a stale expiry, a missing inclusion fee, or a missing balance produces no completed dry run. An unsigned record with a missing `hotkey`, `limit_price`, or `allow_partial` stays `VALIDATED`. An illegal order transition raises and leaves the log unchanged. Constructing an intent, a call, an order, or an outcome with `execution_enabled` true raises. Setting SCALE bytes or a signature on the call raises.

## Least privilege

Schema `btes` is on `btis_test` only. `execution_enabled` is constrained false. The store writes through a session the caller opens. It does not create an engine, and it does not store a hotkey or SCALE bytes. `import bittensor` stays in `app/blockchain/sdk.py`, which reads and does not submit. Grants match schema `btrs`: the migrate role owns the schema, the writer gets DML, and the reader gets SELECT.

## Residual risk

The call record names `add_stake_limit` and `remove_stake_limit` and does not encode them. A later change that fills SCALE bytes from an assumed argument order, or that imports a signing client into `app/execution`, would cross this boundary. `tests/test_btes_security.py` scans the package for a client, a submit path, a key read, and an enabled execution flag.

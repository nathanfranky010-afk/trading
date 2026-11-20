# Security

BTSS does not require a wallet, seed, or private key. Configuration continues to reject those values.

The database role for reads is `btis_reader`. A future writer for schema `btss` is a separate role. It does not get permission to change `live_blocks` or to delete chain facts.

The API binds to `127.0.0.1`. Responses do not include connection URLs. Logs continue to redact passwords and bearer tokens.

No endpoint accepts a signed extrinsic. Tests must not broadcast. The boundary check that forbids `submit_shielded`, `submit_call`, `submit_signature`, `submit_signed`, and `bittensor.intents` under `app/` stays in force.

The reader role cannot select `alembic_version` on this cluster. That is a privilege gap, not a reason to query it with a superuser from the application.

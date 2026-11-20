# Security

Chain access stays read-only. The application boundary test rejects submit and intent helpers, and `app/backtesting` must not contain `submit_`, `sim_swap`, `import bittensor`, or the fee-denominator literal.

`import bittensor` stays inside `app/blockchain/`. Wallet passwords, seeds, and private keys are rejected by config loading. The research API is a local read model. GET `/v1/backtests` and `/btbs` do not register POST.

Database URLs are not written into docs or logs. The writer role is not the migrate role. Production `btis` stays at its current revision unless an operator migrates it on purpose. The suite migrates `btis_test` only.

A historical simulation uses stored rows. It does not fetch the live head unless a separate import job is what the operator started. `execution_enabled` is rejected by `OrderIntent` and by the `btbs.backtest_runs` check. The API does not expose an update route for a completed run.

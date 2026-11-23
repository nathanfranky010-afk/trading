# Mission 12 promotion

`review` in `app/backtesting/promotion.py` stores eight checks for one ready hypothesis. `mean_reversion` is refused before a row is written while it is blocked. An empty operator name is refused. `execution_enabled` stays false.

On the accepted dataset, `momentum` passes the stored-window check, the config-hash check, and the checksum check. It fails out-of-sample evaluation because no test P&L is stored, transaction cost because the comparison has no fee rate, BTRS because no approving risk decision is stored, parameter stability because no fold pair is stored, and cross-subnet robustness because no per-subnet result is stored. The review state is `refused`.

`promote` opens a paper account only for an approved review. The refused review raises `approval` and writes no account. No dry-run order is created. A second review returns the stored row. The test rolled the row back.

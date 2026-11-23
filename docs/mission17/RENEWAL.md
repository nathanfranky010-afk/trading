# Mission 17 renewal

`renew` in `app/backtesting/maintenance.py` recomputes the Mission 16 release decision and stores one renewal at `m17-renewal-v1`. `execution_enabled` stays false.

The renewal is `FAIL`. The decision evidence is the controlled paper-trading failure, and it ends with live execution not authorized. `expires_at` stays empty. That empty expiry is not stored as a pass. All twelve strategy code hashes are `0`, so the code hash status is `unverifiable`. A second call returns the same row. The strategies stay `RESEARCH`.

`tests/test_mission17_renewal.py` passed and rolled the renewal and the certification rows back. `btis_test` is revision `0039_certification_renewals`.

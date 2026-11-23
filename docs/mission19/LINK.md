# Mission 19 link

`record_link` in `app/backtesting/stress_intelligence.py` stores one reading at `m19-link-v1`. `execution_enabled` stays false.

The state is `refused`. Configured policies, approving decisions, and paper accounts are all 0. r and d stay unset. No approving risk decision is written. No paper account is opened. A second call returns the same row.

`tests/test_mission19_link.py` passed and rolled the row back. `btis_test` is revision `0065_stress_links`.

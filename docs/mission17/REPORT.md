# Mission 17 report

`record_report` in `app/backtesting/report.py` stores one report at `m17-report-v1`. `execution_enabled` stays false. No recipient is stored, and delivery is `not_sent`.

The evidence cites the stored rows: review `BLOCKED` with lag 2,904, renewal `FAIL`, health `INSUFFICIENT_DATA`, research `blocked`, comparison `not_compared`, promotion `refused`, rollback `unavailable`, and reliability `NOT_EVALUATED` with latency `not measured`. A second call returns the same row.

`tests/test_mission17_report.py` passed and rolled the rows back. `btis_test` is revision `0046_operational_reports`.

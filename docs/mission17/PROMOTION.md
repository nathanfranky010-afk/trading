# Mission 17 promotion

`request_promotion` in `app/backtesting/promotion_request.py` stores one request at `m17-promotion-v1`. `execution_enabled` stays false.

The state is `refused`. `btbs.governance_versions` is absent. Approved reviews are 0. `reactivate` still raises `approval`. No paper account was opened, and no strategy became `VALIDATED`. A second call returns the same row.

`tests/test_mission17_promotion.py` passed and rolled the row back. `btis_test` is revision `0043_promotion_requests`.

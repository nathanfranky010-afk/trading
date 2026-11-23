# Mission 19 page

`/btbs` has a read-only Stress section. An empty store says “No stored stress.” Stored rows show the dataset as rejected, tail risk and recovery as `NOT_EVALUATED`, scenarios as `not_observed`, the liquidity crisis as `not_applied`, contagion as `unavailable`, drawdown as `INSUFFICIENT_DATA`, protection as `not_transitioned`, the BTRS and BTPS link as `refused`, and validation as `not_validated`. POST `/btbs` stays 405.

`tests/test_mission19_page.py` passed and rolled the rows back. The research server on 127.0.0.1:8766 was restarted so the section loads. The open page shows “No stored stress.” `btis_test` is revision `0067_stress_recoveries`.

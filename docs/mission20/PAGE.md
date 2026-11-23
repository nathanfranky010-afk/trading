# Mission 20 page

`/btbs` has a read-only Regime section. An empty store says “No stored regime.” Stored rows show the dataset as rejected, taxonomy and classification as `not_applied`, transitions as `not_observed`, the forecast and predictive risk as `NOT_EVALUATED`, suitability as `INSUFFICIENT_DATA`, adaptation as `refused`, walk-forward as `not_scored`, the comparison as `not_compared`, and the lifecycle as `not_registered`. POST `/btbs` stays 405.

`tests/test_mission20_page.py` passed and rolled the rows back. The research server on 127.0.0.1:8766 was restarted so the section loads. The open page shows “No stored regime.” `btis_test` is revision `0079_regime_model_lifecycles`.

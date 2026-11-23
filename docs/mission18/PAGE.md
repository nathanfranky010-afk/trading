# Mission 18 page

`/btbs` has a read-only Portfolio intelligence section. `execution_enabled` stays false. POST `/btbs` stays 405.

With no stored rows, the section says `No stored portfolio intelligence.` After the dataset, covariance, efficiency, optimization, liquidity, risk, rebalance, stress, validation, and experiment rows are written inside a rolled-back transaction, the section shows `rejected`, `unavailable`, `INSUFFICIENT_DATA`, `not_applied`, `refused`, `not_observed`, `not_scored`, and `not_opened`. That section does not show `PASS`.

`tests/test_mission18_page.py` passed and rolled the rows back. The research server was restarted so the section can load. Unsigned `GET /btbs` returns 303 to the sign-in page. The signed page was not opened.

# Mission 17 page

`/btbs` has a read-only Operations section. `execution_enabled` stays false. POST `/btbs` stays 405.

With no stored operational rows, the section says `No stored operations.` After the review, renewal, health, research, comparison, promotion, rollback, and reliability rows are written inside a rolled-back transaction, the section shows `BLOCKED`, `FAIL`, `INSUFFICIENT_DATA`, `blocked`, `not_compared`, `refused`, `unavailable`, and `NOT_EVALUATED`. The latency evidence is `not measured`. The Operations section does not show `PASS`.

`tests/test_mission17_page.py` passed and rolled the rows back. The research server was restarted so the section can load. Unsigned `GET /btbs` returns 303 to the sign-in page. The signed page was not opened.

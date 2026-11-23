# Mission 31 page

`/btbs` has a read-only Historical data section after Release engineering. An empty section says `No stored historical data.` Stored rows show `uncontracted`, `FAIL`, `NOT_EVALUATED`, `unverified`, and `not_authorized`. POST `/btbs` stays 405. The page does not show the corruption reading or the assurance reading.

`tests/test_mission31_page.py` passed and rolled the rows back. The research server on 127.0.0.1:8766 was restarted so the section loads. Unsigned `/btbs` returns to sign-in.

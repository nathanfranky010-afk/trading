# Mission 32 page

`/btbs` has a read-only Execution simulation section after Historical data. An empty section says `No stored execution simulation.` Stored rows show `uncontracted`, `FAIL`, `NOT_EVALUATED`, and `not_authorized`. POST `/btbs` stays 405. The page does not show the stress reading or the assurance reading.

`tests/test_mission32_page.py` passed and rolled the rows back. The research server on 127.0.0.1:8766 was restarted so the section loads. Unsigned `/btbs` returns to sign-in.

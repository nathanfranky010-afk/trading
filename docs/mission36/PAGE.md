# Mission 36 page

`/btbs` has a read-only Integration section after Research lifecycle. An empty section says `No stored integration.` Stored rows show `uncontracted`, `FAIL`, `NOT_EVALUATED`, `INSUFFICIENT_DATA`, `unknown`, and `not_authorized`. POST `/btbs` stays 405. The page does not show the stress reading or the assurance reading. `No stored research lifecycle.` remains.

`tests/test_mission36_page.py` passed and rolled the rows back. The research server on 127.0.0.1:8766 was restarted so the section loads. Unsigned `/btbs` returns to sign-in.

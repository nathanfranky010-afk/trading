# Mission 37 page

`/btbs` has a read-only Operational reliability section after Integration. An empty section says `No stored operational reliability.` Stored rows show `uncontracted`, `FAIL`, `NOT_EVALUATED`, `INSUFFICIENT_DATA`, `not_run`, `unknown`, and `not_authorized`. POST `/btbs` stays 405. The page does not show the stress reading or the assurance reading. `No stored integration.` remains.

`tests/test_mission37_page.py` passed and rolled the rows back. The research server on 127.0.0.1:8766 was restarted so the section loads. Unsigned `/btbs` returns to sign-in.

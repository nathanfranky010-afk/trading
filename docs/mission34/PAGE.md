# Mission 34 page

`/btbs` has a read-only Allocation monitoring section after Portfolio construction. An empty section says `No stored allocation monitoring.` Stored rows show `uncontracted`, `INSUFFICIENT_DATA`, `NOT_EVALUATED`, `FAIL`, and `not_authorized`. POST `/btbs` stays 405. The page does not show the stress reading or the assurance reading. `No stored monitor.` remains.

`tests/test_mission34_page.py` passed and rolled the rows back. The research server on 127.0.0.1:8766 was restarted so the section loads. Unsigned `/btbs` returns to sign-in.

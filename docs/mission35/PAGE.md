# Mission 35 page

`/btbs` has a read-only Research lifecycle section after Allocation monitoring. An empty section says `No stored research lifecycle.` Stored rows show `uncontracted`, `INSUFFICIENT_EVIDENCE`, `not_run`, `NOT_EVALUATED`, `FAIL`, `not_authorized`, and `REJECTED`. POST `/btbs` stays 405. The page does not show the stress reading or the assurance reading. The Monitor section still says `No stored monitor.` The research campaign and paper release sections stay empty.

`tests/test_mission35_page.py` passed and rolled the rows back. The research server on 127.0.0.1:8766 was restarted so the section loads. Unsigned `/btbs` returns to sign-in.

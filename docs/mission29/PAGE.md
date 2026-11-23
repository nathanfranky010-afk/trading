# Mission 29 page

`/btbs` has a read-only Performance section after Security assurance. An empty section says `No stored performance engineering.` Stored rows show `NOT_EVALUATED`, `FAIL`, `not_authorized`, `unverified`, and `unknown`. POST `/btbs` stays 405. The page does not show the load reading or the assurance reading.

`tests/test_mission29_page.py` passed and rolled the rows back. The research server on 127.0.0.1:8766 was restarted so the section loads. Unsigned `/btbs` returns to sign-in.

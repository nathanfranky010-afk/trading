# Mission 30 page

`/btbs` has a read-only Release engineering section after Performance. An empty section says `No stored release engineering.` Stored rows show `not_authorized`, `unverified`, `NOT_EVALUATED`, `FAIL`, and `unknown`. POST `/btbs` stays 405. The page does not show the simulation or the assurance reading. The paper-release section stays separate.

`tests/test_mission30_page.py` passed and rolled the rows back. The research server on 127.0.0.1:8766 was restarted so the section loads. Unsigned `/btbs` returns to sign-in.

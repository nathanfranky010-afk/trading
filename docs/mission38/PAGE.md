# Mission 38 page

`/btbs` has a read-only Security acceptance section after Operational reliability. An empty section says `No stored security acceptance.` Stored rows show `NOT_EVALUATED`, `refused`, `FAIL`, `unknown`, `not_run`, and `not_authorized`. POST `/btbs` stays 405. The page does not show the recertification reading or the assurance reading. `No stored security assurance.` remains.

`tests/test_mission38_page.py` passed and rolled the rows back. The research server on 127.0.0.1:8766 was restarted so the section loads. Unsigned `/btbs` returns to sign-in.

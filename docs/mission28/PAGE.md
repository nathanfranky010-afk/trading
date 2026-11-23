# Mission 28 page

`/btbs` has a read-only Security assurance section after Disaster recovery. An empty section says `No stored security assurance.` Stored rows show `NOT_EVALUATED`, `not_authorized`, `unverified`, `refused`, `FAIL`, `unknown`, and `not_run`. POST `/btbs` stays 405. The page does not show the assurance reading.

`tests/test_mission28_page.py` passed and rolled the rows back. The research server on 127.0.0.1:8766 was restarted so the section loads. Unsigned `/btbs` returns to sign-in.

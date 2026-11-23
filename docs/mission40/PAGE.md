# Mission 40 page

`/btbs` has a read-only Project closure section after Release candidate. An empty section says `No stored project closure.` Stored rows through residual risk show `FAIL`, `NOT_EVALUATED`, `refused`, and `not_authorized`. That reading does not show `REJECTED`. `No stored release candidate.` remains. POST `/btbs` stays 405.

`tests/test_mission40_page.py` passed and rolled the rows back. The research server on 127.0.0.1:8766 was restarted so the section loads. Unsigned `/btbs` returns to sign-in.

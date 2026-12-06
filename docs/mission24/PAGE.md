Superseded on 2026-12-06 (America/New_York). Missions 21, 24, and 25 are replaced by docs/research-agent/SPEC_V2.md. This file is historical and is not deleted.

# Mission 24 page

`/btbs` has a read-only Agents section. An empty section says `No stored research agent.` A stored section shows `uncontracted`, `not_scheduled`, `unverified`, `not_authorized`, `NOT_EVALUATED`, `abstained`, `unresolved`, and `refused`. POST `/btbs` stays 405. The research server was restarted so the section can load. Unsigned `/btbs` returns to sign-in.

`tests/test_mission24_page.py` passed and rolled the rows back.

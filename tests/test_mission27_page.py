"""The simulations page shows stored disaster-recovery rows and leaves an empty section empty."""

from datetime import datetime, timezone

from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.app import create_app
from app.backtesting.disaster import record_recovery_observability
from app.database.models.btbs import RecoveryObservation, RecoveryRequirement

WHEN = datetime(2026, 11, 23, 17, 36, tzinfo=timezone.utc)


def _section(page: str) -> str:
    start = page.index("<h2>Disaster recovery</h2>")
    return page[start:page.index("</section>", start)]


def test_the_page_shows_stored_disaster_recovery_and_writes_nothing(recovery_session: Session) -> None:
    client = TestClient(create_app(lambda: recovery_session, auth=None, close_sessions=False))
    before = client.get("/btbs")
    assert before.status_code == 200
    assert "No stored disaster recovery." in before.text
    assert ">PASS<" not in _section(before.text)
    assert recovery_session.scalar(select(RecoveryRequirement.id)) is None
    record_recovery_observability(recovery_session, "research-operator", WHEN)
    stored = client.get("/btbs")
    section = _section(stored.text)
    assert stored.status_code == 200
    for word in (
        ">unknown<",
        ">unverified<",
        ">FAIL<",
        ">NOT_EVALUATED<",
        ">not_authorized<",
        ">not_run<",
    ):
        assert word in section
    assert ">PASS<" not in section
    assert ">CERTIFIED<" not in section
    assert client.post("/btbs").status_code == 405
    assert recovery_session.scalar(select(func.count()).select_from(RecoveryObservation)) == 1

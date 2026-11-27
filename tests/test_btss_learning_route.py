"""POST /btss/learning calls the settings handler. No database is opened."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.api.app import create_app


class _Bind:
    url = "postgresql+psycopg://reader@127.0.0.1/btis_test"


class _OtherDatabase:
    url = "postgresql+psycopg://reader@127.0.0.1/btis"


class _Session:
    def __init__(self, bind: object) -> None:
        self.bind = bind
        self.committed = False
        self.rolled_back = False

    def get_bind(self) -> object:
        return self.bind

    def commit(self) -> None:
        self.committed = True

    def rollback(self) -> None:
        self.rolled_back = True

    def close(self) -> None:
        return None


def _client(session: _Session) -> TestClient:
    return TestClient(create_app(lambda: session, auth=None, close_sessions=False))


def test_learning_post_records_a_blocked_search(monkeypatch) -> None:
    seen: dict[str, object] = {}

    def render(session, *, error=None, notice=None) -> str:
        seen["error"] = error
        seen["notice"] = notice
        return notice or error or "learning"

    def start(*args, **kwargs) -> None:
        seen["started"] = (args, kwargs)

    monkeypatch.setattr("app.api.btss_settings_page.render_learning", render)
    monkeypatch.setattr("app.api.btss_settings_page.start_experiment", start)
    session = _Session(_Bind())
    response = _client(session).post(
        "/btss/learning",
        data={
            "action": "experiment",
            "strategy": "momentum",
            "parent_version_id": "1",
            "method": "grid",
            "seed": "1",
            "budget": "1",
            "axis": "ema_fast",
            "low": "8",
            "high": "10",
            "step": "2",
            "locked": "ema_slow",
        },
    )
    assert response.status_code == 200
    assert response.text == "The search is blocked. No model was fit."
    assert seen["started"] is not None
    assert session.committed is True
    assert session.rolled_back is False


def test_learning_post_refuses_an_objective(monkeypatch) -> None:
    def render(session, *, error=None, notice=None) -> str:
        return error or notice or "learning"

    def start(*args, **kwargs) -> None:
        raise AssertionError("an objective must not start a search")

    monkeypatch.setattr("app.api.btss_settings_page.render_learning", render)
    monkeypatch.setattr("app.api.btss_settings_page.start_experiment", start)
    session = _Session(_Bind())
    response = _client(session).post("/btss/learning", data={"action": "experiment", "objective": "profit"})
    assert response.status_code == 400
    assert response.text == "Objective coefficients stay unset."
    assert session.committed is False
    assert session.rolled_back is True


def test_learning_post_refuses_another_site_and_a_non_test_database(monkeypatch) -> None:
    def start(*args, **kwargs) -> None:
        raise AssertionError("the search must not start")

    monkeypatch.setattr("app.api.btss_settings_page.start_experiment", start)
    session = _Session(_Bind())
    foreign = _client(session).post(
        "/btss/learning",
        data={"action": "experiment"},
        headers={"origin": "https://example.test"},
    )
    assert foreign.status_code == 403
    refused = _client(_Session(_OtherDatabase())).post("/btss/learning", data={"action": "experiment"})
    assert refused.status_code == 400
    assert "must end with _test" in refused.text

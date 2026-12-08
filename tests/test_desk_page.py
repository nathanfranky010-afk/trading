"""`/desk/` is the same index as `/desk`. The hash stays on the address."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.api.app import create_app
from app.auth.service import Authenticator
from app.config.settings import AuthSettings


def test_desk_slash_serves_the_index(tmp_path, monkeypatch) -> None:
    index = tmp_path / "index.html"
    index.write_text("<!doctype html><title>desk</title>", encoding="utf-8")
    assets = tmp_path / "assets"
    assets.mkdir()
    script = assets / "app.js"
    script.write_text("console.log('desk')", encoding="utf-8")
    monkeypatch.setattr("app.api.app.DESK_BUILD", tmp_path)
    client = TestClient(create_app(_unused_session, auth=None, close_sessions=False))

    plain = client.get("/desk", follow_redirects=False)
    slashed = client.get("/desk/", follow_redirects=False)
    named = client.get("/desk/index.html", follow_redirects=False)
    asset = client.get("/desk/assets/app.js", follow_redirects=False)
    missing = client.get("/desk/foo", follow_redirects=False)

    assert plain.status_code == 200
    assert slashed.status_code == 200
    assert named.status_code == 200
    assert plain.text == slashed.text == named.text
    assert "desk" in slashed.text
    assert "location" not in plain.headers
    assert "location" not in slashed.headers
    assert asset.status_code == 200
    assert asset.text == "console.log('desk')"
    assert missing.status_code == 404


def test_desk_slash_stays_public_when_sign_in_is_on(tmp_path, monkeypatch) -> None:
    (tmp_path / "index.html").write_text("desk", encoding="utf-8")
    monkeypatch.setattr("app.api.app.DESK_BUILD", tmp_path)
    client = TestClient(
        create_app(_unused_session, auth=Authenticator("s" * 40, AuthSettings()), close_sessions=False)
    )
    page = client.get("/desk/", follow_redirects=False)
    private = client.get("/v1/coverage", follow_redirects=False)
    assert page.status_code == 200
    assert page.text == "desk"
    assert private.status_code == 401


def _unused_session():
    raise AssertionError("the desk page does not open a session")

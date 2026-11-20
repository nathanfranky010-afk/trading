from __future__ import annotations

import io
import os
from collections.abc import Iterator
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from app.api.app import create_app
from app.auth import cookies
from app.auth.passwords import check_strength, hash_password, verify_password
from app.auth.service import Authenticator, Locked, Throttle
from app.auth.tokens import PREFIX, new_token, token_hash
from app.config.settings import AuthSettings
from app.core.errors import ConfigError
from app.database.models.auth import ApiToken, User

SECRET = "s" * 40
PASSWORD = "correct horse battery"


def test_password_hash_round_trip() -> None:
    stored = hash_password(PASSWORD)
    assert stored.startswith("scrypt$")
    assert PASSWORD not in stored
    assert verify_password(PASSWORD, stored)
    assert not verify_password(PASSWORD + "x", stored)
    assert not verify_password(PASSWORD, "garbage")
    assert hash_password(PASSWORD) != stored


def test_password_strength() -> None:
    check_strength(PASSWORD)
    with pytest.raises(ValueError):
        check_strength("short")


def test_cookie_round_trip_tamper_and_expiry() -> None:
    claim = cookies.SessionClaim(user_id=7, version=2, expires=1_000)
    value = cookies.sign(claim, SECRET)
    assert cookies.read(value, SECRET, now=999) == claim
    assert cookies.read(value, SECRET, now=1_000) is None
    assert cookies.read(value, "t" * 40, now=999) is None
    body, mac = value.split(".")
    forged = cookies.sign(cookies.SessionClaim(8, 2, 1_000), SECRET).split(".")[0]
    assert cookies.read(f"{forged}.{mac}", SECRET, now=999) is None
    assert cookies.read(None, SECRET, now=0) is None
    assert cookies.read("a.b.c", SECRET, now=0) is None


def test_tokens_store_only_hashes() -> None:
    token, digest = new_token()
    assert token.startswith(PREFIX)
    assert len(digest) == 64 and token not in digest
    assert token_hash(token) == digest


def test_secret_is_required() -> None:
    with pytest.raises(ConfigError):
        Authenticator("short", AuthSettings())


def test_throttle_locks_and_expires() -> None:
    throttle = Throttle(attempts=2, window_seconds=60)
    keys = ["user:a"]
    throttle.fail(keys, 0.0)
    throttle.check(keys, 1.0)
    throttle.fail(keys, 1.0)
    with pytest.raises(Locked):
        throttle.check(keys, 2.0)
    throttle.check(keys, 61.5)


@pytest.fixture
def session() -> Iterator[Session]:
    url = os.environ.get("BTIS_TEST_DATABASE_URL", "")
    if not url:
        pytest.skip("BTIS_TEST_DATABASE_URL is not set")
    if not str(make_url(url).database or "").endswith("_test"):
        pytest.fail("database name must end with _test")
    engine = create_engine(url, poolclass=NullPool)
    try:
        with engine.connect() as connection:
            transaction = connection.begin()
            session = Session(bind=connection, join_transaction_mode="create_savepoint")
            try:
                yield session
            finally:
                session.close()
                transaction.rollback()
    finally:
        engine.dispose()


def _user(session: Session, name: str, role: str) -> User:
    user = User(username=name, password_hash=hash_password(PASSWORD), role=role)
    session.add(user)
    session.flush()
    return user


def _client(session: Session, attempts: int = 5) -> tuple[TestClient, Authenticator]:
    auth = Authenticator(SECRET, AuthSettings(login_attempts=attempts))
    app = create_app(lambda: session, auth=auth, close_sessions=False)
    return TestClient(app, base_url="http://testserver"), auth


def _sign_in(client: TestClient, name: str, password: str = PASSWORD, target: str = "/"):
    return client.post(
        "/login",
        content=f"username={name}&password={password.replace(' ', '+')}&next={target}",
        headers={"content-type": "application/x-www-form-urlencoded"},
        follow_redirects=False,
    )


def test_anonymous_pages_redirect_and_json_gets_401(session: Session) -> None:
    client, _ = _client(session)
    page = client.get("/dashboard?subnet=3", follow_redirects=False)
    assert page.status_code == 303
    assert page.headers["location"] == "/login?next=%2Fdashboard%3Fsubnet%3D3"
    api = client.get("/v1/health", follow_redirects=False)
    assert api.status_code == 401
    assert api.json()["error"]["code"] == "unauthenticated"
    assert api.headers["www-authenticate"].startswith("Bearer")
    assert client.get("/login").status_code == 200


def test_sign_in_sets_cookie_and_signs_out(session: Session) -> None:
    _user(session, "viewer1", "viewer")
    client, _ = _client(session)
    response = _sign_in(client, "viewer1", target="/btss")
    assert response.status_code == 303
    assert response.headers["location"] == "/btss"
    cookie = response.headers["set-cookie"]
    assert cookies.COOKIE_NAME in cookie and "HttpOnly" in cookie and "SameSite=strict" in cookie
    home = client.get("/")
    assert home.status_code == 200
    assert "viewer1 · viewer" in home.text and 'href="/logout"' in home.text
    assert 'href="/admin"' not in home.text
    client.get("/logout", follow_redirects=False)
    assert client.get("/", follow_redirects=False).status_code == 303


def test_wrong_password_and_lockout(session: Session) -> None:
    _user(session, "viewer2", "viewer")
    client, _ = _client(session, attempts=2)
    assert _sign_in(client, "viewer2", "wrong password!!").status_code == 401
    assert _sign_in(client, "nobody", "wrong password!!").status_code == 401
    locked = _sign_in(client, "viewer2")
    assert locked.status_code == 429
    assert cookies.COOKIE_NAME not in locked.headers.get("set-cookie", "")


def test_next_is_kept_on_this_site(session: Session) -> None:
    _user(session, "viewer3", "viewer")
    client, _ = _client(session)
    for target in ("https://evil.example", "//evil.example", "/\\evil.example"):
        assert _sign_in(client, "viewer3", target=target).headers["location"] == "/"


def test_cross_site_sign_in_is_rejected(session: Session) -> None:
    _user(session, "viewer4", "viewer")
    client, _ = _client(session)
    response = client.post(
        "/login",
        content=f"username=viewer4&password={PASSWORD.replace(' ', '+')}",
        headers={"content-type": "application/x-www-form-urlencoded", "origin": "https://evil.example"},
        follow_redirects=False,
    )
    assert response.status_code == 403


def test_viewer_is_kept_out_of_admin_routes(session: Session) -> None:
    _user(session, "viewer5", "viewer")
    client, _ = _client(session)
    _sign_in(client, "viewer5")
    for path in ("/docs", "/openapi.json", "/admin"):
        assert client.get(path, follow_redirects=False).status_code == 403, path
    dashboard = client.get("/dashboard")
    assert dashboard.status_code == 200
    assert "<summary>Pass status</summary>" not in dashboard.text


def test_admin_creates_and_revokes_a_token(session: Session) -> None:
    admin = _user(session, "admin1", "admin")
    client, _ = _client(session)
    _sign_in(client, "admin1")
    assert client.get("/docs").status_code == 200
    page = client.get("/admin")
    assert page.status_code == 200 and "admin1" in page.text
    created = client.post(
        "/admin/tokens",
        content=f"user_id={admin.id}&name=notebook&days=3",
        headers={"content-type": "application/x-www-form-urlencoded"},
    )
    assert created.status_code == 200
    row = session.scalars(select(ApiToken).where(ApiToken.user_id == admin.id)).one()
    token = created.text.split("<code>")[1].split("</code>")[0]
    assert token_hash(token) == row.token_hash
    bearer = TestClient(client.app)
    assert bearer.get("/v1/health", headers={"authorization": f"Bearer {token}"}).status_code != 401
    client.post(f"/admin/tokens/{row.id}/revoke", follow_redirects=False)
    assert bearer.get("/v1/health", headers={"authorization": f"Bearer {token}"}).status_code == 401


def test_bearer_token_rules(session: Session) -> None:
    user = _user(session, "viewer6", "viewer")
    client, _ = _client(session)
    token, digest = new_token()
    session.add(ApiToken(user_id=user.id, name="t", token_hash=digest))
    expired, expired_digest = new_token()
    session.add(
        ApiToken(user_id=user.id, name="old", token_hash=expired_digest, expires_at=datetime.now(timezone.utc) - timedelta(days=1))
    )
    session.flush()
    good = {"authorization": f"Bearer {token}"}
    assert client.get("/v1/health", headers=good).status_code != 401
    assert client.get("/docs", headers=good).status_code == 403
    assert client.get("/v1/health", headers={"authorization": f"Bearer {expired}"}).status_code == 401
    assert client.get("/v1/health", headers={"authorization": "Bearer btis_unknown"}).status_code == 401
    assert client.get("/v1/health", headers={"authorization": "Basic abc"}).status_code == 401
    user.disabled = True
    session.flush()
    assert client.get("/v1/health", headers=good).status_code == 401


def test_password_change_ends_existing_sessions(session: Session) -> None:
    user = _user(session, "viewer7", "viewer")
    client, _ = _client(session)
    _sign_in(client, "viewer7")
    assert client.get("/", follow_redirects=False).status_code == 200
    user.session_version += 1
    session.flush()
    assert client.get("/", follow_redirects=False).status_code == 303


def test_warehouse_api_keeps_health_public() -> None:
    from app.api.service import create_app as create_warehouse

    client = TestClient(create_warehouse(None, auth=Authenticator(SECRET, AuthSettings())))
    assert client.get("/health").status_code != 401
    assert client.get("/docs").status_code == 401
    assert client.get("/v1/subnets").status_code == 401
    without_store = client.get("/v1/subnets", headers={"authorization": "Bearer btis_x"})
    assert without_store.status_code == 503
    assert without_store.json()["error"]["code"] == "not_ready"


def test_warehouse_api_keeps_health_public() -> None:
    from app.api.service import create_app as create_warehouse

    client = TestClient(create_warehouse(None, auth=Authenticator(SECRET, AuthSettings())))
    assert client.get("/health").status_code != 401
    assert client.get("/docs").status_code == 401
    assert client.get("/v1/subnets").status_code == 401
    without_store = client.get("/v1/subnets", headers={"authorization": "Bearer btis_x"})
    assert without_store.status_code == 503
    assert without_store.json()["error"]["code"] == "not_ready"


def test_users_cli_reads_password_from_stdin(session: Session, monkeypatch: pytest.MonkeyPatch) -> None:
    from app.workers import users

    monkeypatch.setattr("sys.stdin", io.StringIO(PASSWORD + "\n"))
    parser = users.build_parser()
    args = parser.parse_args(["add", "Cli_User", "--role", "admin", "--password-stdin"])
    assert users._run(session, args, 90) == 0
    session.flush()
    stored = session.scalars(select(User).where(User.username == "cli_user")).one()
    assert stored.role == "admin" and verify_password(PASSWORD, stored.password_hash)
    monkeypatch.setattr("sys.stdin", io.StringIO("short\n"))
    assert users._run(session, parser.parse_args(["passwd", "cli_user", "--password-stdin"]), 90) == 1
    assert users._run(session, parser.parse_args(["disable", "cli_user"]), 90) == 0
    assert stored.disabled and stored.session_version == 2

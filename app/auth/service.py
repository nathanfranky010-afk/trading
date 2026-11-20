"""Identify callers from a session cookie or a bearer token, and check sign-in attempts."""

from __future__ import annotations

import threading
import time
from collections import defaultdict, deque
from contextvars import ContextVar
from dataclasses import dataclass
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth import cookies
from app.auth.passwords import DUMMY_HASH, verify_password
from app.auth.tokens import PREFIX, token_hash
from app.config.settings import AuthSettings, Settings
from app.core.errors import ConfigError
from app.database.models.auth import ApiToken, User

ADMIN = "admin"
VIEWER = "viewer"


@dataclass(frozen=True)
class Principal:
    user_id: int | None
    username: str
    role: str
    via: str

    @property
    def is_admin(self) -> bool:
        return self.role == ADMIN


# Auth disabled is only reachable by passing auth=None to create_app, which the test suite does.
LOCAL = Principal(user_id=None, username="local", role=ADMIN, via="disabled")
CURRENT: ContextVar[Principal | None] = ContextVar("btis_principal", default=None)


class Locked(Exception):
    def __init__(self, seconds: int) -> None:
        super().__init__(f"locked for {seconds} seconds")
        self.seconds = seconds


class Throttle:
    """Failed sign-ins per username and per client address, in this process."""

    def __init__(self, attempts: int, window_seconds: int) -> None:
        self.attempts = attempts
        self.window = window_seconds
        self._failures: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def check(self, keys: list[str], now: float) -> None:
        with self._lock:
            for key in keys:
                recent = self._prune(key, now)
                if len(recent) >= self.attempts:
                    raise Locked(int(recent[0] + self.window - now) + 1)

    def fail(self, keys: list[str], now: float) -> None:
        with self._lock:
            for key in keys:
                self._prune(key, now).append(now)

    def clear(self, keys: list[str]) -> None:
        with self._lock:
            for key in keys:
                self._failures.pop(key, None)

    def _prune(self, key: str, now: float) -> deque[float]:
        recent = self._failures[key]
        while recent and recent[0] <= now - self.window:
            recent.popleft()
        return recent


class Authenticator:
    def __init__(self, secret: str, policy: AuthSettings) -> None:
        if len(secret) < 32:
            raise ConfigError("BTIS_AUTH_SECRET must be at least 32 characters")
        self._secret = secret
        self.policy = policy
        self.throttle = Throttle(policy.login_attempts, policy.lockout_minutes * 60)

    @classmethod
    def from_settings(cls, settings: Settings) -> Authenticator:
        if not settings.auth_secret:
            raise ConfigError("BTIS_AUTH_SECRET is required: the web apps do not start without sign-in")
        return cls(settings.auth_secret, settings.auth)

    @property
    def session_seconds(self) -> int:
        return self.policy.session_hours * 3600

    def identify(self, session: Session, *, authorization: str | None, cookie: str | None) -> Principal | None:
        if authorization:
            scheme, _, value = authorization.partition(" ")
            if scheme.lower() != "bearer" or not value.strip().startswith(PREFIX):
                return None
            return self._from_token(session, value.strip())
        claim = cookies.read(cookie, self._secret, now=int(time.time()))
        if claim is None:
            return None
        user = session.get(User, claim.user_id)
        if user is None or user.disabled or user.session_version != claim.version:
            return None
        return Principal(user.id, user.username, user.role, "session")

    def sign_in(self, session: Session, username: str, password: str, client: str) -> Principal | None:
        name = username.strip().lower()
        keys = [f"user:{name}", f"addr:{client}"]
        now = time.monotonic()
        self.throttle.check(keys, now)
        user = session.scalars(select(User).where(User.username == name)).first()
        valid = verify_password(password, user.password_hash if user is not None else DUMMY_HASH)
        if user is None or not valid or user.disabled:
            self.throttle.fail(keys, now)
            return None
        self.throttle.clear(keys)
        return Principal(user.id, user.username, user.role, "session")

    def cookie_for(self, session: Session, principal: Principal) -> str:
        user = session.get(User, principal.user_id)
        claim = cookies.SessionClaim(user.id, user.session_version, int(time.time()) + self.session_seconds)
        return cookies.sign(claim, self._secret)

    def _from_token(self, session: Session, token: str) -> Principal | None:
        row = session.scalars(select(ApiToken).where(ApiToken.token_hash == token_hash(token))).first()
        if row is None or row.revoked_at is not None:
            return None
        if row.expires_at is not None and row.expires_at <= datetime.now(timezone.utc):
            return None
        user = session.get(User, row.user_id)
        if user is None or user.disabled:
            return None
        return Principal(user.id, user.username, user.role, "token")

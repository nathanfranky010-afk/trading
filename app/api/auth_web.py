"""Sign-in gate, sign-in pages, and the admin token page for the web apps."""

from __future__ import annotations

import html
from collections.abc import Callable
from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qs, quote

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, Response
from sqlalchemy import select
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from app.api.layout import badge, page, section, state_block, table, text, when
from app.auth.cookies import COOKIE_NAME
from app.auth.service import CURRENT, LOCAL, Authenticator, Locked, Principal
from app.auth.tokens import new_token
from app.database.models.auth import ApiToken, User

ADMIN_PATHS = ("/docs", "/redoc", "/openapi.json", "/admin")
MAX_FORM_BYTES = 8192


def install_auth(
    app: FastAPI,
    auth: Authenticator | None,
    session_factory: Callable[[], Session],
    *,
    close_sessions: bool = True,
    pages: bool,
    public: tuple[str, ...] = (),
) -> None:
    """Every route needs a signed-in user except `public` and the sign-in pages."""
    open_paths = set(public) | ({"/login", "/logout"} if pages else set())

    def scoped(work: Callable[[Session], object]) -> object:
        session = session_factory()
        try:
            return work(session)
        finally:
            if close_sessions:
                session.close()

    def identify(request: Request) -> Principal | None:
        authorization = request.headers.get("authorization")
        cookie = request.cookies.get(COOKIE_NAME)
        if not authorization and not cookie:
            return None
        return scoped(lambda session: auth.identify(session, authorization=authorization, cookie=cookie))

    @app.middleware("http")
    async def gate(request: Request, call_next):
        path = request.url.path
        if auth is None:
            principal: Principal | None = LOCAL
        elif path in open_paths or path in {"/desk", "/favicon.svg"} or path.startswith("/desk/"):
            principal = None
        else:
            try:
                principal = await run_in_threadpool(identify, request)
            except Exception:
                return JSONResponse(
                    {"error": {"code": "not_ready", "message": "The account store could not be read", "details": {}}},
                    status_code=503,
                )
            if principal is None:
                return _unauthenticated(request, pages)
            if path.startswith(ADMIN_PATHS) and not principal.is_admin:
                return _forbidden(request, pages)
        request.state.principal = principal
        marker = CURRENT.set(principal)
        try:
            return await call_next(request)
        finally:
            CURRENT.reset(marker)

    if not pages:
        return

    @app.get("/login", response_class=HTMLResponse)
    async def login_page(request: Request, next: str = "/") -> Response:
        if auth is None:
            return RedirectResponse(_safe_next(next), status_code=303)
        try:
            current = await run_in_threadpool(identify, request)
        except Exception:
            current = None
        if current is not None:
            return RedirectResponse(_safe_next(next), status_code=303)
        return HTMLResponse(_login_document(_safe_next(next)))

    @app.post("/login", response_class=HTMLResponse)
    async def login_submit(request: Request) -> Response:
        if auth is None:
            return RedirectResponse("/", status_code=303)
        if not _same_origin(request):
            return HTMLResponse(_login_document("/", "Sign-in request came from another site."), status_code=403)
        form = await _form(request)
        target = _safe_next(form.get("next", "/"))
        username = form.get("username", "")
        password = form.get("password", "")
        client = request.client.host if request.client else "unknown"
        try:
            principal = await run_in_threadpool(
                lambda: scoped(lambda session: auth.sign_in(session, username, password, client))
            )
        except Locked as locked:
            message = f"Too many failed attempts. Try again in {max(1, locked.seconds // 60)} minutes."
            return HTMLResponse(_login_document(target, message, username), status_code=429)
        if principal is None:
            return HTMLResponse(_login_document(target, "Unknown username or password.", username), status_code=401)
        value = await run_in_threadpool(lambda: scoped(lambda session: auth.cookie_for(session, principal)))
        response = RedirectResponse(target, status_code=303)
        response.set_cookie(
            COOKIE_NAME,
            value,
            max_age=auth.session_seconds,
            httponly=True,
            samesite="strict",
            secure=auth.policy.secure_cookie,
            path="/",
        )
        return response

    @app.get("/logout")
    async def logout() -> Response:
        response = RedirectResponse("/login", status_code=303)
        response.delete_cookie(COOKIE_NAME, path="/")
        return response

    @app.get("/admin", response_class=HTMLResponse)
    def admin_page() -> HTMLResponse:
        return HTMLResponse(scoped(lambda session: _admin_document(session)))

    @app.post("/admin/tokens", response_class=HTMLResponse)
    async def create_token(request: Request) -> HTMLResponse:
        if not _same_origin(request):
            return HTMLResponse(_admin_error("Request came from another site."), status_code=403)
        form = await _form(request)
        days = form.get("days", "")
        name = form.get("name", "").strip()
        if not name or len(name) > 100:
            return HTMLResponse(_admin_error("Token name must be 1-100 characters."), status_code=400)
        if not form.get("user_id", "").isdigit() or (days and not days.isdigit()):
            return HTMLResponse(_admin_error("User and days must be whole numbers."), status_code=400)
        user_id = int(form["user_id"])
        lifetime = int(days) if days else (auth.policy.token_days if auth else 90)

        def write(session: Session) -> tuple[int, str] | str:
            if session.get(User, user_id) is None:
                return "That user does not exist."
            token, digest = new_token()
            row = ApiToken(
                user_id=user_id,
                name=name,
                token_hash=digest,
                expires_at=datetime.now(timezone.utc) + timedelta(days=lifetime),
            )
            session.add(row)
            session.commit()
            return row.id, token

        result = await run_in_threadpool(lambda: scoped(write))
        if isinstance(result, str):
            return HTMLResponse(_admin_error(result), status_code=404)
        token_id, token = result
        shown = section(
            f"Token {token_id} created",
            f"<p><code>{html.escape(token)}</code></p>",
            "Copy it now. Only its hash is stored, so it cannot be shown again. "
            "Send it as the header Authorization: Bearer <token>.",
        )
        return HTMLResponse(await run_in_threadpool(lambda: scoped(lambda session: _admin_document(session, shown))))

    @app.post("/admin/tokens/{token_id}/revoke", response_class=HTMLResponse)
    async def revoke_token(token_id: int, request: Request) -> Response:
        if not _same_origin(request):
            return HTMLResponse(_admin_error("Request came from another site."), status_code=403)

        def write(session: Session) -> bool:
            row = session.get(ApiToken, token_id)
            if row is None:
                return False
            if row.revoked_at is None:
                row.revoked_at = datetime.now(timezone.utc)
                session.commit()
            return True

        if not await run_in_threadpool(lambda: scoped(write)):
            return HTMLResponse(_admin_error(f"Token {token_id} does not exist."), status_code=404)
        return RedirectResponse("/admin", status_code=303)


def _unauthenticated(request: Request, pages: bool) -> Response:
    if _wants_page(request, pages):
        target = request.url.path + (f"?{request.url.query}" if request.url.query else "")
        return RedirectResponse(f"/login?next={quote(target, safe='')}", status_code=303)
    return JSONResponse(
        {"error": {"code": "unauthenticated", "message": "Sign in or send Authorization: Bearer <token>", "details": {}}},
        status_code=401,
        headers={"WWW-Authenticate": 'Bearer realm="btis"'},
    )


def _forbidden(request: Request, pages: bool) -> Response:
    if _wants_page(request, pages):
        return HTMLResponse(
            page("Not allowed", state_block(403, "forbidden", "This page needs the admin role."), active=""),
            status_code=403,
        )
    return JSONResponse(
        {"error": {"code": "forbidden", "message": "This route needs the admin role", "details": {}}},
        status_code=403,
    )


def _wants_page(request: Request, pages: bool) -> bool:
    if not pages or request.headers.get("authorization"):
        return False
    path = request.url.path
    if path.startswith("/v1") or path == "/openapi.json":
        return False
    return "application/json" not in request.headers.get("accept", "")


def _same_origin(request: Request) -> bool:
    origin = request.headers.get("origin")
    if origin is None:
        return True
    return origin == f"{request.url.scheme}://{request.headers.get('host', '')}"


async def _form(request: Request) -> dict[str, str]:
    body = await request.body()
    if len(body) > MAX_FORM_BYTES:
        return {}
    parsed = parse_qs(body.decode("utf-8", errors="replace"), keep_blank_values=True)
    result = {key: values[0] for key, values in parsed.items() if values}
    chosen = [item for item in parsed.get("signal_id", []) if item]
    if chosen:
        result["signal_id"] = chosen[0]
        result["signal_ids"] = "\n".join(chosen)
    return result


def _safe_next(value: str) -> str:
    if not value.startswith("/") or value.startswith("//") or "\\" in value:
        return "/"
    return value


def _login_document(target: str, message: str = "", username: str = "") -> str:
    notice = state_block(401, "unauthenticated", message) if message else ""
    form = (
        f"{notice}"
        '<form class="auth" method="post" action="/login" autocomplete="on">'
        f'<input type="hidden" name="next" value="{html.escape(target)}">'
        f'<label>Username <input name="username" autocomplete="username" required value="{html.escape(username)}"></label>'
        '<label>Password <input name="password" type="password" autocomplete="current-password" required></label>'
        '<button type="submit">Sign in</button>'
        "</form>"
        '<p class="note">Accounts are created with <code>btis-users add</code>.</p>'
    )
    return page("Sign in", form, active="/login")


def _admin_error(message: str) -> str:
    return page("Admin", state_block(400, "invalid_argument", message), active="/admin")


def _admin_document(session: Session, banner: str = "") -> str:
    users = session.scalars(select(User).order_by(User.username)).all()
    names = {user.id: user.username for user in users}
    tokens = session.scalars(select(ApiToken).order_by(ApiToken.id.desc())).all()
    now = datetime.now(timezone.utc)
    user_rows = [
        [
            html.escape(user.username),
            badge(user.role, "ok" if user.role == "admin" else ""),
            badge("disabled", "bad") if user.disabled else badge("active", "ok"),
            when(user.created_at),
        ]
        for user in users
    ]
    token_rows = []
    for token in tokens:
        if token.revoked_at is not None:
            state = badge("revoked", "bad")
        elif token.expires_at is not None and token.expires_at <= now:
            state = badge("expired", "warn")
        else:
            state = badge("active", "ok")
        action = (
            f'<form method="post" action="/admin/tokens/{token.id}/revoke"><button type="submit">Revoke</button></form>'
            if token.revoked_at is None
            else ""
        )
        token_rows.append(
            [text(token.id), html.escape(names.get(token.user_id, "?")), html.escape(token.name), when(token.created_at), when(token.expires_at), state, action]
        )
    options = "".join(f'<option value="{user.id}">{html.escape(user.username)}</option>' for user in users if not user.disabled)
    create = (
        '<form class="filters" method="post" action="/admin/tokens">'
        f'<label>User <select name="user_id">{options}</select></label>'
        '<label>Name <input name="name" required maxlength="100" placeholder="e.g. notebook"></label>'
        '<label>Days valid <input name="days" inputmode="numeric" size="5" placeholder="90"></label>'
        '<button type="submit">Create token</button>'
        "</form>"
    )
    body = (
        banner
        + section("Users", table(["Username", "Role", "State", "Created"], user_rows) or '<p class="muted">No users.</p>',
                  "Add, disable, or reset users with btis-users.")
        + section("API tokens", create + (table(["Id", "User", "Name", "Created", "Expires", "State", ""], token_rows) or '<p class="muted">No tokens.</p>'))
    )
    return page("Admin", body, active="/admin")

"""Manage web accounts and API tokens. Passwords are read from the terminal, never from arguments."""

from __future__ import annotations

import argparse
import getpass
import sys
from datetime import datetime, timedelta, timezone

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from app.auth.passwords import check_strength, hash_password
from app.auth.tokens import new_token
from app.config.loader import load_config, research_database_url
from app.core.errors import ConfigError
from app.database.models.auth import ROLES, ApiToken, User


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="btis-users", description=__doc__)
    parser.add_argument("--config", default=None, help="Path to the YAML config")
    parser.add_argument(
        "--database",
        choices=("research", "main"),
        default="research",
        help="research: BTIS_RESEARCH_DATABASE_URL or BTIS_TEST_DATABASE_URL (default). main: BTIS_DATABASE_URL",
    )
    commands = parser.add_subparsers(dest="command", required=True)

    add = commands.add_parser("add", help="Create a user")
    add.add_argument("username")
    add.add_argument("--role", choices=ROLES, default="viewer")
    add.add_argument("--password-stdin", action="store_true", help="Read the password from one stdin line")

    passwd = commands.add_parser("passwd", help="Set a new password and sign out the user's sessions")
    passwd.add_argument("username")
    passwd.add_argument("--password-stdin", action="store_true")

    role = commands.add_parser("role", help="Change a user's role")
    role.add_argument("username")
    role.add_argument("role", choices=ROLES)

    for name, text in (
        ("disable", "Block sign-in and tokens, and sign out sessions"),
        ("enable", "Allow sign-in again"),
        ("signout", "Sign out every session of the user"),
        ("remove", "Delete the user and their tokens"),
    ):
        commands.add_parser(name, help=text).add_argument("username")

    commands.add_parser("list", help="List users")

    token = commands.add_parser("token", help="API tokens").add_subparsers(dest="token_command", required=True)
    create = token.add_parser("create", help="Create a token and print it once")
    create.add_argument("username")
    create.add_argument("--name", required=True)
    create.add_argument("--days", type=int, default=None, help="Lifetime in days (default auth.token_days)")
    token.add_parser("list", help="List tokens")
    revoke = token.add_parser("revoke", help="Revoke a token")
    revoke.add_argument("token_id", type=int)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        settings = load_config(args.config, require_database=args.database == "main")
        url = settings.database_url if args.database == "main" else research_database_url()
    except ConfigError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    engine = create_engine(url, poolclass=NullPool)
    try:
        with Session(engine) as session:
            code = _run(session, args, settings.auth.token_days)
            if code == 0:
                session.commit()
            return code
    finally:
        engine.dispose()


def _run(session: Session, args: argparse.Namespace, token_days: int) -> int:
    if args.command == "list":
        for user in session.scalars(select(User).order_by(User.username)):
            state = "disabled" if user.disabled else "active"
            print(f"{user.username}\t{user.role}\t{state}\t{user.created_at:%Y-%m-%d %H:%M}")
        return 0
    if args.command == "token":
        return _token(session, args, token_days)
    name = args.username.strip().lower()
    user = session.scalars(select(User).where(User.username == name)).first()
    if args.command == "add":
        if user is not None:
            return _fail(f"user {name} already exists")
        if not 3 <= len(name) <= 64:
            return _fail("username must be 3-64 characters")
        password = _password(args.password_stdin)
        if password is None:
            return 1
        session.add(User(username=name, password_hash=hash_password(password), role=args.role))
        print(f"added {name} ({args.role})")
        return 0
    if user is None:
        return _fail(f"no user {name}")
    if args.command == "passwd":
        password = _password(args.password_stdin)
        if password is None:
            return 1
        user.password_hash = hash_password(password)
        user.session_version += 1
    elif args.command == "role":
        user.role = args.role
        user.session_version += 1
    elif args.command == "disable":
        user.disabled = True
        user.session_version += 1
    elif args.command == "enable":
        user.disabled = False
    elif args.command == "signout":
        user.session_version += 1
    elif args.command == "remove":
        session.delete(user)
    print(f"{args.command}: {name}")
    return 0


def _token(session: Session, args: argparse.Namespace, token_days: int) -> int:
    if args.token_command == "list":
        names = {user.id: user.username for user in session.scalars(select(User))}
        now = datetime.now(timezone.utc)
        for row in session.scalars(select(ApiToken).order_by(ApiToken.id)):
            if row.revoked_at is not None:
                state = "revoked"
            elif row.expires_at is not None and row.expires_at <= now:
                state = "expired"
            else:
                state = "active"
            expires = "never" if row.expires_at is None else f"{row.expires_at:%Y-%m-%d}"
            print(f"{row.id}\t{names.get(row.user_id, '?')}\t{row.name}\t{state}\texpires {expires}")
        return 0
    if args.token_command == "revoke":
        row = session.get(ApiToken, args.token_id)
        if row is None:
            return _fail(f"no token {args.token_id}")
        row.revoked_at = row.revoked_at or datetime.now(timezone.utc)
        print(f"revoked token {row.id}")
        return 0
    name = args.username.strip().lower()
    user = session.scalars(select(User).where(User.username == name)).first()
    if user is None:
        return _fail(f"no user {name}")
    days = token_days if args.days is None else args.days
    if days < 1:
        return _fail("--days must be >= 1")
    token, digest = new_token()
    session.add(ApiToken(user_id=user.id, name=args.name, token_hash=digest, expires_at=datetime.now(timezone.utc) + timedelta(days=days)))
    print(token)
    print(f"Token for {name}, valid {days} days. It is shown only once.", file=sys.stderr)
    return 0


def _password(from_stdin: bool) -> str | None:
    if from_stdin:
        password = sys.stdin.readline().rstrip("\n")
    else:
        password = getpass.getpass("Password: ")
        if getpass.getpass("Repeat password: ") != password:
            _fail("passwords differ")
            return None
    try:
        check_strength(password)
    except ValueError as exc:
        _fail(str(exc))
        return None
    return password


def _fail(message: str) -> int:
    print(f"error: {message}", file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

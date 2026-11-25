"""Admit one paper simulation. This does not arm an account, approve risk, sign, or broadcast."""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy.orm import Session

from app.core.errors import ConfigError
from app.database.models import WalletAddress
from app.database.models.btps import PaperAccount

MODES = frozenset({"HISTORICAL_REPLAY", "REALTIME_PAPER"})
_BASE58 = frozenset("123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz")


@dataclass(frozen=True)
class PaperAuthorization:
    mode: str
    account_id: int
    run_id: str
    execution_enabled: bool = False

    def __post_init__(self) -> None:
        if self.execution_enabled:
            raise ConfigError("execution_disabled")
        if self.mode not in MODES:
            raise ConfigError("mode")


def authorize(session: Session, mode: str, account_id: int, run_id: str) -> PaperAuthorization:
    """Record the simulation mode and run on an existing virtual account."""
    if mode not in MODES:
        raise ConfigError("mode")
    identity = run_id.strip()
    if not identity or rejected_identifier(identity):
        raise ConfigError("run_id")
    account = session.get(PaperAccount, account_id)
    if account is None:
        raise ConfigError("missing_account")
    if account.execution_enabled:
        raise ConfigError("execution_disabled")
    if rejected_identifier(account.name) or _stored_wallet(session, account.name):
        raise ConfigError("wallet")
    if _stored_wallet(session, identity):
        raise ConfigError("run_id")
    account.mode = mode
    account.run_id = identity
    session.flush()
    return PaperAuthorization(mode, account.id, identity, False)


def rejected_identifier(value: str) -> bool:
    """A chain address, a secret, or a URL is not a paper name."""
    if "://" in value:
        return True
    lowered = value.lower()
    if any(word in lowered for word in ("mnemonic", "private", "seed")):
        return True
    body = value[2:] if lowered.startswith("0x") else value
    if len(body) >= 64 and all(character in "0123456789abcdefABCDEF" for character in body):
        return True
    return len(value) in {47, 48} and value.startswith("5") and all(character in _BASE58 for character in value)


def _stored_wallet(session: Session, value: str) -> bool:
    return session.get(WalletAddress, value) is not None

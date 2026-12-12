"""One virtual TAO account. Balances are replayed from the journal. Nothing is signed."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.backtesting.accounting.ledger import Ledger
from app.core.errors import ConfigError
from app.database.models import WalletAddress
from app.database.models.base import whole_rao
from app.database.models.btps import PaperAccount, PaperEntry, PaperLeg, PaperReservation, PaperWorker
from app.database.models.btss import StrategySignal
from app.paper.boundary import rejected_identifier

STATEMENT = "Simulated paper account. Not a blockchain transaction."
OPENING = "opening"


@dataclass(frozen=True)
class AccountSnapshot:
    account_id: int
    name: str
    tao_rao: int
    reserved_rao: int
    available_rao: int
    alpha_rao: dict[int, int]
    realized_tao_rao: int
    equity_tao_rao: int | None
    execution_enabled: bool


def open_account(session: Session, name: str, initial_tao_rao: int, opened_at: datetime) -> AccountSnapshot:
    """Open an account with one TAO deposit. The same name and amount returns the stored account."""
    initial_tao_rao = _whole(initial_tao_rao)
    if not name or not initial_tao_rao:
        raise ConfigError("amount must be positive")
    if rejected_identifier(name) or session.get(WalletAddress, name) is not None:
        raise ConfigError("wallet")
    existing = session.scalar(select(PaperAccount).where(PaperAccount.name == name))
    if existing is not None:
        if int(existing.initial_tao_rao) != initial_tao_rao:
            raise ConfigError("duplicate_ref")
        return snapshot(session, existing.id)
    account = PaperAccount(
        name=name,
        opened_at=opened_at,
        initial_tao_rao=initial_tao_rao,
        statement=STATEMENT,
        execution_enabled=False,
    )
    try:
        with session.begin_nested():
            session.add(account)
            session.flush()
    except IntegrityError:
        existing = session.scalar(select(PaperAccount).where(PaperAccount.name == name))
        if existing is None or int(existing.initial_tao_rao) != initial_tao_rao:
            raise ConfigError("duplicate_ref")
        return snapshot(session, existing.id)
    return _append(session, account.id, OPENING, "deposit", None, initial_tao_rao, None)


def deposit(session: Session, account_id: int, ref: str, tao_rao: int) -> AccountSnapshot:
    return _append(session, account_id, ref, "deposit", None, tao_rao, None)


def withdraw(session: Session, account_id: int, ref: str, tao_rao: int) -> AccountSnapshot:
    return _append(session, account_id, ref, "withdraw", None, tao_rao, None)


def post_buy(session: Session, account_id: int, ref: str, lifecycle_id: int, gross_tao_rao: int, alpha_out_rao: int) -> AccountSnapshot:
    """Gross TAO includes the fee. This does not read a signal."""
    return _append(session, account_id, ref, "buy", lifecycle_id, gross_tao_rao, alpha_out_rao)


def post_sell(session: Session, account_id: int, ref: str, lifecycle_id: int, gross_alpha_rao: int, tao_out_rao: int) -> AccountSnapshot:
    """Gross alpha includes the fee. Proceeds are the supplied TAO output only."""
    return _append(session, account_id, ref, "sell", lifecycle_id, tao_out_rao, gross_alpha_rao)


def account_state(session: Session, account_id: int) -> str:
    """CONFIGURED until the worker is armed. Pause and stop refuse new fills."""
    row = session.get(PaperWorker, account_id)
    if row is None:
        return "CONFIGURED"
    if row.status == "running":
        return "ARMED"
    if row.status == "paused":
        return "PAUSED"
    return "STOPPED"


def snapshot(session: Session, account_id: int, spots_rao: dict[int, int | None] | None = None) -> AccountSnapshot:
    account = _account(session, account_id)
    book = _replay(session, account_id)
    equity = None if spots_rao is None else book.equity_tao_rao(spots_rao)
    # A BUY reservation is TAO rao. A SELL or REDUCE stores alpha rao and does not reduce cash.
    exit_signals = select(StrategySignal.signal_id).where(StrategySignal.action.in_(("SELL", "REDUCE")))
    reserved = int(
        session.scalar(
            select(func.coalesce(func.sum(PaperReservation.permitted_rao), 0)).where(
                PaperReservation.account_id == account_id,
                PaperReservation.released_at.is_(None),
                PaperReservation.signal_id.notin_(exit_signals),
            )
        )
        or 0
    )
    return AccountSnapshot(
        account_id=account.id,
        name=account.name,
        tao_rao=book.tao_balance(),
        reserved_rao=reserved,
        available_rao=book.tao_balance() - reserved,
        alpha_rao={lifecycle_id: amount for lifecycle_id, amount in book._alpha.items() if amount},
        realized_tao_rao=book.realized_tao_rao,
        equity_tao_rao=equity,
        execution_enabled=False,
    )


def lock_account_for_posting(session: Session, account_id: int) -> PaperAccount | None:
    """Serialize cash and reservation writers; a stale PostgreSQL snapshot must retry.

    SELECT FOR UPDATE alone doesn't invalidate a concurrent snapshot of the
    child journal tables. An actual row version does, without altering history.
    """
    return session.scalar(
        update(PaperAccount).where(PaperAccount.id == account_id)
        .values(statement=PaperAccount.statement).returning(PaperAccount)
        .execution_options(populate_existing=True, synchronize_session=False)
    )


def _append(
    session: Session,
    account_id: int,
    ref: str,
    kind: str,
    lifecycle_id: int | None,
    tao_rao: int | None,
    alpha_rao: int | None,
) -> AccountSnapshot:
    tao_rao, alpha_rao = _whole(tao_rao), _whole(alpha_rao)
    if lock_account_for_posting(session, account_id) is None:
        raise ConfigError("missing_account")
    existing = session.scalar(select(PaperEntry).where(PaperEntry.account_id == account_id, PaperEntry.ref == ref))
    if existing is not None:
        if not _same(existing, kind, lifecycle_id, tao_rao, alpha_rao):
            raise ConfigError("duplicate_ref")
        return snapshot(session, account_id)
    book = _replay(session, account_id)
    before = len(book.legs)
    _apply(book, ref, kind, lifecycle_id, tao_rao, alpha_rao)
    book.reconcile()
    entry = PaperEntry(
        account_id=account_id,
        ref=ref,
        kind=kind,
        lifecycle_id=lifecycle_id,
        tao_rao=tao_rao,
        alpha_rao=alpha_rao,
    )
    session.add(entry)
    session.flush()
    for leg in book.legs[before:]:
        session.add(
            PaperLeg(
                account_id=account_id,
                entry_id=entry.id,
                ref=leg.ref,
                asset=leg.asset,
                lifecycle_id=leg.lifecycle_id,
                debit_rao=leg.debit_rao,
                credit_rao=leg.credit_rao,
            )
        )
    session.flush()
    return snapshot(session, account_id)


def _apply(book: Ledger, ref: str, kind: str, lifecycle_id: int | None, tao_rao: int | None, alpha_rao: int | None) -> None:
    if kind == "deposit":
        book.deposit(ref, tao_rao or 0)
    elif kind == "withdraw":
        book.withdraw(ref, tao_rao or 0)
    elif kind == "buy":
        book.post_buy(ref, lifecycle_id or 0, tao_rao or 0, alpha_rao or 0)
    elif kind == "sell":
        book.post_sell(ref, lifecycle_id or 0, alpha_rao or 0, tao_rao or 0)
    else:
        raise ConfigError("unknown asset")


def _replay(session: Session, account_id: int) -> Ledger:
    book = Ledger()
    rows = session.scalars(select(PaperEntry).where(PaperEntry.account_id == account_id).order_by(PaperEntry.id)).all()
    for row in rows:
        _apply(book, row.ref, row.kind, row.lifecycle_id, _whole(row.tao_rao), _whole(row.alpha_rao))
    book.reconcile()
    stored = session.scalars(select(PaperLeg).where(PaperLeg.account_id == account_id).order_by(PaperLeg.id)).all()
    if len(stored) != len(book.legs):
        raise ConfigError("tao balance does not match the legs")
    return book


def _same(row: PaperEntry, kind: str, lifecycle_id: int | None, tao_rao: int | None, alpha_rao: int | None) -> bool:
    return (
        row.kind == kind
        and row.lifecycle_id == lifecycle_id
        and _whole(row.tao_rao) == tao_rao
        and _whole(row.alpha_rao) == alpha_rao
    )


def _account(session: Session, account_id: int) -> PaperAccount:
    account = session.get(PaperAccount, account_id)
    if account is None:
        raise ConfigError("missing_account")
    return account


def _whole(value: object) -> int | None:
    if value is None:
        return None
    result = whole_rao(value)
    if result is None:
        raise ConfigError("expected nonnegative whole rao")
    return result

"""Execution clock for delayed real-time paper signals. Never changes the stored signal."""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass, replace
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.analytics.liquidity import MODEL_VERSION
from app.blockchain.spec_gate import spec_status
from app.database.models import Block, LiquidityEstimate, SubnetLifecycle
from app.database.models.base import whole_rao
from app.database.models.btps import PaperAccount
from app.database.models.btss import SignalHistory, StrategyRun, StrategySignal
from app.paper.features import observed_spots
from app.strategy.validation import latest_review

CLOCK_VERSION = "paper-forward-quote-v1"
QUOTE_WINDOW = timedelta(seconds=12)
# How far the stored head may lag wall clock before stored_head_lags is true.
# Quote acceptance uses quote_block_tolerance and max_fill_age instead.
HEAD_LAG_BLOCKS = 2
# A delayed fill may use the stored head or a header this many blocks earlier,
# and the header must still be inside max_fill_age. BTIS_PAPER_QUOTE_BLOCK_TOLERANCE overrides it.
DEFAULT_QUOTE_BLOCK_TOLERANCE = 10
MAX_FILL_AGE_SECONDS = 120
EXECUTION_WAIT_SECONDS = 600
log = logging.getLogger("btis.paper.pricing")
_execution_waits: dict[tuple[int, str], datetime] = {}


@dataclass(frozen=True)
class ExecutionPin:
    """Market inputs at execution, separate from the immutable strategy observation."""

    signal_id: str
    action: str
    lifecycle_id: int
    netuid: int
    source_block: int
    published_at: datetime
    validated_at: datetime
    approved_at: datetime
    available_at: datetime
    as_of_block: int
    as_of: datetime
    block_hash: str
    reference_price_rao: int | None
    observed_at: datetime
    deadline: datetime

    @property
    def delayed(self) -> bool:
        return self.as_of_block != self.source_block

    def accepts_capture(self, captured: datetime | None) -> bool:
        return (captured is not None and captured.utcoffset() is not None
                and self.as_of <= captured <= self.observed_at and captured < self.deadline)

    def accepts(self, quote: LiquidityEstimate | None) -> bool:
        return (
            quote is not None and quote.model_version == MODEL_VERSION
            and quote.block_number == self.as_of_block and self.accepts_capture(quote.quoted_at)
        )

    def accepts_buy_receipt(self, receipt: dict, permitted: int) -> bool:
        """A previously stored risk decision must meet the same clock and amount checks as a new one."""
        captured = receipt.get("quoted_at")
        try:
            moment = datetime.fromisoformat(captured) if isinstance(captured, str) else None
        except ValueError:
            return False
        return (self.accepts_capture(moment) and receipt.get("model") == MODEL_VERSION
                and receipt.get("block") == self.as_of_block and receipt.get("lifecycle_id") == self.lifecycle_id
                and receipt.get("direction") == "tao_to_alpha" and receipt.get("stale") is False
                and whole_rao(receipt.get("size_rao")) == permitted and bool(whole_rao(receipt.get("output_rao")))
                and whole_rao(receipt.get("fee_rao")) is not None)

    def evidence(self, quoted_at: str, admitted_at: datetime) -> dict:
        return {
            "clock": CLOCK_VERSION, "signal_block": self.source_block, "published_at": self.published_at.isoformat(),
            "validated_at": self.validated_at.isoformat(), "approved_at": self.approved_at.isoformat(),
            "available_at": self.available_at.isoformat(), "deadline": self.deadline.isoformat(),
            "fill_block": self.as_of_block, "block_hash": self.block_hash, "block_time": self.as_of.isoformat(),
            "quote_model": MODEL_VERSION, "quoted_at": quoted_at, "admitted_at": admitted_at.isoformat(),
        }


Market = StrategySignal | ExecutionPin
PENDING = frozenset({"awaiting_execution_block", "awaiting_execution_quote"})


def planned_markets(session: Session, account: PaperAccount, signals: list[StrategySignal],
                    max_spot_age: int) -> dict[str, ExecutionPin | None]:
    """Price validated signals only. A missing/pending pin must not fall back to the source block."""
    observed_at = utc_now()
    result = {}
    for signal in signals:
        if signal.validation_status == "VALIDATED" and signal.signal_id not in result:
            pin, _ = execution_market(session, account, signal, observed_at=observed_at, max_spot_age=max_spot_age)
            result[signal.signal_id] = pin
    return result


def execution_market(
    session: Session, account: PaperAccount, signal: StrategySignal, *, observed_at: datetime, max_spot_age: int,
) -> tuple[ExecutionPin | None, str | None]:
    """Pin by time, before looking for a price. A missing quote cannot move the pin.

    A synchronous observation, evaluation and approval at exactly the source header
    can use a provably contemporaneous quote there. A delayed decision uses the
    newest stored header at or after that decision and at or before paper's
    observation. It does not reuse the signal block. The caller has already
    checked validation/approval; missing clock evidence fails closed.
    """
    run = session.get(StrategyRun, signal.run_id)
    source = session.get(Block, signal.as_of_block)
    if run is None or run.status != "completed" or run.version_id != signal.version_id or source is None:
        return None, "missing_signal_clock"
    activation = session.scalar(select(func.max(SignalHistory.effective_at)).where(
        SignalHistory.signal_id == signal.signal_id, SignalHistory.state == "ACTIVE",
    ))
    if activation is None:
        return None, "missing_validation_clock"
    review = latest_review(session, signal.version_id)
    if (review is None or review.status != "APPROVED") and signal.action in {"SELL", "REDUCE"}:
        from app.paper.policy_validate import opening_version_id

        opener = opening_version_id(session, account.id, signal.lifecycle_id)
        review = latest_review(session, opener) if opener is not None else None
    if review is None or review.status != "APPROVED":
        return None, "unapproved_strategy"
    ready = max(signal.as_of, source.block_time, run.evaluated_at, activation, review.reviewed_at, account.opened_at)
    if ready > observed_at:
        return None, "signal_not_available"
    if signal.expires_at is None or observed_at >= signal.expires_at:
        return None, "missing_expiry" if signal.expires_at is None else "stale"
    if not spec_status(source.spec_version).supported:
        return None, "unsupported_spec"
    header = source
    delayed = ready > source.block_time
    if delayed:
        header = session.scalar(select(Block).where(
            Block.block_time >= ready, Block.block_time <= observed_at,
            Block.block_number > signal.as_of_block,
        ).order_by(Block.block_time.desc(), Block.block_number.desc()).limit(1))
        if header is None:
            return None, "awaiting_execution_block"
        if observed_at - header.block_time > max_fill_age():
            return None, "awaiting_execution_block"
        parent = session.get(Block, header.block_number - 1)
        if parent is None or parent.block_hash != header.parent_hash or parent.block_time >= header.block_time:
            return None, "execution_block_gap"
    if not spec_status(header.spec_version).supported:
        return None, "unsupported_spec"
    life = session.get(SubnetLifecycle, signal.lifecycle_id)
    if (life is None or life.netuid != signal.netuid or life.market_kind != "alpha_amm"
            or max(life.first_seen_block, life.registered_at_block) > header.block_number
            or (life.ended_block is not None and life.ended_block <= header.block_number)):
        return None, "inactive_lifecycle"
    next_header = session.get(Block, header.block_number + 1)
    if delayed:
        # Finalized blocks are stored tens of seconds after they are produced.
        # The two-block cap against the stored head is the freshness bound.
        deadline = signal.expires_at
    else:
        deadline = min(header.block_time + QUOTE_WINDOW, signal.expires_at)
        if next_header is not None and next_header.block_time > header.block_time:
            deadline = min(deadline, next_header.block_time)
    if header is not source and next_header is not None and next_header.block_time <= observed_at:
        if next_header.parent_hash != header.block_hash or next_header.block_time <= header.block_time:
            return None, "execution_block_gap"
    if observed_at >= deadline:
        return None, "missed_execution_window"
    price = whole_rao(signal.reference_price_rao) if header is source else None
    if header is not source and signal.action in {"SELL", "REDUCE"}:
        spots = observed_spots(session, {life.id}, header.block_number, max_spot_age)
        _, price = spots.get(life.id, (None, None))
    return ExecutionPin(
        signal.signal_id, signal.action, life.id, life.netuid, signal.as_of_block,
        run.evaluated_at, activation, review.reviewed_at, ready, header.block_number, header.block_time,
        header.block_hash, price, observed_at, deadline,
    ), None


def fresh_span() -> timedelta:
    return QUOTE_WINDOW * (HEAD_LAG_BLOCKS + 1)


def quote_block_tolerance() -> int:
    """Blocks behind the stored head a delayed fill may use. Default 10."""
    return _env_seconds("BTIS_PAPER_QUOTE_BLOCK_TOLERANCE", DEFAULT_QUOTE_BLOCK_TOLERANCE)


def _env_seconds(name: str, default: int) -> int:
    raw = os.environ.get(name)
    if raw is None or raw.strip() == "":
        return default
    try:
        value = int(raw.strip())
    except ValueError:
        log.warning("%s=%r is not an integer; using %s", name, raw, default)
        return default
    if value < 0:
        log.warning("%s=%s is negative; using %s", name, value, default)
        return default
    return value


def max_fill_age() -> timedelta:
    """How old a delayed fill block may be. ``BTIS_PAPER_MAX_FILL_AGE_SECONDS`` overrides 120."""
    return timedelta(seconds=_env_seconds("BTIS_PAPER_MAX_FILL_AGE_SECONDS", MAX_FILL_AGE_SECONDS))


def execution_wait() -> timedelta:
    """How long an execution wait may hold the queue. ``BTIS_PAPER_EXECUTION_WAIT_SECONDS`` overrides 600."""
    return timedelta(seconds=_env_seconds("BTIS_PAPER_EXECUTION_WAIT_SECONDS", EXECUTION_WAIT_SECONDS))


def clear_execution_waits() -> None:
    _execution_waits.clear()


def execution_wait_expired(account_id: int, signal_id: str, now: datetime) -> bool:
    """True once this signal has been waiting longer than the bound. The first call starts the clock."""
    key = (int(account_id), signal_id)
    started = _execution_waits.get(key)
    if started is None:
        _execution_waits[key] = now
        return False
    if now - started >= execution_wait():
        _execution_waits.pop(key, None)
        return True
    return False


def stored_head_lags(session: Session, observed_at: datetime) -> bool:
    """True when the newest stored header is at least two block-intervals behind wall clock.

    The live collector keeps finalized blocks, so the stored head is normally this old
    before a quote is fetched. That lag is not a missed fill.
    """
    head = session.scalars(
        select(Block)
        .where(Block.block_time <= observed_at)
        .order_by(Block.block_time.desc(), Block.block_number.desc())
        .limit(1)
    ).first()
    if head is None:
        return False
    return observed_at - head.block_time >= fresh_span()


def within_stored_head(session: Session, block_number: int, observed_at: datetime) -> bool:
    """True when `block_number` is the stored head, or behind it inside the age and block bounds."""
    head = session.scalars(
        select(Block)
        .where(Block.block_time <= observed_at)
        .order_by(Block.block_time.desc(), Block.block_number.desc())
        .limit(1)
    ).first()
    if head is None:
        return False
    distance = int(head.block_number) - int(block_number)
    if distance < 0 or distance > quote_block_tolerance():
        return False
    header = head if int(head.block_number) == int(block_number) else session.get(Block, int(block_number))
    if header is None or header.block_time > observed_at:
        return False
    return observed_at - header.block_time <= max_fill_age()


def admits(session: Session, pin: ExecutionPin, admitted_at: datetime) -> bool:
    """The admission is still inside the pin, and a delayed pin is inside the fill-age bound."""
    if admitted_at < pin.observed_at or admitted_at >= pin.deadline:
        return False
    if not pin.delayed:
        return True
    return within_stored_head(session, pin.as_of_block, admitted_at)


def _chain_intact(session: Session, header: Block, observed_at: datetime) -> bool:
    """The header's parent link is intact, and so is the next header when that header is already visible."""
    parent = session.get(Block, int(header.block_number) - 1)
    if parent is None or parent.block_hash != header.parent_hash or parent.block_time >= header.block_time:
        return False
    nxt = session.get(Block, int(header.block_number) + 1)
    if nxt is not None and nxt.block_time <= observed_at:
        if nxt.parent_hash != header.block_hash or nxt.block_time <= header.block_time:
            return False
    return True


def _buy_quote(session: Session, pin: ExecutionPin, header: Block, size_rao: int) -> LiquidityEstimate | None:
    return session.scalars(
        select(LiquidityEstimate).where(
            LiquidityEstimate.lifecycle_id == pin.lifecycle_id,
            LiquidityEstimate.block_number == header.block_number,
            LiquidityEstimate.direction == "tao_to_alpha",
            LiquidityEstimate.size_rao == int(size_rao),
            LiquidityEstimate.model_version == MODEL_VERSION,
            LiquidityEstimate.stale.is_(False),
        ).limit(1)
    ).first()


def align_buy_to_stored_quote(session: Session, pin: ExecutionPin, size_at) -> ExecutionPin:
    """Move a delayed capital buy to the newest header whose own size has a stored quote.

    ``size_at(header)`` is the purchase size at that header. The head pin is unchanged
    when no header inside the age bound has a quote of its own size.
    """
    if pin.action != "BUY" or not pin.delayed:
        return pin
    start = int(pin.as_of_block)
    headers = session.scalars(
        select(Block)
        .where(
            Block.block_number <= start,
            Block.block_number >= start - quote_block_tolerance(),
        )
        .order_by(Block.block_number.desc())
    ).all()
    for header in headers:
        if header.block_time < pin.available_at or header.block_time > pin.observed_at:
            continue
        if pin.observed_at - header.block_time > max_fill_age():
            continue
        if not _chain_intact(session, header, pin.observed_at):
            continue
        size = size_at(header)
        if size is None or int(size) <= 0:
            continue
        quote = _buy_quote(session, pin, header, int(size))
        if quote is None or quote.quoted_at is None or quote.quoted_at < pin.available_at:
            continue
        if not _captured_on_header(pin, header, quote.quoted_at):
            continue
        if int(header.block_number) == start:
            return pin
        return replace(
            pin,
            as_of_block=int(header.block_number),
            as_of=header.block_time,
            block_hash=header.block_hash,
        )
    return pin


def prefer_stored_quote(session: Session, pin: ExecutionPin, *, max_spot_age: int, size_rao: int | None = None) -> ExecutionPin:
    """Use a stored quote of this order size on the head, or an earlier header inside the fill-age bound.

    The newest matching size wins. A different size cannot move the pin. A quote captured
    before its header, or before the decision, is ignored. A missing quote leaves the head
    pin unchanged so the collector can fetch that block.
    """
    direction = {"BUY": "tao_to_alpha", "SELL": "alpha_to_tao", "REDUCE": "alpha_to_tao"}.get(pin.action)
    if direction is None or not pin.delayed or size_rao is None or int(size_rao) <= 0:
        return pin
    for offset in range(quote_block_tolerance() + 1):
        header = session.get(Block, pin.as_of_block - offset)
        if header is None or header.block_time < pin.available_at:
            continue
        if pin.observed_at - header.block_time > max_fill_age():
            continue
        quote = session.scalars(
            select(LiquidityEstimate).where(
                LiquidityEstimate.lifecycle_id == pin.lifecycle_id,
                LiquidityEstimate.block_number == header.block_number,
                LiquidityEstimate.direction == direction,
                LiquidityEstimate.size_rao == int(size_rao),
                LiquidityEstimate.model_version == MODEL_VERSION,
                LiquidityEstimate.stale.is_(False),
            ).limit(1)
        ).first()
        if quote is None or not _captured_on_header(pin, header, quote.quoted_at):
            continue
        if header.block_number == pin.as_of_block:
            return pin
        price = pin.reference_price_rao
        if pin.action in {"SELL", "REDUCE"}:
            spots = observed_spots(session, {pin.lifecycle_id}, header.block_number, max_spot_age)
            _, spot = spots.get(pin.lifecycle_id, (None, None))
            if spot is not None:
                price = spot
        return replace(
            pin,
            as_of_block=header.block_number,
            as_of=header.block_time,
            block_hash=header.block_hash,
            reference_price_rao=price,
            deadline=pin.deadline,
        )
    return pin


def _captured_on_header(pin: ExecutionPin, header: Block, captured: datetime | None) -> bool:
    return (
        captured is not None and captured.utcoffset() is not None
        and header.block_time <= captured <= pin.observed_at and captured < pin.deadline
    )


def utc_now() -> datetime:
    return datetime.now(timezone.utc)

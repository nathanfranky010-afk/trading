"""Signal history is append-only. A repeated key does not add a second row."""

from datetime import datetime, timedelta, timezone
from decimal import Decimal

from app.strategy.contracts import MarketSnapshot, PortfolioSnapshot, StrategyContext, StrategyDecision, SubnetIdentity
from app.strategy.lifecycle import SignalBook, net_reward_risk, reward_risk

WHEN = datetime(2026, 11, 19, tzinfo=timezone.utc)


def _context(block: int, held: int | None) -> StrategyContext:
    identity = SubnetIdentity(
        lifecycle_id=1,
        netuid=1,
        mechanism=1,
        market_kind="alpha_amm",
        registered_at_block=1,
        ended_block=None,
        network="finney",
        spec_version=491,
        block_number=block,
        block_hash=None,
        event_time=WHEN,
        available_at=None,
        observed_at=WHEN,
        quality="complete",
    )
    return StrategyContext(
        identity=identity,
        market=MarketSnapshot(
            lifecycle_id=1,
            block_number=block,
            block_hash=None,
            event_time=WHEN,
            available_at=None,
            observed_at=WHEN,
            source_id="lifecycle",
            tao_reserve_rao=10,
            alpha_reserve_rao=20,
            spot_price_rao=None,
            fee_rate=None,
            quality="incomplete",
        ),
        features=(),
        quotes=(),
        portfolio=PortfolioSnapshot(
            synthetic=True,
            observed=held is not None,
            alpha_rao_by_lifecycle=None if held is None else {1: held},
        ),
        as_of_block=block,
        as_of=WHEN,
        config_hash="config",
        input_version="v0",
    )


def _decision(action: str) -> StrategyDecision:
    return StrategyDecision(action=action, reasons=(action.lower(),), factors=(), blocked_reason=None)  # type: ignore[arg-type]


def test_lifecycle_restart_expiry_and_risk() -> None:
    book = SignalBook()
    opened = book.submit(
        "momentum",
        "0",
        _context(5, 4),
        _decision("BUY"),
        effective_at=WHEN,
        expires_at=WHEN + timedelta(hours=1),
        entry_rao=Decimal(20),
        stop_rao=Decimal(10),
        target_rao=Decimal(30),
        cost_rao=Decimal(0),
    )
    assert opened.tracked is not None
    assert opened.tracked.gross_reward_risk == Decimal(1)
    assert opened.tracked.net_reward_risk == Decimal(1)
    assert reward_risk(Decimal(10), Decimal(20), Decimal(5)) is None
    assert net_reward_risk(Decimal(30), Decimal(20), Decimal(10), None) is None
    assert net_reward_risk(Decimal(30), Decimal(20), Decimal(10), Decimal(15)) is None
    active = book.activate(opened.tracked.signal.signal_id, WHEN)
    assert active.state == "ACTIVE"
    assert active.signal.state == "CREATED"
    assert book.expire(WHEN + timedelta(minutes=30)) == ()
    expired = book.expire(WHEN + timedelta(hours=1))
    assert expired[0].state == "EXPIRED"
    assert expired[0].history[0].reason == "created"
    again = book.submit(
        "momentum",
        "0",
        _context(5, 4),
        _decision("BUY"),
        effective_at=WHEN,
        entry_rao=Decimal(20),
        stop_rao=Decimal(10),
        target_rao=Decimal(30),
    )
    assert again.tracked is not None
    assert again.tracked.history == expired[0].history
    book.advance(5)
    restored = SignalBook.restore(*book.export_state())
    replay = restored.submit("momentum", "0", _context(5, 4), _decision("BUY"), effective_at=WHEN)
    assert replay.tracked is again.tracked
    assert restored.submit("momentum", "0", _context(4, 4), _decision("BUY"), effective_at=WHEN).blocked_reason == "replay"
    later = restored.submit("momentum", "0", _context(6, 4), _decision("BUY"), effective_at=WHEN)
    assert later.tracked is not None
    assert later.tracked.state == "CREATED"
    assert restored._records[opened.tracked.signal.signal_id].state == "EXPIRED"
    fresh = SignalBook()
    first = fresh.submit("momentum", "0", _context(1, 4), _decision("BUY"), effective_at=WHEN, entry_rao=Decimal(20), stop_rao=Decimal(10), target_rao=Decimal(30))
    assert first.tracked is not None
    fresh.activate(first.tracked.signal.signal_id, WHEN)
    second = fresh.submit(
        "momentum",
        "0",
        _context(2, 4),
        _decision("BUY"),
        effective_at=WHEN,
        entry_rao=Decimal(20),
        stop_rao=Decimal(10),
        target_rao=Decimal(30),
    )
    assert second.tracked is not None
    assert fresh._records[first.tracked.signal.signal_id].state == "SUPERSEDED"
    assert fresh.apply_exit(second.tracked.signal.signal_id, Decimal(10), WHEN).history[-1].reason == "adverse_price"
    third = fresh.submit(
        "momentum",
        "0",
        _context(3, 4),
        _decision("BUY"),
        effective_at=WHEN,
        entry_rao=Decimal(20),
        stop_rao=Decimal(10),
        target_rao=Decimal(30),
    )
    assert third.tracked is not None
    fresh.activate(third.tracked.signal.signal_id, WHEN)
    assert fresh.apply_exit(third.tracked.signal.signal_id, Decimal(30), WHEN).history[-1].reason == "target"
    flat = SignalBook()
    sell = flat.submit("momentum", "0", _context(1, None), _decision("SELL"), effective_at=WHEN)
    assert sell.tracked is not None
    assert sell.tracked.signal.decision.action == "SELL"
    assert sell.tracked.signal.execution_enabled is False
    assert "exit_without_position" in sell.tracked.signal.decision.reasons
    blocked = flat.submit(
        "momentum",
        "0",
        _context(2, 4),
        _decision("BUY"),
        effective_at=WHEN,
        entry_rao=Decimal(20),
        stop_rao=Decimal(30),
        target_rao=Decimal(40),
    )
    assert blocked.blocked_reason == "risk"

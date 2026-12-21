"""Paper-trading command. It does not sign or submit a transaction.

REALTIME_PAPER reads BTIS_PAPER_DATABASE_URL, or BTIS_DATABASE_URL when that is unset.
Historical replay stays on the research database. Both names must end in `_test`.

The default command does not open a database. `--run` processes one pass. `--follow` repeats it.
"""

from __future__ import annotations

import json
import logging
import time
from datetime import datetime, timezone

from sqlalchemy import create_engine, select
from sqlalchemy.engine import make_url
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from app.config.loader import load_config, paper_database_url, research_database_url
from app.core.errors import ConfigError
from app.core.logging import configure_logging
from app.database.models.btps import PaperAccount, PaperWorker
from app.paper.database import guarded_url, paper_transaction, select_account_url, serialization_failure
from app.paper.worker import WorkerPass, catch_up, emergency_stop, pause, resume, run_once
from app.workers.cli import build_parser
from app.workers.schedule import install_stop

FOLLOW_SECONDS = 12
_stop = False


def main(argv: list[str] | None = None) -> int:
    parser = build_parser("btis-paper")
    parser.add_argument("--run", action="store_true", help="Process the next stored signals for one paper account")
    parser.add_argument("--follow", action="store_true", help="Repeat the pass until pause, stop, or a signal")
    parser.add_argument("--pause", action="store_true")
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--stop", action="store_true")
    parser.add_argument("--audit-clock", action="store_true", help="Read-only timing audit of this account's fills (JSON)")
    parser.add_argument("--account", default=None)
    parser.add_argument("--limit", type=int, default=100)
    args = parser.parse_args(argv)
    settings = load_config(args.config, require_database=False)
    configure_logging(settings.log.level, "paper")
    log = logging.getLogger("btis.workers")
    chosen = [name for name in ("run", "follow", "pause", "resume", "stop", "audit_clock") if getattr(args, name)]
    if not chosen:
        log.info("configuration accepted; pass --run or --follow to open the test database")
        return 0
    if len(chosen) > 1:
        log.error("choose only one paper action")
        return 78
    if not args.account:
        log.error("an account name is required")
        return 78
    try:
        url, account_id = locate(args.account)
    except ConfigError as exc:
        log.error("%s", exc)
        return 1 if "not found" in str(exc) else 78
    log.info("paper database %s", make_url(url).database)
    if args.audit_clock:
        from app.monitoring.daily import read_session
        from app.paper.clock_report import clock_report

        with read_session(url) as reading:
            print(json.dumps(clock_report(reading, account_id), sort_keys=True))
        return 0
    engine = create_engine(url)
    from app.blockchain.adaptation import bind_stored_decoders

    bind_stored_decoders(engine)
    restore = _install_stop()
    try:
        if args.follow:
            from app.realtime.paper_wake import bind_paper, follow_wait, signal_wait, unbind_paper, wake_on_block_enabled

            token = bind_paper(settings)
            try:
                if wake_on_block_enabled(settings):
                    try:
                        wait = follow_wait(settings)
                    except Exception as exc:
                        log.warning(
                            "paper block wait failed at startup; using the interval: %s",
                            type(exc).__name__,
                        )
                        wait = None
                else:
                    wait = signal_wait(settings)
                return follow_loop(
                    once=lambda: _running_pass(engine, account_id, settings, args.limit),
                    prepare=lambda: _follow_prepare(engine, account_id, settings, args.limit),
                    status=lambda: _status(engine, account_id),
                    sleep=_sleep,
                    stop=lambda: _stop,
                    interval=FOLLOW_SECONDS,
                    wait=wait,
                )
            finally:
                unbind_paper(token)
        with Session(engine) as session:
            account = session.get(PaperAccount, account_id)
            if account is None:
                log.error("paper account was not found")
                return 1
            moment = account.opened_at
            if args.stop:
                emergency_stop(session, account.id, moment)
            elif args.pause:
                pause(session, account.id, moment)
            elif args.resume:
                resume(session, account.id, moment)
            elif args.run:
                session.commit()
                started = time.perf_counter()
                _prepare(engine, account_id, settings, args.limit)
                result = paper_transaction(engine, lambda running: run_once(running, account_id, limit=args.limit))
                log.info(
                    "paper pass status=%s processed=%s reason=%s seconds=%.3f execution_enabled=false",
                    result.status,
                    result.processed,
                    result.reason,
                    time.perf_counter() - started,
                )
            if not args.run:
                session.commit()
    except KeyboardInterrupt:
        log.info("stopped")
        return 0
    finally:
        restore()
        engine.dispose()
    return 0


def follow_loop(*, once, status, sleep, stop, prepare=None, interval: float = FOLLOW_SECONDS, wait=None) -> int:
    """Repeat until the worker is stopped or `stop` is set. A paused worker stores quotes and posts nothing.

    `wait` blocks until the next signal notice or the interval. Without it the loop sleeps.
    """
    prepare = prepare or (lambda: None)
    while not stop():
        state = status()
        if state == "stopped":
            return 0
        prepare()
        if state == "running":
            once()
        if wait is not None:
            try:
                wait(interval)
            except Exception as exc:
                logging.getLogger("btis.workers").warning(
                    "paper signal wait failed; using the interval: %s", type(exc).__name__,
                )
                waited = 0.0
                while waited < interval:
                    if stop():
                        return 0
                    step = min(1.0, interval - waited)
                    sleep(step)
                    waited += step
            continue
        waited = 0.0
        while waited < interval:
            if stop():
                return 0
            step = min(1.0, interval - waited)
            sleep(step)
            waited += step
    return 0


def locate(name: str) -> tuple[str, int]:
    """Find the account on the database its mode is allowed to use."""
    research = guarded_url(research_database_url)
    paper = guarded_url(paper_database_url)
    if research is None and paper is None:
        raise ConfigError("set one of BTIS_RESEARCH_DATABASE_URL, BTIS_PAPER_DATABASE_URL, BTIS_DATABASE_URL for paper")
    found: list[tuple[str, str, int]] = []
    for url in dict.fromkeys(item for item in (research, paper) if item):
        engine = create_engine(url)
        try:
            with Session(engine) as session:
                account = session.scalar(select(PaperAccount).where(PaperAccount.name == name))
                if account is not None:
                    found.append((url, account.mode or "", int(account.id)))
        finally:
            engine.dispose()
    return select_account_url(found, research, paper)


def _follow_prepare(engine, account_id: int, settings, limit: int) -> None:
    """Bind decoders stored since startup, then plan quotes. A bind failure does not skip the pass."""
    from app.blockchain.adaptation import refresh_stored_decoders

    refresh_stored_decoders(engine)
    _prepare(engine, account_id, settings, limit)


def _prepare(engine, account_id: int, settings, limit: int) -> None:
    """Plan quotes, close that session, then read the chain. A failed bar is stored as nothing and retried."""
    del limit
    log = logging.getLogger("btis.workers")
    with Session(engine) as session:
        account = session.get(PaperAccount, account_id)
        if account is None:
            return
        plan = _quote_plan(session, account, settings, service=True)
        session.commit()
    if not plan:
        return
    from app.paper.quotes import fetch_then_store, paper_chain_fetcher
    from app.workers.backtest import _store

    def store(results) -> int:
        with Session(engine) as writing:
            _store(writing, results, datetime.now(timezone.utc))
            writing.commit()
        return sum(1 for quote in results.values() if quote is not None)

    started = time.perf_counter()
    try:
        stored, failed = fetch_then_store(plan, paper_chain_fetcher(settings), store)
    except Exception as exc:
        log.warning("quote fetch failed: %s", type(exc).__name__)
        return
    log.info(
        "paper quotes planned=%s stored=%s failed=%s concurrency=%s seconds=%.3f execution_enabled=false",
        len(plan),
        stored,
        failed,
        settings.paper.quotes.concurrency,
        time.perf_counter() - started,
    )


def _quote_plan(session: Session, account: PaperAccount, settings, *, service: bool = False) -> list:
    if account.mode != "REALTIME_PAPER":
        return []
    from app.database.models.btss import StrategyCheckpoint
    from app.paper.account import snapshot
    from app.paper.churn import buy_on_cooldown
    from app.paper.follow import untried_approved_buys
    from app.paper.pricing import planned_markets
    from app.paper.quotes import held_exits_to_quote, needed_buy_quotes, needed_exit_quotes, stored_quote_keys
    from app.paper.recheck import RECHECK_LIMIT, unvalidated_retries
    from app.paper.universe import signal_outside_universe
    from app.strategy.registry import CONSUMER

    worker = session.get(PaperWorker, account.id)
    checkpoint = session.get(StrategyCheckpoint, CONSUMER)
    if worker is None or checkpoint is None or checkpoint.watermark_block is None:
        return []
    height = int(checkpoint.watermark_block)
    size = int(worker.requested_rao)
    lag = settings.paper.follow.max_lag_blocks
    retries = unvalidated_retries(
        session,
        account.id,
        height,
        lag,
        RECHECK_LIMIT,
        prioritize_fresh_buys=bool(getattr(settings.paper, "wake_on_block", False)),
    )
    untried = untried_approved_buys(session, account.id, height, lag)
    candidates = {s.signal_id: s for s in [*untried, *retries] if s.action == "BUY"}
    planned = [s for s in candidates.values() if not signal_outside_universe(session, s.lifecycle_id, s.as_of_block)
               and not buy_on_cooldown(session, account.id, s)]
    exits = held_exits_to_quote(session, account.id, height, lag)
    markets = planned_markets(session, account, [*planned, *exits], worker.max_spot_age_blocks)
    markets = {key: pin for key, pin in markets.items() if pin is not None}
    planned = [markets[s.signal_id] for s in planned if s.signal_id in markets]
    exits = [markets[s.signal_id] for s in exits if s.signal_id in markets]
    current = snapshot(session, account.id)
    from app.paper.policy import PaperRiskLimits, service_policy, stored_policy

    risk = settings.paper.risk
    limits = PaperRiskLimits(risk.max_open_positions, risk.allow_scale_in, risk.policy_version)
    policy = service_policy(worker, limits) if service else None
    capital = (policy is not None and policy.capital is not None) or (not service and worker.capital_policy is not None)
    if capital:
        from app.paper.capital import assess_purchase

        if policy is None:
            policy = stored_policy(worker, limits)
        buys = []
        for signal in planned:
            _, needed = assess_purchase(session, account.id, signal, policy, current=current)
            buys.extend(needed)
    else:
        buys = needed_buy_quotes(planned, size, stored_quote_keys(session, planned))
    sells = needed_exit_quotes(exits, size, current.alpha_rao, stored_quote_keys(session, exits, capital=capital))
    return list(dict.fromkeys([*buys, *sells]))


CATCH_UP_PAGES = 40


def _quote_after_validate(settings) -> bool:
    """True only when the follow pass should quote buys it has just validated."""
    paper = getattr(settings, "paper", None)
    return bool(getattr(paper, "quote_after_validate", False))


def _running_pass(engine, account_id: int, settings, limit: int) -> None:
    """Each catch-up page commits before the next one starts.

    One pass used to hold a single transaction for every page. A backlog of
    several minutes stayed open until the whole walk finished.
    """
    started = time.perf_counter()
    total = 0
    last = None
    quote_after = _quote_after_validate(settings)
    if quote_after:
        validated = paper_transaction(
            engine,
            lambda session: _follow_pass(
                session, account_id, settings, limit, prepare=True, pages=1, execute=False,
            ),
        )
        if validated is None:
            return
        # Validation is committed, so a new planning session sees VALIDATED rows.
        # Quote fetch stays outside that transaction, matching `_prepare`.
        try:
            _prepare(engine, account_id, settings, limit)
        except Exception as exc:
            logging.getLogger("btis.workers").warning(
                "quote after validate failed: %s", type(exc).__name__,
            )
    for index in range(CATCH_UP_PAGES):
        prepare = index == 0 and not quote_after
        result = paper_transaction(
            engine,
            lambda session, prepare=prepare: _follow_pass(
                session, account_id, settings, limit, prepare=prepare, pages=1,
            ),
        )
        if result is None:
            return
        last = result
        total += result.processed
        if result.status != "running" or result.processed == 0:
            break
    if last is None:
        return
    log = logging.getLogger("btis.workers")
    log.info(
        "paper pass status=%s processed=%s reason=%s seconds=%.3f execution_enabled=false",
        last.status,
        total,
        last.reason,
        time.perf_counter() - started,
    )


def _follow_pass(
    session: Session,
    account_id: int,
    settings,
    limit: int,
    *,
    prepare: bool = True,
    pages: int = CATCH_UP_PAGES,
    execute: bool = True,
):
    log = logging.getLogger("btis.workers")
    account = session.get(PaperAccount, account_id)
    if account is None:
        return
    if prepare and account.mode == "REALTIME_PAPER":
        from app.database.models.btss import StrategyCheckpoint
        from app.paper.policy_validate import apply_new_signal_policy
        from app.strategy.registry import CONSUMER

        checkpoint = session.get(StrategyCheckpoint, CONSUMER)
        height = None if checkpoint is None or checkpoint.watermark_block is None else int(checkpoint.watermark_block)
        try:
            validated = apply_new_signal_policy(
                session,
                account.id,
                datetime.now(timezone.utc),
                watermark=height,
                max_lag_blocks=settings.paper.follow.max_lag_blocks,
            )
        except Exception as exc:
            if isinstance(exc, DBAPIError) and serialization_failure(exc):
                raise
            session.rollback()
            log.warning("new-signal policy skipped: %s", type(exc).__name__)
            return
        if validated:
            log.info("validated %s new signals", validated)
        from app.paper.follow import consider_follow_skip

        worker = session.get(PaperWorker, account.id)
        follow = settings.paper.follow
        skipped = None if worker is None else consider_follow_skip(
            session,
            worker,
            max_lag_blocks=follow.max_lag_blocks,
            skip_ahead=follow.skip_ahead,
            now=datetime.now(timezone.utc),
        )
        if skipped is not None:
            log.info(
                "paper skip_ahead from_block=%s to_block=%s skipped=%s reason=%s execution_enabled=false",
                skipped.from_block,
                skipped.to_block,
                skipped.skipped,
                skipped.reason,
            )
    if not execute:
        worker = session.get(PaperWorker, account.id)
        status = "running" if worker is None else worker.status
        return WorkerPass(
            status,
            0,
            None,
            None if worker is None else worker.last_block,
            None if worker is None else worker.last_signal_id,
            False,
        )
    from app.paper.policy import PaperRiskLimits, service_policy

    worker = session.get(PaperWorker, account.id)
    policy = None
    if worker is not None and account.mode == "REALTIME_PAPER":
        risk = settings.paper.risk
        policy = service_policy(worker, PaperRiskLimits(risk.max_open_positions, risk.allow_scale_in, risk.policy_version))
    return catch_up(session, account.id, page=limit, max_pages=pages, policy=policy)


def _status(engine, account_id: int) -> str:
    with Session(engine) as session:
        worker = session.get(PaperWorker, account_id)
        if worker is None:
            return "unarmed"
        return worker.status


def _sleep(seconds: float) -> None:
    import time

    time.sleep(seconds)


def _install_stop():
    def mark() -> None:
        global _stop
        _stop = True

    return install_stop(mark)


if __name__ == "__main__":
    from app.workers.service import main_entry

    main_entry("paper", main)

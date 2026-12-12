"""Historical simulation command. Quotes are read-only runtime calls; nothing is signed or submitted."""

from __future__ import annotations

import argparse
import asyncio
import json
import subprocess
import sys
from collections.abc import Callable
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path

from sqlalchemy import create_engine, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from app.analytics.liquidity import RuntimeQuote, estimate_rows, store_estimates
from app.backtesting.execution.runtime_quote import QuoteRequest
from app.backtesting.runner import (
    DuplicateRun,
    claim,
    fail,
    load_stored_actions,
    persist,
    prepare,
    quotes_for,
    simulate,
    strategy_watermark,
)
from app.backtesting.warehouse import RunSpec
from app.config.loader import load_config, research_database_url
from app.config.settings import Settings
from app.core.errors import ConfigError, RuntimeUnsupported
from app.database.models.base import RAO_PER_TAO
from app.database.models.btbs import BacktestRun

Fetcher = Callable[[list[QuoteRequest]], dict[QuoteRequest, RuntimeQuote | None]]


def run_backtest(
    session: Session,
    settings: Settings,
    spec: RunSpec,
    fetch: Fetcher,
    *,
    now: datetime | None = None,
    retry: bool = False,
    commit: str | None = None,
    require_checkpoint: bool = False,
    stored_quotes_only: bool = False,
) -> BacktestRun:
    """Prepare, claim, then alternate simulation passes and quote fetches until the run completes or fails.

    `stored_quotes_only` rejects a missing quote instead of calling `fetch`.
    `require_checkpoint` fails the run when `btss_registry` has no watermark.
    """
    moment = now or datetime.now(timezone.utc)
    prepared = prepare(
        session,
        settings,
        spec,
        quote_policy="stored_only" if stored_quotes_only else "runtime_fetch",
    )
    try:
        run, execute = claim(session, prepared, now=moment, retry=retry, commit=commit)
        session.commit()
    except IntegrityError:
        session.rollback()
        existing = session.scalars(select(BacktestRun).where(BacktestRun.run_key == prepared.key)).one()
        raise DuplicateRun(existing.id, existing.status) from None
    if not execute:
        return run
    watermark = strategy_watermark(session)
    prepared.window.coverage["strategy_checkpoint"] = watermark
    if require_checkpoint and watermark is None:
        fail(session, run, prepared, ["no_strategy_checkpoint"], now=moment)
        session.commit()
        return run
    if prepared.window.codes:
        fail(session, run, prepared, prepared.window.codes, now=moment)
        session.commit()
        return run
    btbs = settings.btbs
    stored = load_stored_actions(session, spec.strategy, spec.from_block, spec.to_block)
    attempted: set[QuoteRequest] = set()
    for _round in range(btbs.max_quote_rounds):
        try:
            sim = simulate(
                prepared,
                quotes_for(session, prepared),
                btbs.risk_free_per_period,
                stored_quotes_only=stored_quotes_only,
                stored=stored,
            )
        except Exception as exc:
            return _abort(session, run, prepared, "simulation_error", f"{type(exc).__name__}: {exc}", moment)
        if not sim.missing:
            try:
                persist(session, run, prepared, sim, now=moment)
                session.commit()
            except Exception as exc:
                session.rollback()
                return _abort(session, run, prepared, "persist_error", f"{type(exc).__name__}: {exc}", moment)
            return run
        new = [request for request in sim.missing if request not in attempted]
        if not new:
            listed = ", ".join(f"netuid {r.netuid} block {r.block_number} {r.direction} {r.size_rao}" for r in sim.missing[:5])
            return _abort(session, run, prepared, "quote_unavailable", f"the runtime returned no quote for {listed}", moment)
        if len(attempted) + len(new) > btbs.max_quotes_per_run:
            return _abort(session, run, prepared, "quote_budget_exhausted", f"more than {btbs.max_quotes_per_run} quotes needed", moment)
        try:
            results = fetch(new)
        except Exception as exc:
            return _abort(session, run, prepared, "quote_fetch_failed", f"{type(exc).__name__}: {str(exc)[:300]}", moment)
        _store(session, results, moment)
        attempted.update(new)
        session.commit()
    return _abort(session, run, prepared, "quote_rounds_exhausted", f"stopped after {btbs.max_quote_rounds} quote rounds", moment)


def _abort(session: Session, run: BacktestRun, prepared, code: str, detail: str, moment: datetime) -> BacktestRun:
    session.rollback()
    current = session.get(BacktestRun, run.id)
    assert current is not None
    fail(session, current, prepared, [code], now=moment, detail=detail)
    session.commit()
    return current


def _store(session: Session, results: dict[QuoteRequest, RuntimeQuote | None], moment: datetime) -> None:
    for request, quote in results.items():
        if quote is None:
            continue
        rows = estimate_rows(
            request.lifecycle_id,
            request.block_number,
            {(request.direction, request.size_rao): quote},
            market_kind="alpha_amm",
            quoted_at=moment,
        )
        if request.direction == "alpha_to_tao":
            # impact = tao_slippage / Q is defined for a TAO-denominated size only.
            for row in rows:
                row.price_impact = None
        store_estimates(session, rows)
    session.flush()


def chain_fetcher(settings: Settings) -> Fetcher:
    """Read-only runtime quotes at the decision heights."""

    def fetch(requests: list[QuoteRequest]) -> dict[QuoteRequest, RuntimeQuote | None]:
        return asyncio.run(_fetch(settings, requests))

    return fetch


async def _fetch(settings: Settings, requests: list[QuoteRequest]) -> dict[QuoteRequest, RuntimeQuote | None]:
    from app.blockchain.market import MarketStateReader
    from app.blockchain.sdk import SdkChainReader

    reader = SdkChainReader(settings.chain)
    await reader.connect()
    market = MarketStateReader(reader)
    gate = asyncio.Semaphore(settings.btbs.quote_concurrency)
    results: dict[QuoteRequest, RuntimeQuote | None] = {}

    async def one(request: QuoteRequest) -> None:
        async with gate:
            try:
                if request.direction == "tao_to_alpha":
                    quote = await market.quote_tao_for_alpha(request.netuid, request.size_rao, request.block_number)
                    results[request] = RuntimeQuote(quote.alpha_rao, quote.tao_fee_rao, quote.tao_slippage_rao)
                else:
                    quote = await market.quote_alpha_for_tao(request.netuid, request.size_rao, request.block_number)
                    results[request] = RuntimeQuote(quote.tao_rao, quote.alpha_fee_rao, quote.tao_slippage_rao)
            except RuntimeUnsupported:
                results[request] = None

    try:
        await asyncio.gather(*(one(request) for request in requests))
    finally:
        await reader.close()
    return results


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="btis-backtest", description=__doc__)
    parser.add_argument("--config", default=None, help="Path to the YAML config")
    commands = parser.add_subparsers(dest="command", required=True)
    run = commands.add_parser("run", help="Simulate one strategy over a stored block range")
    run.add_argument("--strategy", required=True)
    run.add_argument("--netuids", required=True, help="Comma-separated netuids, for example 1,4,19")
    run.add_argument("--from-block", type=int, required=True)
    run.add_argument("--to-block", type=int, required=True)
    run.add_argument("--capital-tao", required=True, help="Initial TAO")
    run.add_argument("--order-size-tao", required=True, help="TAO per BUY; one of quotes.sizes_tao")
    run.add_argument("--strategy-config", default="{}", help="Strategy parameters as JSON")
    run.add_argument("--seed", type=int, default=0)
    run.add_argument("--retry", action="store_true", help="Rerun a failed run, or a running run whose process is gone")
    run.add_argument("--stored-quotes-only", action="store_true", help="Reject a missing quote. Do not call the chain")
    commands.add_parser("list", help="List stored runs")
    study = commands.add_parser("adaptive-portfolio", help="Compare independent research books on a sealed archive, without DB or RPC")
    study.add_argument("archive", type=Path, help="Point-in-time BTIS capture archive")
    study.add_argument("--policy", type=Path, required=True, help="Explicit research-only capital, risk and stress parameters")
    fit = commands.add_parser("validation-freeze", help="Freeze a purged research experiment using only development data")
    fit.add_argument("development", type=Path)
    fit.add_argument("--policy", type=Path, required=True)
    fit.add_argument("--manifest", type=Path, required=True)
    fit.add_argument("--fold-slots", type=int, default=12)
    fit.add_argument("--embargo-slots", type=int, default=1)
    fit.add_argument("--holdout-slots", type=int, required=True)
    test = commands.add_parser("validation-holdout", help="Score one frozen experiment on a separate later archive")
    test.add_argument("manifest", type=Path)
    test.add_argument("development", type=Path)
    test.add_argument("holdout", type=Path)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.command in {"validation-freeze", "validation-holdout"}:
        from pydantic import ValidationError

        from app.backtesting.validation.archive_cli import run as validate_archive

        try:
            print(json.dumps(validate_archive(args), sort_keys=True))
        except ValidationError as exc:
            print(f"invalid validation input: {exc.errors(include_input=False, include_context=False, include_url=False)}", file=sys.stderr)
            return 2
        except (ConfigError, OSError, ValueError) as exc:
            print(f"validation: {exc}", file=sys.stderr)
            return 2
        return 0
    if args.command == "adaptive-portfolio":
        from pydantic import ValidationError

        from app.analytics.quant_archive import Archive
        from app.backtesting.adaptive_portfolio import run_portfolio_study
        from app.strategy.adaptive_portfolio import PortfolioPolicy

        try:
            archive = Archive.model_validate_json(args.archive.read_bytes())
            policy = PortfolioPolicy.model_validate_json(args.policy.read_bytes())
            print(json.dumps(run_portfolio_study(archive, policy), sort_keys=True, allow_nan=False))
        except ValidationError as exc:
            print(f"invalid study input: {exc.errors(include_input=False, include_context=False, include_url=False)}", file=sys.stderr)
            return 2
        except (ConfigError, OSError, ValueError) as exc:
            print(f"research portfolio: {exc}", file=sys.stderr)
            return 2
        return 0
    try:
        settings = load_config(args.config, require_database=False)
        url = research_database_url()
        if settings.database_url and url == settings.database_url:
            raise ConfigError("the research database URL is the main database; simulations are written to the research database only")
    except ConfigError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    engine = create_engine(url, poolclass=NullPool)
    from app.blockchain.adaptation import bind_stored_decoders

    bind_stored_decoders(engine)
    try:
        with Session(engine) as session:
            if args.command == "list":
                return _list(session)
            return _run(session, settings, args)
    finally:
        engine.dispose()


def _run(session: Session, settings: Settings, args: argparse.Namespace) -> int:
    try:
        spec = RunSpec(
            strategy=args.strategy,
            config=json.loads(args.strategy_config),
            netuids=tuple(int(item) for item in args.netuids.split(",") if item.strip()),
            from_block=args.from_block,
            to_block=args.to_block,
            capital_rao=_tao(args.capital_tao),
            order_size_rao=_tao(args.order_size_tao),
            seed=args.seed,
        )
        run = run_backtest(
            session,
            settings,
            spec,
            chain_fetcher(settings),
            retry=args.retry,
            commit=_commit(),
            require_checkpoint=True,
            stored_quotes_only=args.stored_quotes_only,
        )
    except (ConfigError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    except DuplicateRun as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    print(f"run {run.id} {run.status}" + (f": {run.error}" if run.error else ""))
    return 0 if run.status == "completed" else 1


def _list(session: Session) -> int:
    for run in session.scalars(select(BacktestRun).order_by(BacktestRun.id.desc()).limit(50)):
        print(f"{run.id}\t{run.status}\t{run.strategy}\t{run.netuids}\t{run.from_block}-{run.to_block}\t{run.error or ''}")
    return 0


def _tao(value: str) -> int:
    try:
        amount = Decimal(value)
    except InvalidOperation:
        raise ValueError(f"{value!r} is not a TAO amount") from None
    rao = amount * RAO_PER_TAO
    if rao != rao.to_integral_value():
        raise ValueError(f"{value} TAO is finer than 1 rao")
    return int(rao)


def _commit() -> str | None:
    try:
        return subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True, check=True, timeout=5).stdout.strip() or None
    except Exception:
        return None


if __name__ == "__main__":
    raise SystemExit(main())

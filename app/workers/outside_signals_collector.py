"""Read recent X posts and store checkable calls. This process does not post.

    python -m app.workers.outside_signals_collector
    python -m app.workers.outside_signals_collector --once
    python -m app.workers.outside_signals_collector --follow

The default command exits without a read when outside_signals.enabled is false.
Prefer BTIS_XAI_API_KEY and xAI's server-side x_search tool. BTIS_X_BEARER_TOKEN
is used only when the xAI key is absent, and only for a recent-search GET.
"""

from __future__ import annotations

import argparse
import logging
import os
import sys
from datetime import datetime, timedelta, timezone

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Connection, make_url

from app.application.outside_signal_collect import (
    CollectedCall,
    budget_allows,
    dedupe,
    due,
    parse_model_calls,
    parse_x_posts,
    score_due_claim,
    tao_return_rao,
    tracked_handles,
    usage_from_response,
)
from app.application.outside_signals import normalize_handle
from app.config.loader import load_config
from app.config.settings import OutsideSignalSettings
from app.core.errors import ConfigError
from app.core.logging import configure_logging
from app.database.research_guard import assert_migration_database
from app.infrastructure.x_read import LiveTransport, x_request, xai_request
from app.workers.schedule import install_stop, run_scheduled

log = logging.getLogger("btis.outside_signals")


def database_url(environ: dict[str, str] | None = None) -> str:
    env = os.environ if environ is None else environ
    return (
        env.get("BTIS_TEST_DATABASE_URL", "").strip()
        or env.get("BTIS_RESEARCH_DATABASE_URL", "").strip()
        or env.get("BTIS_DATABASE_URL", "").strip()
    )


def run_pass(
    connection: Connection,
    settings: OutsideSignalSettings,
    *,
    now: datetime,
    transport,
    xai_key: str,
    bearer: str,
) -> dict:
    """One read, then score claims whose horizon has passed. execution_enabled stays false."""
    name = connection.execute(text("SELECT current_database()")).scalar()
    assert_migration_database(None if name is None else str(name))
    calls_used, tokens_used = _usage_since(connection, now - timedelta(hours=1))
    recorded = 0
    skipped = "budget" if not budget_allows(settings, calls_this_hour=calls_used, tokens_this_hour=tokens_used) else ""
    if not skipped:
        payload, source = _read(settings, now=now, transport=transport, xai_key=xai_key, bearer=bearer)
        usage = usage_from_response(payload, settings, source=source)
        calls = parse_model_calls(payload, settings) if source == "xai" else ()
        if source == "x":
            calls = _bearer_calls(payload, settings)
        fresh = dedupe(calls, _known_posts(connection, [call.post_id for call in calls]))
        for call in fresh:
            _insert_call(connection, call)
            recorded += 1
        _insert_usage(connection, usage, now)
    scored = _score_due(connection, settings, now)
    return {
        "execution_enabled": False,
        "recorded": recorded,
        "scored": scored,
        "shortlist_uses_source": False,
        "skipped": skipped,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Collect outside calls from X. Does not post.")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--once", action="store_true")
    mode.add_argument("--follow", action="store_true")
    args = parser.parse_args(argv)
    settings = load_config(require_database=False)
    configure_logging(settings.log.level, "outside-signals")
    if not settings.outside_signals.enabled:
        log.info("outside signal collector is off")
        return 0
    url = database_url()
    if not url:
        raise ConfigError("set BTIS_TEST_DATABASE_URL")
    db_name = make_url(url).database
    assert_migration_database(None if db_name is None else str(db_name))
    xai_key = (os.environ.get("BTIS_XAI_API_KEY") or os.environ.get("XAI_API_KEY") or "").strip()
    bearer = os.environ.get("BTIS_X_BEARER_TOKEN", "").strip()
    if not xai_key and not bearer:
        raise ConfigError("set BTIS_XAI_API_KEY or BTIS_X_BEARER_TOKEN")
    transport = LiveTransport()
    engine = create_engine(url)
    stopped = {"flag": False}

    def once() -> None:
        with engine.begin() as connection:
            result = run_pass(
                connection,
                settings.outside_signals,
                now=datetime.now(timezone.utc),
                transport=transport,
                xai_key=xai_key,
                bearer=bearer,
            )
        log.info(
            "outside signals recorded=%s scored=%s skipped=%s cost_logged=yes execution_enabled=false",
            result["recorded"],
            result["scored"],
            result["skipped"] or "no",
        )

    if not args.once and not args.follow:
        log.info("configuration accepted; pass --once or --follow to read")
        engine.dispose()
        return 0
    restore = install_stop(lambda: stopped.__setitem__("flag", True))
    try:
        return run_scheduled(
            once,
            settings.outside_signals.interval_seconds if args.follow else None,
            sleep=lambda seconds: __import__("time").sleep(seconds),
            stop=lambda: stopped["flag"],
        )
    finally:
        restore()
        engine.dispose()


def _read(settings, *, now, transport, xai_key: str, bearer: str) -> tuple[dict, str]:
    if xai_key:
        prepared = xai_request(settings, now=now)
        payload = transport.post(
            prepared["url"],
            {"Authorization": f"Bearer {xai_key}", "Content-Type": "application/json"},
            prepared["body"],
        )
        return payload, "xai"
    posts = []
    for handle in tracked_handles(settings):
        prepared = x_request(handle)
        page = transport.get(prepared["url"], {"Authorization": f"Bearer {bearer}"})
        page["handle"] = handle
        posts.append(page)
    return {"pages": posts}, "x"


def _bearer_calls(payload: dict, settings: OutsideSignalSettings) -> tuple[CollectedCall, ...]:
    found: list[CollectedCall] = []
    for page in payload.get("pages") or []:
        found.extend(parse_x_posts(page, settings, str(page.get("handle") or "")))
    return tuple(found)


def _usage_since(connection: Connection, since: datetime) -> tuple[int, int]:
    row = connection.execute(
        text(
            "SELECT COALESCE(SUM(calls), 0), COALESCE(SUM(tokens), 0) "
            "FROM btis.outside_signal_usage WHERE recorded_at >= :since"
        ),
        {"since": since},
    ).one()
    return int(row[0]), int(row[1])


def _known_posts(connection: Connection, post_ids: list[str]) -> set[str]:
    if not post_ids:
        return set()
    rows = connection.execute(
        text("SELECT post_id FROM btis.outside_signals WHERE post_id = ANY(:ids)"),
        {"ids": post_ids},
    ).scalars()
    return {str(item) for item in rows}


def _insert_call(connection: Connection, call: CollectedCall) -> None:
    connection.execute(
        text(
            "INSERT INTO btis.outside_signals "
            "(source_handle, claim, asset, direction, horizon_blocks, as_of, excluded, "
            "post_id, post_url, raw_text, execution_enabled) "
            "VALUES (:source_handle, :claim, :asset, :direction, :horizon_blocks, :as_of, :excluded, "
            ":post_id, :post_url, :raw_text, FALSE) "
            "ON CONFLICT (post_id) WHERE post_id IS NOT NULL DO NOTHING"
        ),
        {
            "as_of": call.as_of,
            "asset": call.asset,
            "claim": call.claim,
            "direction": call.direction,
            "excluded": call.excluded or normalize_handle(call.source_handle) == "whalenewsdaily",
            "horizon_blocks": call.horizon_blocks,
            "post_id": call.post_id,
            "post_url": call.post_url,
            "raw_text": call.raw_text,
            "source_handle": call.source_handle,
        },
    )


def _insert_usage(connection: Connection, usage, now: datetime) -> None:
    connection.execute(
        text(
            "INSERT INTO btis.outside_signal_usage "
            "(recorded_at, source, calls, tokens, posts_fetched, users_fetched, cost_in_usd_ticks, execution_enabled) "
            "VALUES (:recorded_at, :source, :calls, :tokens, :posts_fetched, :users_fetched, :cost_in_usd_ticks, FALSE)"
        ),
        {
            "calls": usage.calls,
            "cost_in_usd_ticks": usage.cost_in_usd_ticks,
            "posts_fetched": usage.posts_fetched,
            "recorded_at": now,
            "source": usage.source,
            "tokens": usage.tokens,
            "users_fetched": usage.users_fetched,
        },
    )
    log.info(
        "x read source=%s calls=%s tokens=%s posts=%s users=%s cost_in_usd_ticks=%s ticks_per_usd=10000000000",
        usage.source,
        usage.calls,
        usage.tokens,
        usage.posts_fetched,
        usage.users_fetched,
        usage.cost_in_usd_ticks,
    )


def _score_due(connection: Connection, settings: OutsideSignalSettings, now: datetime) -> int:
    rows = connection.execute(
        text(
            "SELECT signal_id, direction, asset, horizon_blocks, as_of "
            "FROM btis.outside_signals WHERE outcome IS NULL"
        )
    ).mappings()
    scored = 0
    for row in rows:
        if not due(row["as_of"], int(row["horizon_blocks"]), now=now, block_seconds=settings.block_seconds):
            continue
        later = None
        if str(row["asset"]).upper() == "TAO":
            later = tao_return_rao(_tao_price(connection, row["as_of"]), _tao_price(connection, now))
        outcome = score_due_claim(str(row["direction"]), later)
        if outcome is None:
            continue
        connection.execute(
            text(
                "UPDATE btis.outside_signals SET later_return_rao = :later, outcome = :outcome "
                "WHERE signal_id = :signal_id"
            ),
            {"later": later, "outcome": outcome, "signal_id": row["signal_id"]},
        )
        scored += 1
    return scored


def _tao_price(connection: Connection, at: datetime):
    nested = connection.begin_nested()
    try:
        value = connection.execute(
            text(
                "SELECT price_usd FROM btis.tao_price_history "
                "WHERE observed_at <= :at AND price_usd IS NOT NULL "
                "ORDER BY observed_at DESC LIMIT 1"
            ),
            {"at": at},
        ).scalar()
    except Exception:
        nested.rollback()
        return None
    nested.commit()
    return value


if __name__ == "__main__":
    sys.exit(main())

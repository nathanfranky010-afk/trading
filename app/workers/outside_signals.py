"""Record and score outside claims. Paper only. This command does not post to X."""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone

from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

from app.application.outside_signals import record_signal, score_signal
from app.database.research_guard import assert_migration_database


def _parse_time(value: str) -> datetime:
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=timezone.utc)
    return parsed


def insert_signal(url: str, row: dict) -> int:
    name = make_url(url).database
    assert_migration_database(None if name is None else str(name))
    engine = create_engine(url)
    statement = text(
        "INSERT INTO btis.outside_signals "
        "(source_handle, claim, asset, direction, horizon_blocks, as_of, excluded, execution_enabled) "
        "VALUES (:source_handle, :claim, :asset, :direction, :horizon_blocks, :as_of, :excluded, FALSE) "
        "RETURNING signal_id"
    )
    with engine.begin() as connection:
        return int(connection.execute(statement, row).scalar_one())


def update_score(url: str, signal_id: int, later_return_rao: int, outcome: str) -> None:
    name = make_url(url).database
    assert_migration_database(None if name is None else str(name))
    engine = create_engine(url)
    statement = text(
        "UPDATE btis.outside_signals SET later_return_rao = :later_return_rao, outcome = :outcome "
        "WHERE signal_id = :signal_id"
    )
    with engine.begin() as connection:
        connection.execute(
            statement,
            {"later_return_rao": later_return_rao, "outcome": outcome, "signal_id": signal_id},
        )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Log an outside claim and score it later.")
    parser.add_argument("command", choices=("record", "score"))
    parser.add_argument("--source", default="")
    parser.add_argument("--claim", default="")
    parser.add_argument("--asset", default="")
    parser.add_argument("--direction", default="")
    parser.add_argument("--horizon-blocks", type=int, default=0)
    parser.add_argument("--as-of", default="")
    parser.add_argument("--signal-id", type=int, default=0)
    parser.add_argument("--later-return-rao", default="")
    parser.add_argument("--database-url", default="")
    args = parser.parse_args(argv)
    if args.command == "record":
        signal = record_signal(
            source_handle=args.source,
            claim=args.claim,
            asset=args.asset,
            direction=args.direction,
            horizon_blocks=args.horizon_blocks,
            as_of=_parse_time(args.as_of),
        )
        payload = {
            "asset": signal.asset,
            "claim": signal.claim,
            "direction": signal.direction,
            "excluded": signal.excluded,
            "execution_enabled": False,
            "horizon_blocks": signal.horizon_blocks,
            "shortlist_uses_source": False,
            "source_handle": signal.source_handle,
        }
        if args.database_url:
            payload["signal_id"] = insert_signal(
                args.database_url,
                {
                    "as_of": signal.as_of,
                    "asset": signal.asset,
                    "claim": signal.claim,
                    "direction": signal.direction,
                    "excluded": signal.excluded,
                    "horizon_blocks": signal.horizon_blocks,
                    "source_handle": signal.source_handle,
                },
            )
        print(json.dumps(payload, sort_keys=True))
        return 0
    later = None if args.later_return_rao == "" else int(args.later_return_rao)
    placeholder = record_signal(
        source_handle=args.source or "@manual",
        claim=args.claim or "score",
        asset=args.asset or "netuid:0",
        direction=args.direction or "up",
        horizon_blocks=args.horizon_blocks or 600,
        as_of=datetime.now(timezone.utc),
    )
    scored = score_signal(placeholder, later)
    payload = {
        "execution_enabled": False,
        "later_return_rao": scored.later_return_rao,
        "outcome": scored.outcome,
        "signal_id": args.signal_id or None,
    }
    if args.database_url and args.signal_id and scored.outcome is not None and scored.later_return_rao is not None:
        update_score(args.database_url, args.signal_id, scored.later_return_rao, scored.outcome)
    print(json.dumps(payload, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())

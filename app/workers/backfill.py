"""Historical backfill command. Jobs begin in Phase 07."""

from __future__ import annotations

from app.workers.cli import load_worker_settings


def main(argv: list[str] | None = None) -> int:
    load_worker_settings("btis-backfill", argv, "backfill")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

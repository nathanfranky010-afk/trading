"""Live collector command. Collection itself begins in Phase 06."""

from __future__ import annotations

from app.workers.cli import load_worker_settings


def main(argv: list[str] | None = None) -> int:
    load_worker_settings("btis-live", argv, "live")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

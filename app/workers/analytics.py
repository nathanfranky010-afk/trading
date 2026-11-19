"""Analytics command. The pass is app.analytics.schedule.run_pass.

This command still returns after the config check. schedule_seconds is unset, so it does not open the database or sleep.
"""

from __future__ import annotations

from app.workers.cli import load_worker_settings


def main(argv: list[str] | None = None) -> int:
    load_worker_settings("btis-analytics", argv, "analytics")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

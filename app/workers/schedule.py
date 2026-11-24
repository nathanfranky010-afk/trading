"""Repeat a finished pass. An unset interval runs once and does not sleep."""

from __future__ import annotations

from collections.abc import Callable


def run_scheduled(once: Callable[[], None], interval: int | None, *, sleep: Callable[[float], None], stop: Callable[[], bool]) -> int:
    """Call `once`, then wait `interval` seconds and call it again until `stop`.

    `interval` None returns after the first pass. The wait is one second at a time so a stop
    is noticed before the next pass. The lock belongs inside `once`, not across the wait.
    """
    while True:
        if stop():
            return 0
        once()
        if interval is None:
            return 0
        waited = 0.0
        while waited < interval:
            if stop():
                return 0
            step = min(1.0, interval - waited)
            sleep(step)
            waited += step

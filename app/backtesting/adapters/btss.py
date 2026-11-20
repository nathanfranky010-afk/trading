"""Map a BTSS decision onto an intent. Requested size stays empty."""

from __future__ import annotations

from app.backtesting.domain.intents import OrderIntent
from app.strategy.contracts import StrategyContext, signal_from
from app.strategy.replay import point_in_time


class BtssStrategyAdapter:
    """Call the existing evaluate function on the rows visible at the clock."""

    def __init__(self, strategy: object) -> None:
        self._strategy = strategy

    def on_event(self, context: StrategyContext) -> tuple[OrderIntent, ...]:
        visible = point_in_time(context)
        decision = self._strategy.evaluate(visible)  # type: ignore[attr-defined]
        signal = signal_from(self._strategy.name, self._strategy.version, visible, decision)  # type: ignore[attr-defined]
        return (
            OrderIntent(
                signal_id=signal.signal_id,
                strategy=self._strategy.name,  # type: ignore[attr-defined]
                version=self._strategy.version,  # type: ignore[attr-defined]
                as_of_block=visible.as_of_block,
                as_of=visible.as_of,
                lifecycle_id=visible.identity.lifecycle_id,
                netuid=visible.identity.netuid,
                action=decision.action,
                requested_size_rao=None,
                explanation=decision.reasons,
                execution_enabled=False,
            ),
        )

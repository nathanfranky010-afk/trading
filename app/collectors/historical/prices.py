"""CoinGecko TAO/USD points. Provider timestamps and payloads are stored as sent."""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy.orm import Session

from app.database.models import CollectionJob, TaoPriceHistory


def store_market_chart(
    session: Session,
    job: CollectionJob,
    payload: dict,
    *,
    retrieved_at: datetime,
) -> int:
    """Insert one row per price timestamp. Missing cap or volume stays NULL."""
    prices = _series(payload.get("prices"))
    caps = _series(payload.get("market_caps"))
    volumes = _series(payload.get("total_volumes"))
    written = 0
    last: datetime | None = None
    for stamp, price in prices.items():
        observed = datetime.fromtimestamp(stamp / 1000, tz=timezone.utc)
        point = {
            "prices": [stamp, price],
            "market_caps": [stamp, caps[stamp]] if stamp in caps else None,
            "total_volumes": [stamp, volumes[stamp]] if stamp in volumes else None,
        }
        session.add(
            TaoPriceHistory(
                provider="coingecko",
                observed_at=observed,
                price_usd=None if price is None else Decimal(str(price)),
                market_cap_usd=None if stamp not in caps or caps[stamp] is None else Decimal(str(caps[stamp])),
                volume_usd=(
                    None if stamp not in volumes or volumes[stamp] is None else Decimal(str(volumes[stamp]))
                ),
                retrieved_at=retrieved_at,
                raw=point,
            )
        )
        last = observed
        written += 1
    if last is not None:
        job.cursor = last.astimezone(timezone.utc).isoformat()
        job.status = "completed"
        job.last_error = None
    session.flush()
    return written


def _series(value: object) -> dict[int, object]:
    if not value:
        return {}
    points: dict[int, object] = {}
    for pair in value:  # type: ignore[union-attr]
        stamp, amount = pair
        points[int(stamp)] = amount
    return points

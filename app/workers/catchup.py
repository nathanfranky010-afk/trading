"""Jump a follower that is too far behind the stored head.

The block returned here becomes the watermark. Blocks at or before it are not
evaluated, and nothing is written for them. The blocks after it are the
warm-up that the next pass still walks. Indicator lookback is read from stored
analytics; this module does not invent candles, trades, or signals.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config.loader import environment_value
from app.core.errors import ConfigError

DEFAULT_MAX_LAG = 300
DEFAULT_WARMUP = 1250
NOMINAL_BLOCK_SECONDS = 12
BAR_SECONDS = 300
SKIP_PREFIX = "skipped:"


@dataclass(frozen=True)
class CatchupPolicy:
    max_lag: int
    warmup: int
    force: bool = False
    from_block: int | None = None

    def __post_init__(self) -> None:
        if self.max_lag < 0:
            raise ConfigError("max lag blocks must be zero or more")
        if self.warmup < 1:
            raise ConfigError("warm-up blocks must be at least 1")
        if self.from_block is not None and self.from_block < 0:
            raise ConfigError("--from-block must be zero or more")


def add_catchup_arguments(parser) -> None:
    parser.add_argument(
        "--skip-to-head",
        action="store_true",
        help="Jump to the head minus the warm-up even when the lag is inside the max",
    )
    parser.add_argument(
        "--from-block",
        type=int,
        default=None,
        help="Move the watermark to this block. Rows for the skipped gap are not invented",
    )


def policy_from_args(kind: str, args) -> CatchupPolicy:
    if args.skip_to_head and args.from_block is not None:
        raise ConfigError("pass either --skip-to-head or --from-block")
    return policy_from_env(kind, force=bool(args.skip_to_head), from_block=args.from_block)


def policy_from_env(kind: str, *, force: bool = False, from_block: int | None = None, environ=None) -> CatchupPolicy:
    """`kind` is STRATEGIES or ANALYTICS. Warm-up is shared. Zero max lag disables the automatic jump."""
    max_lag = _integer(f"BTIS_{kind}_MAX_LAG_BLOCKS", DEFAULT_MAX_LAG, environ)
    specific = environment_value(f"BTIS_{kind}_WARMUP_BLOCKS", environ=environ)
    if specific is None or specific.strip() == "":
        warmup = _integer("BTIS_CATCHUP_WARMUP_BLOCKS", DEFAULT_WARMUP, environ)
    else:
        warmup = _integer(f"BTIS_{kind}_WARMUP_BLOCKS", DEFAULT_WARMUP, environ)
    return CatchupPolicy(max_lag, warmup, force, from_block)


def retained_blocks(policy: CatchupPolicy) -> int:
    """Blocks left after an automatic jump. Staying inside the max lag avoids an immediate second jump."""
    if policy.max_lag <= 0:
        return policy.warmup
    return min(policy.warmup, policy.max_lag)


def lookback_span(warmup_blocks: int) -> timedelta:
    """Nominal time covered by the warm-up. 1,250 blocks is 50 five-minute bars."""
    bars = max(1, warmup_blocks * NOMINAL_BLOCK_SECONDS // BAR_SECONDS)
    return timedelta(seconds=bars * BAR_SECONDS)


def lookback_time(earliest: datetime, warmup_blocks: int) -> datetime:
    """When a stored candle at `earliest` is old enough for the warm-up lookback."""
    return earliest + lookback_span(warmup_blocks)


def skip_note(count: int, first: int, last: int, head: int) -> str:
    return f"{SKIP_PREFIX}{count}:{first}-{last}:head={head}"


def parse_held_head(note: str | None) -> int | None:
    if not isinstance(note, str) or SKIP_PREFIX not in note:
        return None
    marker = "head="
    index = note.rfind(marker)
    if index < 0:
        return None
    raw = note[index + len(marker):].split()[0]
    try:
        return int(raw)
    except ValueError:
        return None


def skip_watermark(
    watermark: int | None,
    head: int,
    policy: CatchupPolicy,
    *,
    held_head: int | None = None,
) -> int | None:
    """New watermark, or None when this pass should keep walking.

    The result is always below `head`. A jump that was already recorded is
    left in place until the chain moves more than the max lag past that head,
    so the warm-up is not skipped again on the next pass.
    """
    if policy.from_block is not None:
        target = policy.from_block
        if watermark is not None and target <= watermark:
            return None
        if target >= head:
            return None
        return target
    if watermark is None or (policy.max_lag == 0 and not policy.force):
        return None
    lag = head - watermark
    if lag <= 0:
        return None
    if not policy.force and lag <= policy.max_lag:
        return None
    if (
        held_head is not None
        and not policy.force
        and head - held_head <= policy.max_lag
        and watermark >= held_head - policy.warmup
        and watermark < held_head
    ):
        return None
    target = head - retained_blocks(policy)
    if target <= watermark or target >= head:
        return None
    return target


def analytics_resume_block(
    previous: int | None,
    segment_first: int,
    head: int,
    policy: CatchupPolicy,
    *,
    held_head: int | None = None,
) -> tuple[int, int | None]:
    """Start block, and the last block treated as already done.

    The processed window is the indicator lookback plus the retained tail.
    A first pass (`previous is None`) does not skip. The start stays inside
    the stored segment.
    """
    start = segment_first if previous is None or previous < segment_first else previous + 1
    if previous is None or start > head:
        return start, None
    if policy.from_block is not None:
        target = skip_watermark(previous, head, policy, held_head=held_head)
        if target is None:
            return start, None
        return max(start, target + 1), target
    if skip_watermark(previous, head, policy, held_head=held_head) is None:
        return start, None
    window = policy.warmup + retained_blocks(policy)
    resume = head - window
    if resume < previous:
        return start, None
    return max(start, resume + 1), resume


def stored_block_at_or_before(session: Session, block: int) -> int | None:
    from app.database.models import Block

    row = session.get(Block, block)
    if row is not None:
        return int(row.block_number)
    found = session.scalars(
        select(Block.block_number).where(Block.block_number <= block).order_by(Block.block_number.desc()).limit(1)
    ).first()
    return None if found is None else int(found)


def _integer(name: str, default: int, environ) -> int:
    raw = environment_value(name, environ=environ)
    if raw is None or raw.strip() == "":
        return default
    try:
        return int(raw)
    except ValueError as exc:
        raise ConfigError(f"{name} must be an integer") from exc

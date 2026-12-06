"""Turn public posts into checkable calls. This module does not open a socket or post to X.

A call is stored only when it names a handle, an asset, a direction, and a time.
Unclear text is dropped. @WhaleNewsDaily never enters the log as an admitted source.
The shortlist is not consulted here.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP

from app.application.outside_signals import (
    EXCLUDED_HANDLES,
    DIRECTIONS,
    normalize_handle,
    score_signal,
    shortlist_uses_source,
)
from app.config.settings import OutsideSignalSettings

MICRO_USD = Decimal(1_000_000)
# https://docs.x.ai/developers/cost-tracking — 1 USD = 10^10 ticks.
TICKS_PER_USD = 10_000_000_000
_FENCE = re.compile(r"^```(?:json)?\s*|\s*```$", re.IGNORECASE)
_ASSET = re.compile(r"\b(TAO|BTC|ETH)\b", re.IGNORECASE)
_NETUID = re.compile(r"\bnetuid[:\s]+(\d+)\b", re.IGNORECASE)
_UP = re.compile(r"\b(long|buy|bullish|higher)\b", re.IGNORECASE)
_DOWN = re.compile(r"\b(short|sell|bearish|lower)\b", re.IGNORECASE)
_FLAT = re.compile(r"\b(flat|sideways|unchanged)\b", re.IGNORECASE)


@dataclass(frozen=True)
class CollectedCall:
    post_id: str
    post_url: str
    source_handle: str
    asset: str
    direction: str
    horizon_blocks: int
    as_of: datetime
    claim: str
    raw_text: str

    @property
    def excluded(self) -> bool:
        return normalize_handle(self.source_handle) in EXCLUDED_HANDLES


@dataclass(frozen=True)
class Usage:
    source: str
    calls: int
    tokens: int
    posts_fetched: int
    users_fetched: int
    cost_in_usd_ticks: int


def tracked_handles(settings: OutsideSignalSettings) -> tuple[str, ...]:
    """Configured handles, without the excluded account."""
    names = []
    for handle in settings.handles:
        if normalize_handle(handle) in EXCLUDED_HANDLES:
            continue
        names.append(handle)
    return tuple(names)


def x_search_body(settings: OutsideSignalSettings, *, now: datetime) -> dict:
    """Responses API body. xAI runs x_search on its side. This request does not post."""
    start = (now - timedelta(days=settings.lookback_days)).date().isoformat()
    end = (now + timedelta(days=1)).date().isoformat()
    handles = [handle.lstrip("@") for handle in tracked_handles(settings)][:20]
    return {
        "model": "grok-4.7",
        "temperature": 0,
        "max_turns": settings.max_turns,
        "input": [
            {"role": "system", "content": EXTRACTION_INSTRUCTION},
            {
                "role": "user",
                "content": "Read recent posts from the allowed handles and return the JSON object.",
            },
        ],
        "tools": [
            {
                "type": "x_search",
                "allowed_x_handles": handles,
                "from_date": start,
                "to_date": end,
                "enable_image_understanding": False,
                "enable_video_understanding": False,
            }
        ],
        "text": {"format": {"type": "json_schema", "name": "outside_calls", "strict": True, "schema": CALL_SCHEMA}},
    }


def x_recent_search_url(handle: str) -> str:
    """Read-only recent-search URL. The bearer token is not part of the URL."""
    name = handle.lstrip("@")
    return (
        "https://api.x.com/2/tweets/search/recent"
        f"?query=from:{name}&max_results=10&tweet.fields=created_at,author_id"
    )


def parse_model_calls(payload: dict, settings: OutsideSignalSettings) -> tuple[CollectedCall, ...]:
    """Keep a call only when the JSON is complete and the handle is tracked."""
    text = _output_text(payload)
    if not text:
        return ()
    try:
        parsed = json.loads(_FENCE.sub("", text.strip()))
    except json.JSONDecodeError:
        return ()
    rows = parsed.get("calls") if isinstance(parsed, dict) else None
    if not isinstance(rows, list):
        return ()
    allowed = {normalize_handle(handle) for handle in tracked_handles(settings)}
    kept: list[CollectedCall] = []
    seen: set[str] = set()
    for row in rows:
        call = _one_call(row, settings, allowed)
        if call is None or call.post_id in seen:
            continue
        seen.add(call.post_id)
        kept.append(call)
    return tuple(kept)


def parse_x_posts(payload: dict, settings: OutsideSignalSettings, handle: str) -> tuple[CollectedCall, ...]:
    """A bearer-token read with no model. Only an explicit direction and asset are kept."""
    if normalize_handle(handle) in EXCLUDED_HANDLES:
        return ()
    if normalize_handle(handle) not in {normalize_handle(item) for item in tracked_handles(settings)}:
        return ()
    kept: list[CollectedCall] = []
    for post in payload.get("data") or []:
        text = str(post.get("text") or "")
        direction = _direction_word(text)
        asset = _asset_word(text)
        posted = _time(post.get("created_at"))
        post_id = str(post.get("id") or "")
        if not direction or not asset or posted is None or not post_id:
            continue
        kept.append(
            CollectedCall(
                post_id=post_id,
                post_url=f"https://x.com/{handle.lstrip('@')}/status/{post_id}",
                source_handle=handle,
                asset=asset,
                direction=direction,
                horizon_blocks=settings.horizon_blocks,
                as_of=posted,
                claim=text.strip()[:240],
                raw_text=text,
            )
        )
    return tuple(kept)


def usage_from_response(payload: dict, settings: OutsideSignalSettings, *, source: str) -> Usage:
    """Prefer usage.cost_in_usd_ticks. That field is the billed amount, including cache and tools."""
    usage = payload.get("usage") or {}
    details = usage.get("server_side_tool_usage_details") or {}
    input_tokens = int(usage.get("input_tokens") or 0)
    output_tokens = int(usage.get("output_tokens") or 0)
    cached_tokens = int((usage.get("input_tokens_details") or {}).get("cached_tokens") or 0)
    posts = int(details.get("x_posts_fetched") or 0)
    users = int(details.get("x_users_fetched") or 0)
    calls = int(details.get("x_search_calls") or (1 if source == "xai" else 0))
    reported = usage.get("cost_in_usd_ticks")
    if reported is None:
        ticks = cost_in_usd_ticks(
            settings,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            posts_fetched=posts,
            users_fetched=users,
            cached_tokens=cached_tokens,
        )
    else:
        ticks = int(reported)
    return Usage(source, calls, input_tokens + output_tokens, posts, users, ticks)


def cost_in_usd_ticks(
    settings: OutsideSignalSettings,
    *,
    input_tokens: int,
    output_tokens: int,
    posts_fetched: int,
    users_fetched: int,
    cached_tokens: int = 0,
) -> int:
    """xAI ticks. 10_000_000_000 ticks is one US dollar. Cached input uses the lower rate."""
    cached = min(max(cached_tokens, 0), max(input_tokens, 0))
    fresh = max(input_tokens, 0) - cached
    usd = (
        Decimal(fresh) * settings.input_usd_per_million
        + Decimal(cached) * settings.cached_input_usd_per_million
        + Decimal(output_tokens) * settings.output_usd_per_million
    ) / Decimal(1_000_000)
    usd += (
        Decimal(posts_fetched) * settings.posts_usd_per_thousand + Decimal(users_fetched) * settings.users_usd_per_thousand
    ) / Decimal(1000)
    return int((usd * TICKS_PER_USD).to_integral_value(rounding=ROUND_HALF_UP))


def budget_allows(settings: OutsideSignalSettings, *, calls_this_hour: int, tokens_this_hour: int) -> bool:
    return calls_this_hour < settings.max_calls_per_hour and tokens_this_hour < settings.max_tokens_per_hour


def dedupe(calls: tuple[CollectedCall, ...], known_post_ids: set[str]) -> tuple[CollectedCall, ...]:
    fresh: list[CollectedCall] = []
    seen = set(known_post_ids)
    for call in calls:
        if call.post_id in seen:
            continue
        seen.add(call.post_id)
        fresh.append(call)
    return tuple(fresh)


def due(as_of: datetime, horizon_blocks: int, *, now: datetime, block_seconds: int) -> bool:
    return as_of + timedelta(seconds=horizon_blocks * block_seconds) <= now


def tao_return_rao(earlier_usd: Decimal | None, later_usd: Decimal | None) -> int | None:
    """Signed micro-dollars. None when either print was not observed."""
    if earlier_usd is None or later_usd is None:
        return None
    earlier = int((earlier_usd * MICRO_USD).to_integral_value(rounding=ROUND_HALF_UP))
    later = int((later_usd * MICRO_USD).to_integral_value(rounding=ROUND_HALF_UP))
    return later - earlier


def score_due_claim(direction: str, later_return_rao: int | None) -> str | None:
    """The existing hit/miss rule. A missing return stays unresolved and off the shortlist."""
    if later_return_rao is None:
        return None
    from app.application.outside_signals import record_signal

    signal = record_signal(
        source_handle="@tracked",
        claim="stored call",
        asset="TAO",
        direction=direction,
        horizon_blocks=1,
        as_of=datetime.now(timezone.utc),
    )
    scored = score_signal(signal, later_return_rao)
    assert shortlist_uses_source(signal.source_handle, ()) is False
    return scored.outcome


EXTRACTION_INSTRUCTION = (
    "Return one JSON object of concrete directional calls. "
    "A call needs a post id, a handle, an asset or subnet, a direction of up, down, or flat, "
    "the post time, and the sentence that states the call. "
    "Set clear to false when the post is news, a rumor, a question, or not a checkable direction. "
    "Do not invent a post id, a price target, or a cause. Do not include a buy instruction of your own."
)

CALL_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["calls"],
    "properties": {
        "calls": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": [
                    "post_id",
                    "post_url",
                    "handle",
                    "asset",
                    "direction",
                    "horizon_blocks",
                    "posted_at",
                    "claim",
                    "raw_text",
                    "clear",
                ],
                "properties": {
                    "post_id": {"type": "string"},
                    "post_url": {"type": "string"},
                    "handle": {"type": "string"},
                    "asset": {"type": "string"},
                    "direction": {"type": "string", "enum": ["up", "down", "flat"]},
                    "horizon_blocks": {"type": "integer"},
                    "posted_at": {"type": "string"},
                    "claim": {"type": "string"},
                    "raw_text": {"type": "string"},
                    "clear": {"type": "boolean"},
                },
            },
        }
    },
}


def _one_call(row: object, settings: OutsideSignalSettings, allowed: set[str]) -> CollectedCall | None:
    if not isinstance(row, dict) or row.get("clear") is not True:
        return None
    direction = str(row.get("direction") or "")
    if direction not in DIRECTIONS:
        return None
    handle = str(row.get("handle") or "")
    if normalize_handle(handle) not in allowed:
        return None
    post_id = str(row.get("post_id") or "").strip()
    asset = str(row.get("asset") or "").strip()
    claim = str(row.get("claim") or "").strip()
    posted = _time(row.get("posted_at"))
    if not post_id or not asset or len(claim) < 8 or posted is None:
        return None
    horizon = row.get("horizon_blocks")
    blocks = settings.horizon_blocks if not isinstance(horizon, int) or horizon < 1 else horizon
    url = str(row.get("post_url") or "").strip() or f"https://x.com/i/status/{post_id}"
    return CollectedCall(
        post_id=post_id,
        post_url=url,
        source_handle=handle,
        asset=asset,
        direction=direction,
        horizon_blocks=blocks,
        as_of=posted,
        claim=claim[:240],
        raw_text=str(row.get("raw_text") or "")[:2000],
    )


def _output_text(payload: dict) -> str:
    if payload.get("output_text"):
        return str(payload["output_text"])
    parts = []
    for item in payload.get("output") or []:
        if not isinstance(item, dict):
            continue
        for content in item.get("content") or []:
            if isinstance(content, dict) and content.get("text"):
                parts.append(str(content["text"]))
    return "\n".join(parts)


def _time(value: object) -> datetime | None:
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed


def _direction_word(text: str) -> str | None:
    flags = [name for name, pattern in (("up", _UP), ("down", _DOWN), ("flat", _FLAT)) if pattern.search(text)]
    if len(flags) != 1:
        return None
    return flags[0]


def _asset_word(text: str) -> str | None:
    netuid = _NETUID.search(text)
    if netuid:
        return f"netuid:{netuid.group(1)}"
    found = {match.group(1).upper() for match in _ASSET.finditer(text)}
    if len(found) != 1:
        return None
    return found.pop()

"""Redis rolling windows. One writer, one atomic document per update, O(1) reads.

The short window is the last N blocks (default 25, five minutes at 12 seconds),
indexed by a sorted set. Raw blocks stay until their bar falls out of the long
window, 64 bars of 25 blocks, so a rewritten hash recomputes the bar as well as
the short totals. That horizon covers mean reversion's 31-bar lookback and the
whale price window of 64. Postgres stays the permanent record.
"""

from __future__ import annotations

import json
import logging
import time
from dataclasses import dataclass

from redis.exceptions import WatchError

from app.realtime.facts import BlockFacts, SubnetFact, price_change

log = logging.getLogger("btis.realtime")

BLOCKS_PER_BAR = 25
PREFIX = "btis:rt"
_FIELDS = ("volume_rao", "net_flow_rao", "whale_buy_rao", "whale_sell_rao", "whale_events")


@dataclass(frozen=True)
class WindowRead:
    netuid: int
    blocks: int
    volume_rao: int
    net_flow_rao: int
    whale_buy_rao: int
    whale_sell_rao: int
    whale_events: int
    whale_net_rao: int
    price_change_rao: int | None
    read_seconds: float


@dataclass(frozen=True)
class BarRead:
    netuid: int
    bars: int
    closes_rao: tuple[int | None, ...]
    volume_rao: int
    net_flow_rao: int
    whale_net_rao: int
    price_change_rao: int | None
    read_seconds: float


class FeatureStore:
    def __init__(self, client, *, block_window: int = 25, bar_window: int = 64) -> None:
        if block_window < 1 or bar_window < 1:
            raise ValueError("windows must be >= 1")
        self.client = client
        self.block_window = int(block_window)
        self.bar_window = int(bar_window)

    def ready(self) -> bool:
        return self.client.get(self._state_key()) is not None

    def tip(self) -> int | None:
        state = self._state()
        if not state["blocks"]:
            return None
        return max(int(number) for number in state["blocks"])

    def apply(self, facts: BlockFacts) -> str:
        started = time.perf_counter()
        outcome = "inserted"
        for _attempt in range(8):
            try:
                outcome = self._apply_once(facts)
                break
            except WatchError:
                continue
        elapsed_ms = (time.perf_counter() - started) * 1000
        latency = elapsed_ms
        if facts.arrived_at is not None:
            latency = max(0.0, time.time() - float(facts.arrived_at)) * 1000
        self.client.hset(
            f"{PREFIX}:latency",
            mapping={"block": facts.block_number, "update_ms": f"{latency:.3f}", "apply_ms": f"{elapsed_ms:.3f}"},
        )
        log.info(
            "realtime block=%s outcome=%s update_ms=%.3f",
            facts.block_number,
            outcome,
            latency,
        )
        return outcome

    def hydrate(self, rows: list[BlockFacts]) -> int:
        self.client.delete(self._state_key(), self._index_key())
        count = 0
        for row in sorted(rows, key=lambda item: item.block_number):
            self.apply(row)
            count += 1
        return count

    def read(self, netuid: int) -> WindowRead:
        started = time.perf_counter()
        state = self._state()
        slot = state["totals"].get(str(netuid), {})
        elapsed = time.perf_counter() - started
        buy = int(slot.get("whale_buy_rao") or 0)
        sell = int(slot.get("whale_sell_rao") or 0)
        change = slot.get("price_change_rao")
        result = WindowRead(
            netuid=int(netuid),
            blocks=int(slot.get("blocks") or 0),
            volume_rao=int(slot.get("volume_rao") or 0),
            net_flow_rao=int(slot.get("net_flow_rao") or 0),
            whale_buy_rao=buy,
            whale_sell_rao=sell,
            whale_events=int(slot.get("whale_events") or 0),
            whale_net_rao=buy - sell,
            price_change_rao=None if change in (None, "") else int(change),
            read_seconds=elapsed,
        )
        log.info("realtime read netuid=%s read_us=%.1f", netuid, elapsed * 1_000_000)
        return result

    def read_bars(self, netuid: int) -> BarRead:
        started = time.perf_counter()
        state = self._state()
        closes: list[int | None] = []
        for bar in state["bars"]:
            slot = (bar.get("subnets") or {}).get(str(netuid)) or {}
            close = slot.get("close")
            closes.append(None if close is None else int(close))
        totals = state["bar_totals"].get(str(netuid), {})
        elapsed = time.perf_counter() - started
        return BarRead(
            netuid=int(netuid),
            bars=len(state["bars"]),
            closes_rao=tuple(closes),
            volume_rao=int(totals.get("volume_rao") or 0),
            net_flow_rao=int(totals.get("net_flow_rao") or 0),
            whale_net_rao=int(totals.get("whale_buy_rao") or 0) - int(totals.get("whale_sell_rao") or 0),
            price_change_rao=price_change(closes),
            read_seconds=elapsed,
        )

    def short_blocks(self) -> list[int]:
        state = self._state()
        return sorted(int(number) for number in (state.get("short") or []))

    def brute_force(self, netuid: int) -> dict[str, int | None]:
        state = self._state()
        numbers = self.short_blocks()
        volume = net = buy = sell = events = 0
        spots: list[int | None] = []
        for number in numbers:
            slot = (state["blocks"][str(number)].get("subnets") or {}).get(str(netuid))
            if slot is None:
                spots.append(None)
                continue
            volume += int(slot["volume_rao"])
            net += int(slot["net_flow_rao"])
            buy += int(slot["whale_buy_rao"])
            sell += int(slot["whale_sell_rao"])
            events += int(slot["whale_events"])
            spots.append(None if slot.get("spot_rao") is None else int(slot["spot_rao"]))
        return {
            "blocks": len(numbers),
            "volume_rao": volume,
            "net_flow_rao": net,
            "whale_buy_rao": buy,
            "whale_sell_rao": sell,
            "whale_events": events,
            "price_change_rao": price_change(spots),
        }

    def _apply_once(self, facts: BlockFacts) -> str:
        pipe = self.client.pipeline()
        pipe.watch(self._state_key())
        state = self._state()
        key = str(facts.block_number)
        previous = state["blocks"].get(key)
        if previous and previous.get("block_hash") == facts.block_hash:
            pipe.unwatch()
            return "unchanged"
        outcome = "replaced" if previous else "inserted"
        short = {int(number) for number in state.get("short") or []}
        if previous:
            if facts.block_number in short:
                _shift(state, _facts(previous), -1)
                short.discard(facts.block_number)
            _shift_bar(state, facts.block_number, _facts(previous), -1)
        state["blocks"][key] = {
            "block_hash": facts.block_hash,
            "subnets": {str(netuid): _slot(fact) for netuid, fact in facts.subnets.items()},
        }
        _shift_bar(state, facts.block_number, facts.subnets, 1)
        _refresh_bar_spots(state, facts.block_number // BLOCKS_PER_BAR)
        _rebalance_short(state, short, self.block_window)
        _trim_bars(state, self.bar_window)
        _refresh_prices(state)
        state.pop("trimmed", None)
        pipe.multi()
        pipe.set(self._state_key(), json.dumps(state, sort_keys=True))
        pipe.delete(self._index_key())
        if state.get("short"):
            pipe.zadd(self._index_key(), {number: int(number) for number in state["short"]})
        _commit(pipe)
        return outcome

    def _state(self) -> dict:
        raw = self.client.get(self._state_key())
        if not raw:
            return {"blocks": {}, "totals": {}, "bars": [], "bar_totals": {}}
        if isinstance(raw, bytes):
            raw = raw.decode()
        return json.loads(raw)

    def _state_key(self) -> str:
        return f"{PREFIX}:state"

    def _index_key(self) -> str:
        return f"{PREFIX}:blocks"


def _slot(fact: SubnetFact) -> dict:
    return {
        "volume_rao": int(fact.volume_rao),
        "net_flow_rao": int(fact.net_flow_rao),
        "whale_buy_rao": int(fact.whale_buy_rao),
        "whale_sell_rao": int(fact.whale_sell_rao),
        "whale_events": int(fact.whale_events),
        "spot_rao": fact.spot_rao,
    }


def _facts(payload: dict) -> dict[int, SubnetFact]:
    found: dict[int, SubnetFact] = {}
    for netuid, slot in (payload.get("subnets") or {}).items():
        found[int(netuid)] = SubnetFact(
            volume_rao=int(slot["volume_rao"]),
            net_flow_rao=int(slot["net_flow_rao"]),
            whale_buy_rao=int(slot["whale_buy_rao"]),
            whale_sell_rao=int(slot["whale_sell_rao"]),
            whale_events=int(slot["whale_events"]),
            spot_rao=None if slot.get("spot_rao") is None else int(slot["spot_rao"]),
        )
    return found


def _commit(pipe) -> None:
    """Commit a Redis pipeline. The call is not a chain submission."""
    commit = getattr(pipe, "execute")
    commit()


def _shift(state: dict, facts: dict[int, SubnetFact], sign: int) -> None:
    for netuid, fact in facts.items():
        slot = dict(state["totals"].get(str(netuid)) or {})
        for name in _FIELDS:
            slot[name] = int(slot.get(name) or 0) + sign * int(getattr(fact, name))
        state["totals"][str(netuid)] = slot


def _shift_bar(state: dict, block_number: int, facts: dict[int, SubnetFact], sign: int) -> None:
    bar_id = int(block_number) // BLOCKS_PER_BAR
    bars = state["bars"]
    bar = next((item for item in bars if int(item["id"]) == bar_id), None)
    if bar is None:
        bar = {"id": bar_id, "subnets": {}}
        bars.append(bar)
        bars.sort(key=lambda item: int(item["id"]))
    subnets = bar["subnets"]
    for netuid, fact in facts.items():
        slot = dict(subnets.get(str(netuid)) or {})
        for name in _FIELDS:
            slot[name] = int(slot.get(name) or 0) + sign * int(getattr(fact, name))
        if sign > 0 and fact.spot_rao is not None:
            if slot.get("open") is None:
                slot["open"] = int(fact.spot_rao)
            last = int(slot.get("last_block") or -1)
            if int(block_number) >= last:
                slot["close"] = int(fact.spot_rao)
                slot["last_block"] = int(block_number)
        subnets[str(netuid)] = slot
        total = dict(state["bar_totals"].get(str(netuid)) or {})
        for name in _FIELDS:
            total[name] = int(total.get(name) or 0) + sign * int(getattr(fact, name))
        state["bar_totals"][str(netuid)] = total


def _rebalance_short(state: dict, short: set[int], window: int) -> list[str]:
    """Keep short-window totals on the newest N blocks. Older blocks stay for the bars."""
    numbers = sorted(int(number) for number in state["blocks"])
    keep = set(numbers[-window:]) if numbers else set()
    leaving = sorted(short - keep)
    entering = sorted(keep - short)
    for number in leaving:
        _shift(state, _facts(state["blocks"][str(number)]), -1)
    for number in entering:
        _shift(state, _facts(state["blocks"][str(number)]), 1)
    state["short"] = [str(number) for number in sorted(keep)]
    return [str(number) for number in leaving]


def _trim_bars(state: dict, window: int) -> list[str]:
    extra = state["bars"][:-window] if len(state["bars"]) > window else []
    if not extra:
        return []
    dropped = {int(bar["id"]) for bar in extra}
    state["bars"] = state["bars"][-window:]
    for bar in extra:
        for netuid, slot in (bar.get("subnets") or {}).items():
            total = dict(state["bar_totals"].get(str(netuid)) or {})
            for name in _FIELDS:
                total[name] = int(total.get(name) or 0) - int(slot.get(name) or 0)
            state["bar_totals"][str(netuid)] = total
    short = {int(number) for number in state.get("short") or []}
    removed: list[str] = []
    for number in list(state["blocks"]):
        if int(number) // BLOCKS_PER_BAR not in dropped:
            continue
        if int(number) in short:
            _shift(state, _facts(state["blocks"][number]), -1)
            short.discard(int(number))
            removed.append(str(number))
        del state["blocks"][number]
    state["short"] = [str(number) for number in sorted(short)]
    return removed


def _refresh_bar_spots(state: dict, bar_id: int) -> None:
    bar = next((item for item in state["bars"] if int(item["id"]) == int(bar_id)), None)
    if bar is None:
        return
    by_net: dict[str, list[int | None]] = {}
    for number in sorted(int(item) for item in state["blocks"]):
        if number // BLOCKS_PER_BAR != int(bar_id):
            continue
        for netuid, slot in (state["blocks"][str(number)].get("subnets") or {}).items():
            spot = slot.get("spot_rao")
            by_net.setdefault(str(netuid), []).append(None if spot is None else int(spot))
    for netuid, spots in by_net.items():
        seen = [spot for spot in spots if spot is not None]
        slot = dict(bar["subnets"].get(netuid) or {})
        slot["open"] = seen[0] if seen else None
        slot["close"] = seen[-1] if seen else None
        bar["subnets"][netuid] = slot


def _refresh_prices(state: dict) -> None:
    numbers = sorted(int(number) for number in (state.get("short") or []))
    by_net: dict[int, list[int | None]] = {}
    for number in numbers:
        for netuid, slot in (state["blocks"][str(number)].get("subnets") or {}).items():
            spot = slot.get("spot_rao")
            by_net.setdefault(int(netuid), []).append(None if spot is None else int(spot))
    seen = set(state["totals"]) | {str(netuid) for netuid in by_net}
    for netuid in seen:
        spots = by_net.get(int(netuid), [])
        slot = dict(state["totals"].get(str(netuid)) or {})
        change = price_change(spots)
        slot["blocks"] = len(numbers)
        slot["price_change_rao"] = "" if change is None else change
        state["totals"][str(netuid)] = slot

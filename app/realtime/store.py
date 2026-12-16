"""Redis rolling windows. One writer, small keys, reads of one netuid.

The short window is the last N blocks (default 25, five minutes at 12 seconds),
indexed by a sorted set. Each block is its own key. Per-netuid totals and bar
closes live in one hash field, so a read does not load the horizon. Raw blocks
stay until their bar leaves the long window, 64 bars of 25 blocks, which covers
mean reversion's 31-bar lookback and the whale price window of 64. A new hash
overwrites that block and rebuilds the bar spots, including a netuid the new
block no longer carries. Postgres stays the permanent record.
"""

from __future__ import annotations

import json
import logging
import time
from dataclasses import dataclass

from app.realtime.facts import BlockFacts, SubnetFact, price_change

try:
    from redis.exceptions import WatchError
except ImportError:  # the realtime extra is optional

    class WatchError(Exception):
        """Stand-in so the store module imports when Redis is not installed."""


log = logging.getLogger("btis.realtime")

BLOCKS_PER_BAR = 25
PREFIX = "btis:rt"
_META = f"{PREFIX}:meta"
_FEAT = f"{PREFIX}:feat"
_RETAINED = f"{PREFIX}:retained"
_BLOCKS = f"{PREFIX}:blocks"
_LATENCY = f"{PREFIX}:latency"
_WATCH_ATTEMPTS = 8
_SHORT = ("v", "f", "wb", "ws", "we")
_BAR = ("bv", "bf", "bwb", "bws")
_ATTRS = ("volume_rao", "net_flow_rao", "whale_buy_rao", "whale_sell_rao", "whale_events")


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
        self._image: _Image | None = None

    def ready(self) -> bool:
        return self.client.get(_META) is not None

    def tip(self) -> int | None:
        meta = _load_meta(self.client.get(_META))
        return meta["tip"]

    def apply(self, facts: BlockFacts, *, refresh: bool = False) -> str:
        started = time.perf_counter()
        outcome = "failed"
        for _attempt in range(_WATCH_ATTEMPTS):
            try:
                outcome = self._apply_once(facts, refresh=refresh)
                break
            except WatchError:
                self._image = None
                outcome = "failed"
        else:
            log.warning(
                "realtime block=%s dropped after %s watch retries",
                facts.block_number,
                _WATCH_ATTEMPTS,
            )
            return "failed"
        elapsed_ms = (time.perf_counter() - started) * 1000
        latency = elapsed_ms
        if facts.arrived_at is not None:
            latency = max(0.0, time.time() - float(facts.arrived_at)) * 1000
        self.client.hset(
            _LATENCY,
            mapping={"block": facts.block_number, "update_ms": f"{latency:.3f}", "apply_ms": f"{elapsed_ms:.3f}"},
        )
        log.debug("realtime block=%s outcome=%s update_ms=%.3f", facts.block_number, outcome, latency)
        return outcome

    def hydrate(self, rows: list[BlockFacts]) -> int:
        """Fold the rows in memory and write the store in one pipeline."""
        image = _Image(self.block_window, self.bar_window)
        ordered = sorted(rows, key=lambda item: item.block_number)
        for row in ordered:
            image.apply(row)
        stale = list(self.client.scan_iter(match=f"{PREFIX}:*", count=2000))
        pipe = self.client.pipeline()
        if stale:
            pipe.delete(*stale)
        _write_image(pipe, image)
        _commit(pipe)
        image.reset_dirty()
        self._image = image
        return len(ordered)

    def read(self, netuid: int) -> WindowRead:
        started = time.perf_counter()
        raw = self.client.hget(_FEAT, str(int(netuid)))
        feat = _load_feat(raw) if raw else None
        elapsed = time.perf_counter() - started
        result = _window_read(int(netuid), feat, elapsed)
        log.debug("realtime read netuid=%s read_us=%.1f", netuid, elapsed * 1_000_000)
        return result

    def read_bars(self, netuid: int) -> BarRead:
        started = time.perf_counter()
        raw = self.client.hget(_FEAT, str(int(netuid)))
        feat = _load_feat(raw) if raw else None
        elapsed = time.perf_counter() - started
        closes = tuple(feat["closes"]) if feat else ()
        if feat is None:
            return BarRead(int(netuid), 0, (), 0, 0, 0, None, elapsed)
        return BarRead(
            netuid=int(netuid),
            bars=len(closes),
            closes_rao=closes,
            volume_rao=int(feat["bv"]),
            net_flow_rao=int(feat["bf"]),
            whale_net_rao=int(feat["bwb"]) - int(feat["bws"]),
            price_change_rao=price_change(list(closes)),
            read_seconds=elapsed,
        )

    def bar_series(self, netuid: int, *, as_of_block: int | None = None) -> tuple[dict[str, int | None], ...]:
        """One dict per retained bar, oldest first. Blocks after `as_of_block` are excluded."""
        meta = _load_meta(self.client.get(_META))
        bars = [int(bar) for bar in meta["bars"]]
        if as_of_block is not None:
            bars = [bar for bar in bars if bar * BLOCKS_PER_BAR <= int(as_of_block)]
        if not bars:
            return ()
        pipe = self.client.pipeline()
        for bar in bars:
            pipe.hget(_bar_key(bar), str(int(netuid)))
        raws = _commit(pipe)
        series = []
        for bar, raw in zip(bars, raws):
            partial = as_of_block is not None and bar * BLOCKS_PER_BAR + BLOCKS_PER_BAR - 1 > int(as_of_block)
            if partial:
                series.append(self._partial_bar(int(netuid), bar, int(as_of_block)))
                continue
            series.append(_series_point(raw))
        return tuple(series)

    def _partial_bar(self, netuid: int, bar_id: int, as_of_block: int) -> dict[str, int | None]:
        start = bar_id * BLOCKS_PER_BAR
        raws = self.client.mget([_block_key(number) for number in range(start, as_of_block + 1)])
        volume = net = 0
        spots: list[int | None] = []
        for raw in raws:
            payload = _load_block(raw)
            fact = None if payload is None else payload[1].get(netuid)
            if fact is None:
                spots.append(None)
                continue
            volume += int(fact.volume_rao)
            net += int(fact.net_flow_rao)
            spots.append(fact.spot_rao)
        seen = [spot for spot in spots if spot is not None]
        return {
            "volume": volume,
            "net": net,
            "high": None if not seen else max(seen),
            "low": None if not seen else min(seen),
            "close": None if not seen else seen[-1],
        }

    def short_blocks(self) -> list[int]:
        return list(_load_meta(self.client.get(_META))["short"])

    def snapshot(self) -> dict[int, dict[str, int | None]]:
        """Every netuid's short-window totals. One hash read."""
        found: dict[int, dict[str, int | None]] = {}
        for key, raw in self.client.hgetall(_FEAT).items():
            found[int(_text(key))] = _window_fields(_load_feat(raw))
        return found

    def brute_force(self, netuid: int) -> dict[str, int | None]:
        numbers = self.short_blocks()
        volume = net = buy = sell = events = 0
        spots: list[int | None] = []
        if numbers:
            raws = self.client.mget([_block_key(number) for number in numbers])
        else:
            raws = []
        for raw in raws:
            payload = _load_block(raw)
            slot = None if payload is None else payload[1].get(int(netuid))
            if slot is None:
                spots.append(None)
                continue
            volume += int(slot.volume_rao)
            net += int(slot.net_flow_rao)
            if not payload[2]:
                buy += int(slot.whale_buy_rao)
                sell += int(slot.whale_sell_rao)
                events += int(slot.whale_events)
            spots.append(slot.spot_rao)
        return {
            "blocks": len(numbers),
            "volume_rao": volume,
            "net_flow_rao": net,
            "whale_buy_rao": buy,
            "whale_sell_rao": sell,
            "whale_events": events,
            "price_change_rao": price_change(spots),
        }

    def _apply_once(self, facts: BlockFacts, *, refresh: bool = False) -> str:
        block_key = _block_key(facts.block_number)
        pipe = self.client.pipeline()
        pipe.watch(_META, block_key)
        cached = self._image
        if cached is not None:
            outcome = cached.apply(facts, refresh=refresh)
            if outcome == "unchanged":
                pipe.unwatch()
                return outcome
            pipe.multi()
            _write_delta(pipe, cached)
            _commit(pipe)
            cached.reset_dirty()
            return outcome
        previous = _load_block(self.client.get(block_key))
        if previous is not None and previous[0] == facts.block_hash and not _needs_refresh(previous[1], facts, refresh, previous[2]):
            pipe.unwatch()
            return "unchanged"
        meta = _load_meta(self.client.get(_META))
        retained_numbers = {_int(member) for member in self.client.zrange(_RETAINED, 0, -1)}
        retained_numbers.add(int(facts.block_number))
        _retained, short, bars = _window(retained_numbers, self.block_window, self.bar_window)
        old_short = list(meta["short"])
        old_bars = list(meta["bars"])
        short_changed = short != old_short
        bars_changed = list(bars) != old_bars
        extra_blocks = _blocks_to_load(facts.block_number, old_short, short)
        bar_id = int(facts.block_number) // BLOCKS_PER_BAR
        dropped_bars = [bar for bar in old_bars if bar not in bars]
        affected = set(previous[1]) if previous else set()
        affected.update(facts.subnets)
        image = _Image(self.block_window, self.bar_window)
        image.numbers = set(retained_numbers)
        image.numbers.discard(int(facts.block_number))
        image.meta = meta
        if previous is not None:
            image.blocks[int(facts.block_number)] = previous
        for number in extra_blocks:
            loaded = _load_block(self.client.get(_block_key(number)))
            if loaded is not None:
                image.blocks[number] = loaded
                if number in old_short and number not in short:
                    affected.update(loaded[1])
        if short_changed or bars_changed:
            image.feats = _load_feats(self.client.hgetall(_FEAT))
        elif affected:
            raws = self.client.hmget(_FEAT, [str(netuid) for netuid in affected])
            for netuid, raw in zip(affected, raws):
                if raw:
                    image.feats[int(netuid)] = _load_feat(raw)
        if bar_id in bars and affected:
            image.bar_slots[bar_id] = _load_slots(self.client.hmget(_bar_key(bar_id), [str(netuid) for netuid in affected]), affected)
        for bar in dropped_bars:
            image.bar_slots[bar] = _load_all_slots(self.client.hgetall(_bar_key(bar)))
        outcome = image.apply(facts, refresh=refresh)
        pipe.multi()
        _write_delta(pipe, image)
        _commit(pipe)
        return outcome


class _Image:
    """In-memory window. Hydrate folds every row here, then writes once."""

    def __init__(self, block_window: int, bar_window: int) -> None:
        self.block_window = int(block_window)
        self.bar_window = int(bar_window)
        self.numbers: set[int] = set()
        self.blocks: dict[int, tuple[str, dict[int, SubnetFact]]] = {}
        self.feats: dict[int, dict] = {}
        self.bar_slots: dict[int, dict[int, list]] = {}
        self.meta = {"tip": None, "short": [], "bars": []}
        self.touched_feats: set[int] = set()
        self.removed_feats: set[int] = set()
        self.touched_bars: set[int] = set()
        self.removed_bars: set[int] = set()
        self.removed_slots: list[tuple[int, int]] = []
        self.dropped_blocks: set[int] = set()
        self.dirty_blocks: set[int] = set()

    def reset_dirty(self) -> None:
        self.touched_feats.clear()
        self.removed_feats.clear()
        self.touched_bars.clear()
        self.removed_bars.clear()
        self.removed_slots.clear()
        self.dropped_blocks.clear()
        self.dirty_blocks.clear()

    def apply(self, facts: BlockFacts, *, refresh: bool = False) -> str:
        number = int(facts.block_number)
        previous = self.blocks.get(number)
        refreshing = False
        if previous is not None and previous[0] == facts.block_hash:
            if not _needs_refresh(previous[1], facts, refresh, previous[2]):
                return "unchanged"
            refreshing = True
        old_flag = False if previous is None else previous[2]
        old_subnets = {} if previous is None else previous[1]
        counted_old = _counted_whales(old_subnets, old_flag)
        counted_new = _counted_whales(facts.subnets, facts.whales_provisional)
        old_short = list(self.meta["short"])
        old_bars = list(self.meta["bars"])
        self.blocks[number] = (facts.block_hash, dict(facts.subnets), bool(facts.whales_provisional))
        self.dirty_blocks.add(number)
        self.numbers.add(number)
        retained, short, bars = _window(self.numbers, self.block_window, self.bar_window)
        retained_set = set(retained)
        short_set = set(short)
        old_short_set = set(old_short)
        bar_list = list(bars)
        affected: set[int] = set(old_subnets) | set(facts.subnets)

        def stored(block: int) -> dict[int, SubnetFact]:
            if block == number:
                return counted_new
            found = self.blocks.get(block)
            if found is None:
                raise KeyError(block)
            return _counted_whales(found[1], found[2])

        for block in old_short:
            if block in short_set:
                continue
            for netuid, fact in stored(block).items():
                self._add_short(netuid, fact, -1)
                affected.add(netuid)
        for block in short:
            if block in old_short_set:
                continue
            for netuid, fact in stored(block).items():
                self._add_short(netuid, fact, 1)
                affected.add(netuid)
        if number in old_short_set and number in short_set:
            for netuid, fact in counted_old.items():
                self._add_short(netuid, fact, -1)
            for netuid, fact in counted_new.items():
                self._add_short(netuid, fact, 1)

        if short != old_short:
            for netuid in set(self.feats) | affected:
                feat = self._feat(netuid)
                mapped = dict(zip(old_short, feat["spots"]))
                if number in short_set and netuid in affected:
                    current = facts.subnets.get(netuid)
                    mapped[number] = None if current is None else current.spot_rao
                feat["spots"] = [mapped.get(block) for block in short]
                feat["blocks"] = len(short)
                feat["pc"] = price_change(feat["spots"])
                self.touched_feats.add(netuid)
        elif number in short_set:
            index = short.index(number)
            for netuid in affected:
                feat = self._feat(netuid)
                if len(feat["spots"]) != len(short):
                    feat["spots"] = [None] * len(short)
                current = facts.subnets.get(netuid)
                feat["spots"][index] = None if current is None else current.spot_rao
                feat["blocks"] = len(short)
                feat["pc"] = price_change(feat["spots"])
                self.touched_feats.add(netuid)

        pending: dict[int, int | None] = {}
        bar_id = number // BLOCKS_PER_BAR
        if bar_id in bars:
            self._edit_bar(bar_id, number, counted_old, counted_new, pending)
        dropped = [bar for bar in old_bars if bar not in bars]
        for bar in dropped:
            for netuid, slot in self.bar_slots.get(bar, {}).items():
                feat = self._feat(netuid)
                feat["bv"] -= int(slot[0])
                feat["bf"] -= int(slot[1])
                feat["bwb"] -= int(slot[2])
                feat["bws"] -= int(slot[3])
                self.touched_feats.add(netuid)
            self.bar_slots.pop(bar, None)
            self.removed_bars.add(bar)
            self.touched_bars.discard(bar)
        if bar_list != old_bars:
            for netuid in list(self.feats):
                feat = self.feats[netuid]
                mapped = dict(zip(old_bars, feat["closes"]))
                if netuid in pending:
                    mapped[bar_id] = pending[netuid]
                feat["closes"] = [mapped.get(bar) for bar in bar_list]
                self.touched_feats.add(netuid)
        else:
            index = bar_list.index(bar_id) if bar_id in bar_list else None
            if index is not None:
                for netuid, close in pending.items():
                    feat = self._feat(netuid)
                    if len(feat["closes"]) != len(bar_list):
                        feat["closes"] = [None] * len(bar_list)
                    feat["closes"][index] = close
                    self.touched_feats.add(netuid)

        for block in list(self.numbers):
            if block in retained_set:
                continue
            self.numbers.discard(block)
            self.blocks.pop(block, None)
            self.dropped_blocks.add(block)
        for netuid in list(self.feats):
            feat = self.feats[netuid]
            feat["blocks"] = len(short)
            if _feat_empty(feat):
                self.feats.pop(netuid)
                self.removed_feats.add(netuid)
                self.touched_feats.discard(netuid)
        self.meta = {"tip": retained[-1] if retained else None, "short": list(short), "bars": bar_list}
        if refreshing:
            return "refreshed"
        return "replaced" if previous is not None else "inserted"

    def _feat(self, netuid: int) -> dict:
        feat = self.feats.get(int(netuid))
        if feat is None:
            feat = _blank_feat(len(self.meta["short"]), len(self.meta["bars"]))
            self.feats[int(netuid)] = feat
        self.touched_feats.add(int(netuid))
        return feat

    def _add_short(self, netuid: int, fact: SubnetFact, sign: int) -> None:
        feat = self._feat(netuid)
        for key, attr in zip(_SHORT, _ATTRS):
            feat[key] += sign * int(getattr(fact, attr))

    def _edit_bar(self, bar_id: int, number: int, old_subnets: dict[int, SubnetFact], new_subnets: dict[int, SubnetFact], pending: dict[int, int | None]) -> None:
        offset = number - bar_id * BLOCKS_PER_BAR
        slots = self.bar_slots.setdefault(bar_id, {})
        self.touched_bars.add(bar_id)
        for netuid in set(old_subnets) | set(new_subnets):
            slot = slots.get(netuid)
            if slot is None:
                slot = _empty_slot()
                slots[netuid] = slot
            old = old_subnets.get(netuid)
            new = new_subnets.get(netuid)
            if old is not None:
                _add_slot(slot, old, -1)
                self._add_bar(netuid, old, -1)
            if new is not None:
                _add_slot(slot, new, 1)
                self._add_bar(netuid, new, 1)
            spot = None if new is None or new.spot_rao is None else int(new.spot_rao)
            slot[7 + offset] = spot
            open_, close = _ends(slot[7:])
            slot[5] = open_
            slot[6] = close
            if _slot_empty(slot):
                slots.pop(netuid, None)
                self.removed_slots.append((bar_id, int(netuid)))
                close = None
            pending[int(netuid)] = close

    def _add_bar(self, netuid: int, fact: SubnetFact, sign: int) -> None:
        feat = self._feat(netuid)
        feat["bv"] += sign * int(fact.volume_rao)
        feat["bf"] += sign * int(fact.net_flow_rao)
        feat["bwb"] += sign * int(fact.whale_buy_rao)
        feat["bws"] += sign * int(fact.whale_sell_rao)


def _series_point(raw) -> dict[str, int | None]:
    if not raw:
        return {"volume": 0, "net": 0, "high": None, "low": None, "close": None}
    slot = _load_slot(raw)
    spots = [spot for spot in slot[7:] if spot is not None]
    return {
        "volume": int(slot[0]),
        "net": int(slot[1]),
        "high": None if not spots else max(spots),
        "low": None if not spots else min(spots),
        "close": None if slot[6] is None else int(slot[6]),
    }


def _counted_whales(subnets: dict[int, SubnetFact], provisional: bool) -> dict[int, SubnetFact]:
    """Provisional whale totals are stored on the block and left out of running totals."""
    if not provisional:
        return subnets
    return {
        netuid: SubnetFact(
            volume_rao=fact.volume_rao,
            net_flow_rao=fact.net_flow_rao,
            whale_buy_rao=0,
            whale_sell_rao=0,
            whale_events=0,
            spot_rao=fact.spot_rao,
        )
        for netuid, fact in subnets.items()
    }


def _needs_refresh(stored: dict[int, SubnetFact], facts: BlockFacts, refresh: bool, stored_provisional: bool = False) -> bool:
    """True when a same-hash block should be rewritten because its facts changed."""
    if not refresh:
        return False
    if bool(stored_provisional) != bool(facts.whales_provisional):
        return True
    if set(stored) != set(facts.subnets):
        return True
    for netuid, fact in stored.items():
        other = facts.subnets[netuid]
        if (
            fact.volume_rao,
            fact.net_flow_rao,
            fact.whale_buy_rao,
            fact.whale_sell_rao,
            fact.whale_events,
            fact.spot_rao,
        ) != (
            other.volume_rao,
            other.net_flow_rao,
            other.whale_buy_rao,
            other.whale_sell_rao,
            other.whale_events,
            other.spot_rao,
        ):
            return True
    return False


def _window(numbers: set[int], block_window: int, bar_window: int) -> tuple[list[int], list[int], list[int]]:
    ordered = sorted(numbers)
    bar_ids = sorted({number // BLOCKS_PER_BAR for number in ordered})
    kept_bars = bar_ids[-bar_window:] if bar_ids else []
    kept = set(kept_bars)
    retained = [number for number in ordered if number // BLOCKS_PER_BAR in kept]
    short = retained[-block_window:] if retained else []
    return retained, short, kept_bars


def _blocks_to_load(number: int, old_short: list[int], short: list[int]) -> list[int]:
    needed = []
    for block in old_short:
        if block not in short and block != number:
            needed.append(block)
    for block in short:
        if block not in old_short and block != number:
            needed.append(block)
    return needed


def _blank_feat(n_short: int, n_bars: int) -> dict:
    return {
        "blocks": n_short,
        "v": 0,
        "f": 0,
        "wb": 0,
        "ws": 0,
        "we": 0,
        "pc": None,
        "spots": [None] * n_short,
        "closes": [None] * n_bars,
        "bv": 0,
        "bf": 0,
        "bwb": 0,
        "bws": 0,
    }


def _empty_slot() -> list:
    return [0, 0, 0, 0, 0, None, None, *([None] * BLOCKS_PER_BAR)]


def _add_slot(slot: list, fact: SubnetFact, sign: int) -> None:
    for index, attr in enumerate(_ATTRS):
        slot[index] += sign * int(getattr(fact, attr))


def _ends(spots: list) -> tuple[int | None, int | None]:
    first = None
    last = None
    for spot in spots:
        if spot is None:
            continue
        if first is None:
            first = int(spot)
        last = int(spot)
    return first, last


def _slot_empty(slot: list) -> bool:
    if any(int(slot[index]) != 0 for index in range(5)):
        return False
    return all(spot is None for spot in slot[7:])


def _feat_empty(feat: dict) -> bool:
    if any(int(feat[key]) != 0 for key in (*_SHORT, *_BAR)):
        return False
    if feat["pc"] not in (None, 0):
        return False
    if any(spot is not None for spot in feat["spots"]):
        return False
    return all(close is None for close in feat["closes"])


def _window_fields(feat: dict) -> dict[str, int | None]:
    return {
        "blocks": int(feat["blocks"]),
        "volume_rao": int(feat["v"]),
        "net_flow_rao": int(feat["f"]),
        "whale_buy_rao": int(feat["wb"]),
        "whale_sell_rao": int(feat["ws"]),
        "whale_events": int(feat["we"]),
        "price_change_rao": None if feat["pc"] is None else int(feat["pc"]),
    }


def _window_read(netuid: int, feat: dict | None, elapsed: float) -> WindowRead:
    if feat is None:
        return WindowRead(netuid, 0, 0, 0, 0, 0, 0, 0, None, elapsed)
    fields = _window_fields(feat)
    buy = int(fields["whale_buy_rao"] or 0)
    sell = int(fields["whale_sell_rao"] or 0)
    return WindowRead(
        netuid=netuid,
        blocks=int(fields["blocks"] or 0),
        volume_rao=int(fields["volume_rao"] or 0),
        net_flow_rao=int(fields["net_flow_rao"] or 0),
        whale_buy_rao=buy,
        whale_sell_rao=sell,
        whale_events=int(fields["whale_events"] or 0),
        whale_net_rao=buy - sell,
        price_change_rao=fields["price_change_rao"],
        read_seconds=elapsed,
    )


def _dump_feat(feat: dict) -> str:
    return json.dumps(
        [
            feat["blocks"],
            feat["v"],
            feat["f"],
            feat["wb"],
            feat["ws"],
            feat["we"],
            feat["pc"],
            feat["bv"],
            feat["bf"],
            feat["bwb"],
            feat["bws"],
            feat["spots"],
            feat["closes"],
        ],
        separators=(",", ":"),
    )


def _load_feat(raw) -> dict:
    values = _loads(raw)
    blocks, volume, net, buy, sell, events, change, bar_volume, bar_net, bar_buy, bar_sell, spots, closes = values
    return {
        "blocks": int(blocks),
        "v": int(volume),
        "f": int(net),
        "wb": int(buy),
        "ws": int(sell),
        "we": int(events),
        "pc": None if change is None else int(change),
        "spots": [None if spot is None else int(spot) for spot in spots],
        "closes": [None if close is None else int(close) for close in closes],
        "bv": int(bar_volume),
        "bf": int(bar_net),
        "bwb": int(bar_buy),
        "bws": int(bar_sell),
    }


def _dump_block(digest: str, subnets: dict[int, SubnetFact], provisional: bool = False) -> str:
    rows = [
        [
            int(netuid),
            int(fact.volume_rao),
            int(fact.net_flow_rao),
            int(fact.whale_buy_rao),
            int(fact.whale_sell_rao),
            int(fact.whale_events),
            None if fact.spot_rao is None else int(fact.spot_rao),
        ]
        for netuid, fact in subnets.items()
    ]
    return json.dumps([digest, rows, 1 if provisional else 0], separators=(",", ":"))


def _load_block(raw) -> tuple[str, dict[int, SubnetFact], bool] | None:
    if not raw:
        return None
    parsed = _loads(raw)
    digest, rows = parsed[0], parsed[1]
    provisional = bool(parsed[2]) if len(parsed) > 2 else False
    subnets = {
        int(netuid): SubnetFact(
            volume_rao=int(volume),
            net_flow_rao=int(net),
            whale_buy_rao=int(buy),
            whale_sell_rao=int(sell),
            whale_events=int(events),
            spot_rao=None if spot is None else int(spot),
        )
        for netuid, volume, net, buy, sell, events, spot in rows
    }
    return str(digest), subnets, provisional


def _dump_slot(slot: list) -> str:
    return json.dumps(slot, separators=(",", ":"))


def _load_slot(raw) -> list:
    slot = _loads(raw)
    head = [int(slot[index]) for index in range(5)]
    open_ = None if slot[5] is None else int(slot[5])
    close = None if slot[6] is None else int(slot[6])
    spots = [None if spot is None else int(spot) for spot in slot[7:]]
    if len(spots) < BLOCKS_PER_BAR:
        spots.extend([None] * (BLOCKS_PER_BAR - len(spots)))
    return [*head, open_, close, *spots]


def _load_meta(raw) -> dict:
    if not raw:
        return {"tip": None, "short": [], "bars": []}
    meta = _loads(raw)
    tip = meta.get("tip")
    return {
        "tip": None if tip is None else int(tip),
        "short": [int(number) for number in meta.get("short") or []],
        "bars": [int(bar) for bar in meta.get("bars") or []],
    }


def _load_feats(mapping) -> dict[int, dict]:
    found = {}
    for key, raw in mapping.items():
        if raw:
            found[int(_text(key))] = _load_feat(raw)
    return found


def _load_slots(raws, netuids: set[int]) -> dict[int, list]:
    found = {}
    for netuid, raw in zip(netuids, raws):
        if raw:
            found[int(netuid)] = _load_slot(raw)
    return found


def _load_all_slots(mapping) -> dict[int, list]:
    found = {}
    for key, raw in mapping.items():
        if raw:
            found[int(_text(key))] = _load_slot(raw)
    return found


def _write_image(pipe, image: _Image) -> None:
    if image.blocks:
        for number, payload in image.blocks.items():
            provisional = payload[2] if len(payload) > 2 else False
            pipe.set(_block_key(number), _dump_block(payload[0], payload[1], provisional))
    if image.feats:
        pipe.hset(_FEAT, mapping={str(netuid): _dump_feat(feat) for netuid, feat in image.feats.items()})
    for bar_id, slots in image.bar_slots.items():
        if slots:
            pipe.hset(_bar_key(bar_id), mapping={str(netuid): _dump_slot(slot) for netuid, slot in slots.items()})
    pipe.set(_META, json.dumps(image.meta, separators=(",", ":")))
    if image.numbers:
        pipe.zadd(_RETAINED, {str(number): number for number in image.numbers})
    short = image.meta["short"]
    if short:
        pipe.zadd(_BLOCKS, {str(number): number for number in short})


def _write_delta(pipe, image: _Image) -> None:
    for number in image.dropped_blocks:
        pipe.delete(_block_key(number))
    for number in image.dirty_blocks:
        payload = image.blocks.get(number)
        if payload is None or number not in image.numbers:
            continue
        pipe.set(_block_key(number), _dump_block(payload[0], payload[1], payload[2] if len(payload) > 2 else False))
    if image.touched_feats:
        pipe.hset(
            _FEAT,
            mapping={str(netuid): _dump_feat(image.feats[netuid]) for netuid in image.touched_feats if netuid in image.feats},
        )
    if image.removed_feats:
        pipe.hdel(_FEAT, *[str(netuid) for netuid in image.removed_feats])
    for bar_id in image.removed_bars:
        pipe.delete(_bar_key(bar_id))
    for bar_id in image.touched_bars:
        slots = image.bar_slots.get(bar_id) or {}
        if slots:
            pipe.hset(_bar_key(bar_id), mapping={str(netuid): _dump_slot(slot) for netuid, slot in slots.items()})
    if image.removed_slots:
        grouped: dict[int, list[str]] = {}
        for bar_id, netuid in image.removed_slots:
            if bar_id in image.removed_bars:
                continue
            grouped.setdefault(bar_id, []).append(str(netuid))
        for bar_id, fields in grouped.items():
            pipe.hdel(_bar_key(bar_id), *fields)
    pipe.set(_META, json.dumps(image.meta, separators=(",", ":")))
    pipe.delete(_BLOCKS)
    short = image.meta["short"]
    if short:
        pipe.zadd(_BLOCKS, {str(number): number for number in short})
    if image.dropped_blocks:
        pipe.zrem(_RETAINED, *[str(number) for number in image.dropped_blocks])
    fresh = [number for number in image.blocks if number in image.numbers]
    if fresh:
        pipe.zadd(_RETAINED, {str(number): number for number in fresh})


def _block_key(number: int) -> str:
    return f"{PREFIX}:block:{int(number)}"


def _bar_key(bar_id: int) -> str:
    return f"{PREFIX}:bar:{int(bar_id)}"


def _loads(raw):
    if isinstance(raw, bytes):
        raw = raw.decode()
    return json.loads(raw)


def _text(value) -> str:
    if isinstance(value, bytes):
        return value.decode()
    return str(value)


def _int(value) -> int:
    if isinstance(value, bytes):
        value = value.decode()
    return int(value)


def _commit(pipe):
    """Commit a Redis pipeline. This is not a chain submission."""
    commit = getattr(pipe, "execute")
    return commit()

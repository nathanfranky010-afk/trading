"""Read one Telegram Desktop chat without materializing its raw message array."""

from __future__ import annotations

import codecs
import hashlib
import json
import re
from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path
from typing import BinaryIO
from urllib.parse import urlsplit

PARSER_VERSION = "btis-telegram-export-v1"
TRACKER_CHANNEL = 2479970492
TRACKER_SENDER = "user6805045875"
_HEADER = re.compile(r"\bSN\s*(\d{1,5})\s*:\s*(.*?)\s*\b(buy|sell)\b[^\w]*$", re.I | re.S)
_LEADING_SIDE = re.compile(r"^[^\w]*\b(buy|sell)\b[^\w]*SN\s*(\d{1,5})\s*:\s*(.+)$", re.I | re.S)
_NUMBER = r"((?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?)([KMB]?)"
_TAO = r"[𝞃τΤ]"
_SWAP = re.compile(r"^\s*" + _NUMBER + r"\s*α\s*⇄\s*" + _NUMBER + r"\s*" + _TAO, re.M)
_POOL = re.compile(r"^Price:\s*" + _NUMBER + _TAO + r"\s*\|\s*1h:", re.M | re.I)
_POOL_PANEL = re.compile(r"^Price:[^\n|]*\|\s*1h:", re.M | re.I)
_AVERAGE = re.compile(r"^Price(?: per alpha)?:\s*" + _NUMBER + _TAO + r"\s*\(", re.M | re.I)
_IMPACT = re.compile(r"^[ \t]*(?:Impact:[ \t]*)?([+−-]?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?)\s*%", re.M | re.I)
ADDRESS = re.compile(r"[1-9A-HJ-NP-Za-km-z]{47,49}")
_EXTRINSIC = re.compile(r"(\d{1,12})-(\d{1,8})")
_URL = re.compile(r"https?://[^\s<>()]+")


class _Stream:
    """Decode one root member/array item at a time; hash the very same bytes."""

    def __init__(self, stream: BinaryIO):
        self.stream = stream
        self.hash = hashlib.sha256()
        self.bytes = 0
        self.utf8 = codecs.getincrementaldecoder("utf-8-sig")()
        self.decoder = json.JSONDecoder()
        self.buffer = ""
        self.pos = 0
        self.eof = False

    def more(self):
        chunk = self.stream.read(65536)
        self.hash.update(chunk)
        self.bytes += len(chunk)
        self.eof = not chunk
        self.buffer = self.buffer[self.pos:] + self.utf8.decode(chunk, final=self.eof)
        self.pos = 0

    def peek(self):
        while True:
            while self.pos < len(self.buffer):
                char = self.buffer[self.pos]
                if char not in " \t\n\r":
                    return char
                self.pos += 1
            if self.eof:
                return ""
            self.more()

    def take(self, expected):
        if self.peek() != expected:
            raise ValueError(f"expected {expected!r} in Telegram single-chat JSON")
        self.pos += 1

    def members(self, start, end):
        """The caller consumes one complete member at each yield."""
        self.take(start)
        if self.peek() != end:
            while True:
                yield
                if self.peek() == end:
                    break
                self.take(",")
                if self.peek() == end:
                    raise ValueError("trailing comma in Telegram JSON")
        self.take(end)

    def value(self):
        self.peek()
        while True:
            try:
                result, end = self.decoder.raw_decode(self.buffer, self.pos)
            except json.JSONDecodeError:
                if self.eof:
                    raise ValueError("invalid or truncated Telegram JSON") from None
            else:
                if self.eof or (end < len(self.buffer) and self.buffer[end] in " \r\n\t,]}:"):
                    if end - self.pos > 8 * 1024 * 1024:
                        raise ValueError("oversized single-chat JSON member (8 MiB limit)")
                    self.pos = end
                    return result
            if len(self.buffer) - self.pos > 8 * 1024 * 1024:
                raise ValueError("invalid or oversized single-chat JSON member (8 MiB limit)")
            self.more()


def _uint(value):
    if type(value) is int and value >= 0:
        return value
    if isinstance(value, str) and re.fullmatch(r"[0-9]{1,18}", value):
        return int(value)
    return None


def _rao(match, index=1):
    if match is None:
        return None
    value, unit = match.group(index, index + 1)
    whole, _, fraction = value.replace(",", "").partition(".")
    places = {"": 9, "K": 12, "M": 15, "B": 18}[unit.upper()]
    if fraction[places:].strip("0") or len(whole) + places > 78:
        return None  # never round a non-integral rao into an observation
    return int(whole + fraction[:places].ljust(places, "0"))


def _reported_price(pattern, body, field_name, flags):
    values = {_rao(match) for match in pattern.finditer(body)}
    if len(values) > 1:
        flags.append("ambiguous_" + field_name)
        return None
    if None in values:
        flags.append("inexact_" + field_name)
    return next(iter(values), None)


def _content(message):
    parts = message.get("text", "")
    entities = message.get("text_entities", [])
    rich = parts if isinstance(parts, list) else [parts]
    def flatten(items):
        tokens = (x.get("text") if isinstance(x, dict) else x for x in items)
        return "".join(x for x in tokens if isinstance(x, str))
    entities = entities if isinstance(entities, list) else []
    body = flatten(rich) or flatten(entities)
    links = set(_URL.findall(body))
    for item in (*rich, *entities):
        if not isinstance(item, dict):
            continue
        if isinstance(item.get("href"), str):
            links.add(item["href"])
        elif item.get("type") in ("link", "url") and isinstance(item.get("text"), str):
            links.add(item["text"])
    return body, links


def _references(links):
    wallets, validators, refs = set(), set(), set()
    for link in links:
        try:
            url = urlsplit(link)
            host = url.hostname
        except ValueError:
            continue
        if url.scheme != "https" or host not in {"taostats.io", "taomarketcap.com", "www.taostats.io", "www.taomarketcap.com"}:
            continue
        parts = url.path.strip("/").split("/")
        if len(parts) != 2:
            continue
        kind, value = parts
        if kind in {"account", "coldkey"} and ADDRESS.fullmatch(value):
            wallets.add(value)
        elif kind == "validators" and ADDRESS.fullmatch(value):
            validators.add(value)
        elif kind in {"extrinsic", "extrinsics"} and (ref := _EXTRINSIC.fullmatch(value)):
            refs.add(tuple(map(int, ref.groups())))
    return wallets, validators, refs


@dataclass(frozen=True, slots=True)
class Alert:
    message_id: int
    published: int | None
    edited: bool
    edited_at: int | None
    sender_id: str | None
    forwarded: bool
    netuid: int
    label: str
    side: str
    wallet: str | None
    validator: str | None
    block: int | None
    extrinsic_index: int | None
    alpha_rao: int | None
    tao_rao: int | None
    trade_price_rao: int | None
    pool_price_rao: int | None
    impact_pct: str | None
    flags: tuple[str, ...]

    @property
    def has_pool_panel(self):
        return self.pool_price_rao is not None or any(f.endswith("_pool_price") for f in self.flags)


def parse_alert(message, message_id):
    if message.get("type", "message") != "message":
        return None, "not_alert"
    body, links = _content(message)
    # Subnet labels occasionally wrap onto a second line. Stop before any field
    # (including the compact miner/validator forms), not at the first newline.
    heading = re.split(r"\n\s*(?:Account|Acc|Validator|Vali|Miner|Price(?: per alpha)?|Impact):", body, maxsplit=1, flags=re.I)[0]
    header = _HEADER.search(heading) or _HEADER.search(body.partition("\n")[0])
    leading = _LEADING_SIDE.match(heading)
    if header and leading and header[3].lower() != leading[1].lower():
        return None, "conflicting_direction"
    if header:
        netuid, label, side = header.groups()
    elif leading:
        side, netuid, label = leading.groups()
    else:
        return None, "unrecognized_alert" if re.search(r"\bSN\s*\d+\s*:", body, re.I) else "not_alert"
    wallets, validators, refs = _references(links)
    flags = []
    def single(values, label):
        if len(values) == 1:
            return next(iter(values))
        flags.append(("ambiguous_" if values else "missing_") + label)
        return None
    wallet = single(wallets, "wallet")
    validator = single(validators, "validator")
    ref = single(refs, "extrinsic")
    swaps = {(_rao(m), _rao(m, 3)) for m in _SWAP.finditer(body)}
    alpha, tao = next(iter(swaps)) if len(swaps) == 1 else (None, None)
    if len(swaps) > 1:
        flags.append("ambiguous_swap")
    if alpha is None or tao is None:
        flags.append("missing_or_inexact_swap")
    impact = _IMPACT.search(body)
    pct = impact[1].replace(",", "").replace("−", "-") if impact else None
    if pct is None:
        flags.append("missing_impact")
    elif abs(Decimal(pct)) > 100:
        flags.append("impact_out_of_range")
    published = _uint(message.get("date_unixtime"))
    if published is None or published > 253402300799:
        published = None
        flags.append("invalid_publish_time")
    edited = bool(message.get("edited") or message.get("edited_unixtime"))
    sender = message.get("from_id")
    average = _reported_price(_AVERAGE, body, "trade_price", flags)
    pool = _reported_price(_POOL, body, "pool_price", flags)
    if len(_POOL_PANEL.findall(body)) != len(_POOL.findall(body)):
        pool = None
        flags.append("invalid_pool_price")
    return Alert(message_id, published, edited, _uint(message.get("edited_unixtime")),
                 sender if isinstance(sender, str) else None, bool(message.get("forwarded_from") or message.get("forwarded_from_id")),
                 int(netuid), " ".join(label.split()), side.upper(), wallet, validator,
                 *(ref or (None, None)), alpha, tao, average, pool,
                 pct, tuple(flags)), None


@dataclass
class Export:
    channel_id: int = 0
    sha256: str = ""
    byte_count: int = 0
    message_objects: int = 0
    duplicate_messages: int = 0
    alerts: list[Alert] = field(default_factory=list)
    other: list[dict] = field(default_factory=list)

    def add_message(self, message, seen):
        self.message_objects += 1
        mid = _uint(message.get("id")) if isinstance(message, dict) else None
        if mid is None:
            self.other.append({"ordinal": self.message_objects, "reason": "invalid_message_id"})
            return
        encoded = json.dumps(message, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()
        digest = hashlib.sha256(encoded).digest()
        if mid in seen:
            if seen[mid] != digest:
                raise ValueError(f"conflicting revisions for Telegram message {mid}; cannot reconstruct its history")
            self.duplicate_messages += 1
            return
        seen[mid] = digest
        alert, reason = parse_alert(message, mid)
        if alert is None:
            self.other.append({"message_id": mid, "ordinal": self.message_objects, "reason": reason})
        else:
            self.alerts.append(alert)


def read_export(path: Path) -> Export:
    result = Export()
    seen = {}
    keys = set()
    with path.open("rb") as source:
        stream = _Stream(source)
        for _ in stream.members("{", "}"):
            key = stream.value()
            if not isinstance(key, str) or key in keys:
                raise ValueError("invalid or repeated root field in Telegram export")
            keys.add(key)
            stream.take(":")
            if key == "messages":
                for _ in stream.members("[", "]"):
                    result.add_message(stream.value(), seen)
            elif key in {"chats", "left_chats"}:
                raise ValueError("select a single chat in Telegram Desktop; full-account exports are not supported")
            else:
                value = stream.value()
                if key == "id":
                    result.channel_id = _uint(value) or 0
        if stream.peek() or not result.channel_id or "messages" not in keys:
            raise ValueError("expected a complete single-chat Telegram export with id and messages")
        result.sha256, result.byte_count = stream.hash.hexdigest(), stream.bytes
    return result

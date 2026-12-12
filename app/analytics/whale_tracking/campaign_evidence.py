"""Optional offline labels from supplied finalized events and sealed BTIS quote captures."""

from __future__ import annotations

import hashlib
import json
import re
from bisect import bisect_left
from collections import defaultdict
from datetime import datetime, timezone

from app.analytics.quant_archive import Archive
from app.analytics.whale_tracking.campaign_study import ENTRY_SECONDS, EXIT_SECONDS
from app.analytics.whale_tracking.telegram_export import ADDRESS

EVENT_SCHEMA = "btis-finalized-swap-v1"
_SCOPE = "coldkey_lifecycle_all_hotkeys"


def _natural(row, key):
    value = row.get(key)
    if type(value) is not int or not 0 <= value < 10**78:
        raise ValueError(f"expected an unsigned integer for {key}")
    return value


def _check_event(row):
    if not isinstance(row, dict) or row.get("schema_version") != EVENT_SCHEMA or row.get("network") != "finney":
        raise ValueError("expected finalized Finney swap evidence v1")
    if (row.get("finalized") is not True or not isinstance(row.get("source_id"), str) or not row["source_id"].strip()
            or not re.fullmatch(r"0x[0-9a-f]{64}", str(row.get("block_hash")))
            or not ADDRESS.fullmatch(str(row.get("wallet"))) or row.get("side") not in {"BUY", "SELL"}):
        raise ValueError("invalid event provenance or swap identity")
    for key in ("block", "extrinsic_index", "event_index", "netuid", "lifecycle_id", "block_time", "available_at"):
        _natural(row, key)
    if not row["netuid"] or not row["lifecycle_id"] or row["block_time"] > row["available_at"]:
        raise ValueError("invalid event lifecycle or availability")
    for key in ("alpha_rao", "tao_rao"):
        if row.get(key) is not None:
            _natural(row, key)
    before, after = row.get("inventory_before_alpha_rao"), row.get("inventory_after_alpha_rao")
    if before is not None or after is not None:
        if row.get("inventory_scope") != _SCOPE:
            raise ValueError("inventory must cover every hotkey for the coldkey and lifecycle")
        _natural(row, "inventory_before_alpha_rao")
        _natural(row, "inventory_after_alpha_rao")
        if (after > before) != (row["side"] == "BUY") or after == before:
            raise ValueError("inventory delta contradicts the event side")


class ChainIndex:
    def __init__(self):
        self.events = defaultdict(list)
        self.block_hashes = {}
        self.digest = None
        self.count = 0

    @classmethod
    def load(cls, path):
        index = cls()
        identities = {}
        digest = hashlib.sha256()
        with path.open("rb") as stream:
            for line_no, line in enumerate(stream, 1):
                digest.update(line)
                try:
                    row = json.loads(line)
                    _check_event(row)
                except (ValueError, TypeError) as exc:
                    raise ValueError(f"invalid chain evidence line {line_no}: {exc}") from exc
                block, event = row["block"], row["event_index"]
                if index.block_hashes.setdefault(block, row["block_hash"]) != row["block_hash"]:
                    raise ValueError(f"conflicting finalized hashes at block {block}")
                if (block, event) in identities:
                    if identities[block, event] != row:
                        raise ValueError(f"conflicting evidence for event {block}:{event}")
                    continue
                identities[block, event] = row
                index.events[block, row["extrinsic_index"]].append(row)
                index.count += 1
        index.digest = digest.hexdigest()
        return index

    def reconcile(self, alert):
        if self.digest is None:
            return {"status": "no_chain_evidence"}
        if alert.wallet is None or alert.block is None or alert.extrinsic_index is None:
            return {"status": "missing_alert_identity"}
        events = self.events.get((alert.block, alert.extrinsic_index))
        if not events:
            return {"status": "extrinsic_not_in_extract"}
        matches = [e for e in events if (e["wallet"], e["netuid"], e["side"]) == (alert.wallet, alert.netuid, alert.side)]
        if len(matches) != 1:
            return {"status": "ambiguous_event" if matches else "no_matching_swap_in_extract"}
        event = matches[0]
        if alert.published is None or event["block_time"] > alert.published:
            return {"status": "event_clock_after_or_missing_alert_time"}
        inventory = "unavailable"
        before, after = event.get("inventory_before_alpha_rao"), event.get("inventory_after_alpha_rao")
        if before is not None:
            if alert.side == "SELL":
                inventory = "exit_to_zero" if after == 0 else "partial_sell"
            else:
                inventory = "buy_from_zero" if before == 0 else "add_to_position"
        # Independent evidence is a separate label, never a feature backfilled at publication.
        return {"status": "matched_supplied_event", "event": event, "inventory_transition": inventory}


class QuoteTape:
    def __init__(self, archive, digest, chain):
        if archive.network != "finney" or archive.data_kind != "archived_observations":
            raise ValueError("cost evaluation requires an observational Finney BTIS archive, not synthetic inputs")
        self.archive, self.digest = archive, digest
        for frame in archive.frames:
            if frame.block in chain.block_hashes and chain.block_hashes[frame.block] != frame.block_hash:
                raise ValueError("quote archive and finalized event extract disagree on a block hash")
        self.times = [frame.decision_at for frame in archive.frames]
        self.captures = [frame.visible(archive.spec.stride_blocks) for frame in archive.frames]

    @classmethod
    def load(cls, path, chain):
        data = path.read_bytes()
        return cls(Archive.model_validate_json(data), hashlib.sha256(data).hexdigest(), chain)

    def _pin(self, event, published, window):
        earliest = datetime.fromtimestamp(published + window[0], timezone.utc)
        i = bisect_left(self.times, earliest)
        if i == len(self.times) or self.times[i].timestamp() > published + window[1]:
            return None, "no_pin_in_window"
        capture = self.captures[i].get(event["lifecycle_id"])
        if capture is None or capture.netuid != event["netuid"]:
            return None, "missing_lifecycle"
        if (capture.market.event_time < earliest or capture.market.block_number <= event["block"]
                or event["available_at"] > self.times[i].timestamp()):
            return None, "stale_pin_or_late_evidence"
        return (i, capture), None

    def outcome(self, o, verified, policy):
        if o.alert.side != "BUY":
            return {"status": "sell_not_a_short"}
        if verified["status"] != "matched_supplied_event":
            return {"status": "requires_matched_event"}
        event = verified["event"]
        first, reason = self._pin(event, o.alert.published, ENTRY_SECONDS)
        if first is None:
            return {"status": "entry_" + reason}
        last, reason = self._pin(event, o.alert.published, EXIT_SECONDS)
        if last is None:
            return {"status": "exit_" + reason}
        if policy.fold(self.times[last[0]].timestamp()) != policy.fold(o.alert.published):
            return {"status": "cross_split"}
        from app.analytics.quant_study import quoted_round_trip
        fill = quoted_round_trip(first[1], last[1], self.archive.spec)
        if fill is None or not fill["output_tao_rao"]:
            return {"status": "missing_or_unusable_exact_size_quote"}
        return {"status": "quoted_counterfactual", "no_trade_net_tao_rao": 0, **fill}

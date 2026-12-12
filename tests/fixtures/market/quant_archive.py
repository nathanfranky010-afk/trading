"""Deterministic synthetic receipts for the research CLI. Not chain data or a runtime pricing model."""

import json
import random
from datetime import datetime, timedelta, timezone
from decimal import Decimal

RAO = 1_000_000_000
FIRST = 1000
STRIDE = 10


def fixture(slots=84):
    rng = random.Random(391)
    clock = datetime(2026, 1, 1, tzinfo=timezone.utc)
    prices = {1: RAO, 2: 2 * RAO}
    carried = {1: set(), 2: set()}
    frames = []
    for i in range(slots):
        block = FIRST + i * STRIDE
        moment = clock + timedelta(seconds=120 * i)
        stamp = moment.isoformat()
        observed = (moment + timedelta(seconds=1)).isoformat()
        available = (moment + timedelta(seconds=2)).isoformat()
        block_hash = f"synthetic-{block}"
        quotes = {1: {}, 2: {}}
        next_sizes = {1: set(), 2: set()}
        captures, proceeds = {}, {}

        def receipt(life, direction, amount):
            # Synthetic size-matched *observations*; the application never generates or extrapolates a quote.
            fee = amount // 1000
            if direction == "tao_to_alpha":
                slip = amount // (400 + i % 13)
                output = (amount - fee - slip) * RAO // prices[life]
                next_sizes[life].add(output)
            else:
                slip = (amount * prices[life] // RAO) // (400 + i % 13)
                output = (amount - fee) * prices[life] // RAO - slip
            quotes[life][direction, amount] = {
                "lifecycle_id": life, "block_number": block, "direction": direction, "size_rao": amount,
                "output_rao": output, "fee_rao": fee, "slippage_rao": slip, "price_impact": str(Decimal(slip) / amount),
                "model_version": "btas-liquidity-v1", "quoted_at": observed, "quality": "complete",
            }
            return output

        for life in prices:
            phase = (i // 5 + life) % 3
            bps = (-170, 5, 190)[phase] + rng.randrange(-45, 46)
            prices[life] = prices[life] * (10_000 + bps) // 10_000
            bought = receipt(life, "tao_to_alpha", RAO)
            proceeds[life] = receipt(life, "alpha_to_tao", bought)
            for held in sorted(carried[life]):
                receipt(life, "alpha_to_tao", held)
            trade_size = RAO + i * 100_003
            buying = life == 2
            event = {"tx_type": "alpha_buy" if buying else "alpha_sell", "lifecycle_id": life, "coldkey": "wallet-A",
                     "block_number": block, "event_index": life, "block_time": stamp,
                     "tao_net_rao": trade_size - trade_size//1000 if buying else None,
                     "tao_gross_rao": trade_size, "alpha_gross_rao": RAO}
            captures[life] = {
                "available_block": block, "netuid": life, "tao_in_emission_rao": 1000 + (i+life)%9,
                "incentive": str((i + life) % 7 + 1) + "e-2", "trades": [event],
                "social": [{"post_id": f"call-{block}-{life}", "handle": "fixture-source",
                            "direction": "up" if phase == 2 else "down", "prior_hits": 14, "prior_resolved": 22,
                            "history_through_block": block-1, "available_block": block, "available_at": observed}],
                "market": {"lifecycle_id": life, "block_number": block, "block_hash": block_hash,
                           "event_time": stamp, "observed_at": observed, "available_at": available,
                           "source_id": f"fixture:pool:{life}:{block}", "quality": "complete", "fee_rate": None,
                           "tao_reserve_rao": (95 + 4*phase + rng.randrange(10))*RAO,
                           "alpha_reserve_rao": 125*RAO, "spot_price_rao": prices[life]},
            }
        destination_alpha = receipt(2, "tao_to_alpha", proceeds[1])
        receipt(2, "alpha_to_tao", destination_alpha)
        for life, capture in captures.items():
            capture["quotes"] = list(quotes[life].values())
        carried = next_sizes
        frames.append({"network": "fixture", "stride_blocks": STRIDE, "block": block, "block_hash": block_hash,
                       "decision_at": (moment + timedelta(seconds=3)).isoformat(),
                       "trade_universe": list(captures), "captures": list(captures.values())})
    return {
        "schema_version": "btis-quant-capture-v1", "network": "fixture", "dataset_revision": "quant-synthetic-391-v1",
        "data_kind": "synthetic", "frames": frames,
        "links": [{"wallet": "wallet-A", "entity": "hypothesis-A", "basis": "public_label", "strength": "0.65",
                   "source_id": "fixture:label", "available_block": FIRST, "available_at": clock.isoformat()}],
        "spec": {"stride_blocks": STRIDE, "window": 4, "reference_rao": RAO, "whale_min_rao": RAO,
                 "calibration_from": FIRST + 40*STRIDE, "test_from": FIRST + 62*STRIDE},
    }


if __name__ == "__main__":
    print(json.dumps(fixture(), separators=(",", ":")))

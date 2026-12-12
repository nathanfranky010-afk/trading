"""Artificial regime changes, actors and integer receipts. Not a Bittensor pricing model."""

import argparse
import json
from datetime import datetime, timedelta
from decimal import Decimal

from tests.fixtures.market.quant_archive import FIRST, RAO, STRIDE, fixture


def policy():
    return {
        "version": "btis-research-portfolio-v1", "initial_tao_rao": 100 * RAO,
        "capital": {"reserve_fraction": "0.10", "purchase_fraction": "0.01", "max_subnet_share": "0.25",
                    "max_total_share": "0.80", "max_correlated_share": "0.40", "max_pool_share": "0.02",
                    "max_price_impact": "0.03", "max_drawdown_fraction": "0.15", "max_positions": 2,
                    "allow_scale_in": False, "valuation": "net_liquidation"},
        "risk_fraction": "0.005", "stop_fraction": "0.12", "max_es_fraction": "0.02",
        "risk_lookback": 12, "es_confidence": "0.8", "risk_aversion": "0.25", "stress_haircut": "0.035",
        "max_quote_age_seconds": 15, "require_social": False,
    }


def adaptive_fixture(slots=64):
    raw = fixture(slots)
    raw["dataset_revision"] = "synthetic-adaptive-two-pools-v1"
    raw["spec"].update(calibration_from=FIRST + 12*STRIDE, test_from=FIRST + 24*STRIDE, extra_cost_per_leg_rao=10_000)
    raw["links"] = [
        {"wallet": f"lead-{life}-{alias}", "entity": f"group-{life}", "basis": "signed_attestation",
         "strength": "0.90", "source_id": f"fixture:attestation:{life}:{alias}", "available_block": FIRST,
         "available_at": raw["frames"][0]["captures"][0]["market"]["event_time"]}
        for life in (1, 2) for alias in ("a", "b")
    ]
    prices = {1: RAO, 2: 2*RAO}
    known_alpha = {1: set(), 2: set()}
    for i, frame in enumerate(raw["frames"]):
        frame["runtime_spec_version"] = 492
        for cap in frame["captures"]:
            life = cap["market"]["lifecycle_id"]
            phase = (i + 18*(life-1)) % 36
            up = phase < 18
            bps = (100 if up else -105) + (i*13+life) % 35
            prices[life] = prices[life] * (10_000+bps) // 10_000
            price = prices[life]
            level = phase if up else 35-phase
            m = cap["market"]
            m.update(spot_price_rao=price, tao_reserve_rao=(150+level)*RAO, fee_rate=33)
            cap.update(tao_in_emission_rao=1000+level, incentive=str(Decimal(level+1) / 100))
            cap["social"] = [dict(cap["social"][0], handle=f"public-{j}", post_id=f"{life}:{i}:{j}",
                                  direction="up" if up else "down") for j in (1, 2)]
            cap["quotes"] = []

            def quote(side, size):
                fee = size * 33 // 65535
                if side == "tao_to_alpha":
                    slip = size // 1200
                    output = (size - fee - slip) * RAO // price
                else:
                    before_slip = (size - fee) * price // RAO
                    slip = before_slip // 1200
                    output = before_slip - slip
                cap["quotes"].append({
                    "lifecycle_id": life, "block_number": frame["block"], "direction": side, "size_rao": size,
                    "output_rao": output, "fee_rao": fee, "slippage_rao": slip, "price_impact": str(Decimal(slip) / size),
                    "model_version": "btas-liquidity-v1", "quoted_at": m["observed_at"], "quality": "complete",
                })
                return output

            for size in (RAO//4, RAO//2, 3*RAO//4, RAO):
                known_alpha[life].add(quote("tao_to_alpha", size))
            # Include exits for quantities already observed, never for an unknown future entry.
            for size in sorted(known_alpha[life]):
                quote("alpha_to_tao", size)
            trades = []
            moment = datetime.fromisoformat(m["event_time"])
            def trade(wallet, buy, gross, alpha, lag):
                trades.append({
                    "tx_type": "alpha_buy" if buy else "alpha_sell", "lifecycle_id": life, "coldkey": wallet,
                    "block_number": frame["block"] - lag, "event_index": life*10+len(trades),
                    "block_time": (moment - timedelta(seconds=12*lag)).isoformat(),
                    "tao_net_rao": gross - gross*33//65535 if buy else None,
                    "tao_gross_rao": gross, "alpha_gross_rao": alpha,
                })
            gross = RAO + i*1_300_001
            trade(f"lead-{life}-{'a' if i % 2 else 'b'}", up, gross, gross*RAO//price, 2)
            trade(f"follower-{life}", up, gross//3, gross*RAO//price//3, 1)
            trade(f"churn-{life}", True, RAO//8, RAO//9, 0)
            trade(f"churn-{life}", False, RAO//8, RAO//9, 0)
            cap["trades"] = trades
    return raw


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("part", choices=("archive", "policy"))
    part = parser.parse_args().part
    print(json.dumps(adaptive_fixture() if part == "archive" else policy(), separators=(",", ":")))

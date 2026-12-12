"""Versioned factors over closed captures. Gaps break windows; a missing scan is not zero flow."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal

from app.analytics.correlation import log_return, regime_stats
from app.analytics.liquidity import MODEL_VERSION, price_impact
from app.analytics.quant_archive import Archive, Capture, Frame, StudySpec, unique_trades
from app.analytics.scoring import percentiles
from app.application.outside_signals import EXCLUDED_HANDLES, HIT_RATE_MIN, MIN_RESOLVED, normalize_handle
from app.strategy.contracts import FeatureSnapshot
from app.strategy.inputs import flow_ratio

FEATURE_VERSION = "btas-quant-factors-v1"
# Directions used ONLY by the transparent aggregation baseline. Ridge learns its coefficients.
ORIENTATION = {
    "momentum_1": 1, "momentum_window": 1, "relative_strength": 1, "flow_share": 1,
    "flow_acceleration": 1, "whale_pressure": 1, "order_to_depth": -1, "entry_impact": -1,
    "liquidity_change": 1, "realized_volatility": -1, "downside_volatility": -1,
    "emission_change": 1, "incentive_change": 1, "source_sentiment": 1,
}


def source_ref(capture: Capture) -> str:
    m = capture.market
    return f"{m.block_number}:{m.block_hash}:{m.lifecycle_id}:{m.source_id}:{m.available_at.isoformat()}"


@dataclass(frozen=True)
class QuantFeature(FeatureSnapshot):
    value: Decimal | int | None
    inputs: tuple[str, ...]
    parameters: dict
    missing_reason: str | None


@dataclass(frozen=True)
class PeerUniverse:
    source_id: str
    members: tuple[int, ...]
    inputs: tuple[str, ...]
    observed_at: datetime
    available_at: datetime


@dataclass
class FactorRow:
    frame: Frame
    capture: Capture
    factors: dict[str, QuantFeature] = field(default_factory=dict)
    peers: PeerUniverse | None = None

    def add(self, name, value, source, captures, *, reason="missing_input", input_times=(), peers=None, **params):
        # Even a missing value records the capture where its absence was observed.
        inputs = {source_ref(self.capture): self.capture.market}
        inputs.update({source_ref(c): c.market for c in captures if c is not None})
        if peers is not None:
            inputs[peers.source_id] = peers
        observed_at = max([m.observed_at for m in inputs.values()] + list(input_times))
        self.factors[name] = QuantFeature(
            lifecycle_id=self.capture.market.lifecycle_id, name=name,
            value=value, as_of_block=self.frame.block,
            feature_version=FEATURE_VERSION, available_at=max(m.available_at for m in inputs.values()),
            observed_at=observed_at,
            source_id=source, quality="complete" if value is not None else "incomplete",
            inputs=tuple(sorted(inputs)), parameters=params, missing_reason=reason if value is None else None,
        )

    def value(self, name: str) -> Decimal | int | None:
        return self.factors[name].value


def relative_change(current, previous):
    if current is None or previous is None or previous <= 0:
        return None
    return Decimal(current - previous) / Decimal(previous)


def sides(capture: Capture | None, minimum: int = 0) -> tuple[int | None, int | None]:
    trades = None if capture is None else unique_trades(capture)
    if trades is None:
        return None, None
    totals = []
    for kind in ("alpha_buy", "alpha_sell"):
        amounts = []
        for event in trades:
            if event.tx_type != kind:
                continue
            if minimum and event.tao_gross_rao is None:
                amounts.append(None)
            elif not minimum or event.tao_gross_rao >= minimum:
                amounts.append(event.tao_net_rao if kind == "alpha_buy" else event.tao_gross_rao)
        totals.append(None if None in amounts else sum(amounts))
    return tuple(totals)


def difference(left, right):
    return None if left is None or right is None else left - right


def _social(capture: Capture):
    selected = {}
    for call in sorted(capture.social, key=lambda c: (c.available_at, c.post_id)):
        handle = normalize_handle(call.handle)
        if (not handle or handle in EXCLUDED_HANDLES or call.prior_resolved < MIN_RESOLVED
                or call.history_through_block >= capture.market.block_number or call.history_through_block > call.available_block
                or call.available_block > capture.available_block or call.available_at > capture.market.available_at):
            continue
        rate = Decimal(call.prior_hits) / call.prior_resolved
        if rate >= HIT_RATE_MIN:
            selected[handle] = (call, rate)
    if not selected:
        return None, {}, ()
    direction = {"up": 1, "flat": 0, "down": -1}
    value = sum(direction[c.direction] * rate for c, rate in selected.values()) / len(selected)
    evidence = {h: {"post_id": c.post_id, "prior_hits": c.prior_hits, "prior_resolved": c.prior_resolved,
                    "through_block": c.history_through_block, "available_block": c.available_block, "available_at": c.available_at.isoformat(),
                    "direction": c.direction} for h, (c, _) in selected.items()}
    return value, evidence, tuple(c.available_at for c, _ in selected.values())


def _single(frame: Frame, capture: Capture, history: dict, spec: StudySpec) -> FactorRow:
    row = FactorRow(frame, capture)
    m = capture.market
    n = spec.window
    bars = [history.get((frame.block - lag * spec.stride_blocks, m.lifecycle_id)) for lag in range(2*n, -1, -1)]
    prices = [None if c is None else c.market.spot_price_rao for c in bars]
    returns = [log_return(b, a) for a, b in zip(prices, prices[1:])]
    previous = bars[-2]
    opening = None if previous is None else previous.market.tao_reserve_rao
    window = bars[-n-1:]
    pool = "btis.subnet_pool_snapshots"
    for lag, name in ((1, "momentum_1"), (n, "momentum_window")):
        closes = prices[-lag-1:]
        momentum = relative_change(closes[-1], closes[0]) if all(p is not None and p > 0 for p in closes) else None
        row.add(name, momentum, pool, bars[-lag-1:], slots=lag)
    current_returns = returns[-n:]
    row.add("log_return_1", returns[-1], pool, bars[-2:], slots=1)
    stats = regime_stats(current_returns, n)
    prior = regime_stats(returns[:n], n)
    complete = stats.observed == n
    sigma = stats.sigma if complete else None
    downside = (sum((min(r, 0)**2 for r in current_returns), Decimal(0)) / n).sqrt() if complete else None
    row.add("realized_volatility", sigma, pool, window, slots=n, unit="log_return_per_slot")
    row.add("downside_volatility", downside, pool, window, slots=n, target=0)
    row.add("mean_log_return", stats.total / n if complete else None, pool, window, slots=n)
    row.add("trend_t", stats.t if complete else None, pool, window, slots=n)
    vol_ratio = sigma / prior.sigma if sigma is not None and prior.observed == n and prior.sigma else None
    row.add("volatility_ratio", vol_ratio, pool, bars, adjacent_windows=n)
    row.add("liquidity_change", relative_change(m.tao_reserve_rao, opening), pool, bars[-2:], slots=1)
    row.add("tao_depth_rao", m.tao_reserve_rao, pool, [capture])
    row.add("order_to_depth", flow_ratio(spec.reference_rao, m.tao_reserve_rao), pool, [capture], size_rao=spec.reference_rao)
    q = capture.quote("tao_to_alpha", spec.reference_rao)
    # BTAS withholds the impact for thin pools. Raw slippage must not override that decision.
    impact = price_impact(q.slippage_rao, q.size_rao) if q and q.output_rao and q.price_impact is not None else None
    row.add("entry_impact", impact, "btis.liquidity_estimates", [capture], reason="missing_executable_quote_or_impact",
            size_rao=spec.reference_rao, direction="tao_to_alpha", quote_model=MODEL_VERSION,
            quoted_at=q.quoted_at.isoformat() if q else None, input_times=(q.quoted_at,) if q else ())
    buys, sells = sides(capture)
    net = difference(buys, sells)
    flow = "btis.market_transactions"
    row.add("inflow_rao", buys, flow, [capture], stride_blocks=spec.stride_blocks)
    row.add("outflow_rao", sells, flow, [capture], stride_blocks=spec.stride_blocks)
    row.add("net_flow_rao", net, flow, [capture], stride_blocks=spec.stride_blocks)
    row.add("flow_share", flow_ratio(net, opening), flow, bars[-2:], denominator="opening_tao_reserve")
    acceleration = difference(net, difference(*sides(previous)))
    row.add("flow_acceleration", flow_ratio(acceleration, opening), flow, bars[-2:], slots=2)
    whale = difference(*sides(capture, spec.whale_min_rao))
    row.add("whale_net_rao", whale, flow, [capture], minimum_gross_rao=spec.whale_min_rao)
    row.add("whale_pressure", flow_ratio(whale, opening), flow, bars[-2:], minimum_gross_rao=spec.whale_min_rao)
    emission = relative_change(capture.tao_in_emission_rao, previous.tao_in_emission_rao) if previous else None
    incentive = difference(capture.incentive, previous.incentive) if previous else None
    row.add("emission_change", emission, pool, bars[-2:], slots=1, field="tao_in_emission_rao")
    row.add("incentive_change", incentive, "dated_subnet_incentive", bars[-2:], slots=1)
    sentiment, evidence, call_times = _social(capture)
    row.add("source_sentiment", sentiment, "dated_outside_signals", [capture], reason="no_qualified_source",
            minimum_resolved=MIN_RESOLVED, minimum_hit_rate=str(HIT_RATE_MIN), sources=evidence, input_times=call_times)
    return row


def factor_rows(archive: Archive) -> dict[tuple[int, int], FactorRow]:
    """At each pin use only that pin's observed lifecycle universe, not a full-history intersection."""
    if set(archive.spec.factors) - ORIENTATION.keys():
        raise ValueError("unknown or non-dimensionless fusion factor")
    history, result = {}, {}
    for frame in archive.frames:
        visible = frame.visible(archive.spec.stride_blocks)
        history.update({(frame.block, life): capture for life, capture in visible.items()})
        rows = {life: _single(frame, cap, history, archive.spec) for life, cap in sorted(visible.items())}
        momenta = {life: row.value("momentum_window") for life, row in rows.items() if row.value("momentum_window") is not None}
        ranks = percentiles(momenta) if len(momenta) >= 2 else {}
        peers = None
        if momenta:
            features = [rows[life].factors["momentum_window"] for life in momenta]
            peers = PeerUniverse(
                f"cross-section:{frame.block}:{frame.block_hash}", tuple(sorted(momenta)),
                tuple(sorted({ref for f in features for ref in f.inputs})),
                max(f.observed_at for f in features), max(f.available_at for f in features),
            )
        for life, row in rows.items():
            rank = ranks.get(life)
            row.peers = peers
            row.add("relative_strength", None if rank is None else rank / 100, "btas.cross_section", [],
                    reason="insufficient_comparable_peers", slots=archive.spec.window, peers=peers, peer_count=len(momenta))
            result[frame.block, life] = row
    return result

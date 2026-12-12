"""Explainable short-horizon research signals. Not a registry/paper strategy or an order router."""

from dataclasses import dataclass
from decimal import Decimal
from fractions import Fraction
from typing import Annotated, Literal

from pydantic import Field, model_validator

from app.analytics.quant_archive import Archive, Frame, Record
from app.analytics.quant_features import FEATURE_VERSION, FactorRow, source_ref
from app.analytics.quant_study import rolling_regime
from app.analytics.whale_tracking.participation import participation
from app.risk.capital import CapitalLimits

STRATEGY = "btss-adaptive-portfolio-v1"
MOMENTUM = "two-horizon-momentum-v1"
CASH = "cash-v1"
FractionLimit = Annotated[Decimal, Field(gt=0, le=1, decimal_places=18, allow_inf_nan=False)]


class PortfolioPolicy(Record):
    version: Literal["btis-research-portfolio-v1"]
    initial_tao_rao: Annotated[int, Field(gt=0, lt=10**78)]
    capital: CapitalLimits
    risk_fraction: FractionLimit  # independent, no default derived from purchase_fraction
    stop_fraction: FractionLimit
    max_es_fraction: FractionLimit
    es_confidence: Annotated[Decimal, Field(gt=0, lt=1, decimal_places=18)]
    risk_lookback: Annotated[int, Field(ge=2, le=1024)]
    stress_haircut: FractionLimit
    risk_aversion: Annotated[Decimal, Field(ge=0, le=1, decimal_places=18)]
    max_quote_age_seconds: Annotated[int, Field(gt=0)]
    require_social: bool = False

    @model_validator(mode="after")
    def validate_study(self):
        if self.capital.valuation != "net_liquidation" or self.capital.allow_scale_in:
            raise ValueError("v1 compares full-position liquidations, without scale-ins")
        if self.risk_lookback * (1 - Fraction(self.es_confidence)) < 1:
            raise ValueError("risk lookback must cover at least one full tail observation")
        return self


def _social_direction(row):
    sources = row.factors["source_sentiment"].parameters["sources"]
    # Two handles repeating the same post are one piece of evidence.
    posts = {side: {c["post_id"] for c in sources.values() if c["direction"] == side}
             for side in ("up", "down")}
    positive, negative = len(posts["up"]), len(posts["down"])
    if positive >= 2 and positive > negative:
        return "up"
    if negative >= 2 and negative > positive:
        return "down"
    return "uncorroborated"


@dataclass
class Reading:
    row: FactorRow
    regime: dict
    whale: dict
    social: str
    deterioration: tuple[str, ...]
    gross_forecast: Fraction | None
    window_sources: tuple[str, ...]

    def entry_reasons(self, arm: str, policy: PortfolioPolicy) -> list[str]:
        v = self.row.value
        reasons = []
        if any(v(k) is None or v(k) <= 0 for k in ("momentum_1", "momentum_window")):
            reasons.append("momentum_not_confirmed")
        if arm == MOMENTUM:
            return reasons
        if v("relative_strength") is None or v("relative_strength") < Decimal("0.5"):
            reasons.append("relative_strength_unconfirmed")
        if any(v(k) is None or v(k) <= 0 for k in ("flow_acceleration", "net_flow_rao")):
            reasons.append("inflow_not_accelerating")
        if not self.whale["follow_through"]:
            reasons.append("no_independent_whale_follow_through")
        if v("liquidity_change") is None or v("liquidity_change") < 0:
            reasons.append("liquidity_not_confirmed")
        if self.regime["volatility"] in (None, "high") or self.regime["trend"] in (None, "downtrend"):
            reasons.append("adverse_or_unknown_regime")
        if self.social == "down" or ((policy.require_social or self.regime["trend"] != "uptrend") and self.social != "up"):
            reasons.append("social_not_confirmed")
        return reasons

    def evidence(self):
        names = ("momentum_1", "momentum_window", "relative_strength", "net_flow_rao", "flow_acceleration",
                 "whale_net_rao", "liquidity_change", "downside_volatility", "emission_change", "incentive_change")
        values = {n: self.row.value(n) for n in names}
        return {
            "source": source_ref(self.row.capture), "window_sources": self.window_sources, "feature_version": FEATURE_VERSION,
            "factors": {k: str(v) if isinstance(v, Decimal) else v for k, v in values.items()},
            "relative_strength_peers": self.row.peers.members if self.row.peers else (),
            "regime": self.regime, "participation": self.whale, "social": self.social,
            "qualified_sources": self.row.factors["source_sentiment"].parameters["sources"],
            "deterioration": self.deterioration,
            "one_slot_gross_forecast": None if self.gross_forecast is None else str(self.gross_forecast),
        }


def read_market(archive: Archive, frame: Frame, rows, life: int) -> Reading:
    row = rows[frame.block, life]
    stride = archive.spec.stride_blocks
    history = [rows.get((frame.block - i * stride, life)) for i in range(archive.spec.window - 1, -1, -1)]
    caps = [None if item is None else item.capture for item in history]
    whale = participation(archive, frame, caps)
    regime = rolling_regime(row)
    previous = history[-2]
    deterioration = []
    if whale["distributors"]:
        deterioration.append("whale_distribution")
    if all(item is not None and item.value("net_flow_rao") is not None and item.value("net_flow_rao") < 0
           for item in history[-2:]):
        deterioration.append("persistent_outflows")
    if any(row.value(k) is not None and row.value(k) < 0 for k in ("emission_change", "incentive_change")):
        deterioration.append("deteriorating_economics")
    if regime["liquidity_contraction"]:
        deterioration.append("liquidity_contraction")
    if previous is not None:
        old = rolling_regime(previous)
        if ((regime["trend"] == "downtrend" and old["trend"] not in (None, "downtrend"))
                or (regime["volatility"] == "high" and old["volatility"] not in (None, "high"))):
            deterioration.append("adverse_regime_transition")
    mean_log = row.value("mean_log_return")
    forecast = None if mean_log is None else Fraction(mean_log.exp()) - 1
    if forecast is not None and forecast < 0:
        deterioration.append("negative_alpha_outlook")
    return Reading(row, regime, whale, _social_direction(row), tuple(deterioration), forecast,
                   tuple(source_ref(c) for c in caps if c is not None))

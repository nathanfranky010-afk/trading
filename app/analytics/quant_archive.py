"""Pinned, immutable inputs to the research study. No ORM reads or mutable 'latest' rows."""

from __future__ import annotations

from collections.abc import Iterator
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator

from app.analytics.capital_flows.compute import ClassifiedStake
from app.analytics.liquidity import MODEL_VERSION
from app.strategy.contracts import MarketSnapshot, QuoteEstimate

Positive = Annotated[int, Field(strict=True, gt=0)]
Count = Annotated[int, Field(strict=True, ge=0)]
Text = Annotated[str, Field(min_length=1)]
Strength = Annotated[Decimal, Field(ge=0, le=1, allow_inf_nan=False)]


class Record(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True, allow_inf_nan=False)


class SourceCall(Record):
    post_id: Text
    handle: Text
    direction: Literal["up", "down", "flat"]
    prior_hits: Count
    prior_resolved: Count
    history_through_block: Count
    available_block: Count
    available_at: AwareDatetime  # when BOTH the call and that source record were available

    @model_validator(mode="after")
    def valid_counts(self):
        if self.prior_hits > self.prior_resolved:
            raise ValueError("source hits exceed resolved calls")
        return self


class EntityEvidence(Record):
    wallet: Text
    entity: Text  # pseudonymous hypothesis, not an individual's identity
    basis: Literal["signed_attestation", "public_label", "shared_funding", "timing_only"]
    strength: Strength
    source_id: Text
    available_block: Count
    available_at: AwareDatetime


class Capture(Record):
    """One sealed BTIS market snapshot plus inputs from the same capture, never a live join."""

    market: MarketSnapshot
    netuid: Positive  # open alpha AMMs only; never use this as the history key
    available_block: Count
    tao_in_emission_rao: Count | None = None
    incentive: Strength | None = None
    trades: tuple[ClassifiedStake, ...] | None = None  # None: scan incomplete; (): scanned none
    quotes: tuple[QuoteEstimate, ...] = ()
    social: tuple[SourceCall, ...] = ()

    @model_validator(mode="after")
    def validate_amounts_and_times(self):
        m = self.market
        if m.lifecycle_id <= 0 or m.block_number < 0 or not m.source_id.strip():
            raise ValueError("market capture requires a lifecycle, block and immutable source ID")
        if self.available_block < m.block_number:
            raise ValueError("a capture cannot be available before its source block")
        times = [m.event_time, m.available_at, m.observed_at]
        amounts = [m.spot_price_rao, m.alpha_reserve_rao, m.tao_reserve_rao, self.tao_in_emission_rao]
        for trade in self.trades or ():
            times.append(trade.block_time)
            amounts.extend((trade.tao_net_rao, trade.tao_gross_rao, trade.alpha_gross_rao))
            if trade.lifecycle_id != m.lifecycle_id or trade.event_index < 0:
                raise ValueError("classified event belongs to another lifecycle or has an invalid index")
            if trade.tx_type not in {"alpha_buy", "alpha_sell", "stake_transfer", "root_stake_add", "root_stake_remove"}:
                raise ValueError("unsupported classified event; use a missing scan for unclassified events")
            if (trade.tx_type == "alpha_buy" and trade.tao_net_rao is not None and trade.tao_gross_rao is not None
                    and trade.tao_net_rao > trade.tao_gross_rao):
                raise ValueError("net buy exceeds its gross amount")
        for quote in self.quotes:
            times.append(quote.quoted_at)
            amounts.extend((quote.size_rao, quote.output_rao, quote.fee_rao, quote.slippage_rao))
            if quote.price_impact is not None and (not quote.price_impact.is_finite() or quote.price_impact < 0):
                raise ValueError("invalid quote impact")
        if any(t is not None and t.utcoffset() is None for t in times):
            raise ValueError("capture timestamps must include a timezone")
        if any(n is not None and not 0 <= n < 10**78 for n in amounts):
            raise ValueError("amount is outside the unsigned integer rao range")
        return self

    def eligible_quotes(self, direction: str, size: int | None = None) -> Iterator[QuoteEstimate]:
        """Only enumerate sizes already observable on this lifecycle and block."""
        m = self.market
        for q in self.quotes:
            if (q.direction == direction and (size is None or q.size_rao == size) and q.size_rao > 0
                    and q.lifecycle_id == m.lifecycle_id and q.block_number == m.block_number
                    and q.model_version == MODEL_VERSION and q.quality == "complete"
                    and q.quoted_at is not None and m.available_at is not None and m.event_time <= q.quoted_at <= m.available_at
                    and q.output_rao is not None and q.fee_rao is not None and q.fee_rao <= q.size_rao):
                yield q

    def quote(self, direction: str, size: int | None) -> QuoteEstimate | None:
        if size is None:
            return None
        matches = set(self.eligible_quotes(direction, size))
        # Conflicting observations cannot be resolved by list order.
        return next(iter(matches)) if len(matches) == 1 else None


class Successor(Record):
    block: Count
    block_hash: Text
    parent_hash: Text
    block_time: AwareDatetime


class Frame(Record):
    network: Text
    stride_blocks: Positive
    block: Count
    block_hash: Text
    decision_at: AwareDatetime
    captures: tuple[Capture, ...]
    # Lifecycle IDs the archived trade scan actually covered. Absence is not an empty market.
    trade_universe: tuple[Positive, ...] | None = None
    # A warehouse capture can attest its clock with a successor header, never its prices or flows.
    successor: Successor | None = None
    # Old v1 archives remain valid and retain their original serialized checksum.
    runtime_spec_version: Positive | None = Field(default=None, exclude_if=lambda version: version is None)

    @model_validator(mode="after")
    def verify_clock(self):
        s = self.successor
        if s and (s.block != self.block + 1 or s.parent_hash != self.block_hash or self.decision_at >= s.block_time):
            raise ValueError("successor does not attest to the captured block and availability time")
        if self.trade_universe is not None and len(set(self.trade_universe)) != len(self.trade_universe):
            raise ValueError("duplicate lifecycle in trade scan")
        return self

    def visible(self, stride: int) -> dict[int, Capture]:
        latest: dict[int, Capture] = {}
        for capture in self.captures:
            m = capture.market
            if (m.block_number != self.block or m.block_hash != self.block_hash or capture.available_block > self.block
                    or m.available_at is None or m.observed_at is None
                    or not m.event_time <= m.observed_at <= m.available_at <= self.decision_at):
                continue
            previous = latest.get(m.lifecycle_id)
            if previous is not None:
                if previous.market.available_at == m.available_at and previous != capture:
                    raise ValueError("ambiguous simultaneous market revisions")
                if previous.market.available_at >= m.available_at:
                    continue
            latest[m.lifecycle_id] = capture
        result = {life: c for life, c in latest.items() if c.market.quality == "complete"}
        if len({c.netuid for c in result.values()}) != len(result):
            raise ValueError("two active lifecycles claim the same netuid at the pin")
        seen: dict[tuple[int, int], ClassifiedStake] = {}
        for capture in result.values():
            for event in capture.trades or ():
                if not self.block - stride < event.block_number <= self.block or event.block_time > capture.market.event_time:
                    raise ValueError("event falls outside its sealed interval")
                key = (event.block_number, event.event_index)
                if seen.setdefault(key, event) != event:
                    raise ValueError("conflicting chain event identity")
        return result


class StudySpec(Record):
    stride_blocks: Positive
    window: Annotated[int, Field(ge=2, le=256)] = 4
    reference_rao: Positive
    extra_cost_per_leg_rao: Count = 0  # non-swap TAO cost; never deduct the runtime fee twice
    whale_min_rao: Positive
    calibration_from: Count
    test_from: Positive
    factors: tuple[Text, ...] = ("momentum_1", "momentum_window", "relative_strength", "flow_share", "entry_impact")

    @model_validator(mode="after")
    def validate_split(self):
        if self.calibration_from >= self.test_from or not self.factors or len(set(self.factors)) != len(self.factors):
            raise ValueError("need ordered split boundaries and unique nonempty factor names")
        if max(self.reference_rao, self.whale_min_rao, self.extra_cost_per_leg_rao) >= 10**78:
            raise ValueError("study amounts must fit integer rao")
        return self


class Archive(Record):
    schema_version: Literal["btis-quant-capture-v1"]
    network: Text
    dataset_revision: Text
    data_kind: Literal["synthetic", "archived_observations"]
    spec: StudySpec
    frames: tuple[Frame, ...]
    links: tuple[EntityEvidence, ...] = ()

    @model_validator(mode="after")
    def ordered(self):
        if any(f.network != self.network or f.stride_blocks != self.spec.stride_blocks for f in self.frames):
            raise ValueError("capture network or scan interval does not match the study")
        if self.data_kind == "archived_observations" and any(f.successor is None for f in self.frames):
            raise ValueError("observational frames require the successor header to verify the decision clock")
        for left, right in zip(self.frames, self.frames[1:]):
            delta = right.block - left.block
            if delta <= 0 or delta % self.spec.stride_blocks or right.decision_at <= left.decision_at:
                raise ValueError("frames need increasing pinned clocks on the declared block grid")
            if delta == 1 and left.successor is not None and left.successor.block_hash != right.block_hash:
                raise ValueError("adjacent frames do not agree on the successor hash")
        return self


def unique_trades(capture: Capture) -> tuple[ClassifiedStake, ...] | None:
    if capture.trades is None:
        return None
    return tuple(dict.fromkeys(capture.trades))

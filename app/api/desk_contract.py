"""Response models for the nine desk reads.

The handlers still return the same dictionaries. These models describe that
JSON for OpenAPI: field order matches the dictionaries, and nulls stay present.
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict

from app.analytics.scoring import SCORE_VERSION


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid")


class MarketPin(Contract):
    block_number: int
    block_hash: str
    block_time: str
    score_version: str


class ScreenDecision(Contract):
    network: str
    block_number: int
    block_hash: str | None
    score_version: str


class ScreenCounts(Contract):
    ranked: int
    excluded: int
    unscored: int
    root: int
    inactive: int
    alpha: int


class ScreenRow(Contract):
    lifecycle_id: int
    netuid: int
    state: str
    rank: int | None
    score: str | None
    excluded_reason: str | None
    reserve_rao: str | None
    spot_rao: str | None
    missing: list[str]
    signal: str | None


class MarketScreenPage(Contract):
    decision: ScreenDecision
    counts: ScreenCounts
    rows: list[ScreenRow]
    next_cursor: str | None


class DeskName(Contract):
    lifecycle_id: int
    netuid: int
    name: str | None


class DeskNames(Contract):
    rows: list[DeskName]


class TaoUsdQuote(Contract):
    available: bool
    price_usd: str | None
    source: str | None
    observed_at: str | None


class CoverageCheckpoint(Contract):
    stream: str
    last_block: int | None
    last_hash: str | None
    spec_version: int | None
    updated_at: str | None


class CoveragePage(Contract):
    rows: list[CoverageCheckpoint]
    next_cursor: None


class CandleItem(Contract):
    basis: str
    interval: str
    bucket_start: str
    lifecycle_id: int
    open_price_rao: str | None
    high_price_rao: str | None
    low_price_rao: str | None
    close_price_rao: str | None


class CandlePage(Contract):
    basis: str
    interval: str
    items: list[CandleItem]
    note: str | None


class SignalRow(Contract):
    signal_id: str
    run_id: int
    version_id: int
    lifecycle_id: int
    netuid: int
    action: str
    signal_score: str | None
    score_is_probability: bool
    as_of_block: int
    as_of: str
    expires_at: str | None
    reference_price_rao: str | None
    entry_quote_rao: str | None
    data_quality: str
    validation_status: str
    execution_enabled: bool
    reasons: list[str] | None
    input_version: str
    target_strategy: str | None
    regime_map_note: str | None


class SignalPage(Contract):
    rows: list[SignalRow]
    next_cursor: str | None


class SignalFactorRow(Contract):
    id: int
    signal_id: str
    name: str
    value: str | None
    weight: str | None
    contribution: str | None
    source_id: str


class SignalFactorPage(Contract):
    rows: list[SignalFactorRow]
    next_cursor: None


class ScoreRow(Contract):
    lifecycle_id: int
    as_of_block: int
    score_version: str
    score: str | None
    excluded_reason: str | None
    rank: int | None
    coverage: dict[str, Any] | None


class ScoreComponentRow(Contract):
    lifecycle_id: int
    as_of_block: int
    score_version: str
    factor: str
    weight_pct: str
    factor_score: str | None
    contribution: str | None
    evidence: dict[str, Any] | None


class RankingCoverage(Contract):
    stream: str | None
    last_block: int | None
    freshness: str
    lag_blocks: int | None


class RankingDetail(Contract):
    row: ScoreRow
    components: list[ScoreComponentRow]
    coverage: RankingCoverage


def pin_document(block_number: int, block_hash: str, block_time: str) -> dict[str, Any]:
    """The stored pin, plus the score version the desk uses to call the screen."""
    return {
        "block_number": block_number,
        "block_hash": block_hash,
        "block_time": block_time,
        "score_version": SCORE_VERSION,
    }

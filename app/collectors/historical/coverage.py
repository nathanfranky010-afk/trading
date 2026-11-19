"""Spans actually stored, not the span a job requested."""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy.orm import Session


@dataclass(frozen=True)
class CoverageSpan:
    dataset: str
    start: str | None
    end: str | None
    row_count: int


def coverage(session: Session) -> list[CoverageSpan]:
    return [
        _blocks(session),
        _pools(session),
        _tao_usd(session),
    ]


def _blocks(session: Session) -> CoverageSpan:
    low, high, count = session.connection().exec_driver_sql(
        "SELECT min(block_number), max(block_number), count(*) FROM btis.blocks"
    ).one()
    return CoverageSpan("blocks", _text(low), _text(high), int(count))


def _pools(session: Session) -> CoverageSpan:
    low, high, count = session.connection().exec_driver_sql(
        "SELECT min(block_number), max(block_number), count(*) FROM btis.subnet_pool_snapshots"
    ).one()
    return CoverageSpan("subnet_pool_snapshots", _text(low), _text(high), int(count))


def _tao_usd(session: Session) -> CoverageSpan:
    low, high, count = session.connection().exec_driver_sql(
        "SELECT min(observed_at), max(observed_at), count(*) "
        "FROM btis.tao_price_history WHERE provider = 'coingecko'"
    ).one()
    return CoverageSpan(
        "tao_price_history",
        None if low is None else low.isoformat(),
        None if high is None else high.isoformat(),
        int(count),
    )


def _text(value: object) -> str | None:
    if value is None:
        return None
    return str(value)

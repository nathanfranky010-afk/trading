"""Backtest and paper accept a stored COMPATIBLE spec. An unknown spec stays rejected."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

from app.backtesting.execution.runtime_quote import QuoteRequest, StoredQuote, accepted_specs, settle_quote
from app.blockchain.adaptation import DECODER_ID, baseline_digests, load_compatible, readset_hash
from app.blockchain.runtimes import EXTRA, SPEC_NAME
from app.blockchain.spec_gate import supported_versions
from app.database.models import RuntimeDecoder
from app.risk.decision import Policy, RiskRequest, evaluate

WHEN = datetime(2026, 11, 29, tzinfo=timezone.utc)


class _Decoder:
    def __init__(self, status: str, fingerprint: str, *, execution_enabled: bool = False) -> None:
        self.status = status
        self.execution_enabled = execution_enabled
        self.spec_name = SPEC_NAME
        self.decoder_id = DECODER_ID
        self.readset_hash = fingerprint
        self.spec_version = 497


class _Session:
    def __init__(self, row: _Decoder | None) -> None:
        self.row = row

    def get(self, model, key):
        if model is RuntimeDecoder and self.row is not None and key == self.row.spec_version:
            return self.row
        return None

    def scalars(self, _query):
        row = self.row

        class _Rows:
            def all(self) -> list:
                return [] if row is None else [row]

        return _Rows()


def _quote() -> tuple[QuoteRequest, StoredQuote]:
    request = QuoteRequest(7, 1, 9_605_276, "tao_to_alpha", 1_000)
    stored = StoredQuote(7, 9_605_276, "tao_to_alpha", 1_000, 2_000, 10)
    return request, stored


def _risk(spec: int) -> RiskRequest:
    return RiskRequest(
        "signal",
        1,
        None,
        WHEN,
        "buy_and_hold",
        "1",
        1,
        1,
        1,
        spec,
        "BUY",
        1,
        1,
        1,
        None,
        1,
        1,
        1,
        1,
    )


def test_a_stored_compatible_spec_is_accepted_and_an_unknown_spec_is_not() -> None:
    fingerprint = readset_hash(baseline_digests())
    EXTRA.pop(497, None)
    request, stored = _quote()
    try:
        assert 497 not in accepted_specs()
        refused = settle_quote(request, stored, market_kind="alpha_amm", spec_version=497, fee_rate=None, spot_rao=1)
        assert refused.reason == "unsupported_spec"
        assert evaluate(Policy(), _risk(497)).reason == "unsupported_spec"
        assert evaluate(Policy(), _risk(497)).execution_enabled is False
        assert {497} - set(supported_versions())

        assert load_compatible(_Session(None)) == 0
        assert load_compatible(_Session(_Decoder("COMPATIBLE", fingerprint, execution_enabled=True))) == 0
        assert load_compatible(_Session(_Decoder("INCOMPATIBLE", fingerprint))) == 0
        assert 497 not in accepted_specs()

        assert load_compatible(_Session(_Decoder("COMPATIBLE", fingerprint))) == 1
        assert 497 in accepted_specs()
        filled = settle_quote(request, stored, market_kind="alpha_amm", spec_version=497, fee_rate=None, spot_rao=1)
        assert filled.status == "filled"
        assert filled.reason is None
        assert evaluate(Policy(), _risk(497)).reason != "unsupported_spec"
        assert evaluate(Policy(), _risk(497)).execution_enabled is False
        assert not ({497} - set(supported_versions()))
        unknown = settle_quote(request, stored, market_kind="alpha_amm", spec_version=496, fee_rate=None, spot_rao=1)
        assert unknown.reason == "unsupported_spec"
        assert evaluate(Policy(), _risk(496)).reason == "unsupported_spec"
    finally:
        EXTRA.pop(497, None)


def test_backtest_and_paper_bind_stored_decoders() -> None:
    backtest = Path("app/workers/backtest.py").read_text(encoding="utf-8")
    paper = Path("app/workers/paper.py").read_text(encoding="utf-8")
    assert "bind_stored_decoders" in backtest
    assert "bind_stored_decoders" in paper
    runner = Path("app/backtesting/runner.py").read_text(encoding="utf-8")
    assert "execution_enabled=False" in runner

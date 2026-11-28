"""Analytics uses a stored COMPATIBLE decoder. It does not add that spec to the seeded profiles."""

from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime, timezone

import logging

from app.analytics.pipeline import TRADES, _run, _trades
from app.blockchain.adaptation import DECODER_ID, baseline_digests, bind_stored_decoders, readset_hash
from app.blockchain.parse import FEE_RATE_DENOMINATOR
from app.blockchain.runtimes import EXTRA, SPEC_NAME
from app.blockchain.spec_gate import supported_versions
from app.collectors.continuity import Segment
from app.database.models import Block, CollectionCheckpoint, MarketTransaction, RuntimeDecoder, SubnetPoolSnapshot, SystemHealth
from app.processing.flows import flow_formula
from app.processing.trades import classify_stake

HEIGHT = 9_587_046
END = 9_587_047
WHEN = datetime(2026, 11, 28, tzinfo=timezone.utc)
TAO = 1_119_897_436
FEE = (TAO * 33) // FEE_RATE_DENOMINATOR


class _Decoder:
    def __init__(self, status: str, fingerprint: str, *, execution_enabled: bool = False) -> None:
        self.status = status
        self.execution_enabled = execution_enabled
        self.spec_name = SPEC_NAME
        self.decoder_id = DECODER_ID
        self.readset_hash = fingerprint
        self.spec_version = 497


class _DecoderSession:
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


class _PassSession:
    def __init__(self, *, allow: bool) -> None:
        self.allow = allow
        self.added: list = []
        self.blocks = [_Block(HEIGHT, 497), _Block(END, 497)]

    def get(self, model, key):
        if model is MarketTransaction:
            return None
        if model is SubnetPoolSnapshot:
            return _Pool()
        if model is Block:
            return next(block for block in self.blocks if block.block_number == key)
        if model is CollectionCheckpoint:
            for row in self.added:
                if isinstance(row, CollectionCheckpoint) and row.stream == key:
                    return row
            return None
        if model is SystemHealth:
            return None
        return None

    def execute(self, query):
        statement = str(query)
        if "event_name" in statement:
            return iter([("StakeAdded",)])

        class _Result:
            def yield_per(self, _size: int):
                return iter([(497,), (497,)])

            def scalar(self):
                return 497

        return _Result()

    def expunge_all(self) -> None:
        return None

    def scalars(self, query):
        text = str(query)
        entity = query.column_descriptions[0]["entity"]
        if getattr(entity, "__name__", "") == "RuntimeDecoder":
            return _Rows([])
        if "NOT IN" in text:
            blocked = [] if self.allow else [self.blocks[0]]
            return _Rows(blocked)
        if text.lstrip().startswith("SELECT btis.blocks.spec_version"):
            return _Rows([block.spec_version for block in self.blocks])
        return _Rows(self.blocks)

    def add(self, row) -> None:
        self.added.append(row)

    def flush(self) -> None:
        return None

    def expunge(self, _row) -> None:
        return None

    @contextmanager
    def begin_nested(self):
        yield


class _Rows:
    def __init__(self, rows: list) -> None:
        self.rows = rows

    def first(self):
        return self.rows[0] if self.rows else None

    def all(self) -> list:
        return list(self.rows)

    def __iter__(self):
        return iter(self.rows)


class _Block:
    def __init__(self, number: int, spec: int) -> None:
        self.block_number = number
        self.spec_version = spec
        self.block_hash = f"0x{number:064x}"


class _Event:
    block_number = HEIGHT
    event_index = 0
    extrinsic_index = 0
    module = "SubtensorModule"
    event_name = "StakeAdded"
    attributes = ["5Cold", "5Hot", TAO, 2_000_000, 75, FEE]


class _Life:
    id = 7
    market_kind = "alpha_amm"


class _Pool:
    fee_rate = 33
    spot_price_rao = 5_000_000


def _bind(monkeypatch, row: _Decoder | None) -> int:
    holder = _DecoderSession(row)

    class _Factory:
        def __init__(self, engine) -> None:
            del engine

        def __enter__(self):
            return holder

        def __exit__(self, *exc) -> bool:
            return False

    monkeypatch.setattr("sqlalchemy.orm.Session", _Factory)
    return bind_stored_decoders(object())


def test_a_stored_compatible_497_row_lets_analytics_trades_process(monkeypatch) -> None:
    fingerprint = readset_hash(baseline_digests())
    EXTRA.pop(497, None)
    try:
        assert _bind(monkeypatch, _Decoder("COMPATIBLE", fingerprint)) == 1
        assert 497 in supported_versions()
        trade = classify_stake("StakeAdded", _Event.attributes, market_kind="alpha_amm", spec_version=497)
        assert trade is not None
        assert trade.formula_version == "stake-tuple-v1"
        assert flow_formula(497) == "capital-flow-tuple-v1"

        session = _PassSession(allow=True)
        monkeypatch.setattr("app.analytics.pipeline.accepted_spec_versions", lambda _session: (491, 492, 493, 494, 495, 497))
        monkeypatch.setattr("app.analytics.pipeline._iter_events", lambda _session, start, end: iter([_Event()]))
        monkeypatch.setattr("app.analytics.pipeline._lifecycle_at", lambda _session, netuid, block: _Life())
        result = _run(session, object(), TRADES, Segment(HEIGHT, END, 2), END, _trades, WHEN)
        assert result.status == "processed"
        assert result.last_block == END
        assert result.rows == 1
        stored = [row for row in session.added if isinstance(row, MarketTransaction)]
        assert stored[0].formula_version == "stake-tuple-v1"
        assert stored[0].block_number == HEIGHT
    finally:
        EXTRA.pop(497, None)


def test_analytics_trades_fail_clearly_without_a_stored_decoder(monkeypatch) -> None:
    EXTRA.pop(497, None)
    try:
        assert _bind(monkeypatch, None) == 0
        assert 497 not in supported_versions()
        try:
            classify_stake("StakeAdded", _Event.attributes, market_kind="alpha_amm", spec_version=497)
        except ValueError as exc:
            assert str(exc) == "spec 497 has no stake formula version"
        else:
            raise AssertionError("spec 497 was classified without a stored decoder")
        try:
            flow_formula(497)
        except ValueError as exc:
            assert "497" in str(exc)
        else:
            raise AssertionError("spec 497 resolved a flow formula without a stored decoder")

        session = _PassSession(allow=False)
        monkeypatch.setattr("app.analytics.pipeline.accepted_spec_versions", lambda _session: (491, 492, 493, 494, 495))
        result = _run(session, object(), TRADES, Segment(HEIGHT, END, 2), END, lambda *args: None, WHEN)
        assert result.status == "unsupported_runtime"
        assert result.last_block is None
        assert "497" in (result.detail or "")
        assert not any(isinstance(row, MarketTransaction) for row in session.added)
    finally:
        EXTRA.pop(497, None)


def test_the_next_pass_binds_a_decoder_inserted_after_the_failure(monkeypatch, caplog) -> None:
    fingerprint = readset_hash(baseline_digests())
    holder: dict[str, _Decoder | None] = {"row": None}

    class _Live:
        def get(self, model, key):
            row = holder["row"]
            if model is RuntimeDecoder and row is not None and key == row.spec_version:
                return row
            return None

        def scalars(self, _query):
            row = holder["row"]

            class _Found:
                def all(self) -> list:
                    return [] if row is None else [row]

            return _Found()

    class _Factory:
        def __init__(self, engine) -> None:
            del engine

        def __enter__(self):
            return _Live()

        def __exit__(self, *exc) -> bool:
            return False

    monkeypatch.setattr("sqlalchemy.orm.Session", _Factory)
    monkeypatch.setattr("app.analytics.pipeline._iter_events", lambda _session, start, end: iter([_Event()]))
    monkeypatch.setattr("app.analytics.pipeline._lifecycle_at", lambda _session, netuid, block: _Life())
    EXTRA.pop(497, None)
    try:
        assert bind_stored_decoders(object()) == 0
        monkeypatch.setattr("app.analytics.pipeline.accepted_spec_versions", lambda _session: (491, 492, 493, 494, 495))
        failed = _run(_PassSession(allow=False), object(), TRADES, Segment(HEIGHT, END, 2), END, _trades, WHEN)
        assert failed.status == "unsupported_runtime"
        assert failed.last_block is None
        assert "497" in (failed.detail or "")
        assert 497 not in supported_versions()

        holder["row"] = _Decoder("COMPATIBLE", fingerprint)
        with caplog.at_level(logging.INFO, logger="btis.runtime"):
            assert bind_stored_decoders(object()) == 1
        assert "bound stored decoder for spec 497" in caplog.text
        assert 497 in supported_versions()
        monkeypatch.setattr(
            "app.analytics.pipeline.accepted_spec_versions",
            lambda _session: (491, 492, 493, 494, 495, 497),
        )
        processed = _run(_PassSession(allow=True), object(), TRADES, Segment(HEIGHT, END, 2), END, _trades, WHEN)
        assert processed.status == "processed"
        assert processed.last_block == END
        assert processed.rows == 1
    finally:
        EXTRA.pop(497, None)


def test_follow_reloads_stored_decoders_before_each_pass(monkeypatch) -> None:
    from contextlib import contextmanager

    from app.workers import analytics

    calls: list[int] = []
    monkeypatch.setattr("app.blockchain.adaptation.bind_stored_decoders", lambda engine: calls.append(1) or 0)
    monkeypatch.setattr(
        analytics,
        "load_config",
        lambda *args, **kwargs: __import__("types").SimpleNamespace(
            database_url="postgresql://u@localhost/btis_test",
            log=__import__("types").SimpleNamespace(level="INFO"),
            btas=__import__("types").SimpleNamespace(schedule_seconds=1),
        ),
    )
    monkeypatch.setattr(analytics, "configure_logging", lambda *args, **kwargs: None)
    monkeypatch.setattr(analytics, "create_engine", lambda *args, **kwargs: __import__("types").SimpleNamespace(dispose=lambda: None))

    class _Session:
        def __enter__(self):
            return self

        def __exit__(self, *exc) -> bool:
            return False

        def commit(self) -> None:
            return None

        def flush(self) -> None:
            return None

        def expunge_all(self) -> None:
            return None

    @contextmanager
    def _lock(*args, **kwargs):
        yield

    monkeypatch.setattr(analytics, "Session", lambda engine: _Session())
    monkeypatch.setattr("app.workers.service.preflight", lambda *args, **kwargs: None)
    monkeypatch.setattr("app.workers.service.is_service", lambda: False)
    monkeypatch.setattr("app.analytics.publish.publish", lambda session: None)
    monkeypatch.setattr("app.analytics.pipeline.run_pipeline", lambda *args, **kwargs: [])
    monkeypatch.setattr("app.database.locks.role_lock", _lock)
    monkeypatch.setattr(analytics, "safe_deliver", lambda *args, **kwargs: None)
    analytics._stop = False
    sleeps = {"n": 0}

    def sleep(_seconds: float) -> None:
        sleeps["n"] += 1
        if sleeps["n"] >= 2:
            analytics._stop = True

    monkeypatch.setattr(analytics.time, "sleep", sleep)
    try:
        assert analytics.main(["--follow"]) == 0
    finally:
        analytics._stop = False
    assert calls == [1, 1, 1]


def test_a_compatible_row_that_enables_execution_is_not_bound(monkeypatch) -> None:
    fingerprint = readset_hash(baseline_digests())
    EXTRA.pop(497, None)
    try:
        row = _Decoder("COMPATIBLE", fingerprint, execution_enabled=True)
        assert _bind(monkeypatch, row) == 0
        assert 497 not in supported_versions()
        changed = _Decoder("COMPATIBLE", "changed-read-set")
        assert _bind(monkeypatch, changed) == 0
        assert 497 not in supported_versions()
    finally:
        EXTRA.pop(497, None)

from datetime import date, datetime, timezone

import pytest
from sqlalchemy.exc import ProgrammingError

from app.analytics.pipeline import _partition
from app.database.partitions import (
    PartitionPrivilegeError,
    block_partition_bounds,
    ensure_upcoming_partitions,
    upcoming_block_starts,
    upcoming_month_starts,
)


def test_block_ranges_are_one_million_wide() -> None:
    assert block_partition_bounds(0) == (0, 1_000_000)
    assert block_partition_bounds(9_541_273) == (9_000_000, 10_000_000)
    assert block_partition_bounds(10_000_000) == (10_000_000, 11_000_000)


def test_upcoming_ranges_cover_the_anchor_and_two_ahead() -> None:
    assert upcoming_block_starts(9_541_273) == [9_000_000, 10_000_000, 11_000_000]


def test_upcoming_months_cover_the_anchor_and_two_ahead() -> None:
    assert upcoming_month_starts(date(2026, 11, 19)) == [
        date(2026, 11, 1),
        date(2026, 12, 1),
        date(2027, 1, 1),
    ]


def test_six_months_from_december_include_february() -> None:
    assert upcoming_month_starts(date(2026, 12, 1), 6) == [
        date(2026, 12, 1),
        date(2027, 1, 1),
        date(2027, 2, 1),
        date(2027, 3, 1),
        date(2027, 4, 1),
        date(2027, 5, 1),
    ]


def test_negative_block_is_rejected() -> None:
    with pytest.raises(ValueError):
        block_partition_bounds(-1)


class _Scalar:
    def __init__(self, value: object) -> None:
        self.value = value

    def scalar(self) -> object:
        return self.value


class _Writer:
    """btis_writer: can see relations, cannot CREATE or GRANT on schema btis."""

    def __init__(self, *, present: bool, can_create: bool = False, create_error: Exception | None = None) -> None:
        self.present = present
        self.can_create = can_create
        self.create_error = create_error
        self.statements: list[str] = []

    def exec_driver_sql(self, statement: str, params: object = None) -> _Scalar:
        self.statements.append(statement)
        if "to_regclass" in statement:
            names = params[0] if isinstance(params, tuple) else []
            return _Scalar(len(names) if self.present else 0)
        if "has_schema_privilege" in statement:
            return _Scalar(self.can_create)
        if statement.lstrip().upper().startswith(("CREATE", "GRANT")):
            if self.create_error is not None:
                raise self.create_error
            raise AssertionError(statement)
        if "pg_advisory_xact_lock" in statement:
            return _Scalar(None)
        raise AssertionError(statement)


def _denied() -> ProgrammingError:
    class InsufficientPrivilege(Exception):
        pass

    return ProgrammingError(
        "permission denied for schema btis",
        "CREATE TABLE",
        {},
        InsufficientPrivilege("permission denied for schema btis"),
    )


def test_analytics_pass_skips_ddl_when_the_writer_cannot_create() -> None:
    """The analytics pass uses this helper. Existing partitions must not be created again."""
    when = datetime(2026, 11, 28, tzinfo=timezone.utc)
    connection = _Writer(present=True, create_error=_denied())
    ensure_upcoming_partitions(connection, anchor_block=9_600_000, anchor_time=when)
    _partition(type("Session", (), {"connection": lambda self: connection})(), 9_600_000, when)
    assert connection.statements
    assert not any(statement.lstrip().upper().startswith(("CREATE", "GRANT")) for statement in connection.statements)
    assert not any("pg_advisory_xact_lock" in statement for statement in connection.statements)


def test_missing_partition_tells_the_operator_to_use_the_migrate_role() -> None:
    connection = _Writer(present=False)
    with pytest.raises(PartitionPrivilegeError, match="btis_migrate") as raised:
        ensure_upcoming_partitions(
            connection,
            anchor_block=9_600_000,
            anchor_time=datetime(2026, 11, 28, tzinfo=timezone.utc),
        )
    message = str(raised.value)
    assert "Do not grant DDL to btis_writer" in message
    assert "app.workers.partitions" in message
    assert "9000000" in message
    assert "2026-11-01" in message
    assert not any(statement.lstrip().upper().startswith(("CREATE", "GRANT")) for statement in connection.statements)


def test_analytics_logs_a_missing_partition_once_and_exits_78(monkeypatch, caplog) -> None:
    import logging

    from app.database.partitions import PartitionPrivilegeError
    from app.workers import analytics

    monkeypatch.setattr("app.workers.service.preflight", lambda *args, **kwargs: None)
    monkeypatch.setattr("app.workers.service.is_service", lambda: False)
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
    monkeypatch.setattr("app.blockchain.adaptation.bind_stored_decoders", lambda engine: 0)
    calls = {"n": 0}

    def explode(*_args, **_kwargs):
        calls["n"] += 1
        raise PartitionPrivilegeError("missing month 2027-02-01. Run python -m app.workers.partitions as btis_migrate")

    monkeypatch.setattr(analytics, "run_scheduled", explode)
    with caplog.at_level(logging.ERROR, logger="btis.workers"):
        assert analytics.main(["--follow"]) == 78
    assert calls["n"] == 1
    assert caplog.text.count("2027-02-01") == 1


def test_partitions_command_refuses_a_missing_url_and_the_production_name(monkeypatch) -> None:
    from app.workers.partitions import main as partitions_main

    monkeypatch.setenv("BTIS_ENV_FILE", "/tmp/btis-no-such-env-file")
    monkeypatch.delenv("BTIS_MIGRATE_DATABASE_URL", raising=False)
    monkeypatch.delenv("BTIS_MODE", raising=False)
    monkeypatch.delenv("BTIS_ENVIRONMENT", raising=False)
    monkeypatch.setattr("app.workers.partitions.create_engine", lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError("connected")))
    assert partitions_main([]) == 78
    monkeypatch.setenv("BTIS_MIGRATE_DATABASE_URL", "postgresql://btis_migrate@127.0.0.1/btis")
    assert partitions_main([]) == 78
    monkeypatch.setenv("BTIS_MIGRATE_DATABASE_URL", "postgresql://btis_migrate@127.0.0.1/btis_test")
    assert partitions_main(["--months", "1"]) == 78


def test_create_refusal_after_a_privilege_check_still_names_the_migrate_role() -> None:
    connection = _Writer(present=False, can_create=True, create_error=_denied())
    with pytest.raises(PartitionPrivilegeError, match="Do not grant DDL to btis_writer"):
        ensure_upcoming_partitions(
            connection,
            anchor_block=13_000_000,
            anchor_time=datetime(2027, 2, 1, tzinfo=timezone.utc),
        )

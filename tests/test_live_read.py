"""Live pages read the worker database. Simulations stay on the research database."""

from __future__ import annotations

from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.engine import make_url

from app.api.app import create_app
from app.api.data_source import source_line
from app.config.loader import live_read_database_url, research_database_url
from app.core.errors import ConfigError

MISSING = "/tmp/btis-no-such-env-file"


def test_live_read_uses_the_reader_url_and_refuses_btis(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("BTIS_ENV_FILE", MISSING)
    monkeypatch.delenv("BTIS_ENVIRONMENT", raising=False)
    monkeypatch.setenv("BTIS_LIVE_READ_DATABASE_URL", "postgresql://btis_reader@127.0.0.1/btis_test")
    monkeypatch.setenv("BTIS_TEST_DATABASE_URL", "postgresql://writer@127.0.0.1/other_test")
    monkeypatch.setenv("BTIS_DATABASE_URL", "postgresql://writer@127.0.0.1/worker_test")
    monkeypatch.setenv("BTIS_RESEARCH_DATABASE_URL", "postgresql://writer@127.0.0.1/btis_research_test")
    live = live_read_database_url()
    assert make_url(live).database == "btis_test"
    assert make_url(live).username == "btis_reader"
    assert make_url(research_database_url()).database == "btis_research_test"
    monkeypatch.setenv("BTIS_LIVE_READ_DATABASE_URL", "postgresql://btis_reader@127.0.0.1/btis")
    with pytest.raises(ConfigError, match="btis"):
        live_read_database_url()


def test_live_read_falls_back_to_the_test_url_then_the_worker_url(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("BTIS_ENV_FILE", MISSING)
    monkeypatch.delenv("BTIS_ENVIRONMENT", raising=False)
    monkeypatch.delenv("BTIS_LIVE_READ_DATABASE_URL", raising=False)
    monkeypatch.setenv("BTIS_TEST_DATABASE_URL", "postgresql://btis_reader@127.0.0.1/btis_test")
    monkeypatch.setenv("BTIS_DATABASE_URL", "postgresql://writer@127.0.0.1/worker_test")
    monkeypatch.setenv("BTIS_RESEARCH_DATABASE_URL", "postgresql://writer@127.0.0.1/btis_research_test")
    assert make_url(live_read_database_url()).database == "btis_test"
    monkeypatch.delenv("BTIS_TEST_DATABASE_URL")
    assert make_url(live_read_database_url()).database == "worker_test"
    monkeypatch.setenv("BTIS_DATABASE_URL", "postgresql://writer@127.0.0.1/btis")
    with pytest.raises(ConfigError, match="btis"):
        live_read_database_url()


def test_analytics_and_signals_use_the_live_session_and_simulations_do_not() -> None:
    seen: list[str] = []

    class Session:
        def __init__(self, name: str) -> None:
            self.name = name

        def close(self) -> None:
            return None

        def rollback(self) -> None:
            return None

        def get_bind(self) -> object:
            raise RuntimeError(self.name)

        def execute(self, *_args: object, **_kwargs: object) -> object:
            raise RuntimeError(self.name)

        def scalars(self, *_args: object, **_kwargs: object) -> object:
            raise RuntimeError(self.name)

        def connection(self) -> Session:
            return self

    def live() -> Session:
        seen.append("live")
        return Session("live")

    def historical() -> Session:
        seen.append("research")
        return Session("research")

    client = TestClient(create_app(live, auth=None, research_factory=historical), raise_server_exceptions=False)
    client.get("/dashboard")
    assert seen == ["live"]
    seen.clear()
    client.get("/btss")
    assert seen == ["live"]
    seen.clear()
    research = client.get("/research")
    assert seen == ["live"]
    assert research.status_code == 200
    assert "Live worker data" in research.text
    seen.clear()
    client.get("/btbs")
    assert seen == ["research"]
    seen.clear()
    client.get("/v1/backtests")
    assert seen == ["research"]


def test_source_line_names_the_database_and_the_latest_block() -> None:
    when = datetime(2026, 12, 6, 18, tzinfo=timezone.utc)

    class Bind:
        url = "postgresql://btis_reader@127.0.0.1/btis_test"

    class Result:
        def first(self) -> tuple[int, datetime]:
            return (9555569, when)

    class Session:
        def get_bind(self) -> Bind:
            return Bind()

        def execute(self, *_args: object, **_kwargs: object) -> Result:
            return Result()

    line = source_line(Session(), kind="live")  # type: ignore[arg-type]
    assert "Live worker data" in line
    assert "btis_test" in line
    assert "9555569" in line
    assert "2026-12-06" in line
    assert "btis_reader" not in line
    historical = source_line(Session(), kind="historical")  # type: ignore[arg-type]
    assert "Historical simulations" in historical

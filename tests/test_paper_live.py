"""Real-time paper reads the live test database, stores quotes, and follows until stopped."""

import asyncio
from datetime import datetime, timezone
from types import SimpleNamespace

import pytest

from app.core.errors import ConfigError
from app.database.models.base import RAO_PER_TAO
from app.paper.database import select_account_url, url_for_paper_mode
from app.paper.quotes import quote_plan, record_quotes
from app.workers.backfill import HISTORY_GAP, require_backfill_database
from app.workers.paper import follow_loop, main as paper_main

WHEN = datetime(2026, 12, 1, tzinfo=timezone.utc)
MISSING = "/tmp/btis-no-such-env-file"


def _signal(**kwargs):
    base = {
        "action": "BUY",
        "lifecycle_id": 4,
        "netuid": 8,
        "as_of_block": 20,
        "validation_status": "UNVALIDATED",
        "execution_enabled": False,
    }
    base.update(kwargs)
    return SimpleNamespace(**base)


def test_realtime_paper_uses_the_paper_url_and_refuses_btis(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("BTIS_ENV_FILE", MISSING)
    monkeypatch.setenv("BTIS_MODE", "test")
    monkeypatch.setenv("BTIS_PAPER_DATABASE_URL", "postgresql://u@127.0.0.1/paper_test")
    monkeypatch.setenv("BTIS_DATABASE_URL", "postgresql://u@127.0.0.1/live_test")
    monkeypatch.setenv("BTIS_RESEARCH_DATABASE_URL", "postgresql://u@127.0.0.1/research_test")
    assert url_for_paper_mode("REALTIME_PAPER").endswith("/paper_test")
    monkeypatch.delenv("BTIS_PAPER_DATABASE_URL")
    assert url_for_paper_mode("REALTIME_PAPER").endswith("/live_test")
    assert url_for_paper_mode("HISTORICAL_REPLAY").endswith("/research_test")
    monkeypatch.setenv("BTIS_PAPER_DATABASE_URL", "postgresql://u@127.0.0.1/btis")
    with pytest.raises(ConfigError, match="_test"):
        url_for_paper_mode("REALTIME_PAPER")
    monkeypatch.setenv("BTIS_PAPER_DATABASE_URL", "postgresql://u@127.0.0.1/warehouse")
    with pytest.raises(ConfigError, match="_test"):
        url_for_paper_mode("REALTIME_PAPER")


def test_a_realtime_account_is_not_read_from_the_research_database() -> None:
    research = "postgresql://u@127.0.0.1/research_test"
    paper = "postgresql://u@127.0.0.1/live_test"
    with pytest.raises(ConfigError, match="BTIS_PAPER_DATABASE_URL"):
        select_account_url([(research, "REALTIME_PAPER", 3)], research, paper)
    assert select_account_url([(paper, "REALTIME_PAPER", 9)], research, paper) == (paper, 9)
    assert select_account_url([(research, "HISTORICAL_REPLAY", 2)], research, paper) == (research, 2)


def test_backtests_keep_the_research_database(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("BTIS_ENV_FILE", MISSING)
    monkeypatch.setenv("BTIS_RESEARCH_DATABASE_URL", "postgresql://u@127.0.0.1/research_test")
    monkeypatch.setenv("BTIS_DATABASE_URL", "postgresql://u@127.0.0.1/live_test")
    monkeypatch.setenv("BTIS_PAPER_DATABASE_URL", "postgresql://u@127.0.0.1/paper_test")
    seen = {}

    def engine(url, **_kwargs):
        seen["url"] = url
        raise RuntimeError("stop")

    monkeypatch.setattr("app.workers.backtest.create_engine", engine)
    from app.workers.backtest import main as backtest_main

    with pytest.raises(RuntimeError, match="stop"):
        backtest_main(["list"])
    assert seen["url"].endswith("/research_test")


def test_a_buy_plans_every_configured_size_and_does_not_validate() -> None:
    signal = _signal()
    plan = quote_plan([signal], [1, 10, 100, 1000], set())
    assert {item.size_rao for item in plan} == {size * RAO_PER_TAO for size in (1, 10, 100, 1000)}
    assert {item.direction for item in plan} == {"tao_to_alpha"}
    assert {item.block_number for item in plan} == {20}
    held = quote_plan([signal], [1, 10, 100, 1000], {(4, 20, "tao_to_alpha", RAO_PER_TAO)})
    assert RAO_PER_TAO not in {item.size_rao for item in held}
    assert len(held) == 3
    skipped = _signal(action="HOLD")
    assert quote_plan([skipped], [1], set()) == []
    assert skipped.validation_status == "UNVALIDATED"
    assert skipped.execution_enabled is False


def test_record_quotes_uses_the_fetcher_and_leaves_the_signal_alone(monkeypatch: pytest.MonkeyPatch) -> None:
    signal = _signal(action="SELL")
    seen = {}

    def fetch(plan):
        seen["plan"] = plan
        return {item: object() for item in plan}

    monkeypatch.setattr("app.paper.quotes._store", lambda session, results, moment: seen.setdefault("stored", results))
    count = record_quotes(None, [signal], [1], fetch, stored=set(), now=WHEN)
    assert count == 1
    assert seen["plan"][0].direction == "alpha_to_tao"
    assert seen["plan"][0].size_rao == RAO_PER_TAO
    assert signal.validation_status == "UNVALIDATED"
    assert signal.execution_enabled is False
    seen.clear()
    assert record_quotes(None, [signal], [1], fetch, stored={(4, 20, "alpha_to_tao", RAO_PER_TAO)}, now=WHEN) == 0
    assert "plan" not in seen


def test_follow_waits_when_paused_and_stops_without_another_pass() -> None:
    state = {"status": "paused", "trades": 0, "quotes": 0, "slept": 0.0}

    def once() -> None:
        state["trades"] += 1

    def prepare() -> None:
        state["quotes"] += 1

    def sleep(seconds: float) -> None:
        state["slept"] += seconds
        if state["slept"] >= 12:
            state["status"] = "stopped"

    assert follow_loop(once=once, prepare=prepare, status=lambda: state["status"], sleep=sleep, stop=lambda: False, interval=12) == 0
    assert state["trades"] == 0
    assert state["quotes"] == 1


def test_follow_runs_only_while_armed() -> None:
    state = {"passes": 0}

    def once() -> None:
        state["passes"] += 1

    assert follow_loop(once=once, status=lambda: "running", sleep=lambda _seconds: None, stop=lambda: state["passes"] >= 1, interval=12) == 0
    assert state["passes"] == 1


def test_follow_needs_an_account() -> None:
    assert paper_main(["--follow"]) == 78
    assert paper_main([]) == 0


def test_backfill_refuses_btis_and_names_the_history_gap() -> None:
    assert HISTORY_GAP == (9_521_466, 9_584_696)
    with pytest.raises(ConfigError, match="_test"):
        require_backfill_database("postgresql://u@127.0.0.1/btis")
    assert require_backfill_database("postgresql://u@127.0.0.1/btis_test").endswith("/btis_test")


def test_backfill_command_refuses_the_production_database_before_connect(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("BTIS_ENV_FILE", MISSING)
    monkeypatch.setenv("BTIS_MODE", "test")
    monkeypatch.setenv("BTIS_DATABASE_URL", "postgresql://u@127.0.0.1/btis")
    from app.workers.backfill import main as backfill_main

    with pytest.raises(ConfigError, match="_test"):
        backfill_main(["range", "--from", "9521466", "--to", "9584696"])


def test_pause_between_blocks_waits_and_zero_does_not() -> None:
    from app.collectors.historical.blocks import pause_between

    waited = []

    async def sleep(seconds: float) -> None:
        waited.append(seconds)

    asyncio.run(pause_between(1, sleep))
    asyncio.run(pause_between(0, sleep))
    assert waited == [1]


def test_readme_names_the_follow_worker_and_the_gap() -> None:
    text = open("README.md", encoding="utf-8").read()
    assert "BTIS_PAPER_DATABASE_URL" in text
    assert "--follow --account" in text
    assert "9521466" in text and "9584696" in text
    assert "ionice -c 3 nice -n 19" in text
    assert "@reboot" in text
    script = open("deployment/paper-follow.sh", encoding="utf-8").read()
    assert "setsid" in script and "nohup" in script
    assert "paper.log" in script
    assert "not installed" in script.lower() or "not installed" in text.lower()

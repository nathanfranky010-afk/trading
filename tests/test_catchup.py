"""Catch-up math. No database and no invented rows."""

from datetime import datetime, timedelta, timezone

import pytest

from app.core.errors import ConfigError
from app.workers.analytics import main as analytics_main
from app.workers.catchup import (
    DEFAULT_MAX_LAG,
    DEFAULT_WARMUP,
    CatchupPolicy,
    analytics_resume_block,
    lookback_span,
    parse_held_head,
    policy_from_args,
    policy_from_env,
    retained_blocks,
    skip_note,
    skip_watermark,
)
from app.workers.strategies import main as strategies_main

ISOLATED = {"BTIS_ENV_FILE": "/tmp/btis-no-such-env-file"}
HEAD = 9_626_845
WATERMARK = 9_610_536


def test_defaults_leave_a_short_tail_and_a_longer_lookback() -> None:
    policy = policy_from_env("STRATEGIES", environ=ISOLATED)
    assert policy.max_lag == DEFAULT_MAX_LAG == 300
    assert policy.warmup == DEFAULT_WARMUP == 1250
    assert retained_blocks(policy) == 300
    assert lookback_span(1250) == timedelta(minutes=250)
    assert skip_watermark(WATERMARK, HEAD, policy) == HEAD - 300


def test_lag_at_the_max_keeps_walking() -> None:
    policy = CatchupPolicy(300, 1250)
    assert skip_watermark(HEAD - 300, HEAD, policy) is None
    assert skip_watermark(HEAD - 301, HEAD, policy) == HEAD - 300


def test_zero_max_lag_disables_the_jump() -> None:
    policy = CatchupPolicy(0, 1250)
    assert skip_watermark(WATERMARK, HEAD, policy) is None


def test_first_watermark_is_not_skipped() -> None:
    policy = CatchupPolicy(300, 1250)
    assert skip_watermark(None, HEAD, policy) is None


def test_force_jumps_inside_the_max_when_the_tail_is_still_ahead() -> None:
    policy = CatchupPolicy(300, 100, force=True)
    assert skip_watermark(HEAD - 250, HEAD, policy) == HEAD - 100
    assert skip_watermark(HEAD - 50, HEAD, policy) is None


def test_from_block_is_exact_and_does_not_move_backward() -> None:
    policy = CatchupPolicy(300, 1250, from_block=HEAD - 10)
    assert skip_watermark(WATERMARK, HEAD, policy) == HEAD - 10
    assert skip_watermark(HEAD - 10, HEAD, policy) is None
    assert skip_watermark(WATERMARK, HEAD, CatchupPolicy(300, 1250, from_block=HEAD)) is None


def test_recorded_skip_is_not_repeated_until_the_chain_moves() -> None:
    policy = CatchupPolicy(300, 1250)
    note = skip_note(16_009, WATERMARK + 1, HEAD - 300, HEAD)
    assert parse_held_head(note) == HEAD
    assert skip_watermark(HEAD - 300, HEAD + 300, policy, held_head=HEAD) is None
    assert skip_watermark(HEAD - 300, HEAD + 301, policy, held_head=HEAD) == HEAD + 301 - 300


def test_force_ignores_the_recorded_head() -> None:
    policy = CatchupPolicy(300, 100, force=True)
    assert skip_watermark(HEAD - 1000, HEAD, policy, held_head=HEAD) == HEAD - 100


def test_analytics_keeps_the_lookback_and_does_not_skip_a_first_pass() -> None:
    policy = CatchupPolicy(300, 1250)
    assert analytics_resume_block(None, 1, HEAD, policy) == (1, None)
    start, resume = analytics_resume_block(WATERMARK, 1, HEAD, policy)
    assert resume == HEAD - 1250 - 300
    assert start == resume + 1
    assert analytics_resume_block(100, 1, 500, policy)[1] is None


def test_analytics_from_block_starts_after_that_block() -> None:
    policy = CatchupPolicy(300, 1250, from_block=5000)
    assert analytics_resume_block(100, 1, HEAD, policy) == (5001, 5000)


def test_env_overrides_and_rejects_words(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("BTIS_ENV_FILE", ISOLATED["BTIS_ENV_FILE"])
    monkeypatch.setenv("BTIS_ANALYTICS_MAX_LAG_BLOCKS", "40")
    monkeypatch.setenv("BTIS_CATCHUP_WARMUP_BLOCKS", "80")
    policy = policy_from_env("ANALYTICS")
    assert policy.max_lag == 40
    assert policy.warmup == 80
    monkeypatch.setenv("BTIS_STRATEGIES_WARMUP_BLOCKS", "90")
    specific = policy_from_env("STRATEGIES")
    assert specific.warmup == 90
    monkeypatch.setenv("BTIS_STRATEGIES_MAX_LAG_BLOCKS", "later")
    with pytest.raises(ConfigError, match="BTIS_STRATEGIES_MAX_LAG_BLOCKS"):
        policy_from_env("STRATEGIES")


def test_both_flags_are_rejected() -> None:
    with pytest.raises(ConfigError, match="either"):
        policy_from_args("STRATEGIES", type("Args", (), {"skip_to_head": True, "from_block": 5})())


def test_skip_note_mentions_the_count() -> None:
    text = skip_note(12, 8, 19, 40)
    assert text == "skipped:12:8-19:head=40"
    assert parse_held_head(f"rejected:1 {text}") == 40
    assert parse_held_head("no_ingestion") is None


def test_workers_advertise_the_skip_flags(capsys: pytest.CaptureFixture[str]) -> None:
    for entry in (strategies_main, analytics_main):
        with pytest.raises(SystemExit) as caught:
            entry(["--help"])
        assert caught.value.code == 0
        help_text = capsys.readouterr().out
        assert "--skip-to-head" in help_text
        assert "--from-block" in help_text


def test_lookback_anchor_is_the_candle_time() -> None:
    opened = datetime(2026, 12, 1, tzinfo=timezone.utc)
    assert opened + lookback_span(1250) == opened + timedelta(hours=4, minutes=10)

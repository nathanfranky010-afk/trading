"""Outside-signal collection with a fake X read. No network."""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from app.application.outside_signal_collect import (
    TICKS_PER_USD,
    budget_allows,
    cost_in_usd_ticks,
    due,
    parse_model_calls,
    parse_x_posts,
    tao_return_rao,
    tracked_handles,
    usage_from_response,
    x_search_body,
)
from app.application.outside_signals import shortlist_uses_source
from app.config.settings import OutsideSignalSettings
from app.infrastructure.x_read import LiveTransport, reader_for, x_request
from app.workers.outside_signals_collector import main, run_pass

WHEN = datetime(2026, 12, 6, 18, tzinfo=timezone.utc)


def test_x_search_keeps_a_clear_call_and_drops_the_rest() -> None:
    settings = OutsideSignalSettings(handles=["taostats", "WhaleNewsDaily"])
    assert tracked_handles(settings) == ("taostats",)
    body = x_search_body(settings, now=WHEN)
    tool = body["tools"][0]
    assert tool["type"] == "x_search"
    assert tool["allowed_x_handles"] == ["taostats"]
    assert tool["enable_image_understanding"] is False
    assert "statuses/update" not in json.dumps(body)
    payload = {
        "output_text": json.dumps(
            {
                "calls": [
                    _row("1", "taostats", clear=True),
                    _row("1", "taostats", clear=True),
                    _row("2", "taostats", clear=False),
                    _row("3", "WhaleNewsDaily", clear=True),
                    {"clear": True, "direction": "up", "handle": "taostats", "claim": "maybe"},
                ]
            }
        ),
        "usage": {
            "input_tokens": 1000,
            "output_tokens": 100,
            "server_side_tool_usage_details": {"x_search_calls": 1, "x_posts_fetched": 1000, "x_users_fetched": 0},
        },
    }
    calls = parse_model_calls(payload, settings)
    assert [call.post_id for call in calls] == ["1"]
    assert calls[0].direction == "up"
    assert cost_in_usd_ticks(settings, input_tokens=0, output_tokens=0, posts_fetched=1000, users_fetched=0) == 50_000_000_000
    assert cost_in_usd_ticks(settings, input_tokens=1_000_000, output_tokens=0, posts_fetched=0, users_fetched=0) == 20_000_000_000
    posts = parse_x_posts(
        {"data": [{"id": "9", "text": "long TAO into the close", "created_at": "2026-12-06T12:00:00Z"}, {"id": "8", "text": "interesting"}]},
        settings,
        "taostats",
    )
    assert [post.post_id for post in posts] == ["9"]
    assert parse_x_posts({"data": [{"id": "4", "text": "long TAO", "created_at": "2026-12-06T12:00:00Z"}]}, settings, "WhaleNewsDaily") == ()
    assert x_request("taostats")["url"].startswith("https://api.x.com/2/tweets/search/recent")
    try:
        reader_for(LiveTransport())
    except RuntimeError as exc:
        assert "live" in str(exc)
    else:
        raise AssertionError("live read")


def test_one_dollar_is_ten_billion_ticks() -> None:
    """1217 input tokens, 1152 of them cached, and 39 output tokens billed at grok-4.7 rates."""
    settings = OutsideSignalSettings()
    ticks = cost_in_usd_ticks(
        settings,
        input_tokens=1217,
        output_tokens=39,
        posts_fetched=0,
        users_fetched=0,
        cached_tokens=1152,
    )
    assert TICKS_PER_USD == 10_000_000_000
    assert ticks == 9_400_000
    reported = usage_from_response(
        {
            "usage": {
                "cost_in_usd_ticks": 9_400_000,
                "input_tokens": 1217,
                "input_tokens_details": {"cached_tokens": 1152},
                "output_tokens": 39,
                "server_side_tool_usage_details": {"x_posts_fetched": 1000, "x_search_calls": 1},
            }
        },
        settings,
        source="xai",
    )
    assert reported.cost_in_usd_ticks == 9_400_000


def test_budget_blocks_the_read_and_a_pass_does_not_touch_the_shortlist() -> None:
    settings = OutsideSignalSettings(handles=["taostats"], max_calls_per_hour=1, max_tokens_per_hour=100)
    assert budget_allows(settings, calls_this_hour=1, tokens_this_hour=0) is False
    seen = {"posts": 0}

    class Transport:
        def post(self, url, headers, body):
            seen["posts"] += 1
            assert "test-key" not in json.dumps(body)
            return {"output_text": json.dumps({"calls": [_row("7", "taostats", clear=True)]}), "usage": {"input_tokens": 1, "output_tokens": 1}}

    connection = _Connection(usage=(1, 0))
    blocked = run_pass(connection, settings, now=WHEN, transport=Transport(), xai_key="test-key", bearer="")
    assert blocked["skipped"] == "budget"
    assert blocked["recorded"] == 0
    assert blocked["execution_enabled"] is False
    assert blocked["shortlist_uses_source"] is False
    assert seen["posts"] == 0
    connection.usage = (0, 0)
    opened = run_pass(connection, settings, now=WHEN, transport=Transport(), xai_key="test-key", bearer="")
    assert opened["recorded"] == 1
    assert connection.inserted[0]["post_id"] == "7"
    assert "execution_enabled" in connection.insert_sql and "FALSE" in connection.insert_sql
    assert "test-key" not in str(connection.inserted)
    again = run_pass(_Connection(known={"7"}), settings, now=WHEN, transport=Transport(), xai_key="test-key", bearer="")
    assert again["recorded"] == 0
    assert due(WHEN, 600, now=WHEN + timedelta(seconds=600 * 12), block_seconds=12) is True
    assert tao_return_rao(Decimal("1"), Decimal("1.5")) == 500_000
    assert tao_return_rao(Decimal("1"), None) is None
    assert shortlist_uses_source("taostats", tuple("hit" for _ in range(19))) is False
    assert main([]) == 0


def _row(post_id: str, handle: str, *, clear: bool) -> dict:
    return {
        "asset": "TAO",
        "claim": "TAO higher over the next day",
        "clear": clear,
        "direction": "up",
        "handle": handle,
        "horizon_blocks": 600,
        "post_id": post_id,
        "post_url": f"https://x.com/{handle}/status/{post_id}",
        "posted_at": "2026-12-06T12:00:00Z",
        "raw_text": "TAO higher over the next day",
    }


class _Result:
    def __init__(self, kind: str, payload):
        self.kind = kind
        self.payload = payload

    def scalar(self):
        return self.payload

    def one(self):
        return self.payload

    def scalars(self):
        return self.payload

    def mappings(self):
        return self.payload


class _Connection:
    def __init__(self, usage=(0, 0), known=None):
        self.usage = usage
        self.known = set(known or ())
        self.inserted = []
        self.usage_row = None

    def execute(self, statement, params=None):
        sql = str(statement)
        if "current_database" in sql:
            return _Result("scalar", "btis_chain_test")
        if "SUM(calls)" in sql:
            return _Result("one", self.usage)
        if "post_id = ANY" in sql:
            return _Result("scalars", [item for item in params["ids"] if item in self.known])
        if "INSERT INTO btis.outside_signals" in sql:
            self.inserted.append(params)
            self.insert_sql = sql
            return _Result("insert", None)
        if "INSERT INTO btis.outside_signal_usage" in sql:
            self.usage_row = params
            return _Result("insert", None)
        if "outcome IS NULL" in sql:
            return _Result("mappings", [])
        raise AssertionError(sql)

# Outside-signal collector

The collector reads public posts and stores a call only when the post states a direction, an asset, and a time. It does not post, like, follow, or send a message. `execution_enabled` stays false. A stored call does not change the shortlist. A source is eligible for the shortlist only after 20 resolved claims and a hit rate of at least 0.55, and `@WhaleNewsDaily` never qualifies.

The switch in `config/base.yaml` is `outside_signals.enabled`. The default is false. With the switch false, the process logs that it is off and exits.

## What it calls

Checked against the xAI docs on 6 Dec 2026 (`https://docs.x.ai/developers/tools/x-search` and the models page):

- The read is `POST https://api.x.ai/v1/responses` with tool `x_search`. xAI runs the search on its side. The request can limit `allowed_x_handles` (at most 20), `from_date`, and `to_date`. Image and video understanding stay off.
- The model is `grok-4.7`. The reply is constrained with a JSON schema. A row is kept only when `clear` is true and the handle, asset, direction, post id, and time are present.
- Token rates used when the response omits the billed cost, for a prompt under 200k tokens: $2 per million fresh input tokens, $0.50 per million cached input tokens, and $6 per million output tokens.
- X search rates used in that same estimate: $5 per 1,000 posts fetched and $10 per 1,000 profiles fetched.
- `cost_in_usd_ticks` is the xAI usage field. One US dollar is 10,000,000,000 ticks. A response that already includes the field is stored as billed, including cache and tool fees. A grok-4.7 call with 1,217 input tokens (1,152 cached) and 39 output tokens is $0.00094, which is 9,400,000 ticks. One thousand posts and no tokens is 50,000,000,000 ticks.

If `BTIS_XAI_API_KEY` is unset and `BTIS_X_BEARER_TOKEN` is set, the collector falls back to `GET https://api.x.com/2/tweets/search/recent`. That path has no model. It keeps a post only when the text itself contains one direction word and one asset. Unclear posts are dropped.

## Setup

1. On `btis_test` only, as `btis_migrate`:

```
BTIS_DATABASE_URL=postgresql://btis_migrate@127.0.0.1/btis_test alembic upgrade head
```

That applies `0354_outside_signal_posts` after `0353`. Do not point the URL at a database named `btis`.

2. Put the key in `~/.config/btis/btis.env` (mode 600), not in git:

```
BTIS_XAI_API_KEY=
BTIS_X_BEARER_TOKEN=
```

Leave the bearer blank unless you want the fallback. Leave the xAI key blank and the collector refuses to read.

3. The handles in `outside_signals.handles` are the accounts named in the 6 Dec 2026 note, without `@WhaleNewsDaily`. Add or remove handles there. The excluded handle is dropped even if it is listed. At most 20 handles are sent in one xAI request.

4. Set `outside_signals.enabled` to true, or export `BTIS_OUTSIDE_SIGNALS_ENABLED=true`.

5. One pass, or a loop every `interval_seconds` (900 by default):

```
BTIS_TEST_DATABASE_URL=postgresql://btis_migrate@127.0.0.1/btis_test python -m app.workers.outside_signals_collector --once
BTIS_TEST_DATABASE_URL=postgresql://btis_migrate@127.0.0.1/btis_test python -m app.workers.outside_signals_collector --follow
```

The same command is `btis-outside-signals`. The systemd unit is `deployment/systemd/btis-outside-signals.service`. It follows until it is stopped. A missing key exits 78 and is not restarted.

Each pass also scores stored TAO claims whose horizon has passed, using the latest `tao_price_history` print at the claim and at the pass. The later return is the USD change in micro-dollars. Other assets stay unresolved until a return is observed. The hourly caps are `max_calls_per_hour` (6) and `max_tokens_per_hour` (50000). A pass over the cap skips the read and still scores due claims.

A rough hour at the cap, if each of 6 calls fetched 20 posts and used 8,000 tokens split evenly, is about 6 × $0.10 in posts plus a few cents of tokens. The usage row is the figure to trust. Divide `cost_in_usd_ticks` by 10,000,000,000 to read dollars. The hourly guard still counts calls and tokens, and it stores the same tick unit.

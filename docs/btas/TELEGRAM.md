# Telegram alerts

Open rows in `analysis_alerts` can be sent with the Telegram Bot API method `sendMessage`. Delivery is off until `btas.alerts.telegram.enabled` is `true`. The analytics pass calls it after the research rows are committed. A send failure is stored and retried on a later pass. It does not roll back that pass, and the live collector does not call it.

The bot token and chat id are not configuration values. They are read from the environment when a message is sent, and they are not written to the log.

```text
BTIS_TELEGRAM_BOT_TOKEN=
BTIS_TELEGRAM_CHAT_ID=
```

`btas.alert_cooldown_seconds` defaults to 3600. A successful send for an `alert_key` suppresses another send for that key until the cooldown has passed. `btis.alert_deliveries` records each attempt. A row already marked `sent` is not sent again after a restart. A temporary failure (timeout, HTTP 429, or HTTP 5xx) waits 1 second, then 2, then 4, capped at 8, and stops after 3 attempts. HTTP 4xx other than 429 is not retried. The wait is the next analytics pass, not a sleep inside ingestion.

`make telegram-test` sends one message and does not read the database. It works while delivery is still disabled. The command prints `telegram test sent` or a status word. It does not print the token.

An alert message is plain text:

```text
type: score
subnet: 15
value: 25
block: 10
time: 2026-11-28T01:00:00Z
```

`type` is `evidence.type` when present, otherwise `alert_key`. `subnet` is `evidence.netuid` or `evidence.subnet`. `value` is `evidence.value`. `block` is `as_of_block`. `time` is `opened_at` in UTC. A field that was not stored is blank.

## BotFather

1. In Telegram, open `@BotFather` and send `/newbot`.
2. Choose a display name and a username that ends in `bot`.
3. BotFather replies with a token. Put that token in `BTIS_TELEGRAM_BOT_TOKEN` in the environment or in an untracked `.env`. Do not commit it, and do not paste it into a log or a chat.
4. Open the new bot and send `/start`.
5. In a browser or with curl, request `https://api.telegram.org/bot<token>/getUpdates` once. The `message.chat.id` value is `BTIS_TELEGRAM_CHAT_ID`. For a group, add the bot to the group, send a message there, and use that chat id (it is negative).
6. Run `make telegram-test`. The bot should show: `BTIS Telegram test. Research notification only. Not a trading instruction.`
7. Set `btas.alerts.telegram.enabled` to `true` in `config/base.yaml` and restart the analytics worker. The next `--run` or `--follow` pass sends open alerts that are outside the cooldown and have no `sent` delivery row.

A crash after Telegram accepts a message and before the `sent` row is committed can send that alert once more on the next pass. After the `sent` row is stored, a restart does not send it again.

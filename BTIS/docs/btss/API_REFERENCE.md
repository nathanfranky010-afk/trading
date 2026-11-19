# API reference

No BTSS route is registered. The existing app already serves BTAS reads on `127.0.0.1` with this error document:

```json
{"error": {"code": "not_ready", "message": "", "details": {}}}
```

Codes in use: `invalid_argument` 400, `not_found` 404, `coverage_gap` 409, `validation` 422, `not_ready` 503.

Later routes, after approval, are GET only:

| Path | Returns |
| --- | --- |
| `/v1/strategies` | Registry and status |
| `/v1/strategies/{id}/versions` | Code and config hashes |
| `/v1/signals` | Signals for a lifecycle, action, and status |
| `/v1/signals/{id}/factors` | Factor rows |
| `/v1/signals/{id}/outcomes` | Pending and closed horizons |
| `/v1/strategy-runs` | Watermark, duration, error |

There is no POST that creates an order, signs, or broadcasts. `execution_enabled` is false in every payload. Scores are not labeled as probabilities. Empty coverage returns the error document rather than a fabricated signal.

The dashboard, if approved in a later phase, stays server-rendered HTML in this app. It has no execution control. The current `/dashboard` page is the BTAS research view and does not list strategies.

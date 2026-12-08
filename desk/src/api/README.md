HTTP reads for the desk. `client.ts` is the only fetch layer. Each function is one signed-in GET. Paths, params, and response types come from `generated/schema.d.ts`. A 401 opens `/login` and rejects with `ApiError`.

`openapi.json` is the committed snapshot from `python -m app.api.dump_openapi`. `npm run api:types` writes `generated/schema.d.ts` from that file. `types.ts` names the nine desk responses and the screen row with its joined name. CI regenerates the types and fails if the committed file differs. `query.ts` builds a candle window the desk does not send yet.

HTTP reads for the desk. `src/api.ts` stays where it is until a later pull request moves it.

`openapi.json` is the committed snapshot from `python -m app.api.dump_openapi`. `npm run api:types` writes `generated/schema.d.ts` from that file. `types.ts` names the nine desk responses. CI regenerates the types and fails if the committed file differs.

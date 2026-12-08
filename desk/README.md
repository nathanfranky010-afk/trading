# Market desk

Svelte 5, Vite, and TypeScript. The research app serves the built files at `/desk`. This folder does not talk to the chain and has no live-order controls.

## Install

```bash
cd desk
npm ci
```

## Dev

```bash
npm run dev
```

Vite serves `http://127.0.0.1:5173/desk/`. `?demo=1` uses the synthetic snapshot and does not call the API. Warehouse reads are same-origin (`/v1/...`), so they answer on the research app, not on the Vite port.

## Check and build

```bash
npm run api:types
npm test
npm run typecheck
npm run svelte-check
npm run lint
npm run format:check
npm run build
npm run bundle:check
```

`npm run api:types` writes `src/api/generated/schema.d.ts` from `src/api/openapi.json`. Commit that file. `npm test` runs `src/cohort.test.ts`, `src/money.test.ts`, `src/chart.test.ts`, `src/api/query.test.ts`, `src/api/client.test.ts`, the state tests in `src/state/`, the unit tests in `src/ui/`, `tests/unit/route.test.ts`, `tests/unit/bundle-manifest.test.ts`, and `tests/unit/mixed-import-build.test.ts`. `npm run typecheck` checks `src/`, `scripts/`, and the Playwright files (`playwright.config.ts`, `tests/e2e/`, `tests/fixtures/contract.ts`, and the unit tests under `tests/unit/`). `npm run format` writes Prettier output. `npm run build` writes gitignored `desk/build`. The research app (`app.api.research:app`, port 8766) serves that directory at `GET /desk`. See `docs/API_REFERENCE.md`. The size budgets are in `scripts/check-bundle.ts`. 120,000 raw and 45,000 gzip cover the JS and CSS the desk loads up front. Each lazy chunk has its own budget of 40,000 raw and 14,000 gzip. Every JS and CSS file in `build/assets` together stays within 150,000 raw and 55,000 gzip.

Svelte internals like the attributes module can be duplicated into lazy chunks. When kit components move into the main desk, check the chunk graph.

## End to end

```bash
npx playwright install chromium
npm run e2e
```

`npm run e2e` runs the Chromium tests in `tests/e2e/`, including the component kit and its axe check. Outside CI it builds the desk, then Vite previews `desk/build` at `http://127.0.0.1:4173/desk/`. The tests answer `/v1/*` from the JSON in `tests/fixtures/`. A GET for a static build asset is allowed, including source maps, JSON, WASM, and web manifests. Any other method on those paths, and any other same-origin request that is not one of those fixtures, fails the test and names the URL. Retries stay at 0. It does not start the API, a database, or a chain connection. CI builds in the previous step and sets `CI`, so there the same script only previews the build that just finished. Install Chromium once per machine. If the browser will not start, `npx playwright install --with-deps chromium` adds the system libraries.

`/desk/#/kit` opens the component kit. The hash is read in `src/main.ts`. The market desk stays on `/desk/` and `/desk/#/`.

`src/api/client.ts` is the signed-in fetch layer. `src/state/` holds the selected lifecycle, the chart range, the pin, and the 12 second refresh. `src/screens/market/` is the market desk. `src/lib/` is still empty. `tests/unit/` holds the Playwright route test, the bundle-manifest test, and the mixed-import build test. See `CONTRIBUTING.md`.

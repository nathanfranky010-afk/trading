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
npm test
npx tsc --noEmit
npm run svelte-check
npm run lint
npm run format:check
npm run build
npm run bundle:check
```

`npm test` runs `src/cohort.test.ts`, `src/money.test.ts`, and `src/chart.test.ts`. `npm run format` writes Prettier output. `npm run build` writes gitignored `desk/build`. The research app (`app.api.research:app`, port 8766) serves that directory at `GET /desk`. See `docs/API_REFERENCE.md`. The size budgets are in `scripts/check-bundle.mjs`.

`src/api/`, `src/state/`, `src/ui/`, `src/screens/`, and `src/lib/` are reserved for later pull requests. Current modules stay put. `tests/unit/`, `tests/e2e/`, and `tests/fixtures/` are the planned test homes. See `CONTRIBUTING.md`.

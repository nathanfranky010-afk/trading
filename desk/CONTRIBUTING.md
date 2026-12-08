# Contributing to the desk

Pull requests that are only for the desk edit `desk/**`. Do not edit `app/`, `migrations/`, or other backend paths in a desk pull request. Write the API or schema need in the pull request and hand it to the backend owner (`@nathanfranky010-afk` in `.github/CODEOWNERS`). He reviews `/app/api/`, `/migrations/`, and the other backend paths.

## Pull request checklist

- Plain-language summary of what a person sees, or a note that nothing visible changed.
- Screenshots for a user-interface change.
- Bundle size before and after. The budgets live in `scripts/check-bundle.ts`. 120,000 raw and 45,000 gzip cover the initial load. Each lazy chunk is limited to 40,000 raw and 14,000 gzip. Every JS and CSS file in `build/assets` together stays within 150,000 raw and 55,000 gzip. Say so if you raise them.
- Paper trading only. Do not add a control that signs, submits, or broadcasts a transaction. Execution stays off.
- Do not commit `.env` or any secret. Do not read or print `.env` or secret files in the pull request, the logs, or the diff.

## Checks

From `desk/`: `npm run api:types`, `npm test`, `npm run typecheck`, `npm run svelte-check`, `npm run lint`, `npm run format:check`, `npm run build`, `npm run bundle:check`, and `npm run e2e`. When `src/api/openapi.json` changes, commit the file `npm run api:types` writes. `npm run typecheck` includes `src/`, `scripts/`, `playwright.config.ts`, `tests/e2e/`, and `tests/fixtures/contract.ts`. The end-to-end run needs Chromium (`npx playwright install chromium`) and is described in `README.md`.

`svelte/prefer-svelte-reactivity` and `svelte/require-each-key` are on. Existing hits have a targeted `eslint-disable-next-line` and a reason. Leave those call sites on `URLSearchParams`, and leave those `{#each}` blocks unkeyed, unless changing that behavior is the point of the pull request.

`.prettierignore` skips `src/screens/market/MarketScreen.svelte`, `DeskFilters.svelte`, `EvidencePanel.svelte`, `ChartPanel.svelte`, `ScreenerTable.svelte`, `src/chart.ts`, `src/cohort.test.ts`, and `src/desk.css`. Prettier would rewrite text in those templates, reflow the stylesheet, or rewrap the two scripts.

import assert from "node:assert/strict";
import test from "node:test";

import { QUOTE_UNAVAILABLE, coverageLine, quoteFromBody, stepCursor, tallyCounts } from "./snapshot.ts";

test("coverage names each stream and withholds a missing block", () => {
  assert.equal(coverageLine({ rows: [], next_cursor: null }), "No analytics checkpoint is stored.");
  assert.equal(
    coverageLine({
      rows: [
        { stream: "analytics_candles", last_block: 8123456, last_hash: null, spec_version: null, updated_at: null },
        { stream: "analytics_liquidity", last_block: null, last_hash: null, spec_version: null, updated_at: null },
      ],
      next_cursor: null,
    }),
    "analytics_candles 8123456, analytics_liquidity withheld",
  );
});

test("a TAO/USD quote keeps the source and resets the unit when it is missing", () => {
  assert.deepEqual(quoteFromBody({ available: true, price_usd: "412.50", source: "warehouse", observed_at: null }), {
    priceUsd: "412.50",
    note: "From warehouse.",
    resetUnit: false,
  });
  assert.deepEqual(quoteFromBody({ available: true, price_usd: null, source: null, observed_at: null }), {
    priceUsd: null,
    note: "Unavailable. Prices stay in TAO.",
    resetUnit: false,
  });
  assert.deepEqual(quoteFromBody({ available: false, price_usd: "412.50", source: "warehouse", observed_at: null }), {
    priceUsd: null,
    note: "Unavailable. Prices stay in TAO.",
    resetUnit: true,
  });
  assert.equal(QUOTE_UNAVAILABLE.resetUnit, true);
  assert.equal(QUOTE_UNAVAILABLE.note, "Unavailable. Prices stay in TAO.");
});

test("the readout cursor stays inside the visible candles", () => {
  assert.equal(stepCursor(0, 0, -1), 0);
  assert.equal(stepCursor(0, 4, -1), 0);
  assert.equal(stepCursor(1, 4, 1), 2);
  assert.equal(stepCursor(3, 4, 5), 3);
});

test("demo tallies leave root and inactive out of alpha", () => {
  const counts = tallyCounts([
    { state: "ranked" },
    { state: "ranked" },
    { state: "excluded" },
    { state: "unscored" },
    { state: "inactive" },
    { state: "root" },
  ]);
  assert.deepEqual(counts, { ranked: 2, excluded: 1, unscored: 1, root: 1, inactive: 1, alpha: 4 });
});

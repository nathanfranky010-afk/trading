import assert from "node:assert/strict";
import test from "node:test";

import { formatTao, formatUsd, usdFromRao } from "./money.ts";

test("rao stays exact when shown as TAO", () => {
  assert.equal(formatTao(null), "not stored");
  assert.equal(formatTao("1"), "0.000000001");
  assert.equal(formatTao("1000000000"), "1");
  assert.equal(formatTao("1500000000"), "1.5");
  assert.equal(formatTao("1000001"), "0.001000001");
});

test("USD is rao times the TAO price, and a missing price stays unavailable", () => {
  assert.equal(usdFromRao("1000000000", "250.00"), "250.00");
  assert.equal(usdFromRao("1000000", "250"), "0.25");
  assert.equal(formatUsd(null, "250"), "not stored");
  assert.equal(formatUsd("1000000000", null), "unavailable");
  assert.equal(formatUsd("1000000000", "0"), "unavailable");
  assert.equal(formatUsd("1", "250.00"), "0.00");
});

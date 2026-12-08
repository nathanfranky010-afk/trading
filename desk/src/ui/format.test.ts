import assert from "node:assert/strict";
import test from "node:test";

import { formatAsOfEt, formatNumber, formatPrice, formatSignedChange, freshnessLabel } from "./format.ts";

test("numbers group thousands and a missing value stays blank", () => {
  assert.equal(formatNumber(null), "—");
  assert.equal(formatNumber(Number.NaN), "—");
  assert.equal(formatNumber(Number.POSITIVE_INFINITY), "—");
  assert.equal(formatNumber(1234.5), "1,234.50");
  assert.equal(formatNumber(0, 2), "0.00");
  assert.equal(formatNumber(-1.2, 2), "-1.20");
});

test("prices keep the unit outside the grouped number", () => {
  assert.equal(formatPrice(null, "TAO"), "—");
  assert.equal(formatPrice(0.0042, "TAO", 4), "0.0042 TAO");
  assert.equal(formatPrice(12.5, "USD"), "$12.50");
  assert.equal(formatPrice(-12.5, "USD"), "-$12.50");
  assert.equal(formatPrice(12.5), "12.50");
});

test("a gain or a loss has an arrow and a sign, and a flat value has neither", () => {
  assert.deepEqual(formatSignedChange(1.25), { text: "↑ +1.25", direction: "up" });
  assert.deepEqual(formatSignedChange(-0.4), { text: "↓ \u22120.40", direction: "down" });
  assert.deepEqual(formatSignedChange(0), { text: "0.00", direction: "flat" });
  assert.deepEqual(formatSignedChange(-0), { text: "0.00", direction: "flat" });
  assert.deepEqual(formatSignedChange(-0.001), { text: "0.00", direction: "flat" });
  assert.deepEqual(formatSignedChange(null), { text: "—", direction: "missing" });
  assert.deepEqual(formatSignedChange(0.0124, 4), { text: "↑ +0.0124", direction: "up" });
  assert.equal(formatSignedChange(1.25).text.includes("↑"), true);
  assert.equal(formatSignedChange(1.25).text.includes("+"), true);
  assert.equal(formatSignedChange(-1).text.includes("↓"), true);
  assert.equal(formatSignedChange(-1).text.includes("\u2212"), true);
});

test("as-of times use America/New_York and the ET label in both winter and summer", () => {
  assert.equal(formatAsOfEt(null), "as of unknown");
  assert.equal(formatAsOfEt(""), "as of unknown");
  assert.equal(formatAsOfEt("not-a-time"), "as of unknown");
  assert.equal(formatAsOfEt("2026-12-08T17:47:00.000Z"), "as of Dec 8, 2026, 12:47 PM ET");
  assert.equal(formatAsOfEt("2026-12-08T15:10:00.000Z"), "as of Dec 8, 2026, 10:10 AM ET");
  assert.equal(formatAsOfEt("2026-07-15T16:30:00.000Z"), "as of Jul 15, 2026, 12:30 PM ET");
  assert.equal(formatAsOfEt("2026-12-08T17:47:00.000Z").endsWith(" ET"), true);
  assert.equal(formatAsOfEt("2026-07-15T16:30:00.000Z").includes("EDT"), false);
  assert.equal(formatAsOfEt("2026-12-08T17:47:00.000Z").includes("EST"), false);
});

test("freshness labels are words, not colors", () => {
  assert.equal(freshnessLabel("live"), "Live");
  assert.equal(freshnessLabel("stale"), "Stale");
  assert.equal(freshnessLabel("offline"), "Offline");
});

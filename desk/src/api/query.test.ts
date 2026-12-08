import assert from "node:assert/strict";
import test from "node:test";

import { candleWindowQuery } from "./query.ts";

test("candle start and end are ISO-8601 and percent-encoded", () => {
  const start = new Date("2026-12-08T11:30:00.000Z");
  const end = new Date("2026-12-08T12:00:00.000Z");
  assert.equal(candleWindowQuery(start, end), "start=2026-12-08T11%3A30%3A00.000Z&end=2026-12-08T12%3A00%3A00.000Z");
  const params = new URLSearchParams(candleWindowQuery(start, end));
  assert.equal(params.get("start"), start.toISOString());
  assert.equal(params.get("end"), end.toISOString());
});

test("an invalid candle time is not encoded", () => {
  assert.throws(() => candleWindowQuery(new Date("nope"), new Date("2026-12-08T12:00:00.000Z")), RangeError);
});

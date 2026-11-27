import assert from "node:assert/strict";
import test from "node:test";

import { compareRows, matchesQuery, matchesReserve, parseTaoToRao, visiblePage, type Row } from "./cohort.ts";

function row(partial: Partial<Row> & Pick<Row, "lifecycle_id" | "netuid">): Row {
  return {
    state: "ranked",
    rank: partial.lifecycle_id,
    score: "1",
    excluded_reason: null,
    reserve_rao: "1000000000",
    spot_rao: "1",
    missing: [],
    signal: null,
    name: null,
    ...partial,
  };
}

test("exact netuid and SN prefix do not match a longer id", () => {
  const sample = row({ lifecycle_id: 11, netuid: 1, name: "Alpha" });
  assert.equal(matchesQuery(sample, "1"), true);
  assert.equal(matchesQuery(sample, "SN1"), true);
  assert.equal(matchesQuery(sample, "sn1"), true);
  assert.equal(matchesQuery(sample, "11"), false);
  assert.equal(matchesQuery(sample, "01"), false);
  assert.equal(matchesQuery(sample, "alp"), true);
});

test("reserve parsing keeps exact rao and rejects extra precision", () => {
  assert.deepEqual(parseTaoToRao(""), { rao: null });
  assert.deepEqual(parseTaoToRao("1"), { rao: 1_000_000_000n });
  assert.deepEqual(parseTaoToRao("0.000000001"), { rao: 1n });
  assert.equal("error" in parseTaoToRao("1.0000000001"), true);
  assert.equal("error" in parseTaoToRao("-1"), true);
  const missing = row({ lifecycle_id: 1, netuid: 1, reserve_rao: null });
  assert.equal(matchesReserve(missing, 1n), false);
  assert.equal(matchesReserve(missing, null), true);
});

test("rank ties stay on lifecycle id and the page does not grow with the cohort", () => {
  const rows = [
    row({ lifecycle_id: 3, netuid: 8, rank: 1 }),
    row({ lifecycle_id: 2, netuid: 9, rank: 1 }),
    row({ lifecycle_id: 4, netuid: 7, rank: null, reserve_rao: null }),
  ].sort((left, right) => compareRows(left, right, "rank"));
  assert.deepEqual(rows.map((item) => item.lifecycle_id), [2, 3, 4]);
  const many = Array.from({ length: 130 }, (_, index) => row({ lifecycle_id: index + 1, netuid: index + 1 }));
  const page = visiblePage(many, 0);
  assert.equal(page.slice.length, 25);
  assert.equal(visiblePage(many, 99).page, 5);
});

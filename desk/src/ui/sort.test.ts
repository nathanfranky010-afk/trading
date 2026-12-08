import assert from "node:assert/strict";
import test from "node:test";

import { ariaSort, compareSortValues, cycleSort, sortRows } from "./sort.ts";

test("missing values sort last in either direction and ties keep their order", () => {
  const rows = [
    { id: "b", n: 1 },
    { id: "a", n: 2 },
    { id: "c", n: null },
    { id: "d", n: Number.NaN },
    { id: "e", n: 1 },
  ];
  assert.deepEqual(
    sortRows(rows, (row) => row.n, "asc").map((row) => row.id),
    ["b", "e", "a", "c", "d"],
  );
  assert.deepEqual(
    sortRows(rows, (row) => row.n, "desc").map((row) => row.id),
    ["a", "b", "e", "c", "d"],
  );
});

test("text sorts with numeric collation", () => {
  const rows = [{ name: "SN10" }, { name: "SN2" }, { name: "Harbor" }];
  assert.deepEqual(
    sortRows(rows, (row) => row.name, "asc").map((row) => row.name),
    ["Harbor", "SN2", "SN10"],
  );
  assert.equal(compareSortValues("SN2", "SN10") < 0, true);
  assert.equal(compareSortValues(null, 1) > 0, true);
});

test("cycling a column flips direction and a new column starts ascending", () => {
  assert.deepEqual(cycleSort(null, "price"), { id: "price", direction: "asc" });
  assert.deepEqual(cycleSort({ id: "price", direction: "asc" }, "price"), { id: "price", direction: "desc" });
  assert.deepEqual(cycleSort({ id: "price", direction: "desc" }, "price"), { id: "price", direction: "asc" });
  assert.deepEqual(cycleSort({ id: "price", direction: "desc" }, "name"), { id: "name", direction: "asc" });
  assert.equal(ariaSort(null, "price"), "none");
  assert.equal(ariaSort({ id: "price", direction: "asc" }, "price"), "ascending");
  assert.equal(ariaSort({ id: "price", direction: "desc" }, "name"), "none");
  assert.equal(ariaSort({ id: "name", direction: "desc" }, "name"), "descending");
});

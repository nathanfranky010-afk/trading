import assert from "node:assert/strict";
import test from "node:test";

import { lifecycleFromSearch } from "./lifecycle.ts";

test("lifecycle comes from a positive integer in the address", () => {
  assert.equal(lifecycleFromSearch("?lifecycle=7"), 7);
  assert.equal(lifecycleFromSearch("lifecycle=18&demo=1"), 18);
  assert.equal(lifecycleFromSearch(""), null);
  assert.equal(lifecycleFromSearch("?lifecycle="), null);
  assert.equal(lifecycleFromSearch("?lifecycle=0"), null);
  assert.equal(lifecycleFromSearch("?lifecycle=-3"), null);
  assert.equal(lifecycleFromSearch("?lifecycle=1.5"), null);
  assert.equal(lifecycleFromSearch("?lifecycle=7abc"), null);
  assert.equal(lifecycleFromSearch("?name=Northwind"), null);
});

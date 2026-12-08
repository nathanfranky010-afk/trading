import assert from "node:assert/strict";
import test from "node:test";

import { MISSING_SCORE_VERSION, screenScoreVersion, shownScoreVersion, UNOBSERVED_SCORE_VERSION } from "./score.ts";

const pin = {
  block_number: 8123456,
  block_hash: "0xde5c",
  block_time: "2026-12-08T12:00:00+00:00",
  score_version: "btas-score-pctrank-v1",
};

test("the screen version is the pin value", () => {
  assert.equal(screenScoreVersion(pin), "btas-score-pctrank-v1");
  assert.equal(screenScoreVersion({ ...pin, score_version: "other-score" }), "other-score");
});

test("a pin without score_version throws instead of querying", () => {
  assert.equal(MISSING_SCORE_VERSION, "research service is older than this desk: pin has no score_version");
  const missing: { score_version?: string } = { ...pin };
  delete missing.score_version;
  assert.throws(
    () => screenScoreVersion(missing),
    (error: unknown) => error instanceof Error && error.message === MISSING_SCORE_VERSION,
  );
  assert.throws(
    () => screenScoreVersion({ ...pin, score_version: "" }),
    (error: unknown) => error instanceof Error && error.message === MISSING_SCORE_VERSION,
  );
  assert.throws(
    () => screenScoreVersion({ ...pin, score_version: null }),
    (error: unknown) => error instanceof Error && error.message === MISSING_SCORE_VERSION,
  );
});

test("the label covers demo and a pin that has not arrived", () => {
  assert.equal(UNOBSERVED_SCORE_VERSION, "btas-score-pctrank-v1");
  assert.equal(shownScoreVersion(null, false), UNOBSERVED_SCORE_VERSION);
  assert.equal(shownScoreVersion("other-score", true), UNOBSERVED_SCORE_VERSION);
  assert.equal(shownScoreVersion("other-score", false), "other-score");
});

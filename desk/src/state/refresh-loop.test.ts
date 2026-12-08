import assert from "node:assert/strict";
import { mock, test } from "node:test";

import { REFRESH_MS, RefreshLoop } from "./refresh-loop.ts";

test("a new pass aborts the previous signal and keeps its own ticket", () => {
  const loop = new RefreshLoop();
  assert.equal(loop.currentTicket(), 0);
  assert.equal(loop.currentSignal(), null);
  const first = loop.begin();
  const second = loop.begin();
  assert.equal(first.mine, 1);
  assert.equal(second.mine, 2);
  assert.equal(first.signal.aborted, true);
  assert.equal(second.signal.aborted, false);
  assert.equal(loop.isCurrent(first.mine), false);
  assert.equal(loop.isCurrent(second.mine), true);
  assert.equal(loop.currentTicket(), second.mine);
  assert.equal(loop.currentSignal(), second.signal);
});

test("abort cancels the in-flight pass", () => {
  const loop = new RefreshLoop();
  const pass = loop.begin();
  loop.abort();
  assert.equal(pass.signal.aborted, true);
  assert.equal(loop.currentSignal(), null);
  assert.equal(loop.isCurrent(pass.mine), false);
  const next = loop.begin();
  assert.equal(next.signal.aborted, false);
  assert.equal(loop.isCurrent(next.mine), true);
  assert.equal(loop.currentSignal(), next.signal);
});

test("the refresh loop waits 12 seconds and runs only while auto is on", () => {
  mock.timers.enable({ apis: ["setInterval"] });
  try {
    const loop = new RefreshLoop();
    let calls = 0;
    let auto = false;
    const stop = loop.start(
      () => {
        calls += 1;
      },
      () => auto,
    );
    assert.equal(REFRESH_MS, 12_000);
    mock.timers.tick(REFRESH_MS);
    assert.equal(calls, 0);
    auto = true;
    mock.timers.tick(REFRESH_MS);
    assert.equal(calls, 1);
    mock.timers.tick(REFRESH_MS * 2);
    assert.equal(calls, 3);
    stop();
    mock.timers.tick(REFRESH_MS);
    assert.equal(calls, 3);
  } finally {
    mock.timers.reset();
  }
});

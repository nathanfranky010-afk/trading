import assert from "node:assert/strict";
import test from "node:test";

import {
  chronological,
  cursorSlot,
  gap,
  intervalForRange,
  intervalMs,
  latestIndex,
  plot,
  withinRange,
  type Candle,
} from "./chart.ts";
import { demoInterval } from "./demo.ts";

const ACCEPTED_INTERVALS = new Set(["5m", "15m", "1h", "4h", "24h", "7d", "30d"]);

function candle(bucket: string, close: string | null): Candle {
  if (close === null) {
    return {
      bucket_start: bucket,
      open_price_rao: null,
      high_price_rao: null,
      low_price_rao: null,
      close_price_rao: null,
    };
  }
  const price = BigInt(close);
  return {
    bucket_start: bucket,
    open_price_rao: String(price - 100n),
    high_price_rao: String(price + 200n),
    low_price_rao: String(price - 200n),
    close_price_rao: close,
  };
}

function iso(ms: number): string {
  return new Date(ms).toISOString();
}

function drawnCursor(candles: readonly Candle[], cursor: number, width: number): { x: number | null; closed: boolean } {
  const ops: { kind: "move" | "line"; x: number; y: number }[] = [];
  const context = {
    setTransform(): void {},
    clearRect(): void {},
    fillRect(): void {},
    beginPath(): void {},
    moveTo(x: number, y: number): void {
      ops.push({ kind: "move", x, y });
    },
    lineTo(x: number, y: number): void {
      ops.push({ kind: "line", x, y });
    },
    stroke(): void {},
    save(): void {},
    restore(): void {},
    fillStyle: "",
    strokeStyle: "",
    lineWidth: 1,
  };
  const canvas = {
    clientWidth: width,
    width: 0,
    height: 0,
    getContext(): typeof context {
      return context;
    },
  };
  Object.defineProperty(globalThis, "window", {
    value: { devicePixelRatio: 1 },
    configurable: true,
  });
  plot(canvas as unknown as HTMLCanvasElement, candles, "line", cursor, intervalMs("5m"));
  const cursorMove = ops.findIndex((op) => op.kind === "move" && op.y === 8);
  if (cursorMove < 0) return { x: null, closed: false };
  const tail = ops.slice(cursorMove);
  return {
    x: ops[cursorMove].x,
    closed: tail.length === 2 && tail[1].kind === "line" && tail[1].x === ops[cursorMove].x,
  };
}

test("candles stay oldest-first from either input order", () => {
  const older = candle("2026-11-27T14:00:00.000Z", "1000");
  const hole = candle("2026-11-27T14:05:00.000Z", null);
  const newer = candle("2026-11-27T14:10:00.000Z", "3000");
  const junk = candle("not-a-time", "1000");
  const expected = [older.bucket_start, hole.bucket_start, newer.bucket_start];
  for (const input of [
    [newer, hole, older],
    [older, newer, hole],
    [hole, older, newer],
  ]) {
    assert.deepEqual(
      chronological(input).map((row) => row.bucket_start),
      expected,
    );
  }
  const withJunk = chronological([newer, junk, older]);
  assert.deepEqual(
    withJunk.map((row) => row.bucket_start),
    [older.bucket_start, newer.bucket_start, junk.bucket_start],
  );
});

test("the default cursor is the latest candle when the payload is newest-first", () => {
  const newestFirst = [
    candle("2026-11-27T15:00:00.000Z", "3000"),
    candle("2026-11-27T14:10:00.000Z", null),
    candle("2026-11-27T14:00:00.000Z", "1000"),
  ];
  const shown = withinRange(newestFirst, "1h", "2026-11-27T15:00:00.000Z");
  const cursor = latestIndex(shown);
  assert.deepEqual(
    shown.map((row) => row.bucket_start),
    ["2026-11-27T14:00:00.000Z", "2026-11-27T14:10:00.000Z", "2026-11-27T15:00:00.000Z"],
  );
  assert.equal(cursor, shown.length - 1);
  assert.equal(shown[cursor].bucket_start, "2026-11-27T15:00:00.000Z");
  assert.equal(shown[cursor].close_price_rao, "3000");
  const oldestFirst = [...newestFirst].reverse();
  const fromOldest = withinRange(oldestFirst, "1h", "2026-11-27T15:00:00.000Z");
  assert.equal(fromOldest[latestIndex(fromOldest)].close_price_rao, "3000");
});

test("the cursor line and the readout stay on a candle with no close", () => {
  const rows = chronological([
    candle("2026-11-27T14:10:00.000Z", "3000"),
    candle("2026-11-27T14:00:00.000Z", null),
    candle("2026-11-27T14:05:00.000Z", "2000"),
  ]);
  assert.deepEqual(
    rows.map((row) => row.close_price_rao),
    [null, "2000", "3000"],
  );
  const width = 300;
  for (const cursor of [0, 1, 2]) {
    const slot = cursorSlot(rows, cursor);
    const drawn = drawnCursor(rows, cursor, width);
    assert.equal(slot, cursor);
    assert.equal(rows[slot].bucket_start, rows[cursor].bucket_start);
    assert.equal(rows[slot].close_price_rao, rows[cursor].close_price_rao);
    assert.equal(drawn.closed, true);
    assert.equal(drawn.x, (width / rows.length) * cursor + width / rows.length / 2);
  }
  assert.equal(rows[0].close_price_rao, null);
  assert.equal(gap(rows[0].bucket_start, rows[2].bucket_start, intervalMs("5m")), true);
  assert.equal(gap(rows[1].bucket_start, rows[2].bucket_start, intervalMs("5m")), false);
});

test("a range is a time window and the request uses a finer stored interval", () => {
  const end = Date.parse("2026-11-27T15:00:00.000Z");
  const cases = [
    { range: "1h", interval: "5m", seconds: 3600 },
    { range: "4h", interval: "15m", seconds: 14400 },
    { range: "24h", interval: "1h", seconds: 86400 },
  ] as const;
  for (const item of cases) {
    assert.equal(intervalForRange(item.range), item.interval);
    assert.equal(demoInterval(item.range), item.interval);
    assert.equal(ACCEPTED_INTERVALS.has(item.interval), true);
    assert.notEqual(item.interval, item.range);
    assert.ok(intervalMs(item.interval) < item.seconds * 1000);
    const shown = withinRange(
      [
        candle(iso(end + 60_000), "9"),
        candle(iso(end - item.seconds * 1000 - intervalMs(item.interval)), "1"),
        candle(iso(end), "3"),
        candle(iso(end - item.seconds * 1000), "2"),
      ],
      item.range,
      iso(end),
    );
    assert.deepEqual(
      shown.map((row) => row.close_price_rao),
      ["2", "3"],
    );
    assert.equal(shown[latestIndex(shown)].close_price_rao, "3");
  }
  assert.equal(intervalForRange("2h"), null);
  assert.equal(demoInterval("2h"), "5m");
  assert.deepEqual(withinRange([candle(iso(end), "3")], "2h", iso(end)), []);
  assert.equal(intervalMs("5m"), 300_000);
  assert.equal(intervalMs("15m"), 900_000);
  assert.equal(intervalMs("1h"), 3_600_000);
});

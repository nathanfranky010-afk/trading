/** Canvas for stored candles. A time gap breaks the line. Prices stay exact rao strings. */

export interface Candle {
  bucket_start: string;
  open_price_rao: string | null;
  high_price_rao: string | null;
  low_price_rao: string | null;
  close_price_rao: string | null;
}

const RANGE_SECONDS: Record<string, number> = { "1h": 3600, "4h": 14400, "24h": 86400 };

/** Range is the window. The interval is a finer bucket `GET /v1/candles` already accepts. */
const RANGE_INTERVAL: Record<string, string> = { "1h": "5m", "4h": "15m", "24h": "1h" };

const INTERVAL_MS: Record<string, number> = {
  "5m": 300_000,
  "15m": 900_000,
  "1h": 3_600_000,
  "4h": 14_400_000,
  "24h": 86_400_000,
};

export function intervalForRange(range: string): string | null {
  return RANGE_INTERVAL[range] ?? null;
}

export function intervalMs(interval: string): number {
  return INTERVAL_MS[interval] ?? 300_000;
}

/** Oldest first. Either input order is accepted. Unreadable times stay at the end. */
export function chronological(candles: readonly Candle[]): Candle[] {
  return candles
    .map((candle, index) => ({ candle, index }))
    .sort((left, right) => {
      const start = Date.parse(left.candle.bucket_start);
      const end = Date.parse(right.candle.bucket_start);
      const startMissing = Number.isNaN(start);
      const endMissing = Number.isNaN(end);
      if (startMissing || endMissing) {
        if (startMissing && endMissing) return left.index - right.index;
        return startMissing ? 1 : -1;
      }
      if (start !== end) return start - end;
      return left.index - right.index;
    })
    .map((item) => item.candle);
}

/** Index of the newest readable candle. Empty input stays at 0. */
export function latestIndex(candles: readonly Candle[]): number {
  let best = 0;
  let bestStamp = Number.NEGATIVE_INFINITY;
  for (let index = 0; index < candles.length; index += 1) {
    const stamp = Date.parse(candles[index].bucket_start);
    if (Number.isNaN(stamp) || stamp < bestStamp) continue;
    bestStamp = stamp;
    best = index;
  }
  return best;
}

/** Cursor line and readout share this index, including candles with no close. */
export function cursorSlot(candles: readonly Candle[], cursor: number): number {
  if (candles.length === 0) return 0;
  return Math.min(Math.max(cursor, 0), candles.length - 1);
}

export function plot(
  canvas: HTMLCanvasElement,
  candles: readonly Candle[],
  representation: "line" | "candle",
  cursor: number,
  stepMs: number,
  colors: { background: string; series: string; cursor: string; down: string } = {
    background: "#101820",
    series: "#2dd4bf",
    cursor: "#d7e2ee",
    down: "#fb7185",
  },
): void {
  const width = canvas.clientWidth || 320;
  const height = 180;
  const ratio = window.devicePixelRatio || 1;
  canvas.width = Math.floor(width * ratio);
  canvas.height = Math.floor(height * ratio);
  const context = canvas.getContext("2d");
  if (!context) return;
  context.setTransform(ratio, 0, 0, ratio, 0, 0);
  context.clearRect(0, 0, width, height);
  context.fillStyle = colors.background;
  context.fillRect(0, 0, width, height);
  const priced = candles.filter((row) => row.close_price_rao !== null);
  if (priced.length === 0) return;
  const values = priced.flatMap((row) => [row.low_price_rao, row.high_price_rao, row.close_price_rao].filter(Boolean) as string[]);
  let low = BigInt(values[0]);
  let high = low;
  for (const value of values) {
    const current = BigInt(value);
    if (current < low) low = current;
    if (current > high) high = current;
  }
  const span = high === low ? 1n : high - low;
  const slot = width / candles.length;
  const mark = cursorSlot(candles, cursor);
  const y = (value: string) => 16 + Number((high - BigInt(value)) * 148n / span);
  context.lineWidth = 1.5;
  let pen = false;
  let previous: Candle | undefined;
  candles.forEach((row, index) => {
    const x = slot * index + slot / 2;
    if (row.close_price_rao !== null) {
      const close = y(row.close_price_rao);
      if (representation === "line") {
        context.strokeStyle = colors.series;
        context.fillStyle = colors.series;
        const broken = previous !== undefined && gap(previous.bucket_start, row.bucket_start, stepMs);
        if (!pen || broken) {
          context.beginPath();
          context.moveTo(x, close);
          pen = true;
        } else {
          context.lineTo(x, close);
        }
        context.stroke();
        previous = row;
      } else if (row.high_price_rao && row.low_price_rao && row.open_price_rao) {
        const up = BigInt(row.close_price_rao) >= BigInt(row.open_price_rao);
        context.strokeStyle = up ? colors.series : colors.down;
        context.fillStyle = up ? colors.series : colors.down;
        context.beginPath();
        context.moveTo(x, y(row.high_price_rao));
        context.lineTo(x, y(row.low_price_rao));
        context.stroke();
        const top = y(row.open_price_rao);
        const bottom = close;
        context.fillRect(x - 3, Math.min(top, bottom), 6, Math.max(1, Math.abs(bottom - top)));
      }
    }
  });
  const markX = slot * mark + slot / 2;
  context.save();
  context.strokeStyle = colors.cursor;
  context.beginPath();
  context.moveTo(markX, 8);
  context.lineTo(markX, height - 8);
  context.stroke();
  context.restore();
}

export function gap(earlier: string, later: string, stepMs: number): boolean {
  const left = Date.parse(earlier);
  const right = Date.parse(later);
  if (Number.isNaN(left) || Number.isNaN(right)) return true;
  return right - left > stepMs + 1000;
}

export function withinRange(candles: readonly Candle[], range: string, decisionTime: string | null): Candle[] {
  const seconds = RANGE_SECONDS[range];
  if (seconds === undefined) return [];
  const end = decisionTime === null ? null : Date.parse(decisionTime);
  return chronological(candles.filter((row) => {
    const stamp = Date.parse(row.bucket_start);
    if (Number.isNaN(stamp)) return false;
    if (end !== null && !Number.isNaN(end) && stamp > end) return false;
    if (end === null || Number.isNaN(end)) return true;
    return stamp >= end - seconds * 1000;
  }));
}

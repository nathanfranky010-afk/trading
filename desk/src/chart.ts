/** Canvas for stored candles. A time gap breaks the line. Prices stay exact rao strings. */

export interface Candle {
  bucket_start: string;
  open_price_rao: string | null;
  high_price_rao: string | null;
  low_price_rao: string | null;
  close_price_rao: string | null;
}

const RANGE_SECONDS: Record<string, number> = { "1h": 3600, "4h": 14400, "24h": 86400 };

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
  const slot = width / priced.length;
  const y = (value: string) => 16 + Number((high - BigInt(value)) * 148n / span);
  context.strokeStyle = colors.series;
  context.fillStyle = colors.series;
  context.lineWidth = 1.5;
  let pen = false;
  priced.forEach((row, index) => {
    const x = slot * index + slot / 2;
    const close = y(row.close_price_rao as string);
    if (representation === "line") {
      const previous = priced[index - 1];
      const broken = previous !== undefined && gap(previous.bucket_start, row.bucket_start, stepMs);
      if (!pen || broken) {
        context.beginPath();
        context.moveTo(x, close);
        pen = true;
      } else {
        context.lineTo(x, close);
      }
      context.stroke();
    } else if (row.high_price_rao && row.low_price_rao && row.open_price_rao) {
      const up = BigInt(row.close_price_rao as string) >= BigInt(row.open_price_rao);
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
    if (index === cursor) {
      context.save();
      context.strokeStyle = colors.cursor;
      context.beginPath();
      context.moveTo(x, 8);
      context.lineTo(x, height - 8);
      context.stroke();
      context.restore();
    }
  });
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
  return candles.filter((row) => {
    const stamp = Date.parse(row.bucket_start);
    if (Number.isNaN(stamp)) return false;
    if (end !== null && !Number.isNaN(end) && stamp > end) return false;
    if (end === null || Number.isNaN(end)) return true;
    return stamp >= end - seconds * 1000;
  });
}

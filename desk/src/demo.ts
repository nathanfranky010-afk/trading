/** Synthetic desk rows. The banner must stay visible whenever this module is shown. */

import type { Candle } from "./chart.ts";
import type { Row } from "./cohort.ts";

export const DEMO_LABEL = "Synthetic data. This is not the signed-in warehouse.";
export const DEMO_TAO_USD = "250.00";

export function demoRows(): Row[] {
  const rows: Row[] = [];
  for (let index = 1; index <= 130; index += 1) {
    const state = index <= 100 ? "ranked" : index <= 120 ? "excluded" : index <= 128 ? "unscored" : "inactive";
    rows.push({
      lifecycle_id: index,
      netuid: index,
      state,
      rank: state === "ranked" ? index : null,
      score: state === "ranked" ? String(130 - index) : null,
      excluded_reason: state === "excluded" ? "below_min_reserve" : null,
      reserve_rao: index % 17 === 0 ? null : String(BigInt(index) * 1_000_000_000n),
      spot_rao: String(1_000_000 + index),
      missing: state === "unscored" ? ["score"] : index % 17 === 0 ? ["reserve"] : [],
      signal: state === "ranked" && index % 5 === 0 ? "HOLD" : null,
      name: `Sample ${index}`,
    });
  }
  return rows;
}

export function demoInterval(range: string): string {
  if (range === "24h") return "1h";
  if (range === "4h") return "15m";
  return "5m";
}

export function demoCandles(range: string): Candle[] {
  const step = range === "24h" ? 3_600_000 : range === "4h" ? 900_000 : 300_000;
  const count = range === "24h" ? 24 : range === "4h" ? 16 : 12;
  const end = Date.parse("2026-11-27T15:00:00Z");
  const points: Candle[] = [];
  for (let index = 0; index < count; index += 1) {
    if (index === 3) continue;
    const close = 1_000_000 + index * 1_000;
    points.push({
      bucket_start: new Date(end - (count - 1 - index) * step).toISOString(),
      open_price_rao: String(close - 100),
      high_price_rao: String(close + 200),
      low_price_rao: String(close - 200),
      close_price_rao: String(close),
    });
  }
  return points;
}

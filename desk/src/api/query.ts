/** `start` and `end` for a later GET /v1/candles. The desk does not send these yet. */

import type { operations } from "./generated/schema.d.ts";

type CandleQuery = operations["desk_candles_v1_candles_get"]["parameters"]["query"];

export function candleWindowQuery(start: Date, end: Date): string {
  const startText: NonNullable<CandleQuery["start"]> = start.toISOString();
  const endText: NonNullable<CandleQuery["end"]> = end.toISOString();
  return `start=${encodeURIComponent(startText)}&end=${encodeURIComponent(endText)}`;
}

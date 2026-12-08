/** Text for one stored snapshot. These do not change a request. */

import type { Coverage, ScreenCounts, TaoUsd } from "../api/types.ts";

export function coverageLine(body: Coverage): string {
  if (body.rows.length === 0) return "No analytics checkpoint is stored.";
  return body.rows.map((row) => `${row.stream} ${row.last_block ?? "withheld"}`).join(", ");
}

export interface QuoteView {
  priceUsd: string | null;
  note: string;
  resetUnit: boolean;
}

export function quoteFromBody(quote: TaoUsd): QuoteView {
  return {
    priceUsd: quote.available ? quote.price_usd : null,
    note: quote.available && quote.source ? `From ${quote.source}.` : "Unavailable. Prices stay in TAO.",
    resetUnit: !quote.available,
  };
}

export const QUOTE_UNAVAILABLE: QuoteView = {
  priceUsd: null,
  note: "Unavailable. Prices stay in TAO.",
  resetUnit: true,
};

export function stepCursor(cursor: number, length: number, step: number): number {
  const last = Math.max(length - 1, 0);
  return Math.min(Math.max(cursor + step, 0), last);
}

/** Alpha is ranked, excluded, and unscored. Root and inactive stay out of that count. */
export function tallyCounts(source: readonly { state: string }[]): ScreenCounts {
  let ranked = 0;
  let excluded = 0;
  let unscored = 0;
  let root = 0;
  let inactive = 0;
  for (const row of source) {
    if (row.state === "ranked") ranked += 1;
    else if (row.state === "excluded") excluded += 1;
    else if (row.state === "unscored") unscored += 1;
    else if (row.state === "root") root += 1;
    else if (row.state === "inactive") inactive += 1;
  }
  return { ranked, excluded, unscored, root, inactive, alpha: ranked + excluded + unscored };
}

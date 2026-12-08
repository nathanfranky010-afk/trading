/** The label shown before a pin is stored, and on the synthetic desk. The screen request sends `pin.score_version`. */

import type { MarketPin } from "../api/types.ts";

export const UNOBSERVED_SCORE_VERSION = "btas-score-pctrank-v1";

/** `MarketPin.score_version` is required, so the screen query has no fallback. */
export function screenScoreVersion(stored: MarketPin): string {
  return stored.score_version;
}

export function shownScoreVersion(observed: string | null, demo: boolean): string {
  if (demo || observed === null) return UNOBSERVED_SCORE_VERSION;
  return observed;
}

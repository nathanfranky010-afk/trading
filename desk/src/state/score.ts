/** The label shown before a pin is stored, and on the synthetic desk. The screen request sends `pin.score_version`. */

export const UNOBSERVED_SCORE_VERSION = "btas-score-pctrank-v1";

/** An older research service omits the field. The screen must not send `version=undefined`. */
export const MISSING_SCORE_VERSION = "research service is older than this desk: pin has no score_version";

/** `MarketPin.score_version` is required on the wire. A missing runtime value is an error, not a fallback. */
export function screenScoreVersion(stored: { score_version?: string | null }): string {
  if (typeof stored.score_version !== "string" || stored.score_version === "") {
    throw new Error(MISSING_SCORE_VERSION);
  }
  return stored.score_version;
}

export function shownScoreVersion(observed: string | null, demo: boolean): string {
  if (demo || observed === null) return UNOBSERVED_SCORE_VERSION;
  return observed;
}

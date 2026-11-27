/** Links to the research pages that already exist. The desk does not create routes. */

export const NAV = [
  ["Market desk", "/desk", "Screen the stored cohort and open one lifecycle."],
  ["Analytics", "/dashboard", "Stored scores, flows, and the research dashboard."],
  ["Signals", "/btss", "Stored strategy signals and their review state."],
  ["Backtests", "/btbs", "Stored simulation runs. No live order is sent."],
  ["Risk", "/btrs", "Stored risk decisions. Nothing is signed."],
  ["Paper", "/btps", "Paper account, fills, and refusals."],
  ["Dry run", "/btes", "Unsigned execution records. Execution stays off."],
  ["Health", "/readiness", "Collection coverage, gaps, and checkpoints."],
] as const;

/** Lifecycle id from the address. Zero, fractions, and a missing value stay unselected. */

export function lifecycleFromSearch(search: string): number | null {
  const value = Number(new URLSearchParams(search).get("lifecycle"));
  return Number.isInteger(value) && value > 0 ? value : null;
}

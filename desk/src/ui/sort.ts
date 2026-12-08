/** Column sorting. Missing values stay last in either direction. */

export type SortDirection = "asc" | "desc";
export type SortState = { id: string; direction: SortDirection } | null;
export type SortValue = string | number | null;

function missing(value: SortValue): boolean {
  return value === null || (typeof value === "number" && !Number.isFinite(value));
}

export function compareSortValues(left: SortValue, right: SortValue): number {
  if (missing(left) && missing(right)) return 0;
  if (missing(left)) return 1;
  if (missing(right)) return -1;
  if (typeof left === "number" && typeof right === "number") return left - right;
  return String(left).localeCompare(String(right), "en", { numeric: true, sensitivity: "base" });
}

export function sortRows<T>(rows: readonly T[], value: (row: T) => SortValue, direction: SortDirection): T[] {
  return rows
    .map((row, index) => ({ row, index }))
    .sort((left, right) => {
      const leftValue = value(left.row);
      const rightValue = value(right.row);
      if (missing(leftValue) || missing(rightValue)) {
        if (missing(leftValue) && missing(rightValue)) return left.index - right.index;
        return missing(leftValue) ? 1 : -1;
      }
      const compared = compareSortValues(leftValue, rightValue);
      if (compared === 0) return left.index - right.index;
      return direction === "asc" ? compared : -compared;
    })
    .map((item) => item.row);
}

export function cycleSort(current: SortState, columnId: string): SortState {
  if (current === null || current.id !== columnId) return { id: columnId, direction: "asc" };
  return { id: columnId, direction: current.direction === "asc" ? "desc" : "asc" };
}

export function ariaSort(current: SortState, columnId: string): "ascending" | "descending" | "none" {
  if (current === null || current.id !== columnId) return "none";
  return current.direction === "asc" ? "ascending" : "descending";
}

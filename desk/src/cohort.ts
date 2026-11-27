/** Client filters for one already-loaded snapshot. They do not invent a missing reserve. */

export const PAGE_SIZE = 25;
export const RAO_PER_TAO = 1_000_000_000n;

export interface Row {
  lifecycle_id: number;
  netuid: number;
  state: string;
  rank: number | null;
  score: string | null;
  excluded_reason: string | null;
  reserve_rao: string | null;
  spot_rao: string | null;
  missing: string[];
  signal: string | null;
  name: string | null;
}

export type SortKey = "rank" | "reserve" | "netuid";
export type StatusFilter = "all" | "ranked" | "excluded" | "unscored";

export function parseTaoToRao(raw: string): { rao: bigint | null } | { error: string } {
  const text = raw.trim();
  if (text === "") return { rao: null };
  if (!/^\d+(\.\d+)?$/.test(text)) return { error: "Enter a TAO amount such as 100 or 100.5." };
  const [whole, fraction = ""] = text.split(".");
  if (fraction.length > 9) return { error: "TAO has 9 decimal places. Extra digits were not applied." };
  if (whole.length > 1 && whole.startsWith("0")) return { error: "The whole TAO amount has an extra leading zero." };
  const rao = BigInt(whole) * RAO_PER_TAO + BigInt((fraction + "000000000").slice(0, 9));
  return { rao };
}

export function matchesQuery(row: Row, query: string): boolean {
  const text = query.trim();
  if (text === "") return true;
  const prefixed = text.match(/^sn(\d+)$/i);
  if (prefixed) return String(row.netuid) === prefixed[1];
  if (/^\d+$/.test(text)) return String(row.netuid) === text;
  return (row.name ?? "").toLowerCase().includes(text.toLowerCase());
}

export function matchesStatus(row: Row, status: StatusFilter): boolean {
  return status === "all" || row.state === status;
}

export function matchesReserve(row: Row, minimum: bigint | null): boolean {
  if (minimum === null) return true;
  if (row.reserve_rao === null) return false;
  return BigInt(row.reserve_rao) >= minimum;
}

export function compareRows(left: Row, right: Row, sort: SortKey): number {
  const tie = left.lifecycle_id - right.lifecycle_id;
  if (sort === "netuid") return left.netuid - right.netuid || tie;
  if (sort === "reserve") return compareRao(left.reserve_rao, right.reserve_rao) || tie;
  return compareRank(left.rank, right.rank) || tie;
}

export function visiblePage(rows: readonly Row[], page: number): { page: number; pages: number; slice: Row[] } {
  const pages = Math.max(1, Math.ceil(rows.length / PAGE_SIZE));
  const current = Math.min(Math.max(page, 0), pages - 1);
  const start = current * PAGE_SIZE;
  return { page: current, pages, slice: rows.slice(start, start + PAGE_SIZE) };
}

function compareRank(left: number | null, right: number | null): number {
  if (left === null && right === null) return 0;
  if (left === null) return 1;
  if (right === null) return -1;
  return left - right;
}

function compareRao(left: string | null, right: string | null): number {
  if (left === null && right === null) return 0;
  if (left === null) return 1;
  if (right === null) return -1;
  const a = BigInt(left);
  const b = BigInt(right);
  return a < b ? -1 : a > b ? 1 : 0;
}

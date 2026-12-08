/** Stored head from GET /v1/market/pin. Null fields have not been read. */

import type { MarketPin } from "../api/types.ts";

export const pin = $state({
  blockNumber: null as number | null,
  blockHash: null as string | null,
  blockTime: null as string | null,
  scoreVersion: null as string | null,
});

export function applyPin(next: MarketPin): void {
  pin.blockNumber = next.block_number;
  pin.blockHash = next.block_hash;
  pin.blockTime = next.block_time;
  pin.scoreVersion = next.score_version;
}

export function clearPin(): void {
  pin.blockNumber = null;
  pin.blockHash = null;
  pin.blockTime = null;
  pin.scoreVersion = null;
}

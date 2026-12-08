/** JSON bodies for the nine desk reads. Generated from `src/api/openapi.json`. */

import type { paths } from "./generated/schema.d.ts";

type OkJson<Path extends keyof paths> = paths[Path] extends {
  get: { responses: { 200: { content: { "application/json": infer Body } } } };
}
  ? Body
  : never;

/** GET /v1/market/pin */
export type MarketPin = OkJson<"/v1/market/pin">;

/** GET /v1/market/screen */
export type MarketScreen = OkJson<"/v1/market/screen">;

/** GET /v1/desk/names */
export type DeskNames = OkJson<"/v1/desk/names">;

/** GET /v1/desk/tao-usd */
export type TaoUsd = OkJson<"/v1/desk/tao-usd">;

/** GET /v1/coverage */
export type Coverage = OkJson<"/v1/coverage">;

/** GET /v1/candles */
export type Candles = OkJson<"/v1/candles">;

/** GET /v1/signals */
export type Signals = OkJson<"/v1/signals">;

/** GET /v1/signals/{signal_id}/factors */
export type SignalFactors = OkJson<"/v1/signals/{signal_id}/factors">;

/** GET /v1/rankings/opportunities/{lifecycle_id} */
export type Ranking = OkJson<"/v1/rankings/opportunities/{lifecycle_id}">;

/** Signed-in reads. A 401 opens sign-in and is returned to the caller. Paths, params, and response types come from the generated schema. */

import type { operations, paths } from "./generated/schema.d.ts";
import type {
  Candles,
  Coverage,
  DeskNames,
  MarketPin,
  MarketScreen,
  Ranking,
  SignalFactors,
  Signals,
  TaoUsd,
} from "./types.ts";

export class ApiError extends Error {
  status: number;

  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

interface SignInLocation {
  readonly pathname: string;
  readonly search: string;
  assign(url: string): void;
}

const PIN_PATH = "/v1/market/pin" satisfies keyof paths;
const SCREEN_PATH = "/v1/market/screen" satisfies keyof paths;
const NAMES_PATH = "/v1/desk/names" satisfies keyof paths;
const TAO_USD_PATH = "/v1/desk/tao-usd" satisfies keyof paths;
const COVERAGE_PATH = "/v1/coverage" satisfies keyof paths;
const CANDLES_PATH = "/v1/candles" satisfies keyof paths;
const SIGNALS_PATH = "/v1/signals" satisfies keyof paths;
const FACTORS_PATH = "/v1/signals/{signal_id}/factors" satisfies keyof paths;
const RANKING_PATH = "/v1/rankings/opportunities/{lifecycle_id}" satisfies keyof paths;

type ScreenQuery = operations["market_screen_route_v1_market_screen_get"]["parameters"]["query"];
type CandleQuery = operations["desk_candles_v1_candles_get"]["parameters"]["query"];
type SignalQuery = NonNullable<operations["signal_rows_v1_signals_get"]["parameters"]["query"]>;

function signInLocation(): SignInLocation {
  return (globalThis as { location: SignInLocation }).location;
}

async function getJson<T>(path: string, signal: AbortSignal): Promise<T> {
  const response = await fetch(path, {
    credentials: "same-origin",
    headers: { accept: "application/json" },
    signal,
  });
  if (response.status === 401) {
    const page = signInLocation();
    page.assign(`/login?next=${encodeURIComponent(page.pathname + page.search)}`);
    throw new ApiError(401, "Sign in to read the warehouse.");
  }
  const body = (await response.json().catch(() => ({}))) as { error?: { message?: string } };
  if (!response.ok) throw new ApiError(response.status, body.error?.message ?? "The warehouse request failed.");
  return body as T;
}

export function pin(signal: AbortSignal): Promise<MarketPin> {
  return getJson<MarketPin>(PIN_PATH, signal);
}

/** `block`, `version`, `limit`, then `cursor` when one is set. Optional screen params stay off the URL. */
export function screen(
  signal: AbortSignal,
  query: Pick<ScreenQuery, "block" | "version"> & {
    limit: NonNullable<ScreenQuery["limit"]>;
    cursor?: ScreenQuery["cursor"];
  },
): Promise<MarketScreen> {
  let path = `${SCREEN_PATH}?block=${query.block}&version=${encodeURIComponent(query.version)}&limit=${query.limit}`;
  if (query.cursor) path += `&cursor=${encodeURIComponent(query.cursor)}`;
  return getJson<MarketScreen>(path, signal);
}

export function names(signal: AbortSignal): Promise<DeskNames> {
  return getJson<DeskNames>(NAMES_PATH, signal);
}

export function taoUsd(signal: AbortSignal): Promise<TaoUsd> {
  return getJson<TaoUsd>(TAO_USD_PATH, signal);
}

export function coverage(signal: AbortSignal): Promise<Coverage> {
  return getJson<Coverage>(COVERAGE_PATH, signal);
}

/** `lifecycle_id`, `interval`, `basis`. Window and order params stay off the URL. */
export function candles(
  signal: AbortSignal,
  query: Pick<CandleQuery, "lifecycle_id" | "interval" | "basis">,
): Promise<Candles> {
  const path = `${CANDLES_PATH}?lifecycle_id=${query.lifecycle_id}&interval=${encodeURIComponent(query.interval)}&basis=${encodeURIComponent(query.basis)}`;
  return getJson<Candles>(path, signal);
}

export function signals(
  signal: AbortSignal,
  query: {
    lifecycle_id: NonNullable<SignalQuery["lifecycle_id"]>;
    limit: NonNullable<SignalQuery["limit"]>;
  },
): Promise<Signals> {
  const path = `${SIGNALS_PATH}?lifecycle_id=${query.lifecycle_id}&limit=${query.limit}`;
  return getJson<Signals>(path, signal);
}

export function signalFactors(signal: AbortSignal, signalId: string): Promise<SignalFactors> {
  return getJson<SignalFactors>(FACTORS_PATH.replace("{signal_id}", encodeURIComponent(signalId)), signal);
}

export function opportunityRanking(signal: AbortSignal, lifecycleId: number): Promise<Ranking> {
  return getJson<Ranking>(RANKING_PATH.replace("{lifecycle_id}", encodeURIComponent(String(lifecycleId))), signal);
}

/** Signed-in reads. The first 401 opens sign-in and is returned to the caller. A later 401 on the same page does not navigate again. Paths, params, and response types come from the generated schema. */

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

/** The sentence for the redirect that opens /login. Later 401s leave this blank so it is not painted into the page. */
export const SIGN_IN_MESSAGE = "Sign in to read the warehouse.";

/** True after this page has started a sign-in redirect. */
let signingIn = false;

export function isSigningIn(): boolean {
  return signingIn;
}

/** Unit tests start from a page that has not redirected. */
export function resetSigningIn(): void {
  signingIn = false;
}

export interface ReadInit {
  /** A background refresh passes false and keeps the page. The default opens /login. */
  redirectOnUnauthorized?: boolean;
}

export function signInHref(page: Pick<SignInLocation, "pathname" | "search"> = signInLocation()): string {
  return `/login?next=${encodeURIComponent(page.pathname + page.search)}`;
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

function rejectUnauthorized(redirect: boolean): ApiError {
  if (redirect && !signingIn) {
    signingIn = true;
    const page = signInLocation();
    page.assign(signInHref(page));
    return new ApiError(401, SIGN_IN_MESSAGE);
  }
  return new ApiError(401, "");
}

async function getJson<T>(path: string, signal: AbortSignal, init?: ReadInit): Promise<T> {
  const response = await fetch(path, {
    credentials: "same-origin",
    headers: { accept: "application/json" },
    signal,
  });
  if (response.status === 401) throw rejectUnauthorized(init?.redirectOnUnauthorized !== false);
  const body = (await response.json().catch(() => ({}))) as { error?: { message?: string } };
  if (!response.ok) throw new ApiError(response.status, body.error?.message ?? "The warehouse request failed.");
  return body as T;
}

export function pin(signal: AbortSignal, init?: ReadInit): Promise<MarketPin> {
  return getJson<MarketPin>(PIN_PATH, signal, init);
}

/** `block`, `version`, `limit`, then `cursor` when one is set. Optional screen params stay off the URL. */
export function screen(
  signal: AbortSignal,
  query: Pick<ScreenQuery, "block" | "version"> & {
    limit: NonNullable<ScreenQuery["limit"]>;
    cursor?: ScreenQuery["cursor"];
  },
  init?: ReadInit,
): Promise<MarketScreen> {
  let path = `${SCREEN_PATH}?block=${query.block}&version=${encodeURIComponent(query.version)}&limit=${query.limit}`;
  if (query.cursor) path += `&cursor=${encodeURIComponent(query.cursor)}`;
  return getJson<MarketScreen>(path, signal, init);
}

export function names(signal: AbortSignal, init?: ReadInit): Promise<DeskNames> {
  return getJson<DeskNames>(NAMES_PATH, signal, init);
}

export function taoUsd(signal: AbortSignal, init?: ReadInit): Promise<TaoUsd> {
  return getJson<TaoUsd>(TAO_USD_PATH, signal, init);
}

export function coverage(signal: AbortSignal, init?: ReadInit): Promise<Coverage> {
  return getJson<Coverage>(COVERAGE_PATH, signal, init);
}

/** `lifecycle_id`, `interval`, `basis`. Window and order params stay off the URL. */
export function candles(
  signal: AbortSignal,
  query: Pick<CandleQuery, "lifecycle_id" | "interval" | "basis">,
  init?: ReadInit,
): Promise<Candles> {
  const path = `${CANDLES_PATH}?lifecycle_id=${query.lifecycle_id}&interval=${encodeURIComponent(query.interval)}&basis=${encodeURIComponent(query.basis)}`;
  return getJson<Candles>(path, signal, init);
}

export function signals(
  signal: AbortSignal,
  query: {
    lifecycle_id: NonNullable<SignalQuery["lifecycle_id"]>;
    limit: NonNullable<SignalQuery["limit"]>;
  },
  init?: ReadInit,
): Promise<Signals> {
  const path = `${SIGNALS_PATH}?lifecycle_id=${query.lifecycle_id}&limit=${query.limit}`;
  return getJson<Signals>(path, signal, init);
}

export function signalFactors(signal: AbortSignal, signalId: string, init?: ReadInit): Promise<SignalFactors> {
  return getJson<SignalFactors>(FACTORS_PATH.replace("{signal_id}", encodeURIComponent(signalId)), signal, init);
}

export function opportunityRanking(signal: AbortSignal, lifecycleId: number, init?: ReadInit): Promise<Ranking> {
  return getJson<Ranking>(
    RANKING_PATH.replace("{lifecycle_id}", encodeURIComponent(String(lifecycleId))),
    signal,
    init,
  );
}

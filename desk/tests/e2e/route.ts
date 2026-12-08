/** Answer `/v1/*` from hand-made JSON. A non-GET to a static asset, or any other same-origin request that is not a static build asset, fails the test. */

import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

import type { Page, Route } from "@playwright/test";

import { PREVIEW_ORIGIN } from "./preview.ts";

const fixtures = join(dirname(fileURLToPath(import.meta.url)), "../fixtures");

const STATIC_EXTENSION =
  /\.(?:avif|bmp|css|eot|gif|ico|jpe?g|js|json|map|mjs|otf|png|svg|ttf|wasm|webmanifest|webp|woff2?)$/i;

function isIndexDocument(pathname: string): boolean {
  // Vite preview serves the built index at `/desk/` as well as `index.html`.
  return pathname === "/desk" || pathname === "/desk/" || pathname.endsWith("/index.html");
}

export function isStaticBuildAsset(pathname: string): boolean {
  return isIndexDocument(pathname) || STATIC_EXTENSION.test(pathname);
}

/** A string fails the test and names the URL. Null lets a GET static asset, another origin, or `/v1/` through. */
export function unexpectedSameOrigin(method: string, url: URL): string | null {
  if (url.origin !== PREVIEW_ORIGIN) return null;
  if (isStaticBuildAsset(url.pathname)) {
    if (method !== "GET") return `Unexpected same-origin request ${method} ${url.href}`;
    return null;
  }
  if (url.pathname.startsWith("/v1/")) return null;
  return `Unexpected same-origin request ${method} ${url.href}`;
}

export interface ApiTraffic {
  screen: string[];
  candles: string[];
}

interface CandleBody {
  basis: string;
  interval: string;
  items: { bucket_start: string }[];
  note: string | null;
}

function readJson(name: string): unknown {
  return JSON.parse(readFileSync(join(fixtures, name), "utf8"));
}

function readCandles(name: string): CandleBody {
  const body = readJson(name) as CandleBody;
  for (let index = 1; index < body.items.length; index += 1) {
    const newer = Date.parse(body.items[index - 1].bucket_start);
    const older = Date.parse(body.items[index].bucket_start);
    if (Number.isNaN(newer) || Number.isNaN(older) || newer < older) {
      throw new Error(`${name} must list candles newest-first`);
    }
  }
  return body;
}

const pin = readJson("pin.json");
const screen = readJson("screen.json");
const names = readJson("names.json");
const taoUsd = readJson("tao-usd.json");
const coverage = readJson("coverage.json");
const signals = readJson("signals.json");
const factors = readJson("factors.json");
const ranking = readJson("ranking.json");
const candlesByInterval = new Map<string, CandleBody>([
  ["5m", readCandles("candles-5m.json")],
  ["15m", readCandles("candles-15m.json")],
  ["1h", readCandles("candles-1h.json")],
]);

const emptySignals = { rows: [], next_cursor: null };

function candlesFor(url: URL): unknown {
  const interval = url.searchParams.get("interval") ?? "";
  const basis = url.searchParams.get("basis");
  const lifecycleId = url.searchParams.get("lifecycle_id");
  if (basis === "quote") {
    return {
      basis: "quote",
      interval,
      items: [],
      note: "Quote candles are not stored. Spot and executed-trade candles stay separate.",
    };
  }
  if (basis !== "spot_state" || lifecycleId !== "7") {
    return { basis, interval, items: [], note: null };
  }
  const body = candlesByInterval.get(interval);
  if (!body) throw new Error(`No candle fixture for interval ${interval}`);
  return body;
}

async function fulfill(route: Route, body: unknown, status = 200): Promise<void> {
  await route.fulfill({
    status,
    contentType: "application/json",
    body: JSON.stringify(body),
  });
}

function unexpectedRequest(method: string, url: string): Error {
  return new Error(`Unexpected same-origin request ${method} ${url}`);
}

export async function installApi(page: Page): Promise<ApiTraffic> {
  const traffic: ApiTraffic = { screen: [], candles: [] };
  await page.route("**/*", async (route) => {
    const request = route.request();
    const url = new URL(request.url());
    const blocked = unexpectedSameOrigin(request.method(), url);
    if (blocked) throw new Error(blocked);
    if (url.origin !== PREVIEW_ORIGIN || !url.pathname.startsWith("/v1/")) {
      await route.continue();
      return;
    }
    if (request.method() !== "GET") throw unexpectedRequest(request.method(), request.url());
    const path = url.pathname;
    if (path === "/v1/market/pin") return fulfill(route, pin);
    if (path === "/v1/market/screen") {
      traffic.screen.push(url.search);
      return fulfill(route, screen);
    }
    if (path === "/v1/desk/names") return fulfill(route, names);
    if (path === "/v1/desk/tao-usd") return fulfill(route, taoUsd);
    if (path === "/v1/coverage") return fulfill(route, coverage);
    if (path === "/v1/candles") {
      traffic.candles.push(url.search);
      return fulfill(route, candlesFor(url));
    }
    if (path === "/v1/signals") {
      const lifecycleId = url.searchParams.get("lifecycle_id");
      return fulfill(route, lifecycleId === "7" ? signals : emptySignals);
    }
    const factorsMatch = path.match(/^\/v1\/signals\/([^/]+)\/factors$/);
    if (factorsMatch) {
      if (factorsMatch[1] !== "sig-fixture-northwind-7") {
        return fulfill(route, { error: { code: "not_found", message: "Signal was not found", details: {} } }, 404);
      }
      return fulfill(route, factors);
    }
    const rankingMatch = path.match(/^\/v1\/rankings\/opportunities\/(\d+)$/);
    if (rankingMatch) {
      if (rankingMatch[1] !== "7") {
        return fulfill(
          route,
          { error: { code: "not_found", message: `No score for lifecycle ${rankingMatch[1]}`, details: {} } },
          404,
        );
      }
      return fulfill(route, ranking);
    }
    throw unexpectedRequest(request.method(), request.url());
  });
  return traffic;
}

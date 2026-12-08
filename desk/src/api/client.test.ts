import assert from "node:assert/strict";
import test from "node:test";

import {
  ApiError,
  candles,
  coverage,
  isSigningIn,
  names,
  opportunityRanking,
  pin,
  resetSigningIn,
  screen,
  SIGN_IN_MESSAGE,
  signalFactors,
  signals,
  signInHref,
  taoUsd,
} from "./client.ts";

interface Call {
  url: string;
  credentials: RequestCredentials | undefined;
  accept: string | null;
  signal: AbortSignal | null | undefined;
}

interface LocationStub {
  pathname: string;
  search: string;
  assign(url: string): void;
}

function installFetch(status: number, body: unknown, invalidJson = false): { calls: Call[]; restore: () => void } {
  const calls: Call[] = [];
  const previous = globalThis.fetch;
  globalThis.fetch = (async (input: RequestInfo | URL, init?: RequestInit) => {
    const headers = new Headers(init?.headers);
    calls.push({
      url: String(input),
      credentials: init?.credentials,
      accept: headers.get("accept"),
      signal: init?.signal,
    });
    if (invalidJson) return new Response("not-json", { status, headers: { "content-type": "application/json" } });
    return new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json" } });
  }) as typeof fetch;
  return {
    calls,
    restore() {
      globalThis.fetch = previous;
    },
  };
}

function installLocation(pathname: string, search: string): { assigned: string[]; restore: () => void } {
  const assigned: string[] = [];
  const host = globalThis as { location?: LocationStub };
  const previous = host.location;
  const stub: LocationStub = {
    pathname,
    search,
    assign(url: string) {
      assigned.push(url);
    },
  };
  Object.defineProperty(globalThis, "location", { configurable: true, value: stub });
  return {
    assigned,
    restore() {
      if (previous === undefined) delete host.location;
      else Object.defineProperty(globalThis, "location", { configurable: true, value: previous });
    },
  };
}

test("desk reads keep the path, query order, and encoding", async () => {
  const { calls, restore } = installFetch(200, { block_number: 8123456 });
  const signal = new AbortController().signal;
  try {
    await pin(signal);
    await screen(signal, { block: 8123456, version: "btas-score-pctrank-v1", limit: 1000, cursor: null });
    await screen(signal, { block: 8123456, version: "a/b c", limit: 1000, cursor: "next/page" });
    await names(signal);
    await taoUsd(signal);
    await coverage(signal);
    await candles(signal, { lifecycle_id: 7, interval: "5m", basis: "spot_state" });
    await signals(signal, { lifecycle_id: 7, limit: 1 });
    await signalFactors(signal, "sig/fixture");
    await opportunityRanking(signal, 7);
    assert.deepEqual(
      calls.map((call) => call.url),
      [
        "/v1/market/pin",
        "/v1/market/screen?block=8123456&version=btas-score-pctrank-v1&limit=1000",
        "/v1/market/screen?block=8123456&version=a%2Fb%20c&limit=1000&cursor=next%2Fpage",
        "/v1/desk/names",
        "/v1/desk/tao-usd",
        "/v1/coverage",
        "/v1/candles?lifecycle_id=7&interval=5m&basis=spot_state",
        "/v1/signals?lifecycle_id=7&limit=1",
        "/v1/signals/sig%2Ffixture/factors",
        "/v1/rankings/opportunities/7",
      ],
    );
    for (const call of calls) {
      assert.equal(call.credentials, "same-origin");
      assert.equal(call.accept, "application/json");
      assert.equal(call.signal, signal);
    }
    const body = await pin(signal);
    assert.equal(body.block_number, 8123456);
  } finally {
    restore();
  }
});

test("the sign-in link keeps the path and the query", () => {
  assert.equal(SIGN_IN_MESSAGE, "Sign in to read the warehouse.");
  assert.equal(signInHref({ pathname: "/desk/", search: "?lifecycle=7" }), "/login?next=%2Fdesk%2F%3Flifecycle%3D7");
});

test("a 401 redirects to sign-in and still rejects", async () => {
  resetSigningIn();
  const fetched = installFetch(401, { error: { message: "nope" } });
  const page = installLocation("/desk/", "?lifecycle=7");
  const signal = new AbortController().signal;
  try {
    await assert.rejects(pin(signal), (error: unknown) => {
      return error instanceof ApiError && error.status === 401 && error.message === SIGN_IN_MESSAGE;
    });
    assert.deepEqual(page.assigned, ["/login?next=%2Fdesk%2F%3Flifecycle%3D7"]);
    assert.equal(fetched.calls[0]?.url, "/v1/market/pin");
    assert.equal(isSigningIn(), true);
  } finally {
    fetched.restore();
    page.restore();
    resetSigningIn();
  }
});

test("concurrent 401s redirect once and later reads omit the sign-in sentence", async () => {
  resetSigningIn();
  const fetched = installFetch(401, { error: { message: "nope" } });
  const page = installLocation("/desk/", "?lifecycle=7");
  const signal = new AbortController().signal;
  try {
    const first = pin(signal);
    const second = coverage(signal);
    await assert.rejects(first, (error: unknown) => {
      return error instanceof ApiError && error.status === 401 && error.message === SIGN_IN_MESSAGE;
    });
    await assert.rejects(second, (error: unknown) => {
      return error instanceof ApiError && error.status === 401 && error.message === "";
    });
    assert.deepEqual(page.assigned, ["/login?next=%2Fdesk%2F%3Flifecycle%3D7"]);
    assert.equal(isSigningIn(), true);
    await assert.rejects(names(signal), (error: unknown) => {
      return error instanceof ApiError && error.status === 401 && error.message === "";
    });
    assert.deepEqual(page.assigned, ["/login?next=%2Fdesk%2F%3Flifecycle%3D7"]);
  } finally {
    fetched.restore();
    page.restore();
    resetSigningIn();
  }
});

test("a background 401 does not navigate or use up the sign-in redirect", async () => {
  resetSigningIn();
  const fetched = installFetch(401, { error: { message: "nope" } });
  const page = installLocation("/desk/", "");
  const signal = new AbortController().signal;
  try {
    await assert.rejects(pin(signal, { redirectOnUnauthorized: false }), (error: unknown) => {
      return error instanceof ApiError && error.status === 401 && error.message === "";
    });
    assert.deepEqual(page.assigned, []);
    assert.equal(isSigningIn(), false);
    await assert.rejects(taoUsd(signal), (error: unknown) => {
      return error instanceof ApiError && error.status === 401 && error.message === SIGN_IN_MESSAGE;
    });
    assert.deepEqual(page.assigned, ["/login?next=%2Fdesk%2F"]);
    assert.equal(isSigningIn(), true);
  } finally {
    fetched.restore();
    page.restore();
    resetSigningIn();
  }
});

test("a failed read uses the warehouse message and does not redirect", async () => {
  const fetched = installFetch(503, { error: { message: "Warehouse unavailable." } });
  const page = installLocation("/desk/", "");
  try {
    await assert.rejects(coverage(new AbortController().signal), (error: unknown) => {
      return error instanceof ApiError && error.status === 503 && error.message === "Warehouse unavailable.";
    });
    assert.deepEqual(page.assigned, []);
  } finally {
    fetched.restore();
    page.restore();
  }
});

test("a failed read without a message uses the fallback", async () => {
  const fetched = installFetch(500, { detail: [] }, true);
  try {
    await assert.rejects(names(new AbortController().signal), (error: unknown) => {
      return error instanceof ApiError && error.status === 500 && error.message === "The warehouse request failed.";
    });
  } finally {
    fetched.restore();
  }
});

import assert from "node:assert/strict";
import test from "node:test";

import { isStaticBuildAsset, unexpectedSameOrigin } from "../e2e/route.ts";

const origin = "http://127.0.0.1:4173";

test("build assets and the desk index are static", () => {
  assert.equal(isStaticBuildAsset("/desk"), true);
  assert.equal(isStaticBuildAsset("/desk/"), true);
  assert.equal(isStaticBuildAsset("/desk/index.html"), true);
  assert.equal(isStaticBuildAsset("/desk/assets/index-a1b2c3.js"), true);
  assert.equal(isStaticBuildAsset("/desk/assets/index-a1b2c3.css"), true);
  assert.equal(isStaticBuildAsset("/desk/assets/inter.woff2"), true);
  assert.equal(isStaticBuildAsset("/favicon.svg"), true);
  assert.equal(isStaticBuildAsset("/favicon.ico"), true);
});

test("a same-origin request outside the build assets and /v1 names the URL", () => {
  const url = new URL(`${origin}/api/health?x=1`);
  assert.equal(unexpectedSameOrigin("GET", url), `Unexpected same-origin request GET ${url.href}`);
  assert.match(unexpectedSameOrigin("POST", new URL(`${origin}/desk/config.json`)) ?? "", /\/desk\/config\.json$/);
  assert.equal(unexpectedSameOrigin("GET", new URL(`${origin}/v1`)), `Unexpected same-origin request GET ${origin}/v1`);
});

test("static assets, /v1 fixtures, and other origins are not blocked here", () => {
  assert.equal(unexpectedSameOrigin("GET", new URL(`${origin}/desk/`)), null);
  assert.equal(unexpectedSameOrigin("GET", new URL(`${origin}/desk/assets/index-a1b2c3.js`)), null);
  assert.equal(unexpectedSameOrigin("GET", new URL(`${origin}/v1/market/pin`)), null);
  assert.equal(unexpectedSameOrigin("GET", new URL(`${origin}/v1/not-a-fixture`)), null);
  assert.equal(unexpectedSameOrigin("GET", new URL("https://example.test/api/health")), null);
});

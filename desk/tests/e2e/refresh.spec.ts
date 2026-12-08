import { expect, test, type Page } from "@playwright/test";

import { installApi, type ApiTraffic } from "./route.ts";

function pinCount(traffic: ApiTraffic): number {
  return traffic.requests.filter((path) => path === "/v1/market/pin").length;
}

async function pauseClock(page: Page): Promise<void> {
  const now = await page.evaluate(() => Date.now());
  // The fake clock moves during the round trip, so pause a second ahead of the sample.
  await page.clock.pauseAt(now + 1_000);
}

async function showDesk(page: Page): Promise<void> {
  await page.goto("/desk/");
  await expect(page.getByRole("button", { name: "SN7" })).toBeVisible();
}

/** A new mount while time is paused, so the 12 second interval has its full period left. */
async function remountPaused(page: Page): Promise<void> {
  await pauseClock(page);
  await page.evaluate(() => {
    location.hash = "#/kit";
  });
  await expect(page).toHaveTitle("Component kit · Market desk");
  await page.evaluate(() => {
    location.hash = "#/";
  });
  await expect(page.getByRole("button", { name: "SN7" })).toBeVisible();
}

/** Coverage and the quote are the last reads of a mount, so a later 401 is the refresh under test. */
async function snapshotSettled(page: Page): Promise<void> {
  await expect(page.getByText("analytics_candles 8123456, analytics_liquidity 8123456")).toBeVisible();
  await expect(page.getByText("From warehouse.")).toBeVisible();
}

test("auto-refresh asks the warehouse again on the 12 second interval", async ({ page }) => {
  await page.clock.install({ time: new Date("2026-12-08T12:00:00Z") });
  const traffic = await installApi(page);
  await showDesk(page);
  await remountPaused(page);
  const baseline = pinCount(traffic);
  await page.getByRole("checkbox", { name: /Auto-refresh/ }).check();
  await page.clock.fastForward(11_000);
  expect(pinCount(traffic)).toBe(baseline);
  await page.clock.fastForward(1_000);
  await expect.poll(() => pinCount(traffic)).toBe(baseline + 1);
  await page.clock.fastForward(12_000);
  await expect.poll(() => pinCount(traffic)).toBe(baseline + 2);
});

test("switching to the kit stops refreshes and a late 401 does not redirect", async ({ page }) => {
  await page.clock.install({ time: new Date("2026-12-08T12:00:00Z") });
  const traffic = await installApi(page);
  await showDesk(page);
  await remountPaused(page);
  await page.getByRole("checkbox", { name: /Auto-refresh/ }).check();
  const baseline = traffic.requests.length;
  traffic.holdNextPin(401);
  await page.clock.fastForward(12_000);
  await expect.poll(() => traffic.requests.length).toBe(baseline + 1);
  expect(traffic.requests.at(-1)).toBe("/v1/market/pin");
  await page.evaluate(() => {
    location.hash = "#/kit";
  });
  await expect(page).toHaveTitle("Component kit · Market desk");
  traffic.releasePin();
  await expect(page).toHaveURL(/\/desk\/#\/kit$/);
  expect(traffic.logins).toEqual([]);
  const settled = traffic.requests.length;
  await page.clock.fastForward(12_000);
  await page.clock.fastForward(12_000);
  expect(traffic.requests.length).toBe(settled);
  await expect(page.getByRole("heading", { name: "Component kit", level: 1 })).toBeVisible();
});

test("a 401 on first load opens sign-in once", async ({ page }) => {
  const traffic = await installApi(page, { unauthorized: true });
  await page.goto("/desk/");
  await expect(page).toHaveURL(/\/login\?next=%2Fdesk%2F$/);
  await page.evaluate(() => undefined);
  expect(traffic.logins).toEqual(["?next=%2Fdesk%2F"]);
  expect(traffic.requests).toEqual(["/v1/market/pin"]);
});

test("a 401 on auto-refresh keeps the snapshot and shows the sign-in banner", async ({ page }, testInfo) => {
  await page.clock.install({ time: new Date("2026-12-08T12:00:00Z") });
  const traffic = await installApi(page);
  await showDesk(page);
  await remountPaused(page);
  await snapshotSettled(page);
  traffic.failUnauthorized();
  await page.getByRole("checkbox", { name: /Auto-refresh/ }).check();
  const baseline = traffic.requests.length;
  await page.clock.fastForward(12_000);
  const banner = page.getByRole("alert");
  await expect(banner).toHaveText("Session expired. Sign in to resume.");
  await expect(page.getByRole("button", { name: "Sign in" })).toBeVisible();
  await expect(page.getByText("Stale", { exact: true })).toBeVisible();
  await expect(page.getByRole("button", { name: "SN7" })).toBeVisible();
  await expect(page.getByText("analytics_candles 8123456, analytics_liquidity 8123456")).toBeVisible();
  await expect(page.getByText("Sign in to read the warehouse.")).toHaveCount(0);
  await expect(page.getByRole("checkbox", { name: /Auto-refresh/ })).not.toBeChecked();
  await expect(page).toHaveURL(/\/desk\/#\/$/);
  expect(traffic.logins).toEqual([]);
  expect(traffic.requests.length).toBeGreaterThan(baseline);
  const settled = traffic.requests.length;
  await page.clock.fastForward(12_000);
  expect(traffic.requests.length).toBe(settled);
  await page.getByRole("button", { name: "Sign in" }).focus();
  await expect(page.getByRole("button", { name: "Sign in" })).toBeFocused();
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page).toHaveURL(/\/login\?next=%2Fdesk%2F$/);
  expect(traffic.logins).toEqual(["?next=%2Fdesk%2F"]);
  await page.screenshot({ path: testInfo.outputPath("session-expired-banner.png") });
});

test("a range change after the session expires stays on the snapshot", async ({ page }) => {
  await page.clock.install({ time: new Date("2026-12-08T12:00:00Z") });
  const traffic = await installApi(page);
  await showDesk(page);
  await remountPaused(page);
  await snapshotSettled(page);
  traffic.failUnauthorized();
  await page.getByRole("checkbox", { name: /Auto-refresh/ }).check();
  await page.clock.fastForward(12_000);
  const banner = page.getByRole("alert");
  await expect(banner).toHaveText("Session expired. Sign in to resume.");
  await page.getByRole("button", { name: "SN7" }).click();
  await expect(page).toHaveURL(/lifecycle=7/);
  expect(traffic.logins).toEqual([]);
  const baseline = traffic.requests.length;
  await page.getByRole("button", { name: "Range 4h" }).click();
  await expect.poll(() => traffic.requests.length).toBeGreaterThan(baseline);
  expect(traffic.requests.slice(baseline)).toContain("/v1/market/pin");
  expect(traffic.logins).toEqual([]);
  await expect(page).not.toHaveURL(/\/login/);
  await expect(banner).toHaveText("Session expired. Sign in to resume.");
  await expect(page.getByRole("button", { name: "SN7" })).toBeVisible();
  await expect(page.getByText("analytics_candles 8123456, analytics_liquidity 8123456")).toBeVisible();
  await expect(page.getByText("Sign in to read the warehouse.")).toHaveCount(0);
});

test("leaving demo mode treats the next warehouse read as a first load", async ({ page }) => {
  const traffic = await installApi(page);
  await showDesk(page);
  await page.getByRole("button", { name: "Demo data" }).click();
  await expect(page.getByText("Synthetic data. This is not the signed-in warehouse.")).toBeVisible();
  traffic.failUnauthorized();
  await page.getByRole("button", { name: "Use warehouse" }).click();
  await expect(page).toHaveURL(/\/login\?next=%2Fdesk%2F$/);
  expect(traffic.logins).toEqual(["?next=%2Fdesk%2F"]);
});

test("a pin without score_version is shown in the error area and does not query the screen", async ({ page }) => {
  const traffic = await installApi(page, { omitScoreVersion: true });
  await page.goto("/desk/");
  await expect(page.getByRole("alert")).toContainText(
    "research service is older than this desk: pin has no score_version",
  );
  expect(traffic.screen).toEqual([]);
  expect(traffic.requests).toEqual(["/v1/market/pin"]);
});

test("demo mode renders the synthetic desk without warehouse calls", async ({ page }) => {
  const traffic = await installApi(page);
  await page.goto("/desk/?demo=1");
  await expect(page.getByText("Synthetic data. This is not the signed-in warehouse.")).toBeVisible();
  const sample = page.getByRole("button", { name: "SN1", exact: true });
  await expect(sample).toBeVisible();
  await expect(sample).toContainText("Sample 1");
  expect(traffic.requests).toEqual([]);
  expect(traffic.screen).toEqual([]);
  expect(traffic.candles).toEqual([]);
});

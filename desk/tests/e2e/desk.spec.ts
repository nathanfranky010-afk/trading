import { expect, test } from "@playwright/test";

import { installApi } from "./route.ts";

test("loads the snapshot, opens evidence, and switches the chart range", async ({ page }, testInfo) => {
  expect(false, "temporary probe: force an e2e failure so the report upload runs").toBe(true);
  const traffic = await installApi(page);
  await page.goto("/desk/");

  const cards = page.getByRole("region", { name: "Snapshot" }).locator("p");
  await expect(cards.nth(0).locator("strong")).toHaveText("8123456");
  await expect(cards.nth(1).locator("strong")).toHaveText("2026-12-08T12:00:00+00:00");
  await expect(cards.nth(2).locator("strong")).toHaveText("2");
  await expect(cards.nth(3).locator("strong")).toHaveText("analytics_candles 8123456, analytics_liquidity 8123456");
  await expect(page.getByText("From warehouse.")).toBeVisible();
  await expect(page.getByText("412.50")).toBeVisible();
  await expect(page.getByText(/Snapshot 8123456 0xde5c0000/)).toBeVisible();
  await expect(page.getByText("Cohort 3 alpha, 2 ranked, 1 excluded, 0 unscored.")).toBeVisible();
  await expect(page.getByText("Synthetic data. This is not the signed-in warehouse.")).toHaveCount(0);

  const northwind = page.getByRole("button", { name: "SN7" });
  const harbor = page.getByRole("button", { name: "SN18" });
  const quarry = page.getByRole("button", { name: "SN41" });
  await expect(northwind).toContainText("Northwind");
  await expect(northwind).toContainText("81.05");
  await expect(northwind).toContainText("120");
  await expect(harbor).toContainText("Harbor");
  await expect(harbor).toContainText("not stored");
  await expect(quarry).toContainText("excluded");
  await expect(quarry).toContainText("not stored");
  await expect(page.getByText("Select a row. The lifecycle id stays in the address.")).toBeVisible();
  expect(
    traffic.screen.some((query) => query.includes("block=8123456") && query.includes("version=btas-score-pctrank-v1")),
  ).toBe(true);
  expect(traffic.candles).toEqual([]);

  await northwind.click();
  await expect(page).toHaveURL(/lifecycle=7/);
  await expect(page.getByRole("heading", { name: "Evidence SN7" })).toBeVisible();
  await expect(page.getByText("Lifecycle 7. State ranked. Signal HOLD.")).toBeVisible();
  await expect(page.getByLabel("Price chart. Use the arrow keys to move the readout.")).toBeVisible();
  await expect(page.getByText("Range 1h. Candle interval 5m. Basis spot.")).toBeVisible();
  await expect(page.getByText("Time 2026-12-08T11:55:00+00:00. Close 0.0042 TAO.")).toBeVisible();
  await expect(page.getByRole("cell", { name: "2026-12-08T11:30:00+00:00" })).toBeVisible();
  await expect(
    page.getByText(
      "Action HOLD. Review UNVALIDATED. Quality complete. Expires 2026-12-08T18:00:00+00:00. Version fixture-inputs-v1. Execution false.",
    ),
  ).toBeVisible();
  await expect(page.getByText("momentum_12 value 0.71 weight 0.20 contribution 0.142")).toBeVisible();
  await expect(page.getByText("capital_flow weight 25 score 90 contribution 22.5")).toBeVisible();
  expect(
    traffic.candles.some(
      (query) =>
        query.includes("lifecycle_id=7") && query.includes("interval=5m") && query.includes("basis=spot_state"),
    ),
  ).toBe(true);

  const height = await page.evaluate(() => document.documentElement.scrollHeight);
  await page.setViewportSize({ width: 1440, height: Math.min(height, 4000) });
  await page.screenshot({ path: testInfo.outputPath("desk-smoke.png") });

  await page.getByRole("button", { name: "Range 4h" }).click();
  await expect(page.getByRole("button", { name: "Range 4h" })).toHaveAttribute("aria-pressed", "true");
  await expect(page.getByRole("button", { name: "Range 1h" })).toHaveAttribute("aria-pressed", "false");
  await expect(page.getByText("Range 4h. Candle interval 15m. Basis spot.")).toBeVisible();
  await expect(page.getByText("Time 2026-12-08T11:45:00+00:00. Close 0.0051 TAO.")).toBeVisible();
  await expect(page.getByRole("cell", { name: "2026-12-08T11:55:00+00:00" })).toHaveCount(0);

  await page.getByRole("button", { name: "Range 24h" }).click();
  await expect(page.getByRole("button", { name: "Range 24h" })).toHaveAttribute("aria-pressed", "true");
  await expect(page.getByText("Range 24h. Candle interval 1h. Basis spot.")).toBeVisible();
  await expect(page.getByText("Time 2026-12-08T11:00:00+00:00. Close 0.0064 TAO.")).toBeVisible();
  await expect(page.getByRole("cell", { name: "2026-12-08T06:00:00+00:00" })).toBeVisible();
  expect(traffic.candles.some((query) => query.includes("interval=15m"))).toBe(true);
  expect(traffic.candles.some((query) => query.includes("interval=1h") && query.includes("basis=spot_state"))).toBe(
    true,
  );
});

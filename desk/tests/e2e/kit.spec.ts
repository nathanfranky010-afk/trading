import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";

import { installApi } from "./route.ts";

test("kit page shows each control and leaves the desk route alone", async ({ page }, testInfo) => {
  await installApi(page);
  await page.goto("/desk/#/kit");

  await expect(page).toHaveTitle("Component kit · Market desk");
  await expect(page.getByRole("heading", { name: "Component kit", level: 1 })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Market desk" })).toHaveCount(0);
  const paper = page.locator(".paper");
  await expect(paper).toBeVisible();
  await expect(paper).toContainText("PAPER");
  await expect(paper).toContainText("trading only. No live execution.");

  await expect(page.getByRole("button", { name: "Primary" }).first()).toBeEnabled();
  await expect(page.getByRole("button", { name: "Danger" }).first()).toBeEnabled();
  await expect(page.getByRole("button", { name: "Disabled" })).toBeDisabled();
  await expect(page.getByRole("button", { name: "Refresh Loading" })).toBeDisabled();

  await expect(page.getByText("↑ +1.25")).toBeVisible();
  await expect(page.getByText("↓ −0.40")).toBeVisible();
  await expect(page.getByText("as of Dec 8, 2026, 12:47 PM ET")).toBeVisible();
  await expect(page.getByText("as of Dec 8, 2026, 10:10 AM ET")).toBeVisible();
  await expect(page.getByText("as of unknown")).toBeVisible();
  await expect(page.getByRole("status")).toHaveCount(3);
  await expect(page.getByText("Ctrl")).toBeVisible();

  const change = page.getByRole("columnheader", { name: "Change" });
  await expect(change).toHaveAttribute("aria-sort", "descending");
  await page.getByRole("button", { name: "Price" }).click();
  await expect(page.getByRole("columnheader", { name: "Price" })).toHaveAttribute("aria-sort", "ascending");
  const bodyRows = page.locator(".kit tbody tr");
  await expect(bodyRows).toHaveCount(4);
  await expect(bodyRows.nth(0)).toContainText("Harbor");
  await expect(bodyRows.nth(0)).not.toHaveAttribute("role", "button");
  await expect(page.getByRole("cell", { name: "0.0031 TAO" })).toHaveCSS("text-align", "right");
  await bodyRows.nth(0).focus();
  await page.keyboard.press("ArrowDown");
  await expect(bodyRows.nth(1)).toBeFocused();
  await page.keyboard.press("End");
  await expect(bodyRows.nth(3)).toBeFocused();

  const book = page.getByRole("tab", { name: "Book" });
  await book.focus();
  await page.keyboard.press("ArrowRight");
  await expect(page.getByRole("tab", { name: "Orders" })).toHaveAttribute("aria-selected", "true");
  await expect(page.getByRole("tabpanel")).toContainText("Paper orders only");
  await page.keyboard.press("ArrowLeft");
  await expect(book).toHaveAttribute("aria-selected", "true");
  await page.keyboard.press("End");
  await expect(page.getByRole("tab", { name: "Risk" })).toHaveAttribute("aria-selected", "true");

  await page.getByRole("tab", { name: "Book" }).click();
  await expect(page.getByRole("tab", { name: "Book" })).toHaveAttribute("aria-selected", "true");
  await page.screenshot({ path: testInfo.outputPath("kit.png"), fullPage: true });

  await page.getByRole("link", { name: "Back to the market desk" }).click();
  await expect(page).toHaveURL(/\/desk\/#\/$/);
  await expect(page).toHaveTitle("Market desk");
  await expect(page.getByRole("heading", { name: "Market desk", level: 1 })).toBeVisible();
  await expect(page.getByText("Paper research. No live order control.")).toBeVisible();
  await expect(page.getByRole("heading", { name: "Component kit" })).toHaveCount(0);
});

test("kit page has no axe violations", async ({ page }, testInfo) => {
  await installApi(page);
  await page.goto("/desk/#/kit");
  await expect(page.getByRole("heading", { name: "Component kit", level: 1 })).toBeVisible();
  const results = await new AxeBuilder({ page }).analyze();
  const summary = results.violations.map((item) => `${item.id}: ${item.help} (${item.nodes.length})`).join("\n");
  await testInfo.attach("axe-violations", {
    body: JSON.stringify({ violations: results.violations, summary }, null, 2),
    contentType: "application/json",
  });
  expect(summary, summary).toBe("");
});

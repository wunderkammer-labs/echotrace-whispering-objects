import { expect, test } from "@playwright/test";

import { demoServers } from "./demo-server.mjs";

const open = demoServers(9441);

function row(page) {
  return page.getByRole("navigation", { name: "Administrator sections" });
}

test("a tab jumps to its section and marks it", async ({ page }) => {
  await open(page, "/components/tabs");
  await row(page).getByRole("link", { name: "Hub settings" }).click();
  await expect(row(page).getByRole("link", { name: "Hub settings" })).toHaveAttribute("aria-current", "true");
  await expect(row(page).locator("[aria-current]")).toHaveCount(1);
  const gap = await page.evaluate(() => {
    const bar = document.querySelector('[aria-label="Administrator sections"]').getBoundingClientRect();
    return Math.round(document.getElementById("hub").getBoundingClientRect().top - bar.bottom);
  });
  expect(gap).toBe(24);
});

test("the row stays in view and follows the section in view", async ({ page }) => {
  await open(page, "/components/tabs");
  await page.evaluate(() => document.getElementById("museum").scrollIntoView());
  await expect(row(page).getByRole("link", { name: "Museum settings" })).toHaveAttribute("aria-current", "true");
  expect(await row(page).evaluate((nav) => nav.getBoundingClientRect().top)).toBe(0);
  await page.evaluate(() => window.scrollTo(0, 0));
  await expect(row(page).getByRole("link", { name: "Staff accounts" })).toHaveAttribute("aria-current", "true");
});

test("the keyboard reaches each tab and Enter jumps", async ({ page }) => {
  await open(page, "/components/tabs");
  await row(page).getByRole("link", { name: "Staff accounts" }).focus();
  await page.keyboard.press("Tab");
  await page.keyboard.press("Tab");
  await page.keyboard.press("Tab");
  await page.keyboard.press("Enter");
  await expect(page).toHaveURL(/#logs$/);
  await expect(row(page).getByRole("link", { name: "Logs" })).toHaveAttribute("aria-current", "true");
});

test("a page opened at a section marks that section's tab", async ({ page }) => {
  await open(page, "/components/tabs#logs");
  await expect(row(page).getByRole("link", { name: "Logs" })).toHaveAttribute("aria-current", "true");
  await expect(row(page).locator("[aria-current]")).toHaveCount(1);
});

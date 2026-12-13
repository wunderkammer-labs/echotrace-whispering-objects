import { expect, test } from "@playwright/test";

import { demoServers } from "./demo-server.mjs";

const open = demoServers(9451);

test("the sidebar marks the current page and shows the issue count", async ({ page }) => {
  await open(page, "/components/navigation");
  const nav = page.getByRole("navigation", { name: "Main" });
  await expect(nav.locator('[aria-current="page"]')).toHaveText("Dashboard");
  await expect(nav.getByRole("link", { name: "Issues 2" })).toBeVisible();
});

test("a nav item takes the hover fill under the pointer", async ({ page }) => {
  await open(page, "/components/navigation");
  const item = page.getByRole("navigation", { name: "Main" }).getByRole("link", { name: "Story" });
  const fill = () => item.evaluate((element) => getComputedStyle(element).backgroundColor);
  const resting = await fill();
  await item.hover();
  expect(await fill()).not.toBe(resting);
});

test("the keyboard walks the sidebar in reading order", async ({ page }) => {
  await open(page, "/components/navigation");
  const nav = page.getByRole("navigation", { name: "Main" });
  await nav.getByRole("link", { name: "Dashboard" }).focus();
  await page.keyboard.press("Tab");
  await expect(nav.getByRole("link", { name: "Open Exhibit" })).toBeFocused();
});

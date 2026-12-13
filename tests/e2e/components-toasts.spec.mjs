import { expect, test } from "@playwright/test";

import { demoServers } from "./demo-server.mjs";

const open = demoServers(9501);

test("toasts sit fixed 24 px from the window's bottom right and are announced politely", async ({ page }) => {
  await open(page, "/components/toasts");
  const region = page.locator(".toast-region");
  await expect(region).toHaveAttribute("aria-live", "polite");
  const box = await region.boundingBox();
  const size = page.viewportSize();
  expect(size.width - (box.x + box.width)).toBe(24);
  expect(size.height - (box.y + box.height)).toBe(24);
  await page.mouse.wheel(0, 400);
  expect(await region.boundingBox()).toEqual(box);
});

test("success closes itself after five seconds and an error stays until dismissed", async ({ page }) => {
  await page.clock.install();
  await open(page, "/components/toasts");
  const region = page.locator(".toast-region");
  await expect(region.locator(".toast")).toHaveCount(2);
  await page.clock.runFor(4900);
  await expect(region.locator(".toast-success")).toHaveCount(1);
  await page.clock.runFor(200);
  await expect(region.locator(".toast-success")).toHaveCount(0);
  await page.clock.runFor(60000);
  const error = region.locator(".toast-error");
  await expect(error).toHaveCount(1);
  await error.getByRole("button", { name: "Dismiss" }).click();
  await expect(error).toHaveCount(0);
});

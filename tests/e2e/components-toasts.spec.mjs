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

test("every toast, errors included, closes after six seconds and Dismiss closes it at once", async ({ page }) => {
  await page.clock.install();
  await open(page, "/components/toasts");
  const region = page.locator(".toast-region");
  await expect(region.locator(".toast")).toHaveCount(2);
  await page.clock.runFor(5900);
  await expect(region.locator(".toast")).toHaveCount(2);
  await page.clock.runFor(200);
  await expect(region.locator(".toast")).toHaveCount(0);
  await open(page, "/components/toasts");
  await region.locator(".toast-error").getByRole("button", { name: "Dismiss" }).click();
  await expect(region.locator(".toast-error")).toHaveCount(0);
});

test("a toast stays while the pointer or keyboard is on it and closes six seconds after both leave", async ({ page }) => {
  await page.clock.install();
  await open(page, "/components/toasts");
  const region = page.locator(".toast-region");
  const success = region.locator(".toast-success");
  const error = region.locator(".toast-error");
  await success.hover();
  await error.getByRole("button", { name: "Dismiss" }).focus();
  await page.clock.runFor(20000);
  await expect(success).toHaveCount(1);
  await expect(error).toHaveCount(1);
  await page.mouse.move(0, 0);
  await page.clock.runFor(5900);
  await expect(success).toHaveCount(1);
  await page.clock.runFor(200);
  await expect(success).toHaveCount(0);
  await expect(error).toHaveCount(1);
  await page.keyboard.press("Shift+Tab");
  await page.clock.runFor(6100);
  await expect(error).toHaveCount(0);
});

test("a page can show a toast after an action, and an error is announced at once", async ({ page }) => {
  await page.clock.install();
  await open(page, "/components/toasts");
  const region = page.locator(".toast-region");
  await region.locator(".toast").getByRole("button", { name: "Dismiss" }).first().click();
  await region.locator(".toast").getByRole("button", { name: "Dismiss" }).first().click();
  await page.getByRole("button", { name: "Check in token 17" }).click();
  await page.getByRole("button", { name: "Test sound" }).click();
  const success = region.locator(".toast-success");
  await expect(success.locator(".toast-message")).toHaveText("Token 17 checked in and is ready for the next visitor.");
  await expect(success).not.toHaveAttribute("role");
  await expect(region.getByRole("alert")).toHaveText(/Gallery Clock is not responding/);
  await page.mouse.move(0, 0);
  await page.clock.runFor(6100);
  await expect(region.locator(".toast")).toHaveCount(0);
});

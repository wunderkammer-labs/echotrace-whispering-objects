import { expect, test } from "@playwright/test";

import { demoServers } from "./demo-server.mjs";

const open = demoServers(9491);

test("a danger dialog opens on Cancel and Escape returns focus to its button", async ({ page }) => {
  await open(page, "/components/dialogs");
  const opener = page.locator('[data-dialog="delete-object"]');
  await opener.click();
  const dialog = page.locator("#delete-object");
  await expect(dialog).toBeVisible();
  await expect(dialog).toHaveAccessibleName("Delete this object?");
  await expect(dialog).toHaveAccessibleDescription(/It can’t be undone/);
  await expect(dialog.getByRole("button", { name: "Cancel" })).toBeFocused();
  await page.keyboard.press("Escape");
  await expect(dialog).toBeHidden();
  await expect(opener).toBeFocused();
});

test("other dialogs open on the action, or on their first field", async ({ page }) => {
  await open(page, "/components/dialogs");
  await page.locator('[data-dialog="close-day"]').click();
  await expect(page.getByRole("button", { name: "Close Exhibit" })).toBeFocused();
  await page.keyboard.press("Escape");
  await page.locator('[data-dialog="reset-password"]').click();
  await expect(page.getByLabel("Temporary password")).toBeFocused();
});

test("focus never reaches the page behind, which stops scrolling and dims", async ({ page }) => {
  await open(page, "/components/dialogs");
  await page.locator('[data-dialog="delete-object"]').click();
  const dialog = page.locator("#delete-object");
  for (let step = 0; step < 4; step += 1) {
    await page.keyboard.press("Tab");
    const outside = await dialog.evaluate(
      (element) => document.activeElement !== document.body && !element.contains(document.activeElement),
    );
    expect(outside).toBe(false);
  }
  expect(await page.evaluate(() => getComputedStyle(document.body).overflow)).toBe("hidden");
  const scrim = await dialog.evaluate((element) => getComputedStyle(element, "::backdrop").backgroundColor);
  expect(scrim).not.toBe("rgba(0, 0, 0, 0)");
  await dialog.getByRole("button", { name: "Cancel" }).click();
  await expect(dialog).toBeHidden();
  expect(await dialog.evaluate((element) => element.returnValue)).toBe("cancel");
});

test("an open dialog keeps the room the page's scrollbar took, so the page does not shift", async ({ page }) => {
  await open(page, "/components/dialogs");
  await page.evaluate(() => {
    const width = document.documentElement.clientWidth - 15;
    Object.defineProperty(document.documentElement, "clientWidth", { get: () => width });
  });
  await page.locator('[data-dialog="delete-object"]').click();
  await expect(page.locator("#delete-object")).toBeVisible();
  expect(await page.evaluate(() => getComputedStyle(document.body).paddingRight)).toBe("15px");
  await page.keyboard.press("Escape");
  expect(await page.evaluate(() => getComputedStyle(document.body).paddingRight)).toBe("0px");
});

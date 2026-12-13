import { expect, test } from "@playwright/test";

import { demoServers } from "./demo-server.mjs";

const open = demoServers(9461);

const chevronOpacity = (action) =>
  action.locator(".quick-action-chevron").evaluate((element) => getComputedStyle(element).opacity);

test("the chevron rests light and turns full ink on hover and keyboard focus", async ({ page }) => {
  await open(page, "/components/quick-actions");
  const [first, second] = await page.getByRole("button", { name: "Open Exhibit" }).all();
  expect(await chevronOpacity(first)).toBe("0.35");
  await first.hover();
  expect(await chevronOpacity(first)).toBe("1");
  await page.mouse.move(0, 0);
  await first.focus();
  await page.keyboard.press("Tab");
  await expect(second).toBeFocused();
  expect(await chevronOpacity(second)).toBe("1");
});

test("pressing drops the key edge and the button by 2 px", async ({ page }) => {
  await open(page, "/components/quick-actions");
  const action = page.getByRole("button", { name: "Open Exhibit" }).first();
  const look = () =>
    action.evaluate((element) => {
      const style = getComputedStyle(element);
      return { shadow: style.boxShadow, transform: style.transform };
    });
  expect((await look()).shadow).not.toBe("none");
  await action.hover();
  await page.mouse.down();
  expect(await look()).toEqual({ shadow: "none", transform: "matrix(1, 0, 0, 1, 0, 2)" });
  await page.mouse.up();
});

test("a quick action with an address is a link", async ({ page }) => {
  await open(page, "/components/quick-actions");
  await expect(page.getByRole("link", { name: "Open Exhibit" })).toHaveAttribute("href", "#states");
});

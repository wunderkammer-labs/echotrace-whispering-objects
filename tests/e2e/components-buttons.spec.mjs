import { expect, test } from "@playwright/test";

import { demoServers } from "./demo-server.mjs";

const open = demoServers(9421);

test("buttons are plain buttons unless they lead somewhere", async ({ page }) => {
  await open(page, "/components/buttons");
  const types = await page.locator("button.button").evaluateAll(
    (buttons) => [...new Set(buttons.map((button) => button.getAttribute("type")))],
  );
  expect(types).toEqual(["button"]);
  await expect(page.locator("a.button")).toHaveAttribute("href", "#sizes");
});

test("the keyboard skips disabled buttons and reaches loading ones", async ({ page }) => {
  await open(page, "/components/buttons");
  const reached = [];
  for (let step = 0; step < 30; step += 1) {
    await page.keyboard.press("Tab");
    reached.push(await page.evaluate(() => {
      const element = document.activeElement;
      return { disabled: element.disabled, busy: element.getAttribute("aria-disabled") };
    }));
  }
  expect(reached.some((item) => item.disabled)).toBe(false);
  expect(reached.some((item) => item.busy === "true")).toBe(true);
});

for (const [theme, width, offset] of [["default", "2px", "2px"], ["high-contrast", "3px", "1px"]]) {
  test(`the focus ring ends 4 px out in ${theme}`, async ({ page }) => {
    await open(page, "/components/buttons", theme);
    await page.keyboard.press("Tab");
    const ring = await page.evaluate(() => {
      const style = getComputedStyle(document.activeElement);
      return [style.outlineStyle, style.outlineWidth, style.outlineOffset];
    });
    expect(ring).toEqual(["solid", width, offset]);
  });
}

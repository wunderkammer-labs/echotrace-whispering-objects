import { expect, test } from "@playwright/test";

import { demoServers } from "./demo-server.mjs";

const open = demoServers(9471);

const edge = (input) =>
  input.evaluate((element) => {
    const style = getComputedStyle(element);
    return { width: style.borderTopWidth, colour: style.borderTopColor };
  });

test("each field is named by its label and described by its helper line", async ({ page }) => {
  await open(page, "/components/fields");
  const error = page.locator("#field-error");
  await expect(error).toHaveAccessibleName("Object name");
  await expect(error).toHaveAccessibleDescription("Give this object a name so staff can find it.");
  await expect(error).toHaveAttribute("aria-invalid", "true");
  await expect(page.getByLabel("Username")).toBeDisabled();
});

test("focus thickens the edge without moving the text, and shows the ring", async ({ page }) => {
  await open(page, "/components/fields");
  const input = page.locator("#field-default");
  const resting = await edge(input);
  const textLeft = () =>
    input.evaluate((element) => {
      const style = getComputedStyle(element);
      return parseFloat(style.borderLeftWidth) + parseFloat(style.paddingLeft);
    });
  const before = await textLeft();
  await input.focus();
  const focused = await edge(input);
  expect(focused.width).toBe("2px");
  expect(focused.colour).not.toBe(resting.colour);
  expect(await textLeft()).toBe(before);
  expect(await input.evaluate((element) => getComputedStyle(element).outlineStyle)).toBe("solid");
});

test("the warning and error lines carry an icon as well as colour", async ({ page }) => {
  await open(page, "/components/fields");
  for (const name of ["error", "warning"]) {
    await expect(page.locator(`#field-${name}-helper .field-helper-icon`)).toBeVisible();
  }
  await expect(page.locator("#field-default-helper .field-helper-icon")).toHaveCount(0);
});

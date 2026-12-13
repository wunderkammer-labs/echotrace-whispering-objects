import { expect, test } from "@playwright/test";

import { demoServers } from "./demo-server.mjs";

const open = demoServers(9481);

async function closedLanguage(page) {
  await open(page, "/components/selects");
  return page.locator(".select").first();
}

test("opening puts the focus in the find field and lists every option", async ({ page }) => {
  const select = await closedLanguage(page);
  const trigger = select.getByRole("button", { name: /Visitor language/ });
  await expect(trigger).toHaveAttribute("aria-expanded", "false");
  await trigger.click();
  await expect(trigger).toHaveAttribute("aria-expanded", "true");
  await expect(select.getByRole("combobox")).toBeFocused();
  await expect(select.getByRole("option")).toHaveCount(2);
});

test("typing filters the list, says how many match and picks with the keyboard", async ({ page }) => {
  await open(page, "/components/selects");
  const select = page.locator(".select").nth(1);
  const find = select.getByRole("combobox");
  await expect(select.getByRole("option", { name: /Lantern Case/ })).toHaveClass(/is-active/);
  await expect(select.locator(".select-note")).toHaveText("2 objects match “lan”");
  await find.fill("gallery 1");
  await expect(select.locator(".select-option:not([hidden])")).toHaveCount(2);
  await find.press("ArrowDown");
  await find.press("Enter");
  await expect(select.locator('input[type="hidden"]')).toHaveValue("clock");
  const trigger = select.getByRole("button", { name: /Object/ });
  await expect(trigger).toBeFocused();
  await expect(trigger).toContainText("Gallery Clock");
});

test("a search with no match says so", async ({ page }) => {
  await open(page, "/components/selects");
  const select = page.locator(".select").nth(1);
  await select.getByRole("combobox").fill("Doric");
  await expect(select.locator(".select-empty")).toHaveText("No object matches “Doric”.");
  await expect(select.locator(".select-note")).toBeHidden();
});

test("a greyed option cannot be chosen and Escape closes the menu", async ({ page }) => {
  await open(page, "/components/selects");
  const select = page.locator(".select").nth(2);
  const added = select.getByRole("option", { name: /English/ });
  await expect(added).toHaveAttribute("aria-disabled", "true");
  await added.click({ force: true });
  await expect(select.locator(".select-menu")).toBeVisible();
  await expect(select.locator('input[type="hidden"]')).toHaveValue("");
  await select.getByRole("combobox").press("Escape");
  await expect(select.locator(".select-menu")).toBeHidden();
  await expect(select.getByRole("button", { name: /Language/ })).toBeFocused();
});

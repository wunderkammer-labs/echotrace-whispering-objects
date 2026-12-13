import { expect, test } from "@playwright/test";

import { demoServers } from "./demo-server.mjs";

const open = demoServers(9511);

async function tokens(page) {
  await open(page, "/components/tables");
  return page.locator("#tokens");
}

const shownTokens = (table) => table.locator("tbody tr:not([hidden]) td:first-child").allTextContents();

test("a heading sorts the whole list, reverses on a second press and keeps the focus", async ({ page }) => {
  const table = await tokens(page);
  const status = table.getByRole("columnheader", { name: "Status" });
  const token = table.getByRole("columnheader", { name: "Token" });
  await expect(status).not.toHaveAttribute("aria-sort");
  await status.getByRole("button").focus();
  await page.keyboard.press("Enter");
  await expect(status).toHaveAttribute("aria-sort", "ascending");
  await expect(status.getByRole("button")).toBeFocused();
  await expect(status.locator(".sort-arrow")).toBeVisible();
  await expect(table.locator("tbody tr:not([hidden]) td:nth-child(2)").first()).toHaveText("At the desk");
  await page.keyboard.press("Enter");
  await expect(status).toHaveAttribute("aria-sort", "descending");
  await expect(table.locator("tbody tr:not([hidden]) td:nth-child(2)").first()).toHaveText("Out");
  await token.getByRole("button").click();
  await expect(status).not.toHaveAttribute("aria-sort");
  await expect(token).toHaveAttribute("aria-sort", "ascending");
  await token.getByRole("button").click();
  expect((await shownTokens(table))[0]).toBe("30");
});

test("ten rows a page with the footer, and the focus moves on when Next runs out", async ({ page }) => {
  const table = await tokens(page);
  const range = table.locator(".page-footer-range");
  const previous = table.getByRole("button", { name: "Previous" });
  const next = table.getByRole("button", { name: "Next" });
  await expect(table.locator("tbody tr:not([hidden])")).toHaveCount(10);
  await expect(range).toHaveText("Showing 1–10 of 30");
  await expect(previous).toBeDisabled();
  await next.focus();
  await page.keyboard.press("Enter");
  await expect(range).toHaveText("Showing 11–20 of 30");
  await expect(next).toBeFocused();
  await page.keyboard.press("Enter");
  await expect(range).toHaveText("Showing 21–30 of 30");
  await expect(next).toBeDisabled();
  await expect(previous).toBeFocused();
});

test("find and chips work on the whole list, combine, and start again at page 1", async ({ page }) => {
  const table = await tokens(page);
  const range = table.locator(".page-footer-range");
  await table.getByRole("button", { name: "Next" }).click();
  await table.getByLabel("Find a token").fill("2");
  await expect(range).toHaveText("Showing 1–10 of 12");
  const count = (name) => table.getByRole("button", { name: new RegExp(`^${name} \\d+$`) }).locator(".filter-chip-count");
  await expect(count("All")).toHaveText("12");
  await expect(count("Out")).toHaveText("7");
  await expect(count("At the desk")).toHaveText("5");
  const out = table.getByRole("button", { name: /^Out \d+$/ });
  await out.focus();
  await page.keyboard.press("Space");
  await expect(out).toHaveAttribute("aria-pressed", "true");
  await expect(out).toBeFocused();
  await expect(table.getByRole("button", { name: /^All \d+$/ })).toHaveAttribute("aria-pressed", "false");
  await expect(range).toHaveText("Showing 1–7 of 7");
  expect(await shownTokens(table)).toEqual(["12", "21", "24", "25", "26", "27", "28"]);
  await expect(table.getByRole("button", { name: "Next" })).toBeDisabled();
});

test("nothing found says so and keeps the header", async ({ page }) => {
  const table = await tokens(page);
  await table.getByLabel("Find a token").fill("99");
  await expect(table.locator(".table-empty")).toHaveText("No tokens match");
  await expect(table.locator(".table-empty")).toBeVisible();
  await expect(table.locator("thead")).toBeVisible();
  await expect(table.locator(".page-footer-range")).toHaveText("Showing 0 of 0");
  await expect(table.getByRole("button", { name: /^Lost \d+$/ }).locator(".filter-chip-count")).toHaveText("0");
});

test("a cell that does not apply shows a dash in the secondary colour", async ({ page }) => {
  const table = await tokens(page);
  const dash = table.locator("tbody tr:not([hidden]) .table-dash").first();
  await expect(dash).toHaveText("–");
  const [dashColour, secondary] = await dash.evaluate((element) => [
    getComputedStyle(element).color,
    getComputedStyle(element.closest("table").querySelector("thead .column-heading")).color,
  ]);
  expect(dashColour).toBe(secondary);
});

test("a wrapped heading keeps its line breaks when sorted and the arrow sits by the first line", async ({ page }) => {
  const table = await tokens(page);
  const status = table.locator("thead th").nth(1);
  await status.evaluate((header) => {
    header.querySelector(".column-heading-label").textContent = "Listened through";
    header.closest("table").querySelectorAll("col")[header.cellIndex].style.width = "112px";
  });
  const label = status.locator(".column-heading-label");
  const before = await label.boundingBox();
  expect(before.height).toBeGreaterThan(16);
  await status.getByRole("button").click();
  await expect(status).toHaveAttribute("aria-sort", "ascending");
  const after = await label.boundingBox();
  const arrow = await status.locator(".sort-arrow").boundingBox();
  expect([after.width, after.height]).toEqual([before.width, before.height]);
  expect(arrow.y - after.y).toBe(1);
  expect(arrow.x - (after.x + after.width)).toBeCloseTo(4, 0);
});

test("at tablet width the toolbar stacks and the table scrolls sideways with a line saying so", async ({ page }) => {
  await page.setViewportSize({ width: 820, height: 1024 });
  const table = await tokens(page);
  const box = async (selector) => table.locator(selector).first().boundingBox();
  const [input, chips, scroll, hint] = [
    await box(".field-input"),
    await box(".filter-chips"),
    await box(".table-scroll"),
    await box(".table-hint"),
  ];
  expect(chips.y - (input.y + input.height)).toBe(16);
  expect(scroll.y - (chips.y + chips.height)).toBe(16);
  expect(hint.y - (scroll.y + scroll.height)).toBe(8);
  await expect(table.locator(".table-hint")).toHaveText("Swipe the table sideways for every column.");
  const widths = await table.locator(".table-scroll").evaluate((element) => [element.scrollWidth, element.clientWidth]);
  expect(widths[0]).toBeGreaterThan(widths[1]);
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(820);
  await page.setViewportSize({ width: 1440, height: 1024 });
  await expect(table.locator(".table-hint")).toBeHidden();
});

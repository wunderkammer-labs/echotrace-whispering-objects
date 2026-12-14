import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";

import { startServer } from "../../scripts/visual-lib.mjs";

let nextPort = 9701;

async function tokensPage(page, path = "/tokens", theme = "default") {
  const port = nextPort;
  nextPort += 1;
  const stop = await startServer({ port, scenario: "tokens", theme: theme === "high-contrast" ? "high_contrast" : theme });
  await page.context().addCookies([
    { name: "__Host-echotrace_staff_session", value: "session-1", url: "https://127.0.0.1" },
  ]);
  await page.setViewportSize({ width: 1440, height: 1024 });
  await page.goto(`http://127.0.0.1:${port}${path}`);
  await expect(page.locator("html")).toHaveAttribute("data-staff-theme", theme);
  return stop;
}

const row = (page, number) => page.locator(`tr:has(td:text-is("${number}"))`);

test("checking out a token at the desk ends with a message and the row turns Out", async ({
  page,
}) => {
  const stop = await tokensPage(page);
  try {
    await page.fill("#field-check-out-number", "15");
    await page.locator('[data-token-form="check-out"] button[type="submit"]').click();
    await expect(page.locator(".toast-message").first()).toHaveText("Token 15 checked out in English.");
    await expect(row(page, "15").locator("td").nth(1)).toContainText("Out");
  } finally {
    await stop();
  }
});

test("a still-checked-out token asks for check-in first and waits there", async ({ page }) => {
  const stop = await tokensPage(page, "/tokens?check-out=07");
  try {
    await expect(page.locator('[data-token-line="check-out"]')).toContainText(
      "Token 07 is still checked out.",
    );
    await expect(
      page.locator('[data-token-form="check-out"] button[type="submit"]'),
    ).toBeDisabled();
    await expect(page.locator("#field-check-in-number")).toHaveValue("07");
    await expect(page.locator('[data-token-submit="check-in"]')).toBeFocused();
  } finally {
    await stop();
  }
});

test("checking in from the catch page ends the journey and the row returns to the desk", async ({
  page,
}) => {
  const stop = await tokensPage(page, "/tokens?check-out=07");
  try {
    await page.locator('[data-token-submit="check-in"]').click();
    await expect(page.locator(".toast-message").first()).toHaveText("Token 07 checked in and is ready for the next visitor.");
    await expect(row(page, "07").locator("td").nth(1)).toContainText("At the desk");
  } finally {
    await stop();
  }
});

test("a lost token checks out straight away", async ({ page }) => {
  const stop = await tokensPage(page);
  try {
    await page.fill("#field-check-out-number", "30");
    await page.locator('[data-token-form="check-out"] button[type="submit"]').click();
    await expect(page.locator(".toast-message").first()).toContainText("Token 30 checked out");
    await expect(row(page, "30").locator("td").nth(1)).toContainText("Out");
  } finally {
    await stop();
  }
});

test("marking a token lost asks first and the row turns Lost", async ({ page }) => {
  const stop = await tokensPage(page);
  try {
    await page.locator('[aria-label="Actions for token 03"]').click();
    await page.locator('[data-mark-lost="03"]').click();
    const dialog = page.locator("#mark-lost-dialog");
    await expect(dialog).toBeVisible();
    await expect(dialog.locator(".dialog-title")).toHaveText("Mark Token 03 lost?");
    await expect(dialog.getByRole("button", { name: "Mark lost" })).toBeFocused();
    await expect(dialog).toContainText("Its journey ends, and it isn't counted at the desk.");
    await dialog.getByRole("button", { name: "Mark lost" }).click();
    await expect(page.locator(".toast-message").first()).toHaveText("Token 03 marked lost.");
    await expect(row(page, "03").locator("td").nth(1)).toContainText("Lost");
  } finally {
    await stop();
  }
});

test("retiring a token asks first and the row leaves the list", async ({ page }) => {
  const stop = await tokensPage(page);
  try {
    await page.locator('[data-retire="21"]').click();
    const dialog = page.locator("#retire-dialog");
    await expect(dialog).toBeVisible();
    await expect(dialog.locator(".dialog-title")).toHaveText("Retire Token 21?");
    await expect(dialog.getByRole("button", { name: "Cancel" })).toBeFocused();
    await dialog.getByRole("button", { name: "Retire token" }).click();
    await expect(page.locator(".toast-message").first()).toHaveText("Token 21 retired.");
    await expect(row(page, "21")).toHaveCount(0);
  } finally {
    await stop();
  }
});

test("the Check in button on a row checks that token in", async ({ page }) => {
  const stop = await tokensPage(page);
  try {
    await row(page, "07").getByRole("button", { name: "Check in" }).click();
    await expect(page.locator(".toast-message").first()).toHaveText("Token 07 checked in and is ready for the next visitor.");
    await expect(row(page, "07").locator("td").nth(1)).toContainText("At the desk");
  } finally {
    await stop();
  }
});

test("typing a token that is still out fills Check in and keeps the check-out form", async ({ page }) => {
  const stop = await tokensPage(page);
  try {
    await page.locator('[data-select] button.select-trigger').click();
    await page.getByRole("option", { name: "Spanish" }).click();
    await page.fill("#field-check-out-number", "07");
    await expect(page.locator('[data-token-line="check-out"]')).toContainText("Token 07 is still checked out.");
    await expect(page.locator("#field-check-in-number")).toHaveValue("07");
    await page.press("#field-check-out-number", "Enter");
    await expect(page.locator('[data-token-submit="check-in"]')).toBeFocused();
    await page.keyboard.press("Enter");
    await expect(page.locator(".toast-message").first()).toHaveText("Token 07 checked in and is ready for the next visitor.");
    await expect(page.locator("#field-check-out-number")).toHaveValue("07");
    await expect(page.locator('input[name="language"]')).toHaveValue("language-1");
    await expect(page.locator('[data-token-submit="check-out"]')).toBeEnabled();
  } finally {
    await stop();
  }
});

test("the token table sorts by battery", async ({ page }) => {
  const stop = await tokensPage(page);
  try {
    await page.getByRole("button", { name: "Battery" }).click();
    await page.getByRole("button", { name: "Battery" }).click();
    await expect(page.locator("tbody tr:not([hidden])").first().locator("td").first()).toHaveText("24");
  } finally {
    await stop();
  }
});

test("the tokens page passes the accessibility checker in both themes", async ({ page }) => {
  for (const theme of ["default", "high-contrast"]) {
    const stop = await tokensPage(page, "/tokens", theme);
    try {
      const results = await new AxeBuilder({ page }).analyze();
      expect(results.violations).toEqual([]);
    } finally {
      await stop();
    }
  }
});
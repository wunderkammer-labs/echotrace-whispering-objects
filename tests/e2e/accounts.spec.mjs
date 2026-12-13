import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";

import { startServer } from "../../scripts/visual-lib.mjs";

const EDIT = "/system/accounts/priya.nair";
let nextPort = 9101;

async function signedIn(page, scenario = "all-active", theme = "default") {
  const port = nextPort;
  nextPort += 1;
  const stop = await startServer({ port, scenario, theme });
  await page.context().addCookies([
    { name: "__Host-echotrace_staff_session", value: "session-1", url: "https://127.0.0.1" },
  ]);
  return { url: `http://127.0.0.1:${port}`, stop };
}

test("leaving Edit staff account without changes does not ask", async ({ page }) => {
  const hub = await signedIn(page);
  try {
    await page.goto(`${hub.url}${EDIT}`);
    await page.click(".back-link");
    await expect(page).toHaveURL(`${hub.url}/system#staff-accounts`);
  } finally {
    await hub.stop();
  }
});

test("leaving Edit staff account with changes asks first", async ({ page }) => {
  const hub = await signedIn(page);
  try {
    await page.goto(`${hub.url}${EDIT}`);
    await page.fill("#field-email", "priya@museum.org");
    const question = page.locator("#leave-dialog");
    for (const leave of [".back-link", ".form-actions a", ".sidebar a[href='/']"]) {
      await page.click(leave);
      await expect(question).toBeVisible();
      await expect(question.locator(".dialog-body")).toHaveText(
        "Your changes to Priya Nair’s account have not been saved. If you leave now, they are lost.",
      );
      await question.getByRole("button", { name: "Keep editing" }).click();
      await expect(question).toBeHidden();
      await expect(page).toHaveURL(`${hub.url}${EDIT}`);
      await expect(page.locator("#field-email")).toHaveValue("priya@museum.org");
    }
    await page.click(".form-actions a");
    await question.getByRole("button", { name: "Leave without saving" }).click();
    await expect(page).toHaveURL(`${hub.url}/system#staff-accounts`);
  } finally {
    await hub.stop();
  }
});

test("logging out with changes asks first", async ({ page }) => {
  const hub = await signedIn(page);
  try {
    await page.goto(`${hub.url}${EDIT}`);
    await page.check("#role-administrator");
    await page.click(".user-menu");
    await page.getByRole("button", { name: "Log out" }).click();
    const question = page.locator("#leave-dialog");
    await expect(question).toBeVisible();
    await question.getByRole("button", { name: "Leave without saving" }).click();
    await expect(page).toHaveURL(`${hub.url}/login`);
  } finally {
    await hub.stop();
  }
});

test("Save changes does not ask", async ({ page }) => {
  const hub = await signedIn(page);
  try {
    await page.goto(`${hub.url}${EDIT}`);
    await page.fill("#field-email", "priya@museum.org");
    await page.getByRole("button", { name: "Save changes" }).click();
    await expect(page).toHaveURL(`${hub.url}/system#staff-accounts`);
    await expect(page.locator(".toast")).toContainText("Changes saved for Priya Nair.");
  } finally {
    await hub.stop();
  }
});

for (const theme of ["default", "high_contrast"]) {
  test(`axe finds no violations on the account pages in ${theme}`, async ({ page }) => {
    const hub = await signedIn(page, "all-active", theme);
    try {
      for (const path of ["/system", "/system/accounts/new", EDIT]) {
        await page.goto(`${hub.url}${path}`);
        const result = await new AxeBuilder({ page }).analyze();
        expect(result.violations, `${path} ${JSON.stringify(result.violations)}`).toEqual([]);
      }
    } finally {
      await hub.stop();
    }
  });
}

test("leaving Add staff account names the person who has not been added", async ({ page }) => {
  const hub = await signedIn(page);
  try {
    await page.goto(`${hub.url}/system/accounts/new`);
    await page.click(".back-link");
    await expect(page).toHaveURL(`${hub.url}/system#staff-accounts`);
    await page.goto(`${hub.url}/system/accounts/new`);
    const question = page.locator("#leave-dialog");
    const body = question.locator(".dialog-body");
    await page.fill("#field-email", "leo.martins@museum.org");
    await page.click(".back-link");
    await expect(body).toHaveText("This account hasn’t been added. If you leave now, what you’ve entered is lost.");
    await question.getByRole("button", { name: "Keep editing" }).click();
    await page.fill("#field-full_name", "  Leo   Martins ");
    await page.click(".form-actions a");
    await expect(body).toHaveText("Leo Martins hasn’t been added. If you leave now, what you’ve entered is lost.");
    await question.getByRole("button", { name: "Leave without saving" }).click();
    await expect(page).toHaveURL(`${hub.url}/system#staff-accounts`);
  } finally {
    await hub.stop();
  }
});

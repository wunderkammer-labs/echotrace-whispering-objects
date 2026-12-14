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

test("Your account opens from the user menu and its toggle works from the keyboard", async ({ page }) => {
  const hub = await signedIn(page, "ready");
  try {
    await page.goto(`${hub.url}/`);
    await page.click(".user-menu");
    await page.getByRole("link", { name: "User settings" }).click();
    await expect(page).toHaveURL(`${hub.url}/account`);
    const toggle = page.getByRole("switch", { name: "High contrast" });
    await expect(toggle).not.toBeChecked();
    await expect(page.locator(".toggle-state:visible")).toHaveText("Off");
    await toggle.focus();
    await page.keyboard.press("Space");
    await expect(toggle).toBeChecked();
    await expect(page.locator(".toggle-state:visible")).toHaveText("On");
    await page.click(".sidebar a[href='/']");
    const question = page.locator("#leave-dialog");
    await expect(question.locator(".dialog-body")).toHaveText(
      "Your changes to your account have not been saved. If you leave now, they are lost.",
    );
    await question.getByRole("button", { name: "Keep editing" }).click();
    await page.getByRole("button", { name: "Save changes" }).click();
    await expect(page).toHaveURL(`${hub.url}/account`);
    await expect(page.locator("html")).toHaveAttribute("data-staff-theme", "high-contrast");
    await expect(page.locator(".toast")).toContainText("Your changes are saved.");
  } finally {
    await hub.stop();
  }
});

for (const theme of ["default", "high_contrast"]) {
  test(`axe finds no violations on Your account in ${theme}`, async ({ page }) => {
    const hub = await signedIn(page, "ready", theme);
    try {
      await page.goto(`${hub.url}/account`);
      const result = await new AxeBuilder({ page }).analyze();
      expect(result.violations, JSON.stringify(result.violations)).toEqual([]);
    } finally {
      await hub.stop();
    }
  });
}

test("the staff accounts table sorts by name and by last login", async ({ page }) => {
  const hub = await signedIn(page);
  try {
    await page.goto(`${hub.url}/system`);
    const firstName = page.locator(".staff-account-row:not([hidden]) .staff-account-name").first();
    const name = page.getByRole("button", { name: "Name" });
    await name.click();
    await expect(name.locator("xpath=..")).toHaveAttribute("aria-sort", "ascending");
    await expect(firstName).toHaveText("Ana Kowalski");
    await page.getByRole("button", { name: "Last login" }).click();
    const logins = page.locator(".staff-account-row:not([hidden]) td:nth-child(4)");
    await expect(logins.first()).toHaveText("Not yet");
  } finally {
    await hub.stop();
  }
});

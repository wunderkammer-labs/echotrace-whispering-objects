import { execFile } from "node:child_process";
import { promisify } from "node:util";

import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";

import { startServer } from "../../scripts/visual-lib.mjs";

const run = promisify(execFile);
const PASSWORD = "lantern-demo-1";
const SIZES = [
  { width: 1440, height: 1024 },
  { width: 820, height: 1180 },
];
const NAMES = [
  "Dana Reyes",
  "  José   María O'Neill-Ruiz ",
  "Zoë Ångström",
  "Ana Kowalski 3rd",
  "Łukasz Żółć",
  "Ma Ying-jeou",
  "An exceptionally long full name that runs past forty characters",
  "İlknur Şahin",
];

let nextPort = 8991;

async function hub(scenario, theme = "default") {
  const port = nextPort;
  nextPort += 1;
  const stop = await startServer({ port, scenario, theme });
  return { url: `http://127.0.0.1:${port}`, stop };
}

async function logIn(page, username, password) {
  await page.fill("#field-username", username);
  await page.fill("#field-password", password);
  await page.click(".auth-form button[type=submit]");
}

async function expectNoViolations(page) {
  const result = await new AxeBuilder({ page }).analyze();
  expect(result.violations, JSON.stringify(result.violations)).toEqual([]);
}

for (const size of SIZES) {
  for (const theme of ["default", "high_contrast"]) {
    test(`logging in lands on the Dashboard at ${size.width} px, ${theme}`, async ({ page }) => {
      const { url, stop } = await hub("ready", theme);
      try {
        await page.setViewportSize(size);
        await page.goto(`${url}/login`);
        await expect(page.locator("html")).toHaveAttribute("data-staff-theme", "default");
        await logIn(page, "dana.reyes", "not-the-password");
        await expect(page.locator(".form-message")).toHaveText(
          "That username and password don’t match. Check them and try again.",
        );
        await expect(page.locator("#field-username")).toHaveValue("dana.reyes");
        await logIn(page, "dana.reyes", PASSWORD);
        await expect(page).toHaveURL(`${url}/`);
        await expect(page.locator("html")).toHaveAttribute(
          "data-staff-theme",
          theme === "high_contrast" ? "high-contrast" : "default",
        );
      } finally {
        await stop();
      }
    });
  }

  test(`a first login asks for a new password at ${size.width} px`, async ({ page }) => {
    const { url, stop } = await hub("ready");
    try {
      await page.setViewportSize(size);
      await page.goto(`${url}/login`);
      await logIn(page, "leo.martins", PASSWORD);
      await expect(page).toHaveURL(`${url}/choose-password`);
      await page.goto(`${url}/issues`);
      await expect(page).toHaveURL(`${url}/choose-password`);
      await page.fill("#field-password", "a-new-password");
      await page.fill("#field-confirm", "a-different-one");
      await page.click("form button[type=submit]");
      await expect(page.locator("#field-confirm-helper")).toHaveText("Type the same password twice.");
      await page.fill("#field-password", "a-new-password");
      await page.fill("#field-confirm", "a-new-password");
      await page.click("form button[type=submit]");
      await expect(page).toHaveURL(`${url}/`);
    } finally {
      await stop();
    }
  });

  test(`after a timeout the notice explains it and logging in returns to the Dashboard at ${size.width} px`, async ({ page }) => {
    const { url, stop } = await hub("ready");
    try {
      await page.setViewportSize(size);
      await page.goto(`${url}/login?reason=expired`);
      await expect(page.locator(".callout")).toContainText("You were logged out");
      await logIn(page, "dana.reyes", PASSWORD);
      await expect(page).toHaveURL(`${url}/`);
    } finally {
      await stop();
    }
  });
}

test("a deactivated account is refused with the drawn message", async ({ page }) => {
  const { url, stop } = await hub("ready");
  try {
    await page.goto(`${url}/login`);
    await logIn(page, "priya.nair", PASSWORD);
    await expect(page.locator(".form-message")).toHaveText(
      "This account is deactivated. Ask an administrator to restore it.",
    );
  } finally {
    await stop();
  }
});

test("setup creates the administrator and lands on the Dashboard with the welcome toast", async ({ page }) => {
  const { url, stop } = await hub("fresh");
  try {
    await page.goto(`${url}/`);
    await expect(page).toHaveURL(`${url}/setup`);
    await page.click("form[action='/setup'] button[type=submit]");
    await expect(page.locator("#field-full_name-helper")).toHaveText("Enter your full name.");
    await page.fill("#field-full_name", "Dana Reyes");
    await page.fill("#field-email", "dana.reyes@museum.org");
    await page.fill("#field-password", PASSWORD);
    await page.click("form[action='/setup'] button[type=submit]");
    await expect(page).toHaveURL(`${url}/`);
    await expect(page.locator(".toast")).toContainText("Welcome, Dana. Your account is ready.");
    await expect(page.locator(".callout")).toContainText("Start with your story");
    await page.goto(`${url}/setup`);
    await expect(page).toHaveURL(`${url}/`);
  } finally {
    await stop();
  }
});

test("the username preview agrees with the hub's own rule", async ({ page }) => {
  const { stdout } = await run(".venv/bin/python", [
    "-c",
    "import json, sys; from hub.services.accounts import generate_username;"
      + " print(json.dumps([generate_username(name) for name in json.loads(sys.argv[1])]))",
    JSON.stringify(NAMES),
  ], { env: { ...process.env, PYTHONPATH: "." } });
  const expected = JSON.parse(stdout);
  const { url, stop } = await hub("fresh");
  try {
    await page.goto(`${url}/setup`);
    for (const [index, name] of NAMES.entries()) {
      await page.fill("#field-full_name", name);
      await expect(page.locator("#field-username")).toHaveValue(expected[index]);
    }
  } finally {
    await stop();
  }
});

test("axe finds no violations on the pages before sign-in at both sizes", async ({ page }) => {
  const ready = await hub("ready");
  const fresh = await hub("fresh");
  try {
    for (const size of SIZES) {
      await page.setViewportSize(size);
      await page.goto(`${ready.url}/login`);
      await expectNoViolations(page);
      await page.goto(`${ready.url}/login?reason=expired`);
      await expectNoViolations(page);
      await logIn(page, "dana.reyes", "not-the-password");
      await expectNoViolations(page);
      await page.goto(`${fresh.url}/setup`);
      await expectNoViolations(page);
      await page.click("form[action='/setup'] button[type=submit]");
      await expectNoViolations(page);
    }
    await page.goto(`${ready.url}/login`);
    await logIn(page, "leo.martins", PASSWORD);
    await expectNoViolations(page);
  } finally {
    await ready.stop();
    await fresh.stop();
  }
});

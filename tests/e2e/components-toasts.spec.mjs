import { spawn } from "node:child_process";

import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";

let port = 8991;
const children = [];

async function start(scenario, theme) {
  for (let attempt = 1; attempt <= 3; attempt += 1) {
    port += 1;
    const child = spawn(
      ".venv/bin/python",
      [
        "scripts/staff_demo_server.py",
        "--root",
        `/tmp/et-e2e-toasts-${port}`,
        "--port",
        String(port),
        "--scenario",
        scenario,
        "--theme",
        theme,
      ],
      { env: { ...process.env, PYTHONPATH: "." }, stdio: "ignore" },
    );
    children.push(child);
    const deadline = Date.now() + 15000;
    while (Date.now() < deadline) {
      try {
        await fetch(`http://127.0.0.1:${port}/`);
        return port;
      } catch {
        if (child.exitCode !== null) break;
        await new Promise((resolve) => setTimeout(resolve, 150));
      }
    }
  }
  throw new Error("The demo server never started");
}

test.afterAll(() => {
  for (const child of children) child.kill();
});

async function open(page, target, theme) {
  await page.context().addCookies([
    {
      name: "echotrace_staff_session",
      value: "session-1",
      domain: "127.0.0.1",
      path: "/",
    },
  ]);
  await page.goto(`http://127.0.0.1:${target}/components/toasts`);
  await expect(page.locator("html")).toHaveAttribute(
    "data-staff-theme",
    theme,
  );
}

test("the keyboard reaches each close button and hides its toast", async ({
  page,
}) => {
  const target = await start("ready", "default");
  await open(page, target, "default");
  const toasts = page.locator(".ts-toast");
  await expect(toasts).toHaveCount(3);
  const firstClose = toasts.nth(0).locator(".ts-toast-close");
  await firstClose.focus();
  await page.keyboard.press("Enter");
  await expect(toasts.nth(0)).toBeHidden();
  await expect(toasts.nth(1)).toBeVisible();
  await page.keyboard.press("Tab");
  const secondClose = toasts.nth(1).locator(".ts-toast-close");
  await expect(secondClose).toBeFocused();
});

test("axe finds no violations on the toast demo in both themes", async ({
  page,
}) => {
  for (const theme of ["default", "high_contrast"]) {
    const target = await start("ready", theme);
    await open(page, target, theme === "high_contrast" ? "high-contrast" : "default");
    const results = await new AxeBuilder({ page })
      .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"])
      .analyze();
    expect(results.violations).toEqual([]);
  }
});
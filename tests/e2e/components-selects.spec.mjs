import { spawn } from "node:child_process";

import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";

let port = 9001;
const children = [];

async function start(scenario, theme) {
  for (let attempt = 1; attempt <= 3; attempt += 1) {
    port += 1;
    const child = spawn(
      ".venv/bin/python",
      [
        "scripts/staff_demo_server.py",
        "--root",
        `/tmp/et-e2e-selects-${port}`,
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
  await page.goto(`http://127.0.0.1:${target}/components/selects`);
  await expect(page.locator("html")).toHaveAttribute(
    "data-staff-theme",
    theme,
  );
}

test("the keyboard opens the menu, finds an option and chooses it", async ({
  page,
}) => {
  const target = await start("ready", "default");
  await open(page, target, "default");
  const trigger = page.locator(".ts-select-trigger");
  const menu = page.locator(".ts-select-menu");
  const find = page.locator(".ts-select-find");
  await expect(menu).toBeHidden();
  await trigger.focus();
  await page.keyboard.press("Enter");
  await expect(menu).toBeVisible();
  await expect(find).toBeFocused();
  await page.keyboard.type("fre");
  const options = page.locator(".ts-select-options li");
  await expect(options.filter({ hasText: "French" })).toBeVisible();
  await expect(options).toHaveCount(5);
  await expect(page.locator(".ts-select-options li:not([hidden])")).toHaveCount(
    1,
  );
  await page.keyboard.press("Enter");
  await expect(menu).toBeHidden();
  await expect(page.locator(".ts-select-value")).toHaveText("French");
  await expect(trigger).toBeFocused();
  await trigger.click();
  await expect(find).toHaveValue("");
  await page.keyboard.press("Escape");
  await expect(menu).toBeHidden();
  await expect(trigger).toBeFocused();
});

test("axe finds no violations on the select demo in both themes", async ({
  page,
}) => {
  for (const theme of ["default", "high_contrast"]) {
    const target = await start("ready", theme);
    await open(
      page,
      target,
      theme === "high_contrast" ? "high-contrast" : "default",
    );
    const results = await new AxeBuilder({ page })
      .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"])
      .analyze();
    expect(results.violations).toEqual([]);
  }
});
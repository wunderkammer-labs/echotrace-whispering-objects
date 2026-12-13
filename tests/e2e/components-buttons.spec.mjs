import { spawn } from "node:child_process";

import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";

let port = 8961;
const children = [];

async function start(scenario, theme) {
  for (let attempt = 1; attempt <= 3; attempt += 1) {
    port += 1;
    const child = spawn(
      ".venv/bin/python",
      [
        "scripts/staff_demo_server.py",
        "--root",
        `/tmp/et-e2e-components-${port}`,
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
  await page.goto(`http://127.0.0.1:${target}/components/buttons`);
  await expect(page.locator("html")).toHaveAttribute(
    "data-staff-theme",
    theme,
  );
}

test("the keyboard reaches a button, shows the focus ring and follows it", async ({
  page,
}) => {
  const widths = { default: "2px", high_contrast: "3px" };
  for (const theme of ["default", "high_contrast"]) {
    const target = await start("ready", theme);
    await open(page, target, theme === "high_contrast" ? "high-contrast" : "default");
    const first = page.locator(".components-board .cell").first();
    await page.keyboard.press("Tab");
    await expect(first.locator("a, button")).toBeFocused();
    const outline = await first
      .locator("a, button")
      .evaluate((element) => getComputedStyle(element).outlineWidth);
    expect(outline).toBe(widths[theme]);
    await page.keyboard.press("Enter");
    await expect(page).toHaveURL(/\/issues$/);
  }
});

test("axe finds no violations on the button demo in both themes", async ({
  page,
}) => {
  for (const theme of ["default", "high_contrast"]) {
    const target = await start("ready", theme);
    await open(page, target, theme === "high_contrast" ? "high-contrast" : "default");
    const result = await new AxeBuilder({ page }).analyze();
    expect(result.violations, JSON.stringify(result.violations)).toEqual([]);
  }
});
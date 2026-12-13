import { spawn } from "node:child_process";

import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";

let port = 8981;
const children = [];

async function start(scenario, theme) {
  for (let attempt = 1; attempt <= 3; attempt += 1) {
    port += 1;
    const child = spawn(
      ".venv/bin/python",
      [
        "scripts/staff_demo_server.py",
        "--root",
        `/tmp/et-e2e-dialogs-${port}`,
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
  await page.goto(`http://127.0.0.1:${target}/components/dialogs`);
  await expect(page.locator("html")).toHaveAttribute(
    "data-staff-theme",
    theme,
  );
}

test("the open dialog takes focus, keeps it inside and Esc returns it", async ({
  page,
}) => {
  const target = await start("ready", "default");
  await open(page, target, "default");
  const trigger = page.locator("[data-dialog-open]");
  const overlay = page.locator("[data-dialog-overlay]");
  await expect(overlay).toBeHidden();
  await trigger.focus();
  await page.keyboard.press("Enter");
  await expect(overlay).toBeVisible();
  const cancel = overlay.locator("button", { hasText: "Cancel" });
  const confirm = overlay.locator("button", { hasText: "Delete object" });
  await expect(cancel).toBeFocused();
  await page.keyboard.press("Tab");
  await expect(confirm).toBeFocused();
  await page.keyboard.press("Tab");
  await expect(cancel).toBeFocused();
  await page.keyboard.press("Shift+Tab");
  await expect(confirm).toBeFocused();
  await page.keyboard.press("Escape");
  await expect(overlay).toBeHidden();
  await expect(trigger).toBeFocused();
});

test("axe finds no violations on the dialog demo in both themes", async ({
  page,
}) => {
  for (const theme of ["default", "high_contrast"]) {
    const target = await start("ready", theme);
    await open(page, target, theme === "high_contrast" ? "high-contrast" : "default");
    await page.locator("[data-dialog-open]").click();
    const results = await new AxeBuilder({ page })
      .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"])
      .analyze();
    expect(results.violations).toEqual([]);
    await page.keyboard.press("Escape");
  }
});
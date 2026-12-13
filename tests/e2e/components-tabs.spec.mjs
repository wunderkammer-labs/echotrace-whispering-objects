import { spawn } from "node:child_process";

import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";

let port = 9201;
const children = [];

async function start(scenario, theme) {
  for (let attempt = 1; attempt <= 3; attempt += 1) {
    port += 1;
    const child = spawn(
      ".venv/bin/python",
      [
        "scripts/staff_demo_server.py",
        "--root",
        `/tmp/et-e2e-tabs-${port}`,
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

const pages = ["/components/tabs", "/components/tabs-states", "/components/fields"];

for (const theme of ["default", "high_contrast"]) {
  for (const path of pages) {
    test(`axe finds no violations on ${path} in ${theme}`, async ({ page }) => {
      const target = await start("ready", theme);
      await page.context().addCookies([
        {
          name: "echotrace_staff_session",
          value: "session-1",
          domain: "127.0.0.1",
          path: "/",
        },
      ]);
      await page.goto(`http://127.0.0.1:${target}${path}`);
      await expect(page.locator("html")).toHaveAttribute(
        "data-staff-theme",
        theme === "high_contrast" ? "high-contrast" : "default",
      );
      const results = await new AxeBuilder({ page })
        .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"])
        .analyze();
      expect(results.violations).toEqual([]);
    });
  }
}
import { spawn } from "node:child_process";

import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";

let port = 8971;
const children = [];

async function start(scenario, theme) {
  for (let attempt = 1; attempt <= 3; attempt += 1) {
    port += 1;
    const child = spawn(
      ".venv/bin/python",
      [
        "scripts/staff_demo_server.py",
        "--root",
        `/tmp/et-e2e-tables-${port}`,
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
  await page.goto(`http://127.0.0.1:${target}/components/tables/live`);
  await expect(page.locator("html")).toHaveAttribute(
    "data-staff-theme",
    theme,
  );
}

function heading(page, label) {
  return page.locator("#table thead th", { hasText: label });
}

test("the live table sorts one column at a time and shows its direction", async ({
  page,
}) => {
  const target = await start("ready", "default");
  await open(page, target, "default");
  await heading(page, "Object").locator("button").click();
  await expect(heading(page, "Object")).toHaveAttribute(
    "aria-sort",
    "ascending",
  );
  await expect(page.locator("#table tbody tr").first()).toContainText(
    "Cedar Door",
  );
  await heading(page, "Object").locator("button").click();
  await expect(heading(page, "Object")).toHaveAttribute(
    "aria-sort",
    "descending",
  );
  await expect(page.locator("#table tbody tr").first()).toContainText(
    "Wind Chime",
  );
  await heading(page, "Battery").locator("button").click();
  await expect(heading(page, "Object")).not.toHaveAttribute("aria-sort", /./);
  await expect(heading(page, "Battery")).toHaveAttribute(
    "aria-sort",
    "ascending",
  );
  await expect(
    heading(page, "Access").locator("button"),
  ).toBeDisabled();
});

test("find and chips work on the whole list, never only the page shown", async ({
  page,
}) => {
  const target = await start("ready", "default");
  await open(page, target, "default");
  await page.locator("[data-table-find]").fill("chime");
  await expect(page.locator("#table tbody tr")).toHaveCount(1);
  await expect(page.locator("[data-table-showing]")).toHaveText(
    "Showing 1–1 of 1",
  );
  await page.locator("[data-table-find]").fill("");
  await page.locator(".ts-live-chips .ts-chip").nth(2).click();
  await expect(page.locator("#table tbody tr")).toHaveCount(3);
  await expect(page.locator("[data-table-showing]")).toHaveText(
    "Showing 1–3 of 3",
  );
  await page.locator(".ts-live-chips .ts-chip").nth(0).click();
  await expect(page.locator(".ts-live-chips .ts-chip").first()).toContainText(
    "12",
  );
});

test("paging shows ten rows a page and disables the ends", async ({ page }) => {
  const target = await start("ready", "default");
  await open(page, target, "default");
  await expect(page.locator("[data-table-showing]")).toHaveText(
    "Showing 1–10 of 12",
  );
  await expect(page.locator("[data-table-previous]")).toBeDisabled();
  await page.locator("[data-table-next]").click();
  await expect(page.locator("[data-table-showing]")).toHaveText(
    "Showing 11–12 of 12",
  );
  await expect(page.locator("[data-table-next]")).toBeDisabled();
  await page.locator("[data-table-previous]").click();
  await expect(page.locator("[data-table-showing]")).toHaveText(
    "Showing 1–10 of 12",
  );
});

test("axe finds no violations on the live table in both themes", async ({
  page,
}) => {
  for (const theme of ["default", "high_contrast"]) {
    const target = await start("ready", theme);
    await open(page, target, theme === "high_contrast" ? "high-contrast" : "default");
    const result = await new AxeBuilder({ page }).analyze();
    expect(result.violations, JSON.stringify(result.violations)).toEqual([]);
  }
});
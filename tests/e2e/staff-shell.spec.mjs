import { execFile, spawn } from "node:child_process";
import { promisify } from "node:util";

import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";

const run = promisify(execFile);

let port = 8941;
const children = [];

function start(scenario, theme) {
  port += 1;
  const child = spawn(
    ".venv/bin/python",
    [
      "scripts/staff_demo_server.py",
      "--root",
      `/tmp/et-e2e-${port}`,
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
  return port;
}

async function waitReady(target) {
  const deadline = Date.now() + 15000;
  while (Date.now() < deadline) {
    try {
      await fetch(`http://127.0.0.1:${target}/`);
      return;
    } catch {
      await new Promise((resolve) => setTimeout(resolve, 150));
    }
  }
  throw new Error("The demo server never started");
}

async function open(page, target, path, theme = "default") {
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
    theme,
  );
}

test.afterAll(async () => {
  for (const child of children) child.kill();
});

test("the shell shows the story, the person and the badge", async ({ page }) => {
  const target = start("ready", "default");
  await waitReady(target);
  await page.setViewportSize({ width: 1440, height: 1024 });
  await open(page, target, "/");
  await expect(page.locator(".brand-story")).toHaveText("The Lantern Case");
  await expect(page.locator(".user-name")).toHaveText("Dana Reyes");
  await expect(page.locator(".badge-state-label")).toHaveText("Exhibit open");
  await expect(page.locator(".badge-health-label")).toHaveText("System ready");
  await expect(page.locator(".page-description")).toContainText(
    "Everything is running.",
  );
});

test("the user menu opens, closes on Escape and closes on an outside click", async ({ page }) => {
  const target = start("ready", "default");
  await waitReady(target);
  await page.setViewportSize({ width: 1440, height: 1024 });
  await open(page, target, "/");
  const button = page.locator(".user-menu");
  const panel = page.locator("#user-menu");
  await expect(panel).toBeHidden();
  await button.click();
  await expect(panel).toBeVisible();
  await expect(button).toHaveAttribute("aria-expanded", "true");
  await expect(panel.locator(".user-menu-item")).toHaveCount(3);
  await expect(panel).toContainText("User settings");
  await expect(panel).toContainText("High contrast dark mode");
  await expect(panel).toContainText("Log out");
  await page.keyboard.press("Escape");
  await expect(panel).toBeHidden();
  await expect(button).toBeFocused();
  await button.click();
  await expect(panel).toBeVisible();
  await page.locator(".brand-story").click();
  await expect(panel).toBeHidden();
});

test("the theme switch turns high contrast on and off again", async ({ page }) => {
  const target = start("ready", "default");
  await waitReady(target);
  await page.setViewportSize({ width: 1440, height: 1024 });
  await open(page, target, "/");
  await page.locator(".user-menu").click();
  await page.getByRole("button", { name: "High contrast dark mode" }).click();
  await expect(page.locator("html")).toHaveAttribute("data-staff-theme", "high-contrast");
  await expect(page.locator(".user-name")).toHaveText("Dana Reyes");
  await page.locator(".user-menu").click();
  const panel = page.locator("#user-menu");
  await expect(panel).toContainText("Light mode");
  await expect(panel.locator(".user-menu-item .icon").nth(1)).toHaveAttribute(
    "style",
    /sun\.svg/,
  );
  await page.getByRole("button", { name: "Light mode" }).click();
  await expect(page.locator("html")).toHaveAttribute("data-staff-theme", "default");
  await page.locator(".user-menu").click();
  await expect(panel.locator(".user-menu-item .icon").nth(1)).toHaveAttribute(
    "style",
    /contrast\.svg/,
  );
});

test("the badge counts and names issues the same way the Issues page does", async ({ page }) => {
  const target = start("check-today", "default");
  await waitReady(target);
  await page.setViewportSize({ width: 1440, height: 1024 });
  await page.clock.install();
  await open(page, target, "/issues");
  await expect(page.locator(".badge-health-label")).toHaveText(
    "Check today: Token 07 battery low",
  );
  await expect(page.locator(".issue-title")).toHaveText("Token 07’s battery is low.");
  await expect(page.locator(".nav-count")).toHaveText("1");
  await run(
    ".venv/bin/python",
    [
      "-c",
      `import sqlite3,time;db=sqlite3.connect(f'/tmp/et-e2e-${target}/generations/00000000-0000-4000-8000-000000000001/hub.db');`
      + `db.execute('UPDATE issue_fact SET resolved_ms=?', (int(time.time()*1000),));`
      + `db.execute('DELETE FROM active_issue');db.commit()`,
    ],
  );
  await page.clock.runFor(6000);
  await expect(page.locator(".badge-health-label")).toHaveText("System ready");
  await expect(page.locator(".nav-count")).toHaveCount(0);
  await expect(page.locator("[data-issues-summary]")).toHaveText("Nothing is wrong right now.");
  await expect(page.locator(".all-clear-title")).toHaveText("Nothing needs attention");
});

test("polling backs off while requests fail and resumes after", async ({ page }) => {
  const target = start("ready", "default");
  await waitReady(target);
  await page.clock.install();
  await open(page, target, "/");
  let requests = 0;
  let successes = 0;
  page.on("response", (reply) => {
    if (reply.url().endsWith("/api/status")) successes += 1;
  });
  await page.route("**/api/status", (route) => {
    requests += 1;
    return route.abort();
  });
  for (let i = 0; i < 12; i += 1) await page.clock.runFor(5000);
  await expect.poll(() => requests).toBeGreaterThanOrEqual(2);
  expect(requests).toBeLessThanOrEqual(4);
  await page.unroute("**/api/status");
  const before = successes;
  for (let i = 0; i < 20 && successes === before; i += 1) {
    await page.clock.runFor(5000);
    await page.waitForTimeout(100);
  }
  expect(successes).toBeGreaterThan(before);
});

test("a hidden tab stops polling and coming back resumes it", async ({ page }) => {
  const target = start("ready", "default");
  await waitReady(target);
  await page.clock.install();
  await open(page, target, "/");
  await page.clock.runFor(6000);
  let requests = 0;
  await page.route("**/api/status", (route) => {
    requests += 1;
    return route.continue();
  });
  await page.evaluate(() => {
    window.__hiddenDescriptor = Object.getOwnPropertyDescriptor(
      Document.prototype,
      "hidden",
    );
    Object.defineProperty(Document.prototype, "hidden", {
      configurable: true,
      get: () => true,
    });
    document.dispatchEvent(new Event("visibilitychange"));
  });
  for (let i = 0; i < 4; i += 1) await page.clock.runFor(5000);
  expect(requests).toBe(0);
  await page.evaluate(() => {
    Object.defineProperty(Document.prototype, "hidden", window.__hiddenDescriptor);
    document.dispatchEvent(new Event("visibilitychange"));
  });
  await expect.poll(() => requests).toBeGreaterThanOrEqual(1);
});

test("the tablet drawer opens from the menu button and closes on Escape", async ({ page }) => {
  const target = start("ready", "default");
  await waitReady(target);
  await page.setViewportSize({ width: 820, height: 1180 });
  await open(page, target, "/");
  await expect(page.locator(".menu-button")).toBeVisible();
  await expect(page.locator(".topbar-logo.logo-light")).toBeVisible();
  await page.click(".menu-button");
  await expect(page.locator("body")).toHaveClass(/nav-open/);
  await expect(page.locator(".nav-backdrop")).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(page.locator("body")).not.toHaveClass(/nav-open/);
  await expect(page.locator(".nav-backdrop")).toBeHidden();
});

for (const [theme, scrim] of [["default", "color(srgb 0.109804 0.109804 0.105882 / 0.4)"], ["high_contrast", "color(srgb 0 0 0 / 0.6)"]]) {
  test(`the drawer dims the page with the dialog's scrim in ${theme}`, async ({ page }) => {
    const target = start("ready", theme);
    await waitReady(target);
    await page.setViewportSize({ width: 820, height: 1180 });
    await open(page, target, "/", theme === "high_contrast" ? "high-contrast" : "default");
    await page.click(".menu-button");
    const [drawer, dialog] = await page.evaluate(() => {
      const probe = document.createElement("dialog");
      probe.className = "dialog";
      document.body.append(probe);
      probe.showModal();
      const colours = [
        getComputedStyle(document.querySelector(".nav-backdrop")).backgroundColor,
        getComputedStyle(probe, "::backdrop").backgroundColor,
      ];
      probe.remove();
      return colours;
    });
    expect(drawer).toBe(dialog);
    expect(drawer).toBe(scrim);
  });
}

test("a hung status request is abandoned and polling carries on", async ({ page }) => {
  const target = start("ready", "default");
  await waitReady(target);
  await page.clock.install();
  await open(page, target, "/");
  let requests = 0;
  await page.route("**/api/status", () => {
    requests += 1;
  });
  for (let i = 0; i < 8; i += 1) await page.clock.runFor(5000);
  await expect.poll(() => requests).toBeGreaterThanOrEqual(2);
});

for (const width of [820, 768]) {
  test(`the closed drawer is out of the keyboard route at ${width} px`, async ({ page }) => {
    const target = start("ready", "default");
    await waitReady(target);
    await page.setViewportSize({ width, height: 1180 });
    await open(page, target, "/");
    await expect(page.locator(".sidebar")).toBeHidden();
    const menu = page.locator(".menu-button");
    await menu.focus();
    await page.keyboard.press("Enter");
    await expect(page.locator(".sidebar .nav-item").first()).toBeFocused();
    await page.keyboard.press("Escape");
    await expect(menu).toBeFocused();
    await expect(page.locator(".sidebar")).toBeHidden();
    for (let i = 0; i < 4; i += 1) {
      await page.keyboard.press("Tab");
      const inside = await page.evaluate(() =>
        document.querySelector(".sidebar").contains(document.activeElement),
      );
      expect(inside).toBe(false);
    }
  });
}

test("high contrast focus rings are 3 px", async ({ page }) => {
  const target = start("ready", "high_contrast");
  await waitReady(target);
  await page.setViewportSize({ width: 1440, height: 1024 });
  await open(page, target, "/", "high-contrast");
  const badge = page.locator(".badge");
  await badge.focus();
  await page.keyboard.press("Shift+Tab");
  await page.keyboard.press("Tab");
  await expect(badge).toBeFocused();
  expect(await badge.evaluate((element) => getComputedStyle(element).outlineWidth)).toBe("3px");
});

test("status never relies on colour alone", async ({ page }) => {
  const target = start("check-today", "default");
  await waitReady(target);
  await page.setViewportSize({ width: 1440, height: 1024 });
  await open(page, target, "/issues");
  await expect(page.locator(".issue-severity")).toHaveText("Check today");
  await expect(page.locator(".badge-health-label")).toContainText("Check today");
  await expect(page.locator(".nav-count")).toHaveText("1");
});

test("the keyboard reaches the skip link and focuses it visibly", async ({ page }) => {
  const target = start("ready", "default");
  await waitReady(target);
  await open(page, target, "/");
  await page.keyboard.press("Tab");
  const focused = page.locator(".skip-link");
  await expect(focused).toBeFocused();
  const outline = await focused.evaluate((element) =>
    getComputedStyle(element).outlineWidth,
  );
  expect(outline).not.toBe("0px");
});

test("axe finds no violations on the shell in both themes and sizes", async ({ page }) => {
  for (const theme of ["default", "high_contrast"]) {
    for (const scenario of ["ready", "check-today", "fix-now"]) {
      const target = start(scenario, theme);
      await waitReady(target);
      for (const path of ["/", "/issues"]) {
        for (const size of [
          { width: 1440, height: 1024 },
          { width: 820, height: 1180 },
          { width: 768, height: 1024 },
        ]) {
          await page.setViewportSize(size);
          await open(page, target, path, theme === "high_contrast" ? "high-contrast" : "default");
          const closed = await new AxeBuilder({ page }).analyze();
          expect(closed.violations, JSON.stringify(closed.violations)).toEqual([]);
          if (size.width <= 820) {
            await page.click(".menu-button");
            const drawer = await new AxeBuilder({ page }).analyze();
            expect(drawer.violations, JSON.stringify(drawer.violations)).toEqual([]);
          }
        }
      }
    }
  }
});
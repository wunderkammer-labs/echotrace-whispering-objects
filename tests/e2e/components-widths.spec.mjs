import { spawn } from "node:child_process";

import { expect, test } from "@playwright/test";

let port = 9301;
const children = [];

async function start(scenario, theme) {
  for (let attempt = 1; attempt <= 3; attempt += 1) {
    port += 1;
    const child = spawn(
      ".venv/bin/python",
      [
        "scripts/staff_demo_server.py",
        "--root",
        `/tmp/et-e2e-widths-${port}`,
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

const tableSlugs = [
  "activity-row",
  "activity-table-header",
  "column-heading",
  "filter-chip",
  "filter-chip-selected",
  "issue-history-row",
  "issue-history-table-header",
  "journey-table-header",
  "language-table-header",
  "staff-account-row",
  "staff-account-table-header",
  "token-table-header",
  "visitor-card-row",
  "visitor-card-table-header",
];

const pages = [
  ["/components/buttons", ".btn"],
  ["/components/quick-actions", ".quick-action"],
  ["/components/fields", ".field-input"],
  ["/components/dialogs", ".btn"],
  ["/components/toasts", ".ts-toast"],
  ["/components/selects", ".ts-select-trigger"],
  ["/components/tabs", ".ts-tab"],
  ["/components/tabs-states", ".ts-tab"],
  ["/components/chips/language", ".ts-chip"],
  ["/components/chips/role", ".ts-tag"],
  ["/components/chips/status", ".ts-status-tag"],
  ...tableSlugs.map((slug) => [
    `/components/tables/${slug}`,
    slug.endsWith("-header") || slug === "column-heading"
      ? ".ts-th"
      : slug.startsWith("filter-chip")
        ? ".ts-chip"
        : ".ts-td",
  ]),
];

for (const width of [1024, 820]) {
  test(`every demo page shows its component at ${width} px`, async ({
    page,
  }) => {
    const target = await start("ready", "default");
    await page.context().addCookies([
      {
        name: "echotrace_staff_session",
        value: "session-1",
        domain: "127.0.0.1",
        path: "/",
      },
    ]);
    await page.setViewportSize({ width, height: 1180 });
    for (const [path, selector] of pages) {
      await page.goto(`http://127.0.0.1:${target}${path}`);
      await expect(page.locator(selector).first(), path).toBeVisible();
    }
  });
}
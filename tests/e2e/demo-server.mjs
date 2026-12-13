import { expect, test } from "@playwright/test";

import { SESSION_COOKIE, startServer } from "../../scripts/visual-lib.mjs";

export const THEMES = { default: "default", "high-contrast": "high_contrast" };

export function demoServers(firstPort) {
  const ports = { default: firstPort, "high-contrast": firstPort + 1 };
  const stops = [];
  test.beforeAll(async () => {
    for (const [theme, port] of Object.entries(ports)) {
      stops.push(await startServer({ port, scenario: "ready", theme: THEMES[theme] }));
    }
  });
  test.afterAll(async () => {
    for (const stop of stops) await stop();
  });
  return async function open(page, path, theme = "default") {
    await page.context().addCookies([SESSION_COOKIE]);
    await page.goto(`http://127.0.0.1:${ports[theme]}${path}`);
    await expect(page.locator("html")).toHaveAttribute("data-staff-theme", theme);
  };
}

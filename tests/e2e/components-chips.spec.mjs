import { expect, test } from "@playwright/test";

import { demoServers } from "./demo-server.mjs";

const open = demoServers(9431);

test("language chips say their state in words, not by colour and dashes alone", async ({ page }) => {
  await open(page, "/components/chips");
  const names = await page.locator(".language-chip").evaluateAll(
    (chips) => chips.map((chip) => chip.textContent.trim()),
  );
  expect(names).toEqual(["EN, available", "EN, missing", "EN, draft"]);
  await expect(page.locator(".language-chip-edge").first()).toHaveAttribute("aria-hidden", "true");
});

test("status tags pair the colour with a word and a shape", async ({ page }) => {
  await open(page, "/components/chips");
  for (const tag of await page.locator(".status-tag").all()) {
    await expect(tag).not.toHaveText("");
    await expect(tag.locator(".status-tag-icon, .status-tag-dot")).toHaveCount(1);
  }
});

test("codes use the bundled mono font", async ({ page }) => {
  await open(page, "/components/chips");
  const loaded = await page.evaluate(async () => {
    await document.fonts.ready;
    return [...document.fonts]
      .filter((face) => face.family.replaceAll('"', "") === "Spline Sans Mono")
      .map((face) => face.status);
  });
  expect(loaded).toEqual(["loaded"]);
});

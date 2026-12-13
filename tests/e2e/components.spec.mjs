import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";

import { THEMES, demoServers } from "./demo-server.mjs";

const PAGES = ["buttons", "chips", "dialogs", "fields", "navigation", "quick-actions", "selects", "tables", "tabs", "toasts"];
const WIDTHS = [1440, 1024, 820];

const open = demoServers(9411);

for (const name of PAGES) {
  for (const theme of Object.keys(THEMES)) {
    test(`the ${name} demo is accessible and fits in ${theme}`, async ({ page }) => {
      for (const width of WIDTHS) {
        await page.setViewportSize({ width, height: 1024 });
        await open(page, `/components/${name}`, theme);
        const results = await new AxeBuilder({ page })
          .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"])
          .analyze();
        expect(results.violations, `${width} px`).toEqual([]);
        const overflow = await page.evaluate(
          () => document.documentElement.scrollWidth - window.innerWidth,
        );
        expect(overflow, `${width} px`).toBeLessThanOrEqual(0);
      }
    });
  }
}

import { mkdirSync, writeFileSync } from "node:fs";
import { join } from "node:path";

import { chromium } from "@playwright/test";
import { PNG } from "pngjs";

import {
  SESSION_COOKIE,
  TOLERANCE,
  boardFrom,
  countDifferences,
  readManifest,
  readReference,
  startServer,
} from "./visual-lib.mjs";

const PORT = Number(process.env.PORT ?? 8932);
const MANIFEST = readManifest();

const MENU_STRIP = { x: 1168, y: 0, width: 272, height: 245 };
const LIGHT_BEFORE_SIGN_IN = "The pages before sign-in always show the light theme (decided December 13, 2026), so this high contrast board is compared against the light page and differs everywhere.";
const SETUP_ROUNDING = "The board places the card at y 118 for a centre of 118.5 (the log in board rounds 238.5 up), so the page card sits 1 px lower. The boards also show example typed text; the demo shows empty fields.";

const BOARDS = [
  { id: 98545, scenario: "ready", path: "/" },
  { id: 253918, scenario: "ready", path: "/" },
  { id: 147141, scenario: "closed", path: "/" },
  { id: 254886, scenario: "closed", path: "/" },
  { id: 143611, scenario: "fix-now", path: "/" },
  { id: 254422, scenario: "fix-now", path: "/" },
  { id: 147372, scenario: "ready", path: "/" },
  { id: 255115, scenario: "ready", path: "/" },
  { id: 143452, scenario: "ready", path: "/issues" },
  { id: 253759, scenario: "ready", path: "/issues" },
  { id: 146938, scenario: "fix-now", path: "/issues" },
  { id: 254683, scenario: "fix-now", path: "/issues" },
  { id: 652950, scenario: "fix-now", path: "/issues" },
  { id: 653871, scenario: "fix-now", path: "/issues" },
  { id: 147676, scenario: "ready", path: "/login", signed_in: false, area: "auth" },
  { id: 255419, scenario: "ready", path: "/login", signed_in: false, area: "auth", note: LIGHT_BEFORE_SIGN_IN },
  { id: 147822, scenario: "first-login", path: "/choose-password", area: "auth" },
  { id: 255562, scenario: "first-login", path: "/choose-password", area: "auth" },
  { id: 601392, scenario: "fresh", path: "/setup", signed_in: false, area: "auth", note: SETUP_ROUNDING },
  { id: 602201, scenario: "fresh", path: "/setup", signed_in: false, area: "auth", note: LIGHT_BEFORE_SIGN_IN },
  { id: 98780, scenario: "ready", path: "/", open_menu: true, area: "menu", region: MENU_STRIP },
  { id: 254153, scenario: "ready", path: "/", open_menu: true, area: "menu", region: MENU_STRIP },
];

const NOTES = {
  dashboard: "Page content (stat cards, quick actions, issue rows) is phase 8; 3a shows a placeholder.",
  issues: "Live times differ from the board's 1:52 pm; no Reminder kind is raised until later phases, so the boards' visitor-card reminder row is absent.",
  auth: "The boards show the placeholder story name and example typed text (a username and password dots); the demo shows the real story name and empty fields.",
  menu: "Only the menu strip (x 1168-1440, y 0-245, the button and the open panel) is compared; the body below is the phase 8 placeholder. The remaining pixels are letter edges and corner pixels, which the design renderer and Chromium draw differently.",
};

async function capture(browser, board, path, signed_in = true, open_menu = false) {
  const context = await browser.newContext({
    viewport: { width: board.width, height: board.height },
    deviceScaleFactor: 1,
  });
  if (signed_in) await context.addCookies([SESSION_COOKIE]);
  const page = await context.newPage();
  await page.goto(`http://127.0.0.1:${PORT}${path}`);
  await page.waitForLoadState("networkidle");
  if (open_menu) {
    await page.click(".user-menu");
    await page.waitForLoadState("networkidle");
    await page.waitForTimeout(300);
  }
  const image = PNG.sync.read(await page.screenshot());
  await context.close();
  return image;
}

function clip(box, over) {
  const x = Math.max(box.x, over.x);
  const y = Math.max(box.y, over.y);
  const right = Math.min(box.x + box.width, over.x + over.width);
  const bottom = Math.min(box.y + box.height, over.y + over.height);
  return { x, y, width: Math.max(0, right - x), height: Math.max(0, bottom - y) };
}

function compare(board, reference, image, region) {
  const whole = region ?? { x: 0, y: 0, width: reference.width, height: reference.height };
  const full = countDifferences(reference, image, whole);
  const bands = board.width <= 820
    ? [{ x: 0, y: 0, width: reference.width, height: 64 }]
    : [
      { x: 0, y: 0, width: 240, height: reference.height },
      { x: 240, y: 0, width: reference.width - 240, height: 64 },
    ];
  const chrome = bands.reduce(
    (sum, band) => sum + countDifferences(reference, image, clip(band, whole)),
    0,
  );
  return { full, chrome };
}

const rows = [];
const browser = await chromium.launch();
try {
  for (const entry of BOARDS) {
    const board = boardFrom(MANIFEST, entry.id);
    const theme = board.theme === "high-contrast" ? "high_contrast" : "default";
    const stop = await startServer({ port: PORT, scenario: entry.scenario, theme });
    try {
      const image = await capture(
        browser,
        board,
        entry.path,
        entry.signed_in !== false,
        entry.open_menu === true,
      );
      mkdirSync("tests/visual/captures", { recursive: true });
      writeFileSync(
        join("tests/visual/captures", `${board.id}-${board.theme}.png`),
        PNG.sync.write(image),
      );
      const reference = readReference(board);
      const area = entry.area ?? (board.name.startsWith("Issues") ? "issues" : "dashboard");
      const sized = reference.width === image.width && reference.height === image.height;
      const counts = sized
        ? compare(board, reference, image, entry.region)
        : { full: null, chrome: null };
      rows.push({
        board,
        scenario: entry.scenario,
        ...counts,
        note: sized ? entry.note ?? NOTES[area] : "size mismatch",
      });
    } finally {
      await stop();
    }
  }
} finally {
  await browser.close();
}

const lines = [
  "# Shell visual differences",
  "",
  `Run ${new Date().toISOString().slice(0, 10)}. Tool: scripts/visual-diff.mjs.`,
  "Playwright chromium, deviceScaleFactor 1, viewport equals the board size.",
  `A pixel counts as different when any channel differs by more than ${TOLERANCE}.`,
  "Chrome means the sidebar column plus the top bar. The Dashboard body is a placeholder until",
  "phase 8; the Issues body is built.",
  "",
  "| Board | Theme | Scenario | Viewport | Full px | Chrome px | Notes |",
  "| --- | --- | --- | --- | --- | --- | --- |",
];
for (const row of rows) {
  lines.push(
    `| ${row.board.id} ${row.board.name} | ${row.board.theme} | ${row.scenario} |`
      + ` ${row.board.width}x${row.board.height} | ${row.full} | ${row.chrome} | ${row.note} |`,
  );
}
mkdirSync("tests/visual/differences", { recursive: true });
writeFileSync("tests/visual/differences/shell.md", `${lines.join("\n")}\n`);
console.log(lines.join("\n"));
